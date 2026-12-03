import json
from datetime import date, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, String, DateTime, JSON, Uuid
from sqlalchemy.orm import DeclarativeBase, Session, mapped_column
import main  # 只注册模型；测试只连接下面的内存库。
import project_date_adjustments as service
import project_audit_service as audits
from business_numbering import BusinessNumberLease, allocate
from chat_time import now
from concurrency import StaleUpdateError


class TestBase(DeclarativeBase):
    __test__ = False


class Actor(TestBase):
    __tablename__ = 'app_user'
    id = mapped_column(Uuid, primary_key=True)
    username = mapped_column(String)
    full_name = mapped_column(String)


def project_class(name, table):
    return type(name, (TestBase,), dict(__tablename__=table, id=mapped_column(Uuid, primary_key=True), order_no=mapped_column(String, unique=True), project_status=mapped_column(String), project_name=mapped_column(String), email_subject_preview=mapped_column(String), parent_project_id=mapped_column(Uuid, nullable=True), updated_at=mapped_column(DateTime), created_at=mapped_column(DateTime)))


PROJECTS = {kind: project_class(kind.title(), kind+'_project') for kind in ('translation','interpretation','annotation','recruitment')}


class Child(TestBase):
    __tablename__ = 'translation_sub_order'
    id = mapped_column(Uuid, primary_key=True)
    parent_project_id = mapped_column(Uuid)
    sub_order_no = mapped_column(String, unique=True)
    status = mapped_column(String)


class Audit(TestBase):
    __tablename__ = 'project_operation_audit'
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    project_type = mapped_column(String)
    project_id = mapped_column(Uuid)
    order_no = mapped_column(String)
    project_name = mapped_column(String)
    operation_type = mapped_column(String)
    operation_source = mapped_column(String)
    actor_user_id = mapped_column(Uuid)
    actor_username_snapshot = mapped_column(String)
    actor_name_snapshot = mapped_column(String)
    previous_order_no = mapped_column(String)
    change_reason = mapped_column(String)
    project_snapshot = mapped_column(JSON)
    occurred_at = mapped_column(DateTime(timezone=True), default=now)


@pytest.fixture
def db(monkeypatch):
    engine = create_engine('sqlite://')
    TestBase.metadata.create_all(engine)
    BusinessNumberLease.__table__.create(engine)
    monkeypatch.setattr(service, 'project_model', lambda kind: PROJECTS[kind])
    monkeypatch.setattr(service, 'ProjectOperationAudit', Audit)
    monkeypatch.setattr(audits, 'ProjectOperationAudit', Audit)
    monkeypatch.setattr(audits, 'AppUser', Actor)
    import models, annotation_models, annotation_service
    monkeypatch.setattr(models, 'TranslationSubOrder', Child)
    monkeypatch.setattr(annotation_models, 'AnnotationProject', PROJECTS['annotation'])
    monkeypatch.setattr(annotation_service, 'reserve_annotation_order_no', lambda *args, **kwargs: None)
    with Session(engine) as session:
        yield session
    engine.dispose()


def seed(db, kind):
    actor = Actor(id=uuid4(), username='qa', full_name='自动操作人')
    number = {'translation':'TP','interpretation':'IP','annotation':'AP','recruitment':'HP'}[kind]+'-261203-001'
    row = PROJECTS[kind](id=uuid4(), order_no=number, project_name='日期调整测试', email_subject_preview=number+' 测试主题', updated_at=now().replace(tzinfo=None), created_at=datetime(2026,12,3,9))
    db.add_all([actor,row]); db.commit()
    return actor,row


@pytest.mark.parametrize('kind', PROJECTS)
def test_four_project_dates_renumber_with_server_actor_audit_and_old_number_protected(db, kind):
    actor,row=seed(db,kind); old=row.order_no; created=row.created_at
    result=service.adjust(db,kind,row.id,date(2026,11,20),'补录实际项目日期',old,row.updated_at,actor);db.commit()
    assert result['order_no']==old[:3]+'261120-001'
    assert row.email_subject_preview.startswith(result['order_no'])
    assert row.created_at==created
    record=service.history(db,kind,row.id)['items'][0]
    assert record['from_date']=='2026-12-03' and record['to_date']=='2026-11-20'
    assert record['actor_name']=='自动操作人' and record['reason']=='补录实际项目日期'
    assert record['occurred_at'].isoformat().endswith('+08:00')
    assert db.query(BusinessNumberLease).filter_by(number=old,state='used').count()==1
    db.info['number_actor']=actor.id
    assert allocate(db,kind,old[:10],1)!=old


@pytest.mark.parametrize('kind',['translation','annotation'])
def test_descendants_follow_root_and_failed_attempt_is_atomic(db,kind):
    actor,row=seed(db,kind);old=row.order_no
    if kind=='translation':
        child=Child(id=uuid4(),parent_project_id=row.id,sub_order_no=old+'.001.002')
    else:
        child=PROJECTS[kind](id=uuid4(),parent_project_id=row.id,order_no=old+'.001',updated_at=now().replace(tzinfo=None))
    db.add(child);db.commit()
    result=service.adjust(db,kind,row.id,date(2026,11,21),'调整母订单日期',old,row.updated_at,actor);db.commit()
    assert (child.sub_order_no if kind=='translation' else child.order_no).startswith(result['order_no']+'.')
    with pytest.raises(HTTPException):service.adjust(db,kind,row.id,date(2026,11,22),'旧窗口',old,row.updated_at,actor)
    db.rollback(); assert row.order_no==result['order_no']


def test_stale_version_and_same_date_do_not_change_order(db):
    actor,row=seed(db,'interpretation');old=row.order_no
    with pytest.raises(StaleUpdateError):service.adjust(db,'interpretation',row.id,date(2026,11,21),'日期修正',old,datetime(2020,1,1),actor)
    db.rollback()
    with pytest.raises(HTTPException):service.adjust(db,'interpretation',row.id,date(2026,12,3),'相同日期',old,row.updated_at,actor)
    db.rollback(); assert row.order_no==old


def test_draft_creation_records_each_reason_with_server_identity_and_validates_final_number(db):
    actor,row=seed(db,'translation');row.order_no='TP-261120-001'
    db.info['project_date_adjustments']=json.dumps([dict(from_date='2026-12-03',to_date='2026-11-21',reason='补录日期',actor_name='伪造'),dict(from_date='2026-11-21',to_date='2026-11-20',reason='再次核对')])
    service.record_draft_adjustments(db,row,'translation',actor.id);db.commit()
    records=service.history(db,'translation',row.id)['items']
    assert len(records)==2 and all(r['actor_name']=='自动操作人' for r in records)
    row.order_no='TP-261119-001'
    with pytest.raises(HTTPException):service.record_draft_adjustments(db,row,'translation',actor.id)
    db.rollback()
