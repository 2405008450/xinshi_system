"""子客户直接上级占号、落库与删除回收，使用独立 SQLite 内存库。"""
import json
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, insert, select
from sqlalchemy.orm import Session

# 注册模型关联，不导入应用入口或启动服务。
import annotation_models, interpretation_models, recruitment_models, workflow_models  # noqa: F401
import resource_models, manuscript_models, task_models, annotation_ops_models, resource_request_models  # noqa: F401
from business_numbering import (
    BusinessNumberDeletionHistory, BusinessNumberLease, allocate, install_number_guards, spec,
)
from models import Base, Client, ClientAddress, ClientCooperation, SubClient, SubClientAddress
from sub_client_hierarchy import SubClientHierarchy


class NumberSession(Session):
    pass


install_number_guards(NumberSession)
ROOT = 'CL-261212-999'


@pytest.fixture
def db():
    engine = create_engine('sqlite:///:memory:')
    Base.metadata.create_all(engine, tables=[
        model.__table__ for model in (Client, ClientAddress, ClientCooperation, SubClient, SubClientAddress,
                                      SubClientHierarchy, BusinessNumberLease, BusinessNumberDeletionHistory)
    ])
    with NumberSession(engine, expire_on_commit=False) as session:
        session.info['number_actor'] = uuid4()
        yield session
    engine.dispose()


def root(db, code=ROOT):
    key = uuid4()
    db.execute(insert(Client).values(id=key, client_code=code, client_name='演示母客户', client_short_name='母客户'))
    return key


def child(db, root_id, code, parent_id=None):
    row = SubClient(id=uuid4(), parent_client_id=root_id, client_name='演示子客户',
                    client_short_name='子客户', sub_client_code=code)
    if parent_id:
        row.parent_sub_client_id = parent_id
    db.add(row)
    db.flush()
    if parent_id:
        db.add(SubClientHierarchy(sub_client_id=row.id, parent_sub_client_id=parent_id))
        db.flush()
    return row


def reserve(db, parent_id):
    db.info['number_reserve'] = uuid4()
    try:
        number = allocate(db, *spec(db, 'subclient', parent_id))
        lease = db.info.pop('number_reserved_row')
        assert lease.scope == f'subclient:{parent_id}' and lease.number == number
        db.commit()
        return lease
    finally:
        db.info.pop('number_reserve')


def test_direct_parent_sequences_and_lease_consumption_do_not_interfere(db):
    root_id = root(db)
    first = child(db, root_id, ROOT + '.001')
    sibling = child(db, root_id, ROOT + '.002')
    a = reserve(db, first.id)
    b = reserve(db, first.id)
    c = reserve(db, sibling.id)
    d = reserve(db, root_id)
    assert [item.number for item in (a, b, c, d)] == [
        ROOT + '.001.001', ROOT + '.001.002', ROOT + '.002.001', ROOT + '.003',
    ]
    db.info['number_tokens'] = json.dumps([str(a.id), str(c.id)])
    assert allocate(db, *spec(db, 'subclient', first.id)) == a.number
    child(db, root_id, a.number, first.id)
    child(db, root_id, c.number, sibling.id)
    db.commit()
    assert [item.state for item in (a, b, c, d)] == ['used', 'active', 'used', 'active']
    db.info.pop('number_tokens')
    assert reserve(db, first.id).number == ROOT + '.001.003'


def test_another_window_cannot_consume_reserved_nested_number(db):
    root_id = root(db)
    parent = child(db, root_id, ROOT + '.001')
    lease = reserve(db, parent.id)
    with pytest.raises(HTTPException) as error:
        child(db, root_id, lease.number, parent.id)
    assert error.value.status_code == 409
    db.rollback()
    assert lease.state == 'active'


def test_correct_token_cannot_be_consumed_with_wrong_parent(db):
    root_id = root(db)
    parent = child(db, root_id, ROOT + '.001')
    lease = reserve(db, parent.id)
    db.info['number_tokens'] = json.dumps([str(lease.id)])
    with pytest.raises(HTTPException) as error:
        child(db, root_id, lease.number)
    assert error.value.status_code == 409
    db.rollback()
    assert lease.state == 'active'


def test_legacy_number_does_not_imply_hierarchy_before_table_is_initialized(db):
    SubClientHierarchy.__table__.drop(db.connection())
    root_id = root(db)
    child(db, root_id, ROOT + '.001')
    legacy = child(db, root_id, ROOT + '.001.002')
    assert reserve(db, legacy.id).number == ROOT + '.001.002.001'
    db.delete(legacy)
    db.commit()
    history = db.scalars(select(BusinessNumberDeletionHistory)).one()
    assert history.scope == f'subclient:{root_id}'


@pytest.mark.parametrize('reload_row', [False, True])
def test_delete_recycles_under_first_level_parent_even_after_reload(db, reload_row):
    root_id = root(db)
    parent = child(db, root_id, ROOT + '.001')
    lease = reserve(db, parent.id)
    original_id = lease.id
    db.info['number_tokens'] = json.dumps([str(original_id)])
    second = child(db, root_id, lease.number, parent.id)
    db.commit()
    db.info.pop('number_tokens')
    if reload_row:
        db.expunge(second)
        second = db.get(SubClient, second.id)
    db.delete(second)
    db.commit()
    history = db.scalars(select(BusinessNumberDeletionHistory)).one()
    assert (history.scope, history.number) == (f'subclient:{parent.id}', ROOT + '.001.001')
    assert history.snapshot['parent_client_id'] == str(root_id)
    assert lease.state == 'released'
    assert reserve(db, root_id).number == ROOT + '.002'
    replacement = reserve(db, parent.id)
    assert replacement.id != original_id and replacement.number == history.number


def test_third_level_and_wrong_parent_are_rejected(db):
    root_id = root(db)
    first = child(db, root_id, ROOT + '.001')
    second = child(db, root_id, ROOT + '.001.001', first.id)
    db.commit()
    with pytest.raises(HTTPException):
        spec(db, 'subclient', second.id)
    with pytest.raises(HTTPException):
        child(db, root_id, ROOT + '.001.001.001', second.id)
    db.rollback()
    with pytest.raises(HTTPException):
        child(db, root_id, ROOT + '.002.001', first.id)
    db.rollback()
    with pytest.raises(HTTPException):
        child(db, root(db, 'CL-261212-888'), ROOT + '.001.002', first.id)


def test_too_long_parent_and_sequence_overflow_leave_no_lease(db):
    code = 'C' * 50
    root_id = root(db, code)
    first = child(db, root_id, code + '.12345')
    too_long = child(db, root_id, code + '.123456')
    child(db, root_id, first.sub_client_code + '.999', first.id)
    db.commit()
    with pytest.raises(HTTPException):
        spec(db, 'subclient', too_long.id)
    with pytest.raises(HTTPException) as error:
        reserve(db, first.id)
    assert error.value.status_code == 422
    assert db.scalars(select(BusinessNumberLease)).all() == []
