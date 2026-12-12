"""两级子客户的编号和归属回归，只使用内存 SQLite。"""
from contextlib import contextmanager
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import Uuid, event

from tests.test_chat_participant_access import environment


@pytest.fixture
def clients(environment):
    from models import Client
    from sub_client_hierarchy import SubClientHierarchy

    db, _ = environment
    SubClientHierarchy.__table__.create(db.get_bind(), checkfirst=True)

    # 隔离库没有 PostgreSQL 的 gen_random_uuid() 默认值。
    @event.listens_for(db, 'before_flush')
    def assign_ids(session, *_):
        for row in session.new:
            if hasattr(row, 'id') and row.id is None and isinstance(row.__table__.c.id.type, Uuid):
                row.id = uuid4()

    roots = [
        Client(id=uuid4(), client_code=f'CL-261213-{i:03d}', client_name=name, client_short_name=name)
        for i, name in enumerate(('演示集团甲', '演示集团乙'), 1)
    ]
    db.add_all(roots)
    db.commit()
    return db, roots[0], roots[1]


def create(db, root, name, **fields):
    import crud
    from schemas import SubClientCreate

    data = SubClientCreate(parent_client_id=root.id, client_short_name=name, **fields)
    return crud.create_sub_client(db, data)


@contextmanager
def rejected(db):
    with pytest.raises((HTTPException, ValueError)) as error:
        yield
    if isinstance(error.value, HTTPException):
        assert 400 <= error.value.status_code < 500
    db.rollback()


def test_independent_sequences_and_hierarchy_after_reload(clients):
    import crud
    from schemas import ClientResponse, SubClientResponse

    db, root, _ = clients
    first = create(db, root, '华南分公司')
    a = create(db, root, '广州办事处', parent_sub_client_id=first.id)
    b = create(db, root, '深圳办事处', parent_sub_client_id=first.id)
    second = create(db, root, '华北分公司')
    c = create(db, root, '北京办事处', parent_sub_client_id=second.id)
    expected = {
        first.id: ('.001', None),
        a.id: ('.001.001', first.id),
        b.id: ('.001.002', first.id),
        second.id: ('.002', None),
        c.id: ('.002.001', second.id),
    }
    # 清掉创建阶段的 ORM 对象，分别核对单个子客户和母客户详情的实际响应。
    db.expunge_all()
    detail = SubClientResponse.model_validate(crud.get_sub_client(db, b.id))
    assert detail.parent_client_id == root.id
    assert detail.parent_sub_client_id == first.id
    db.expunge_all()
    client = ClientResponse.model_validate(crud.get_client(db, root.id))
    assert {item.id for item in client.sub_clients} == set(expected)
    for item in client.sub_clients:
        suffix, parent_id = expected[item.id]
        assert item.sub_client_code == root.client_code + suffix
        assert item.parent_client_id == root.id
        assert item.parent_sub_client_id == parent_id


def test_ordinary_update_preserves_second_level_parent_and_number(clients):
    import crud
    from schemas import SubClientUpdate

    db, root, _ = clients
    parent = create(db, root, '分公司')
    child = create(db, root, '办事处', parent_sub_client_id=parent.id)
    number = child.sub_client_code
    crud.update_sub_client(db, child.id, SubClientUpdate(client_short_name='新办事处', remarks='已核对'))
    db.expunge_all()
    saved = crud.get_sub_client(db, child.id)
    assert (saved.client_short_name, saved.remarks) == ('新办事处', '已核对')
    assert (saved.parent_client_id, saved.parent_sub_client_id, saved.sub_client_code) == (
        root.id, parent.id, number)


@pytest.mark.parametrize('invalid_parent', ['missing', 'other-client', 'third-level'])
def test_rejects_invalid_parent_without_creating_or_consuming_number(clients, invalid_parent):
    from models import SubClient

    db, root, other = clients
    parent = create(db, root, '一级部门')
    child = create(db, root, '二级部门', parent_sub_client_id=parent.id)
    foreign = create(db, other, '另一集团部门')
    invalid_id = {'missing': uuid4(), 'other-client': foreign.id, 'third-level': child.id}[invalid_parent]
    with rejected(db):
        create(db, root, '禁止新增', parent_sub_client_id=invalid_id)
    assert db.query(SubClient).count() == 3
    sibling = create(db, root, '同级部门', parent_sub_client_id=parent.id)
    assert sibling.sub_client_code == parent.sub_client_code + '.002'


@pytest.mark.parametrize('conflict', ['duplicate', 'wrong-prefix'])
def test_rejects_conflicting_or_forged_second_level_number(clients, conflict):
    import crud
    from models import SubClient

    db, root, _ = clients
    parent = create(db, root, '分公司')
    other = create(db, root, '其他分公司')
    child = create(db, root, '原有部门', parent_sub_client_id=parent.id)
    code = child.sub_client_code if conflict == 'duplicate' else other.sub_client_code + '.001'
    with rejected(db):
        create(db, root, '伪造部门', parent_sub_client_id=parent.id, sub_client_code=code)
    assert db.query(SubClient).count() == 3
    saved = crud.get_sub_client(db, child.id)
    assert saved.client_short_name == '原有部门'
    assert saved.parent_sub_client_id == parent.id


@pytest.mark.parametrize('change', ['parent-code', 'child-code', 'reparent', 'detach'])
def test_rejects_changing_linked_numbers_and_parent(clients, change):
    import crud
    from schemas import SubClientUpdate

    db, root, _ = clients
    parent = create(db, root, '一级部门')
    other = create(db, root, '另一个一级部门')
    child = create(db, root, '二级部门', parent_sub_client_id=parent.id)
    target_id, fields = {
        'parent-code': (parent.id, {'sub_client_code': root.client_code + '.099'}),
        'child-code': (child.id, {'sub_client_code': parent.sub_client_code + '.099'}),
        'reparent': (child.id, {'parent_sub_client_id': other.id}),
        'detach': (child.id, {'parent_sub_client_id': None}),
    }[change]
    with rejected(db):
        crud.update_sub_client(db, target_id, SubClientUpdate(**fields))
    assert crud.get_sub_client(db, parent.id).sub_client_code == root.client_code + '.001'
    saved = crud.get_sub_client(db, child.id)
    assert saved.parent_sub_client_id == parent.id
    assert saved.sub_client_code == root.client_code + '.001.001'


def test_delete_parent_only_after_last_child_is_removed(clients):
    import crud

    db, root, _ = clients
    root_id = root.id
    parent = create(db, root, '分公司')
    first = create(db, root, '办事处甲', parent_sub_client_id=parent.id)
    second = create(db, root, '办事处乙', parent_sub_client_id=parent.id)
    assert crud.delete_sub_client(db, first.id)
    with rejected(db):
        crud.delete_sub_client(db, parent.id)
    assert crud.get_sub_client(db, second.id).parent_sub_client_id == parent.id
    assert crud.delete_sub_client(db, second.id)
    assert crud.delete_sub_client(db, parent.id)
    db.expunge_all()
    assert crud.get_client(db, root_id).sub_clients == []
