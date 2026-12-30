"""按已生效班次生成只读核算副本，原始打卡及申请快照始终保留。"""
from contextvars import ContextVar
from collections import defaultdict
from datetime import timedelta
from functools import wraps
from types import SimpleNamespace

from sqlalchemy.orm import object_session
from uuid import uuid4
from sqlalchemy import Uuid, DateTime, JSON, String, ForeignKey, inspect
from sqlalchemy.orm import mapped_column
from fastapi.encoders import jsonable_encoder
from models import Base, AppUser
from chat_time import now

_context = ContextVar('attendance_calculation', default=None)


def identity_periods_ready(db):
    from employee_identity import EmployeeIdentityPeriod
    return inspect(db.connection()).has_table(EmployeeIdentityPeriod.__tablename__)


class ScheduleInputs:
    """一次核算批量读取涉及的周/月安排，复用原班次解析规则。"""
    def __init__(self, db):
        self.db = db
        self.rows = {}
        self.availability = {}
        self.fixed_people = {}
        self.trainee_ids = set()
        self.identity_periods = {}
        self.temporary_shifts = {}
        self.delay_requests = {}

    def ready(self, checker):
        if checker not in self.availability:
            self.availability[checker] = checker(self.db)
        return self.availability[checker]

    def get(self, model, key):
        if (model, key) not in self.rows:
            self.rows[model, key] = self.db.get(model, key)
        return self.rows[model, key]

    def prefetch(self, days):
        from monthly_shift import MonthlyShiftPlan, ready as monthly_ready
        from weekly_shift import shift_week_start
        from weekly_shift_publication import WeeklyShiftPublication, ready as weekly_ready
        from weekend_duty_management import WeekendDutyPublication, ready as duty_ready
        from weekend_night_duty import NightDutyPlan, ready as night_ready
        months = {day.replace(day=1) for day in days}
        weeks = {shift_week_start(day) for day in days}
        for model, keys, checker in ((MonthlyShiftPlan, months, monthly_ready),
                                     (WeeklyShiftPublication, weeks, weekly_ready),
                                     (WeekendDutyPublication, months, duty_ready),
                                     (NightDutyPlan, months, night_ready)):
            missing = {key for key in keys if (model, key) not in self.rows}
            if not missing:
                continue
            column = list(model.__table__.primary_key.columns)[0]
            rows = self.db.query(model).filter(column.in_(missing)).all() if self.ready(checker) else []
            for key in missing:
                self.rows[model, key] = None
            for row in rows:
                self.rows[model, getattr(row, column.name)] = row

    def prefetch_adjustments(self, pairs):
        from attendance_delay_start import DelayStart, ready
        from attendance_service import midnight, stamp
        from employee_identity import EmployeeIdentityPeriod, trainee_ids
        from attendance_temporary_shift import TemporaryShift, ready as temporary_ready

        ids = {uid for uid, _ in pairs}
        self.trainee_ids.update(trainee_ids(self.db, list(ids)))
        days = {day for _, day in pairs}
        if self.ready(identity_periods_ready):
            periods = self.db.query(EmployeeIdentityPeriod).filter(
                EmployeeIdentityPeriod.user_id.in_(ids), EmployeeIdentityPeriod.start_date <= max(days),
                EmployeeIdentityPeriod.end_date > min(days),
            ).order_by(EmployeeIdentityPeriod.start_date, EmployeeIdentityPeriod.id)
            by_uid = defaultdict(list)
            for row in periods:
                by_uid[row.user_id].append(row)
            self.identity_periods.update({uid: by_uid[uid] for uid in ids})
        if self.ready(temporary_ready):
            rows = self.db.query(TemporaryShift).filter(TemporaryShift.user_id.in_(ids), TemporaryShift.day.in_(days))
            for row in rows:
                self.temporary_shifts.setdefault(row.day, {})[row.user_id] = row
        if not self.ready(ready):
            return
        delays = self.db.query(DelayStart).filter(
            DelayStart.user_id.in_(ids),
            DelayStart.requested_start >= midnight(min(days)),
            DelayStart.requested_start < midnight(max(days) + timedelta(days=1)),
        ).order_by(DelayStart.created_at.desc(), DelayStart.id.desc())
        for row in delays:
            self.delay_requests.setdefault((str(row.user_id), stamp(row.requested_start).date()), row)

    def trainees(self, ids, day):
        result = self.trainee_ids.intersection(ids)
        for uid in ids:
            for period in self.identity_periods.get(uid, []):
                if period.start_date <= day < period.end_date:
                    if period.is_management_trainee:
                        result.add(uid)
                    else:
                        result.discard(uid)
        return result

    def fixed_entries(self, values, only_active):
        import json
        from fixed_shift import entries
        key = json.dumps(values, sort_keys=True), only_active
        if key not in self.fixed_people:
            self.fixed_people[key] = entries(self.db, values, only_active=only_active)
        return self.fixed_people[key]


def calculation_scope(function):
    """一次业务调用共享班次查询；调用结束即清理，不跨请求缓存。"""
    @wraps(function)
    def wrapped(db, *args, **kwargs):
        current = _context.get()
        if current is not None and current['db'] is db:
            return function(db, *args, **kwargs)
        token = _context.set({'db': db, 'shifts': {}, 'groups': {}})
        try:
            return function(db, *args, **kwargs)
        finally:
            _context.reset(token)
    return wrapped


def state(db):
    current = _context.get()
    return current if current is not None and current['db'] is db else {'db': db, 'shifts': {}, 'groups': {}}


def load_shifts(db, pairs, cache):
    """同日人员一起解析，报表及后续年假、追责计算复用结果。"""
    from models import AppUser
    import attendance_service as attendance
    pending = set(pairs) - cache['shifts'].keys()
    if not pending:
        return
    users = {row.id: row for row in db.query(AppUser).filter(AppUser.id.in_({uid for uid, _ in pending})).all()}
    schedule = cache.setdefault('schedule', ScheduleInputs(db))
    schedule.prefetch({day for _, day in pending})
    schedule.prefetch_adjustments(pending)
    by_day = defaultdict(list)
    for uid, day in pending:
        by_day[day].append(uid)
    for day, ids in sorted(by_day.items()):
        shifts = attendance.shifts_for(db, [users[uid] for uid in ids if uid in users], day, schedule=schedule)
        for uid in ids:
            cache['shifts'][uid, day] = shifts.get(str(uid))


def project_rows(db, rows):
    """输入须包含所选日期的全部组；返回普通对象，绝不污染 ORM。"""
    cache = state(db)
    load_shifts(db, {(row.user_id, row.day) for row in rows}, cache)
    groups = defaultdict(list)
    for row in rows:
        if hasattr(row, 'segment'):
            groups[row.user_id, row.day].append(row)
    cache['groups'].update(groups)
    return [project(row, db, cache) for row in rows]


def project(row, db=None, cache=None):
    if getattr(row, '_attendance_projected', False):
        return row
    db = db if db is not None else object_session(row) if hasattr(row, '_sa_instance_state') else None
    if db is None or not all(hasattr(row, name) for name in ('id', 'user_id', 'check_in', 'check_out')):
        return row
    import attendance_clock as clock
    import attendance_service as attendance
    cache = cache if cache is not None else state(db)
    key = row.user_id, row.day
    original = dict(row.shift_snapshot)
    values = {name: getattr(row, name) for name in ('id', 'user_id', 'day', 'check_in', 'check_out')}
    if hasattr(row, 'segment'):
        values.update(segment=row.segment, confirmations=dict(row.confirmations))
    if original.get('overtime_only'):
        shift = original
    else:
        load_shifts(db, {key}, cache)
        effective = cache['shifts'][key]
        if not effective:
            shift = {**original, 'recalculation_warning': '缺少有效班次依据，暂按原打卡班次核算，请联系行政核对'}
        else:
            effective = clock.clock_shift(effective)
            # 保留本人实际居家声明和跨日签退带入的上班基准，不带入旧班次时间。
            for name in ('late_start_at', 'start_adjustment_id', 'home_office_day', 'home_office_approval_status', 'home_office_hours', 'clock_pairs_unrestricted'):
                if name in original and (name != 'home_office_day' or original[name]):
                    effective[name] = original[name]
            if not hasattr(row, 'segment'):
                shift = effective
            else:
                if key not in cache['groups']:
                    cache['groups'][key] = db.query(clock.Clock).filter_by(user_id=row.user_id, day=row.day).all()
                siblings = cache['groups'][key]
                if not any(item.id == row.id for item in siblings):
                    siblings.append(row)
                regular = sorted([item for item in siblings if not item.shift_snapshot.get('overtime_only')], key=lambda item: (attendance.stamp(item.check_in), item.segment))
                position = next((index for index, item in enumerate(regular) if item.id == row.id), 0)
                parts = clock.segments(effective)
                if clock.allows_multiple(effective):
                    shift = clock.snapshot(effective, row.segment)
                    shift['continuation'] = position > 0
                elif original.get('code') == effective.get('code') and row.segment < len(parts):
                    # 漏了第一段的历史补卡仍按其原段号核算，不能误映射为白天。
                    shift = clock.snapshot(effective, row.segment)
                elif position < len(parts):
                    shift = clock.snapshot(effective, position)
                else:
                    # 改为单段后多出来的实际工作组仍保留，只对第一组判断迟到。
                    shift = {**clock.snapshot(effective, 0), 'continuation': True,
                             'recalculation_warning': '已有打卡组数超过新班次分段数，保留实际工作组，请行政核对'}
                if len(parts) > 1 and not clock.allows_multiple(effective) and len(clock.segments(clock.clock_shift(original))) == 1:
                    shift = {**shift, 'periods': effective['periods'], 'continuation': position > 0,
                             'recalculation_warning': '原打卡为整日组，新班次为分段班，暂按完整班次核算，请行政核对分段'}
                # 晚餐只抵扣一次，依据实际确认顺序，不沿用可能失效的旧组标记。
                preceding = [item for item in siblings if item.id != row.id and item.check_out and
                             (attendance.stamp(item.check_out), item.segment) <
                             (attendance.stamp(row.check_out) if row.check_out else attendance.stamp(row.check_in), row.segment)]
                shift['dinner_already_deducted'] = any(item.confirmations.get('dinner_eaten') is True and clock.dinner_confirmation_required(item.day, item.check_out) for item in preceding)
    return SimpleNamespace(**values, shift_snapshot=shift, _attendance_projected=True)


def leave_days(db, leave, saved_days=None):
    """申请实际区间不变；每个业务日按生效班次重新求交。"""
    import attendance_service as attendance
    cache = state(db)
    uid = getattr(leave, 'employee_id', None) or leave.user_id
    left = attendance.stamp(getattr(leave, 'start_date', None) or leave.start_at)
    right = attendance.stamp(getattr(leave, 'end_date', None) or leave.end_at)
    day = left.date()
    days = []
    while attendance.midnight(day) < right:
        days.append(day)
        day += timedelta(days=1)
    load_shifts(db, {(uid, day) for day in days}, cache)
    saved = {item['day']: item for item in saved_days or []}
    result = []
    for day in days:
        shift = cache['shifts'][uid, day]
        if shift is None and day.isoformat() in saved:
            old = saved[day.isoformat()]
            result.append({**old, 'shift': {**(old.get('shift') or {}), 'recalculation_warning': '缺少有效班次依据，暂按原请假快照核算'}})
            continue
        old = saved.get(day.isoformat())
        if old and shift and all((old.get('shift') or {}).get(name) == shift.get(name) for name in ('code', 'periods', 'effective_periods')):
            # 班次未变时保留既有核准时长；只重算受班次调整影响的日期。
            result.append({**old, 'shift': shift})
            continue
        minutes = round(sum(attendance.overlap(left, right, a, b) for a, b in attendance.intervals(day, shift)) / 60, 2)
        result.append({'day': day.isoformat(), 'shift': shift, 'minutes': minutes})
    return result


def prime_leaves(db, leaves):
    """先收集全部申请日期，避免不同人员的同日请假逐条查询。"""
    import attendance_service as attendance
    pairs = set()
    for leave in leaves:
        uid = getattr(leave, 'employee_id', None) or leave.user_id
        left = attendance.stamp(getattr(leave, 'start_date', None) or leave.start_at)
        right = attendance.stamp(getattr(leave, 'end_date', None) or leave.end_at)
        day = left.date()
        while attendance.midnight(day) < right:
            pairs.add((uid, day))
            day += timedelta(days=1)
    load_shifts(db, pairs, state(db))


def publish_change(db):
    """由班次写入方提交成功后调用；广播只用于界面失效通知。"""
    from models import AppUser
    from notification_ws import broadcast_to_users
    recipients = [str(uid) for uid, in db.query(AppUser.id).filter(AppUser.is_active.is_(True), AppUser.is_deleted.is_(False)).all()]
    broadcast_to_users(recipients, {'type': 'attendance_schedule_changed'})


class AttendanceRuleAudit(Base):
    __tablename__='attendance_rule_audit'
    id=mapped_column(Uuid,primary_key=True,default=uuid4)
    entity_id=mapped_column(Uuid,nullable=False,index=True)
    entity_type=mapped_column(String(40),nullable=False)
    actor_id=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=False)
    reason=mapped_column(String(500),nullable=False)
    before=mapped_column(JSON,nullable=False)
    after=mapped_column(JSON,nullable=False)
    created_at=mapped_column(DateTime(timezone=True),nullable=False,default=now)


def audit(db,user,row,before,after,reason):
    if before==after:return False
    if '_attendance_rule_audit_ready' not in db.info:db.info['_attendance_rule_audit_ready']=inspect(db.connection()).has_table('attendance_rule_audit')
    if db.info['_attendance_rule_audit_ready']:
        db.add(AttendanceRuleAudit(entity_id=row.id,entity_type=row.__tablename__,actor_id=user.id,reason=reason,before=jsonable_encoder(before),after=jsonable_encoder(after),created_at=now()))
    else:
        # 隔离测试和未初始化环境仍保留记录，不静默丢弃审计。
        if hasattr(row,'confirmations'):
            values=dict(row.confirmations or {})
            values['rule_adjustments']=[*values.get('rule_adjustments',[]),jsonable_encoder(dict(actor_id=user.id,reason=reason,before=before,after=after,created_at=now()))]
            row.confirmations=values
    return True


def recalculate(db, actor, start, end, user_ids=None, reason='排班修改后重新计算考勤'):
    """审计生效核算的前后变化，原始打卡和请假快照保持不变。"""
    import attendance_service as service
    import attendance_clock as clock
    from attendance_models import AttendanceDay, AttendanceLeave

    counts = dict(clocks=0, leaves=0)
    if not service.ready(db) or not inspect(db.connection()).has_table(AttendanceRuleAudit.__tablename__):
        return counts
    db.info['_attendance_rule_audit_ready'] = True
    models = [AttendanceDay] + ([clock.Clock] if clock.ready(db) else [])
    clocks = []
    for model in models:
        query = db.query(model).filter(model.day >= start, model.day <= end)
        if user_ids is not None:
            query = query.filter(model.user_id.in_(user_ids))
        clocks.extend(query.with_for_update().all())
    leaves = db.query(AttendanceLeave).filter(
        AttendanceLeave.start_at < service.midnight(end + timedelta(days=1)),
        AttendanceLeave.end_at > service.midnight(start),
    )
    if user_ids is not None:
        leaves = leaves.filter(AttendanceLeave.user_id.in_(user_ids))
    leaves = leaves.with_for_update().all()
    if not clocks and not leaves:
        return counts

    entries = db.query(AttendanceRuleAudit).filter(
        AttendanceRuleAudit.entity_id.in_([row.id for row in clocks + leaves])
    ).order_by(AttendanceRuleAudit.created_at.desc(), AttendanceRuleAudit.id.desc())
    latest = {}
    for entry in entries:
        if isinstance(entry.after, list) or isinstance(entry.after, dict) and 'periods' in entry.after:
            latest.setdefault((entry.entity_type, entry.entity_id), entry.after)

    for row, projected in zip(clocks, project_rows(db, clocks)):
        if row.shift_snapshot.get('overtime_only') or row.shift_snapshot.get('night_duty_session'):
            continue
        value = jsonable_encoder(projected.shift_snapshot)
        if value.get('recalculation_warning'):
            continue
        prior = latest.get((row.__tablename__, row.id), row.shift_snapshot)
        if audit(db, actor, row, prior, value, reason):
            counts['clocks'] += 1
    prime_leaves(db, leaves)
    for row in leaves:
        value = jsonable_encoder(leave_days(db, row, row.days))
        prior = latest.get((row.__tablename__, row.id), row.days)
        if audit(db, actor, row, prior, value, reason):
            counts['leaves'] += 1
    db.flush()
    return counts


def delayed_early_leave(rows,leaves):
    """顺延后的未出勤尾段折算请假；多段打卡先求并集，扣除正式请假。"""
    import attendance_service as service
    grouped={}
    for row in rows:grouped.setdefault((row.user_id,row.day),[]).append(project(row))
    events=[]
    for (uid,day),entries in grouped.items():
        regular=[r for r in entries if r.shift_snapshot.get('delay_start_id') and not r.shift_snapshot.get('overtime_only')]
        if not regular or any(not r.check_out for r in regular):continue
        last=max(regular,key=lambda r:service.stamp(r.check_out))
        shift=last.shift_snapshot;periods=service.intervals(day,shift)
        windows=service.merged([(service.stamp(item.start_date),service.stamp(item.end_date)) for item in leaves if item.employee_id==uid])
        spans=[]
        for left,right in periods:
            pieces=[(max(left,service.stamp(last.check_out)),right)]
            for a,b in windows:pieces=[part for c,d in pieces for part in ((c,min(d,a)),(max(c,b),d)) if part[1]>part[0]]
            spans.extend((a,b) for a,b in pieces if b>a)
        minutes=round(sum((b-a).total_seconds()/60 for a,b in service.merged(spans)),2)
        if minutes:events.append(dict(id=f'delay-early:{last.id}',clock_id=str(last.id),user_id=str(uid),day=day.isoformat(),source='delay_start_early_leave',source_label='延迟上班顺延后提前下班折算请假',start_at=spans[0][0],end_at=spans[-1][1],minutes=minutes,reason=f"延迟上班后应于 {shift['delayed_end_at']} 下班；未出勤尾段按请假统计，已扣除正式请假及班间休息"))
    return events
