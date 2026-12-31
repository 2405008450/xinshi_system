"""会后确认与逐人报告追加在同一事务完成；可删除、不重复生成。"""
from meeting_numbering import code_for
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from pydantic import BaseModel, Field, model_validator
from fastapi import HTTPException
from models import AppUser
from task_models import DailyReport, DailyReportItem
from meeting_models import Meeting, MeetingParticipant
from meeting_service import stamp, require_ready
from chat_time import now
from work_report_dates import report_business_date


class AgendaAllocation(BaseModel):
    agenda_index: int = Field(ge=0, le=49)
    user_ids: list[UUID] = Field(min_length=1, max_length=2000)
    minutes: int = Field(ge=1, le=1440)
    user_minutes: dict[UUID, int] = Field(default_factory=dict, max_length=2000)

    @model_validator(mode='after')
    def validate_minutes(self):
        if not set(self.user_minutes) <= set(self.user_ids) or any(value < 1 or value > 1440 for value in self.user_minutes.values()):
            raise ValueError('个人议程分钟数须为1至1440，并属于本议程参与人员')
        return self


class ActualWrite(BaseModel):
    start_at: datetime
    end_at: datetime
    user_ids: list[UUID] = Field(min_length=1, max_length=2000)
    agenda_allocations: list[AgendaAllocation] | None = Field(default=None, max_length=50)

    @model_validator(mode='after')
    def validate_time(self):
        if self.start_at.tzinfo is None or self.end_at.tzinfo is None:
            raise ValueError('请使用UTC+8会议时间')
        self.start_at, self.end_at = stamp(self.start_at), stamp(self.end_at)
        if self.end_at <= self.start_at or self.end_at - self.start_at > timedelta(hours=24):
            raise ValueError('实际耗时须为1分钟至24小时')
        if (self.end_at-self.start_at).total_seconds() < 60:
            raise ValueError('实际耗时至少1分钟')
        return self


def confirm(db, user, meeting_id, data):
    require_ready(db)
    row = db.query(Meeting).filter_by(id=meeting_id, organizer_id=user.id).with_for_update().first()
    if not row:
        raise HTTPException(404, '会议不存在或不是召开人')
    if row.confirmed_at:
        return {'already_confirmed': True, 'written_count': len(row.actual_user_ids)}
    if data.end_at > now():
        raise HTTPException(422, '会议尚未结束，不能确认实际结束时间')
    members = db.query(MeetingParticipant).filter_by(meeting_id=row.id).all()
    ids = set(data.user_ids) | {user.id}
    if not ids <= {p.user_id for p in members} | {user.id}:
        raise HTTPException(422, '实际参与人员须在会议邀请名单内，可剔除未到人员')
    users = db.query(AppUser).filter(AppUser.id.in_(ids)).order_by(AppUser.id).with_for_update().all()
    from math import ceil
    minutes = ceil((data.end_at-data.start_at).total_seconds()/60)
    allocations = {uid: [] for uid in ids}
    if data.agenda_allocations is not None:
        count = max(1, len(row.agendas))
        indexes = [item.agenda_index for item in data.agenda_allocations]
        if len(set(indexes)) != len(indexes) or set(indexes) != set(range(count)):
            raise HTTPException(422, '请逐项核对全部议程，每项只能分配一次')
        for item in data.agenda_allocations:
            if not set(item.user_ids) <= ids:
                raise HTTPException(422, '议程参与人员须在实际参会名单内')
            content = row.agendas[item.agenda_index]['content'] if row.agendas else row.topic
            for uid in set(item.user_ids):
                allocations[uid].append({'agenda_index': item.agenda_index, 'content': content,
                                         'minutes': item.user_minutes.get(uid, item.minutes)})
        for uid, values in allocations.items():
            if not values:
                raise HTTPException(422, '每名实际参会人员（含召开人）须分配议程工时')
            if sum(value['minutes'] for value in values) > 1440:
                raise HTTPException(422, '每人议程工时合计不能超过1440分钟')
    day = report_business_date(data.start_at)
    moment = now()
    reports = []
    actor_name = user.full_name or user.username
    association = row.association or {}
    projects = association.get('projects') or ([association['project']] if association.get('project') else [])
    projects = list({(project.get('project_type'), project.get('id')): project for project in projects}.values())
    project = projects[0] if len(projects) == 1 else {}
    project_name = '\n'.join(item.get('project_name') or item.get('order_no') or '-' for item in projects) if projects else row.topic
    order_no = '\n'.join(item.get('order_no') or '-' for item in projects) if projects else ''
    client_name = '\n'.join(item.get('client_name') or item.get('client_short_name') or '-' for item in projects) if projects else ''
    for person in users:
        report = db.query(DailyReport).filter_by(user_id=person.id, report_date=day).with_for_update().first()
        if not report:
            report = DailyReport(id=uuid4(), user_id=person.id, report_date=day, status='draft', generated_at=moment.replace(tzinfo=None), created_at=moment.replace(tzinfo=None), updated_at=moment.replace(tzinfo=None))
            db.add(report); db.flush()
        agendas = [a['content'] for a in row.agendas if str(person.id) in a['user_ids'] or person.id == user.id and a.get('same_people', True)]
        personal_allocations = sorted(allocations[person.id], key=lambda value: value['agenda_index'])
        personal_minutes = sum(value['minutes'] for value in personal_allocations) if data.agenda_allocations is not None else minutes
        content = f'{actor_name}召开的会议：{code_for(db, row)} · {row.topic}'
        if personal_allocations:
            content += '\n会议议程及耗时：\n' + '\n'.join(f"{value['agenda_index']+1}. {value['content']}（{value['minutes']}分钟）" for value in personal_allocations)
        elif agendas:
            content += '\n会议议程：\n' + '\n'.join(f'{i+1}. {text}' for i, text in enumerate(agendas))
        training = row.meeting_type == '培训会议'
        metadata = {'report_types': ['培训工作::培训会议' if training else '会议::'+row.meeting_type],
                    'order_no': order_no, 'selected_project_name': project_name,
                    'client_name': client_name, 'client_source': 'project' if projects else '',
                    'linked_projects': projects,
                    'quantity': 1, 'quantity_unit': '次', 'source': 'meeting', 'meeting_id': str(row.id),
                    '_feedback_key': str(uuid4()), 'added_at': moment.isoformat(),
                    'actual_start_at': data.start_at.isoformat(), 'actual_end_at': data.end_at.isoformat()}
        metadata['meeting_agenda_minutes'] = personal_allocations
        if project:
            metadata.update(project_id=project['id'], selected_project_type=project['project_type'])
        if association.get('technical_task_id'):
            metadata['technical_task_id'] = association['technical_task_id']
        entry = DailyReportItem(id=uuid4(), report_id=report.id, source_type='manual', source_id=row.id,
            task_type='培训工作' if training else '会议', task_name=project_name[:255],
            progress_content=content, duration_minutes=personal_minutes, sort_order=max((i.sort_order for i in report.items),default=-1)+1,
            display_metadata=metadata, created_at=moment.replace(tzinfo=None))
        report.items.append(entry)
        report.updated_at = moment.replace(tzinfo=None)
        reports.append(report)
    row.actual_start_at, row.actual_end_at = data.start_at, data.end_at
    row.actual_user_ids, row.confirmed_at = sorted(str(uid) for uid in ids), moment
    row.association = {**(row.association or {}), 'actual_agenda_allocations': [item.model_dump(mode='json') for item in data.agenda_allocations] if data.agenda_allocations is not None else None}
    db.commit()
    from consultation_work_report import publish_report_update
    import logging
    for report in reports:
        try:
            publish_report_update(db, report)
        except Exception:
            logging.getLogger(__name__).exception('会议报告已落库，实时推送失败')
    return {'already_confirmed': False, 'written_count': len(reports), 'report_date': day, 'duration_minutes': minutes}
