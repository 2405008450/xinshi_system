"""确认笔译维护合作状态；客户显示跨四类项目的首次来稿时间，读取不回写历史。"""
from uuid import uuid4
from sqlalchemy import Column, DateTime, ForeignKey, Uuid, case, event, exists, func, inspect, or_, select, union_all
from sqlalchemy.orm import Session, aliased, relationship
from models import Base, Client, SubClient, TranslationProject, TranslationSubOrder
from annotation_progress_time import business_now, business_datetime

# 后续正常生产节点意味着确认已完成；取消、暂停不能凭当前值反推确认。
CONFIRMED_STATUSES=('confirmed','已确认','in_progress','organized','arranged','translator_assigned','sent_to_translator','translator_returned','special_checked','typeset','special_checked_typeset','reviewed','sent_to_client','completed','client_feedback','feedback_sent_to_client')


class ClientProjectConfirmation(Base):
    __tablename__='client_project_confirmation'
    project_id=Column(Uuid,ForeignKey('translation_project.id',ondelete='CASCADE'),primary_key=True)
    # 显式声明 ORM 依赖，确保同一事务中先插入项目，再保存合作确认依据。
    project=relationship('TranslationProject')
    received_at=Column(DateTime(timezone=True))
    confirmed_at=Column(DateTime(timezone=True),nullable=False,default=business_now)
    # 显式关联使 ORM 在同一次 flush 中先 INSERT 项目，再 INSERT 确认记录。
    project=relationship(TranslationProject)


def first_project_received(model=Client):
    from interpretation_models import InterpretationProject
    from annotation_models import AnnotationProject
    from development_models import DevelopmentProject
    from recruitment_models import RecruitmentProject
    dates = []
    for project_model, field in ((TranslationProject, 'customer_reception_time'),
                                 (InterpretationProject, 'customer_consultation_time'),
                                 (AnnotationProject, 'customer_consultation_time'),
                                 (RecruitmentProject, 'customer_consultation_time'), (DevelopmentProject, 'customer_consultation_time')):
        project = aliased(project_model)
        sub = aliased(SubClient)
        owner = project.sub_client_id == model.id if model is SubClient else or_(
            project.client_id == model.id, project.sub_client_id.in_(select(sub.id).where(sub.parent_client_id == model.id)))
        conditions = [owner, getattr(project, field).is_not(None)]
        if project_model is TranslationProject:
            conditions.append(project.annotation_migrated_at.is_(None))
        if project_model is AnnotationProject:
            conditions.append(project.parent_project_id.is_(None))
        dates.append(select(getattr(project, field).label('received_at')).where(*conditions).correlate(model))
    received = union_all(*dates).subquery()
    return select(func.min(received.c.received_at)).scalar_subquery()


def has_confirmed_project(model=Client):
    root=aliased(TranslationProject);sub=aliased(SubClient)
    confirmed=or_(root.project_status.in_(CONFIRMED_STATUSES),exists(select(ClientProjectConfirmation.project_id).where(ClientProjectConfirmation.project_id==root.id)),exists(select(TranslationSubOrder.id).where(TranslationSubOrder.parent_project_id==root.id,TranslationSubOrder.status.in_(CONFIRMED_STATUSES))))
    owner=root.sub_client_id==model.id if model is SubClient else or_(root.client_id==model.id,root.sub_client_id.in_(select(sub.id).where(sub.parent_client_id==model.id)))
    return exists(select(root.id).where(owner,confirmed)).correlate(model)


def expressions(model=Client):
    eligible = has_confirmed_project(model)
    # Cooperation status still requires confirmation; the displayed first receipt does not.
    return case((eligible,'active'),else_=func.coalesce(model.client_status,'pending')), first_project_received(model)


def attach_clients(db,clients=(),sub_clients=()):
    for model,rows in ((Client,list(clients)),(SubClient,[*sub_clients,*[sub for client in clients for sub in client.sub_clients]])):
        if not rows:continue
        status,start=expressions(model)
        values={key:(state,date) for key,state,date in db.query(model.id,status,start).filter(model.id.in_([row.id for row in rows])).all()}
        for row in rows:
            row._auto_client_status,row._auto_cooperation_start_date=values[row.id]


def capture(session,flush_context,instances):
    changed=list(session.new)+list(session.dirty)
    roots={}
    for row in changed:
        if isinstance(row,TranslationProject):roots[id(row)]=row
        elif isinstance(row,TranslationSubOrder):
            status=inspect(row).attrs.status.history
            if row.status in CONFIRMED_STATUSES or any(value in CONFIRMED_STATUSES for value in status.deleted):
                root=session.get(TranslationProject,row.parent_project_id)
                if root:roots[id(root)]=root
    if not roots:return
    with session.no_autoflush:
        for root in roots.values():
            if not root.id:root.id=uuid4()
            evidence=session.get(ClientProjectConfirmation,root.id)
            history=inspect(root).attrs.project_status.history
            child_confirmed=any(isinstance(row,TranslationSubOrder) and row.parent_project_id==root.id and (row.status in CONFIRMED_STATUSES or any(value in CONFIRMED_STATUSES for value in inspect(row).attrs.status.history.deleted)) for row in changed)
            if not evidence and (root.project_status in CONFIRMED_STATUSES or any(value in CONFIRMED_STATUSES for value in history.deleted) or child_confirmed):
                evidence=ClientProjectConfirmation(project=root,confirmed_at=business_now());session.add(evidence)
            if not evidence:continue
            evidence.received_at=business_datetime(root.customer_reception_time) if root.customer_reception_time else None
            sub=session.get(SubClient,root.sub_client_id) if root.sub_client_id else None
            client_id=root.client_id or (sub.parent_client_id if sub else None)
            client=session.get(Client,client_id) if client_id else None
            for owner in (client,sub):
                if not owner:continue
                before=(owner.client_status,owner.cooperation_start_date)
                owner.client_status='active'
                if root.customer_reception_time:
                    received=business_datetime(root.customer_reception_time).replace(tzinfo=None)
                    if owner.cooperation_start_date is None or received<business_datetime(owner.cooperation_start_date).replace(tzinfo=None):owner.cooperation_start_date=received
                if before!=(owner.client_status,owner.cooperation_start_date):owner.updated_at=business_now().replace(tzinfo=None)


event.listen(Session,'before_flush',capture)
