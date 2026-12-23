"""仅用隔离 SQLite 验证拆分时项目、咨询和子客户的归属。"""
from uuid import uuid4

from fastapi import HTTPException
import pytest
from sqlalchemy import event, insert, update

from annotation_progress_time import business_now
from client_contact_people import ClientContactPerson
import client_split_projects as split
from customer_requirements import CustomerRequirement
from customer_statement_workspace import StatementWorkspace
from interpretation_customer_finance import InterpretationCustomerFinance
from models import Client, Consultation, SubClient
from resource_request_models import ResourceRequest
from routers import auth
from sub_client_hierarchy import SubClientHierarchy
from tests.test_chat_participant_access import environment


@pytest.fixture
def setup(environment, monkeypatch):
    db, users = environment
    db.autoflush = False
    allowed = {f'{role}:{action}' for role in ('clients', 'projects', 'consultations') for action in ('read', 'write')}
    monkeypatch.setattr(auth, 'user_has_permission', lambda db, uid, perm: perm in allowed)

    @event.listens_for(db, 'before_flush')
    def set_id(session, *_):
        for row in session.new:
            if isinstance(row, SubClient) and row.id is None:
                row.id = uuid4()

    source, target = (Client(id=uuid4(), client_code=code, client_short_name=code, client_name=code+'公司')
                      for code in ('S', 'T'))
    db.add_all([source, target])
    db.commit()
    return db, users[0], source, target, allowed


def add(db, kind, client, code, sub=None, **values):
    uid = uuid4()
    field = 'consultation_code' if kind == 'consultation' else 'order_no'
    db.execute(insert(split.MODELS[kind].__table__).values(
        id=uid, client_id=client.id, sub_client_id=sub.id if sub else None, project_name='示例',
        **{field: code}, **values))
    return uid


def branch(db, source):
    upper, lower = (SubClient(id=uuid4(), parent_client_id=source.id, sub_client_code=code,
                              client_name=name+'全称', client_short_name=name)
                    for code, name in [('S.002', '分公司'), ('S.002.003', '办事处')])
    db.add_all([upper, lower, SubClientHierarchy(sub_client_id=lower.id, parent_sub_client_id=upper.id),
                ClientContactPerson(sub_client_id=lower.id, contact_name='小陈', normalized_name='小陈')])
    db.flush()
    return upper, lower


def test_move_group_and_related_records_only(setup):
    db, user, source, target, _ = setup
    consult = add(db, 'consultation', source, 'EQ1', client_source='推荐', sales_person_id=user.id)
    tp = add(db, 'translation', source, 'TP1', consultation_id=consult)
    ap = add(db, 'annotation', source, 'AP1', legacy_translation_project_id=tp)
    child = add(db, 'annotation', source, 'AP2', parent_project_id=ap)
    ip = add(db, 'interpretation', source, 'IP1', consultation_id=consult)
    rp = add(db, 'recruitment', source, 'RP1')
    stay = add(db, 'translation', source, 'TP2')
    db.add_all([CustomerRequirement(client_id=source.id, module='translation', field='project',
                                    content='指定要求', source_project_id=tp),
                CustomerRequirement(client_id=source.id, module='translation', field='general', content='通用要求')])
    db.execute(insert(ResourceRequest.__table__).values(id=uuid4(), client_id=source.id, translation_project_id=tp))
    db.commit()
    records = split.items(db, source, user)
    combined = next(item for item in records if 'EQ1' in item['value'])
    assert len(records) == 3 and len(combined['raw']['members']) == 5
    assert all(text in combined['value'] for text in ('推荐', '指定要求', 'TP1', 'IP1', 'AP1', 'AP2'))
    assert '通用要求' not in combined['value']
    selected = {combined['key'], f'project:recruitment:{rp}', 'basic:remarks'}
    split.transfer(db, source, target, selected, user, business_now())
    db.expire_all()
    for kind, uid in [('consultation', consult), ('translation', tp), ('interpretation', ip),
                      ('annotation', ap), ('annotation', child), ('recruitment', rp)]:
        assert db.get(split.MODELS[kind], uid).client_id == target.id
    assert db.get(Consultation, consult).sales_person_id == user.id
    assert db.get(split.MODELS['translation'], stay).client_id == source.id
    assert dict(db.query(CustomerRequirement.content, CustomerRequirement.client_id).all()) == {
        '指定要求': target.id, '通用要求': source.id}
    request = db.query(ResourceRequest).one()
    assert (request.client_id, request.client_code_snapshot) == (target.id, 'T')
    db.rollback()
    assert db.get(Consultation, consult).client_id == source.id
    assert db.get(split.MODELS['translation'], tp).client_id == source.id


@pytest.mark.parametrize('whole', [False, True])
def test_transfer_sub_client_or_only_recreate_its_path(setup, whole):
    db, user, source, target, _ = setup
    upper, lower = branch(db, source)
    consult = add(db, 'consultation', source, 'EQ1', lower, client_source='官网')
    ip = add(db, 'interpretation', source, 'IP1', lower)
    db.commit()
    records = split.items(db, source, user)
    assert len(records) == 3
    sub_key = f'project:sub_client:{upper.id}'
    with pytest.raises(HTTPException, match='还有关联记录'):
        split.validate(db, source, records, {sub_key}, user)
    selected = {f'project:consultation:{consult}', f'project:interpretation:{ip}'}
    if whole:
        selected.add(sub_key)
    split.transfer(db, source, target, selected, user, business_now())
    db.expire_all()
    top, bottom = db.query(SubClient).filter_by(parent_client_id=target.id).order_by(SubClient.sub_client_code).all()
    assert (top.sub_client_code, bottom.sub_client_code) == ('T.001', 'T.001.001')
    assert db.get(SubClientHierarchy, bottom.id).parent_sub_client_id == top.id
    assert db.get(Consultation, consult).sub_client_id == bottom.id
    assert db.get(split.MODELS['interpretation'], ip).sub_client_id == bottom.id
    assert db.query(ClientContactPerson).one().sub_client_id == lower.id
    assert (bottom.id == lower.id) is whole
    assert lower.parent_client_id == (target.id if whole else source.id)


def test_standalone_child_keeps_its_id_and_contact(setup):
    db, user, source, target, allowed = setup
    upper, lower = branch(db, source)
    allowed.clear()
    allowed.update({'clients:read', 'clients:write'})
    selected = {f'project:sub_client:{upper.id}'}
    current = split.items(db, source, user, lock=True)
    checked = split.validate(db, source, current, selected, user)
    split.transfer(db, source, target, selected, user, business_now(), current=current, checked=checked)
    assert lower.parent_client_id == target.id
    assert db.query(ClientContactPerson).one().sub_client_id == lower.id


@pytest.mark.parametrize('oral', [False, True])
def test_sub_client_with_active_board_cannot_change_owner(setup, oral):
    db, user, source, target, _ = setup
    upper, lower = branch(db, source)
    board = {'group': f'oral:sub_client:{lower.id}'} if oral else {'sub_client_id': str(lower.id)}
    workspace = {'boards': [board]}
    db.add(InterpretationCustomerFinance(client_id=source.id, payload={'_oral_workspace': workspace})
           if oral else StatementWorkspace(client_id=source.id, payload=workspace))
    db.flush()
    with pytest.raises(HTTPException, match='有效对账单') as blocked:
        split.transfer(db, source, target, {f'project:sub_client:{upper.id}'}, user, business_now())
    assert blocked.value.status_code == 422 and lower.parent_client_id == source.id


def test_project_with_active_statement_cannot_move(setup):
    db, user, source, target, _ = setup
    tp = add(db, 'translation', source, 'TP1')
    db.add(StatementWorkspace(client_id=source.id, payload={
        'boards': [{'id': 'board'}],
        'tasks': {'task': {'board_id': 'board', 'rows': [{'root_id': str(tp)}]}}}))
    db.flush()
    with pytest.raises(HTTPException, match='对账单') as blocked:
        split.transfer(db, source, target, {f'project:translation:{tp}'}, user, business_now())
    assert blocked.value.status_code == 422
    assert db.get(split.MODELS['translation'], tp).client_id == source.id


def test_invisible_or_cross_client_link_blocks_move(setup):
    db, user, source, target, allowed = setup
    consult = add(db, 'consultation', source, 'EQ1', client_source='专属来源')
    tp = add(db, 'translation', source, 'TP1', consultation_id=consult)
    key = f'project:translation:{tp}'
    allowed.remove('consultations:write')
    with pytest.raises(HTTPException) as denied:
        split.transfer(db, source, target, {key}, user, business_now())
    assert denied.value.status_code == 403
    allowed.remove('consultations:read')
    records = split.items(db, source, user)
    assert [row['key'] for row in records] == [key]
    assert 'TP1' in records[0]['value'] and '保留在原客户' in records[0]['value']
    assert all(private not in str(records) for private in ('EQ1', '专属来源', str(consult)))
    assert split.validate(db, source, records, {'field:remarks'}, user) == ({}, set())
    with pytest.raises(HTTPException, match='权限和客户归属') as restricted:
        split.transfer(db, source, target, {key}, user, business_now())
    assert restricted.value.status_code == 422
    allowed.update({'consultations:read', 'consultations:write'})
    allowed.remove('projects:read')
    records = split.items(db, source, user)
    assert [row['key'] for row in records] == [f'project:consultation:{consult}']
    assert 'EQ1' in records[0]['value'] and 'TP1' not in str(records)
    with pytest.raises(HTTPException, match='权限和客户归属'):
        split.validate(db, source, records, {records[0]['key']}, user)
    allowed.add('projects:read')
    add(db, 'recruitment', target, 'RP1', consultation_id=consult)
    with pytest.raises(HTTPException, match='还有关联记录'):
        split.transfer(db, source, target, {key}, user, business_now())
    db.execute(update(Consultation).where(Consultation.id == consult).values(client_id=target.id))
    records = split.items(db, source, user)
    assert [row['key'] for row in records] == [key]
    assert all(private not in str(records) for private in ('EQ1', '专属来源', str(consult)))
    with pytest.raises(HTTPException, match='权限和客户归属'):
        split.validate(db, source, records, {key}, user)
    assert db.get(split.MODELS['translation'], tp).client_id == source.id
