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
    return type(name, (TestBase,), dict(__tablename__=table, id=mapped_column(Uuid, primary_key=True), order_no=mapped_column(String, unique=True), idempotency_key=mapped_column(String), project_status=mapped_column(String), project_name=mapped_column(String), email_subject_preview=mapped_column(String), parent_project_id=mapped_column(Uuid, nullable=True), updated_at=mapped_column(DateTime), created_at=mapped_column(DateTime)))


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
    monkeypatch.setattr('recruitment_service.RecruitmentProject', PROJECTS['recruitment'])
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


@pytest.mark.parametrize('kind',['translation','annotation','recruitment'])
def test_descendants_follow_root_and_failed_attempt_is_atomic(db,kind):
    actor,row=seed(db,kind);old=row.order_no
    if kind=='translation':
        child=Child(id=uuid4(),parent_project_id=row.id,sub_order_no=old+'.001.002')
    elif kind == 'recruitment':
        child=PROJECTS[kind](id=uuid4(), idempotency_key=f'dispatch-month:{row.id}:2027-01',
                             order_no=old+'.001', updated_at=now().replace(tzinfo=None))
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


@pytest.mark.parametrize('kind', PROJECTS)
def test_manual_sequence_keeps_project_date_and_audits_change(db, kind):
    actor, row = seed(db, kind)
    old = row.order_no
    result = service.adjust(db, kind, row.id, None, '核对订单流水号', old, row.updated_at, actor, sequence=17)
    db.commit()
    assert result['order_no'] == old[:-3] + '017'
    assert service.order_date(result['order_no']) == date(2026, 12, 3)
    assert row.email_subject_preview.startswith(result['order_no'])
    assert not service.history(db, kind, row.id)['items']
    record = service.history(db, kind, row.id, source=service.NUMBER_SOURCE)['items'][0]
    assert record['previous_order_no'] == old and record['actor_name'] == '自动操作人'
    assert db.query(BusinessNumberLease).filter_by(number=old, state='used').count() == 1
    assert db.query(BusinessNumberLease).filter_by(number=result['order_no'], state='used').count() == 1


@pytest.mark.parametrize('state', ['active', 'used'])
def test_manual_sequence_rejects_live_or_historically_used_number(db, state):
    from datetime import timedelta
    actor, row = seed(db, 'translation')
    target = 'TP-261203-017'
    db.add(BusinessNumberLease(id=uuid4(), owner_id=actor.id, window_id=uuid4(), scope='translation', number=target, state=state, expires_at=now()+timedelta(minutes=15)))
    db.commit()
    with pytest.raises(HTTPException) as error:
        service.adjust(db, 'translation', row.id, None, '不能抢号', row.order_no, row.updated_at, actor, sequence=17)
    assert error.value.status_code == 409
    db.rollback()
    assert row.order_no == 'TP-261203-001'


@pytest.mark.parametrize('kind', ['translation', 'annotation'])
def test_manual_sequence_updates_descendant_suffixes(db, kind):
    actor, row = seed(db, kind)
    old = row.order_no
    if kind == 'translation':
        child = Child(id=uuid4(), parent_project_id=row.id, sub_order_no=old+'.001.002')
    else:
        child = PROJECTS[kind](id=uuid4(), parent_project_id=row.id, order_no=old+'.001.002', updated_at=now().replace(tzinfo=None))
    db.add(child); db.commit()
    result = service.adjust(db, kind, row.id, None, '母订单流水号修正', old, row.updated_at, actor, sequence=19)
    db.commit()
    assert (child.sub_order_no if kind == 'translation' else child.order_no) == result['order_no']+'.001.002'


def test_new_project_sequence_rotates_lease_and_old_window_cannot_overwrite(db):
    from datetime import timedelta
    actor, row = seed(db, 'interpretation')
    lease = BusinessNumberLease(id=uuid4(), owner_id=actor.id, window_id=uuid4(), scope='interpretation', number='IP-261203-002', state='active', expires_at=now()+timedelta(minutes=15))
    db.add(lease); db.commit()
    old_token = lease.id
    result = service.reserve_sequence(db, old_token, 23, lease.number, actor)
    db.commit()
    assert result['number'] == 'IP-261203-023'
    assert lease.state == 'released'
    with pytest.raises(HTTPException):
        service.reserve_sequence(db, old_token, 24, 'IP-261203-002', actor)
    db.rollback()
    db.info.update(number_tokens=json.dumps([result['token']]), number_actor=actor.id)
    assert allocate(db, 'interpretation', 'IP-261203-', 1) == result['number']


def test_new_sequence_audit_rejects_mismatch_and_records_server_identity(db):
    actor, row = seed(db, 'translation')
    row.order_no = 'TP-261203-017'
    db.info['project_date_adjustments'] = json.dumps([dict(from_date='2026-12-03', to_date='2026-12-03', adjustment_type='sequence', previous_order_no='TP-261203-001', order_no=row.order_no, reason='指定流水号', actor_name='伪造')])
    service.record_draft_adjustments(db, row, 'translation', actor.id); db.commit()
    record = service.history(db, 'translation', row.id, source=service.NUMBER_SOURCE)['items'][0]
    assert record['actor_name'] == '自动操作人' and record['order_no'] == row.order_no
    row.order_no = 'TP-261203-018'
    with pytest.raises(HTTPException):
        service.record_draft_adjustments(db, row, 'translation', actor.id)
    db.rollback()


@pytest.mark.parametrize('value', [0, -1, 1.2, True, 1000000])
def test_invalid_sequence_values_are_rejected(value):
    with pytest.raises(HTTPException):
        service.sequence_number('TP-261203-001', value)
