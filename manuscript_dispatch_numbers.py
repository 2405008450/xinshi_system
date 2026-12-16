"""笔译派稿号。编号按已确认的译员明细分配，独立于客户项目号。"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime
import re
from uuid import UUID

from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import UnboundExecutionError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from business_time import BUSINESS_TIMEZONE
from manuscript_models import ManuscriptArrangement as Line, ManuscriptDispatch as Batch
from manuscript_models import ManuscriptDispatchNumber as Number
from models import Translator
from resource_models import ResourcePerson


def numbers_ready(db) -> bool:
    if not isinstance(db, Session):
        return False
    try:
        if db.info.get("manuscript_number_ready"):
            return True
        if inspect(db.connection()).has_table(Number.__tablename__):
            db.info["manuscript_number_ready"] = True
            return True
        return False
    except UnboundExecutionError:
        return False


def _local(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=BUSINESS_TIMEZONE)
    return value.astimezone(BUSINESS_TIMEZONE)


def _resource_codes(db, translator_ids):
    # 人才主档与旧 translator 桥接，保留原始资源编号，不修改人才档案。
    query = select(Translator.id, Translator.translator_code)
    has_resources = inspect(db.connection()).has_table(ResourcePerson.__tablename__)
    if has_resources:
        query = query.add_columns(ResourcePerson.resource_code).outerjoin(
            ResourcePerson, ResourcePerson.id == func.coalesce(Translator.resource_person_id, Translator.id)
        )
    codes = {}
    for row in db.execute(query.where(Translator.id.in_(translator_ids))):
        code = ((row[2] if has_resources else None) or row[1] or "").strip()
        if not re.fullmatch(r"RC[0-9]{6,}", code):
            raise ValueError("请先核实译员的 RC 资源编号，无法生成派稿订单号")
        codes[row[0]] = code
    if codes.keys() != translator_ids:
        raise ValueError("存在未关联资源的译员，无法生成派稿订单号")
    return codes


def _historical_time(line, confirmed_at):
    # 早期个别服务使用的无时区确认时间早于数据库创建时间。
    # 取数据库创建时刻作为下限，不改写历史时间，不对整批数据做时区平移。
    event = line.reassigned_at or confirmed_at or line.created_at
    if event is None:
        raise ValueError("缺少派稿日期，无法补录派稿订单号")
    moment = _local(event)
    return max(moment, _local(line.created_at)) if line.created_at else moment


def project_day(order_no: str) -> date:
    """项目号日期决定编号和序列分组；派稿时间只用于同组历史排序。"""
    match = re.fullmatch(r"TP-(?:20)?([0-9]{6})-[0-9]+(?:[.][0-9]+)*", order_no or "")
    if match:
        try:
            return datetime.strptime("20" + match[1], "%Y%m%d").date()
        except ValueError:
            pass
    raise ValueError("原笔译订单号缺少有效项目日期，请先核实")


def _from_suborder(
    line: Line, project_order_no: str | None, previous_order_no: str | None,
) -> bool:
    if line.sub_order_id is not None or not project_order_no or not previous_order_no:
        return False
    return bool(re.fullmatch(re.escape(project_order_no) + r"(?:\.[0-9]+)+", previous_order_no))


def former_suborder_file_name(
    line: Line, project_order_no: str | None, previous_order_no: str | None,
) -> str | None:
    """仅原子单派稿改挂到自己的母单时，沿用该派稿的独立文件名。"""
    if not _from_suborder(line, project_order_no, previous_order_no):
        return None
    return (line.project_name_snapshot or "").strip() or None


def former_suborder_languages(
    db: Session, links: Iterable[tuple[Line, str | None, str | None, str | None]],
) -> dict[str, str]:
    """批量读取改挂母单前的派稿语向。子单号可以复用，须同时核对母单、原号和派稿单号。"""
    from business_numbering import BusinessNumberDeletionHistory as History, history_ready

    keys = {
        (f"translation_suborder:{line.translation_project_id}", old_no, number)
        for line, project_no, old_no, number in links
        if number and _from_suborder(line, project_no, old_no)
    }
    if not keys or not history_ready(db):
        return {}
    rows = db.execute(
        select(History.scope, History.number, History.snapshot["dispatch_order_no"],
               History.snapshot["language_pair"])
        .where(History.entity_type == "translation_sub_order",
               History.number.in_({old_no for _, old_no, _ in keys}))
        .order_by(History.deleted_at.desc(), History.id.desc())
    )
    result = {}
    for scope, old_no, number, language in rows:
        if (isinstance(number, str) and (scope, old_no, number) in keys
                and isinstance(language, str) and language.strip()):
            result.setdefault(number, language.strip())
    return result


def _lock_resources(db, groups):
    # 同一资源与项目日期串行取号。多人派稿固定加锁顺序，事务结束时释放。
    if db.get_bind().dialect.name == "postgresql":
        keys = sorted({f"manuscript-number:{code}:{day.isoformat()}" for code, day in groups})
        db.execute(text("""
            SELECT pg_advisory_xact_lock(hashtextextended(k, 0))
              FROM (SELECT unnest(CAST(:keys AS text[])) AS k ORDER BY k) AS ordered_keys
        """), {"keys": keys}).all()


def check_dispatch_targets(db, project_id, child_id, translator_ids, *, lock=False, current_line=None):
    """同一具体订单和同一资源只保留一笔有效派稿。草稿不占号，取消记录仍保留。"""
    ids = list(translator_ids)
    if not ids:
        return
    if lock and db.get_bind().dialect.name == "postgresql":
        # 不同草稿的批次锁各自独立。使用目标订单锁，等待上一笔确认提交后再查询。
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:target, 0))"),
                   {"target": f"manuscript-target:{project_id}:{child_id or 'root'}"})
    resource = func.coalesce(Translator.resource_person_id, Translator.id)
    people = dict(db.execute(select(Translator.id, resource).where(Translator.id.in_(ids))).all())
    keys = [people.get(key, key) for key in ids]
    if len(set(keys)) < len(keys):
        raise ValueError("同一订单不能重复选择同一译员")

    query = (select(Line.translator_name_snapshot, Line.status)
             .select_from(Line).join(Batch, Batch.id == Line.dispatch_id)
             .join(Translator, Translator.id == Line.translator_id)
             .where(Line.translation_project_id == project_id, Line.sub_order_id == child_id,
                    resource.in_(keys), Line.status.in_(("ready", "failed", "sent")),
                    Batch.confirmed_at.is_not(None), Batch.status != "cancelled"))
    if current_line is not None:
        query = query.where(Line.id != current_line)
    if numbers_ready(db):
        query = query.outerjoin(Number, Number.arrangement_id == Line.id).add_columns(Number.dispatch_order_no)
    previous = db.execute(query.order_by((Line.status == "sent").desc(), Line.created_at, Line.id).limit(1)).first()
    if previous:
        number = getattr(previous, "dispatch_order_no", None) or "（待核对编号）"
        state = {"ready": "待发送", "sent": "已发送", "failed": "发送失败"}[previous.status]
        raise ValueError(f"该订单已为{previous.translator_name_snapshot}安排派稿 {number}（{state}）。"
                         "请在稿件安排记录中打开原单，勿重复派稿。")


def plan_numbers(lines, codes, moments, reservations):
    """同一资源同一项目日期跨天续号，取消及删除后不复用已发号码。"""
    counters = defaultdict(int)
    for code, day, seq in reservations:
        counters[code, day] = max(counters[code, day], seq)
    for line in sorted(lines, key=lambda item: (moments[item.id], item.id)):
        code = codes[line.translator_id]
        day = project_day(line.order_no_snapshot)
        counters[code, day] += 1
        seq = counters[code, day]
        yield line, seq, f"{code}-TP{day:%y%m%d}-{seq:02d}"


def ensure_dispatch_numbers(
    db: Session, arrangements, *, actor_id: UUID | None, assigned_at: datetime | None,
    migration_id: UUID | None = None,
) -> list[Number]:
    """在调用方事务内发号并回填关系，返回本次新建的记录。重发、重复执行均沿用原号。"""
    lines = {line.id: line for line in arrangements}
    if not lines:
        return []
    if None in lines:
        raise ValueError("请先保存派稿明细")
    if not numbers_ready(db):
        raise ValueError("派稿编号表尚未初始化，暂不能发号")

    codes = _resource_codes(db, {line.translator_id for line in lines.values()})
    if assigned_at is None:
        confirmed = dict(db.execute(select(Batch.id, Batch.confirmed_at).where(
            Batch.id.in_({line.dispatch_id for line in lines.values() if line.dispatch_id})
        )).all())
        moments = {line.id: _historical_time(line, confirmed.get(line.dispatch_id))
                   for line in lines.values()}
    else:
        moments = dict.fromkeys(lines, _local(assigned_at))

    _lock_resources(db, {(codes[line.translator_id], project_day(line.order_no_snapshot)) for line in lines.values()})
    existing = {r.original_arrangement_id: r for r in db.scalars(
        select(Number).where(Number.original_arrangement_id.in_(lines.keys()))
    )}
    for key, record in existing.items():
        line = lines[key]
        if (record.arrangement_id, record.translator_id, record.translation_project_id, record.sub_order_id) != (
            line.id, line.translator_id, line.translation_project_id, line.sub_order_id
        ):
            raise ValueError("派稿号的原始关联不一致，请核实项目及译员")
        set_committed_value(line, "number_record", record)
    if len(existing) == len(lines):
        return []
    reservations = db.execute(
        select(Number.resource_code, Number.project_day, func.max(Number.sequence_no))
        .where(Number.resource_code.in_(codes.values()))
        .group_by(Number.resource_code, Number.project_day)
    )
    created = []
    now = datetime.now(BUSINESS_TIMEZONE)
    pending = (line for line in lines.values() if line.id not in existing)
    for line, seq, number in plan_numbers(pending, codes, moments, reservations):
        if line.status == "draft":
            raise ValueError("草稿尚未确认，不能分配派稿订单号")
        code = codes[line.translator_id]
        moment = moments[line.id]
        day = project_day(line.order_no_snapshot)
        reason = "backfill" if assigned_at is None else (
            "reassign" if line.reassigned_from_arrangement_id else "confirm"
        )
        record = Number(
            original_arrangement_id=line.id, arrangement_id=line.id, dispatch_id=line.dispatch_id,
            translation_project_id=line.translation_project_id, sub_order_id=line.sub_order_id,
            translator_id=line.translator_id, resource_code=code, project_day=day, sequence_no=seq,
            previous_order_no=line.order_no_snapshot, dispatch_order_no=number,
            reason=reason, assigned_at=moment, recorded_at=now, actor_id=actor_id, migration_id=migration_id,
        )
        created.append(record)
        set_committed_value(line, "number_record", record)
    db.add_all(created)
    db.flush()
    return created
