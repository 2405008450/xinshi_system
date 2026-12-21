"""仅通过隔离 SQLite 验证预览、授权、合并、四类项目转挂及历史。"""
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event, insert, select

from client_consolidation import router
from client_contact_people import ClientContactPerson, names_for
from client_consolidation_history import ClientConsolidationHistory
from client_consolidation_projects import TYPES
from customer_requirements import CustomerRequirement
from database import get_db
from models import Client, SubClient, TranslationProject
from routers import auth
from sub_client_hierarchy import SubClientHierarchy
from tests.test_chat_participant_access import environment


@pytest.fixture
def api(environment, monkeypatch):
    db, users = environment
    db.autoflush = False
    def client(code, **kwargs):
        return Client(id=uuid4(), client_code=code, client_name=code + '公司', client_short_name=code,
                      client_status='pending', **kwargs)
    a, b, target = (client('A', remarks='甲', city='南京', client_manager='旧姓名', manager_contact='保密'),
                    client('B', remarks='乙', city='杭州'), client('T', remarks='原文', city='广州'))
    db.add_all([a, b, target])
    db.flush()
    db.add(ClientContactPerson(client_id=a.id, contact_name='小陈', normalized_name='小陈'))
    db.commit()
    @event.listens_for(db, 'before_flush')
    def ids(session, *_):
        for row in session.new:
            if isinstance(row, SubClient) and row.id is None:
                row.id = uuid4()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[auth.get_current_user] = lambda: users[0]
    allowed = {'clients:read', 'clients:write', 'projects:read', 'projects:write'}
    monkeypatch.setattr(auth, 'user_has_permission', lambda db, uid, perm: perm in allowed)
    with TestClient(app, base_url='http://testserver/clients/consolidation/') as http:
        yield db, http, a, b, target, allowed


def plan(target, *pairs):
    return dict(target_id=str(target.id), selections=[{'source_id': str(c.id), 'key': key} for c, key in pairs])


def project(db, module, client, order, sub=None):
    table = TYPES[module][1].__table__
    pk = uuid4()
    db.execute(insert(table).values(id=pk, order_no=order, project_name='示例', client_id=client.id,
                                    sub_client_id=sub.id if sub else None))
    return pk


def preview(http, data):
    response = http.post('preview', json=data)
    assert response.status_code == 200, response.text
    return response.json()


def save(http, data):
    token = preview(http, data)['token']
    assert token
    response = http.post('apply', json={**data, 'token': token})
    assert response.status_code == 200, response.text
    return response


def test_compare_multi_source_and_projects(api):
    db, http, a, b, target, _ = api
    ids = {m: project(db, m, a if i % 2 else b, f'P-{i}') for i, m in enumerate(TYPES)}
    db.add(CustomerRequirement(client_id=a.id, module='translation', field='remarks', content='原文要求'))
    db.commit()
    result = http.post('compare', json={'client_ids':[str(c.id) for c in (a, b, target)]})
    assert result.status_code == 200, result.text
    assert '保密' not in result.text
    items = result.json()['clients'][0]['items']
    assert all(i['value'] and 'raw' not in i for i in items)
    contact = next(i for i in items if i['key'].startswith('contact:'))
    req = next(i for i in items if i['key'].startswith('extra:'))
    data = plan(target, (a, 'remarks'), (b, 'remarks'), (b, 'city'), (a, contact['key']), (a, req['key']))
    changes = preview(http, data)['changes']
    assert len([c for c in changes if c['section'] == '关联项目']) == 4
    assert target.remarks == '原文' and db.query(ClientConsolidationHistory).count() == 0
    save(http, data)
    db.expire_all()
    assert (a.remarks, b.remarks, target.remarks, target.city) == ('甲', '乙', '原文\n甲\n乙', '杭州')
    assert target.client_manager is None and not target.manager_contact
    assert names_for(db, target) == ['小陈']
    assert db.query(CustomerRequirement).filter_by(client_id=target.id).one().content == '原文要求'
    for m, pk in ids.items():
        table = TYPES[m][1].__table__
        assert db.scalar(select(table.c.client_id).where(table.c.id == pk)) == target.id
    for c in (a, b, target):
        records = http.get('history', params={'client_id': str(c.id)}).json()
        assert records['total'] == 1
        assert records['items'][0]['actor_name'] == 'owner'
        assert records['items'][0]['target_code'] == 'T'
        assert records['items'][0]['changes'] == changes


def test_authorization_and_conflicts(api):
    db, http, a, b, target, allowed = api
    data = plan(target, (a, 'city'))
    assert http.post('preview', json=plan(target, (a, 'city'), (b, 'city'))).status_code == 422
    assert http.post('preview', json=plan(target, (target, 'city'))).status_code == 422
    assert http.post('preview', json=plan(target, (a, 'client_code'))).status_code == 409
    assert http.post('preview', json={**data, 'target_ids': [str(a.id)]}).status_code == 422
    assert preview(http, plan(target, (a, 'client_name')))['warnings']
    token = preview(http, data)['token']
    assert http.post('apply', json={**plan(target, (b, 'city')), 'token': token}).status_code == 409
    project(db, 'translation', a, 'P-added')
    db.commit()
    assert http.post('apply', json={**data, 'token': token}).status_code == 409
    assert target.city == '广州' and not db.query(ClientConsolidationHistory).count()
    allowed.remove('projects:write')
    assert http.post('preview', json=data).status_code == 403
    allowed.remove('projects:read')
    assert 'P-added' not in http.post('compare', json={'client_ids': [str(a.id)]}).text
    allowed.remove('clients:write')
    assert http.post('preview', json=data).status_code == 403
    assert http.post('apply', json={**data, 'token': token}).status_code == 403
    assert http.post('compare', json={'client_ids': [str(a.id)]}).status_code == 200
    allowed.clear()
    assert http.post('compare', json={'client_ids': [str(a.id)]}).status_code == 403
    assert http.get('history', params={'client_id':str(a.id)}).status_code == 403


def test_project_only_with_two_levels_and_unselected_source(api):
    db, http, a, b, target, _ = api
    def sub(code, name):
        return SubClient(id=uuid4(), parent_client_id=a.id, sub_client_code=code, client_name=name, client_short_name=name)
    upper, lower = sub('A.001', '华南'), sub('A.001.001', '深圳')
    db.add_all([upper, lower, SubClientHierarchy(sub_client_id=lower.id, parent_sub_client_id=upper.id)])
    pk = project(db, 'translation', a, 'P-1', lower)
    other = project(db, 'translation', b, 'P-2')
    db.commit()
    save(http, plan(target, (a, 'projects:all')))
    db.expire_all()
    moved = db.get(TranslationProject, pk)
    assert moved.client_id == target.id and moved.sub_client_id != lower.id
    assert db.get(SubClient, moved.sub_client_id).sub_client_code == 'T.001.001'
    assert lower.parent_client_id == a.id and target.remarks == '原文'
    assert db.get(TranslationProject, other).client_id == b.id
    change = db.query(ClientConsolidationHistory).one().changes[0]
    assert 'A.001.001' in change['before'] and 'T.001.001' in change['after']


def test_rollback_after_project_transfer_failure(api, monkeypatch):
    import client_consolidation_reports
    db, http, a, b, target, _ = api
    pk = project(db, 'translation', a, 'P-rollback')
    db.commit()
    def fail(*_):
        raise RuntimeError('模拟后续写入失败')
    monkeypatch.setattr(client_consolidation_reports, 'sync_project_reports', fail)
    with pytest.raises(RuntimeError, match='模拟后续写入失败'):
        save(http, plan(target, (a, 'remarks')))
    db.expire_all()
    assert db.get(TranslationProject, pk).client_id == a.id
    assert target.remarks == '原文' and not db.query(ClientConsolidationHistory).count()


def test_latest_project_owner_with_two_immutable_history_entries(api):
    db, http, a, b, target, allowed = api
    pk = project(db, 'translation', a, 'TP-steps')
    db.commit()
    save(http, plan(b, (a, 'projects:all')))
    save(http, plan(target, (b, 'projects:all')))
    db.expire_all()
    assert db.get(TranslationProject, pk).client_id == target.id
    response = http.get('history', params={'client_id':str(b.id), 'page_size':1}).json()
    assert response['total'] == 2
    assert response['items'][0]['changes'][0]['before'] == 'B（B）'
    assert response['items'][0]['changes'][0]['after'] == 'T（T）'
    earlier = http.get('history', params={'client_id':str(b.id), 'page_size':1, 'page':2}).json()
    assert earlier['items'][0]['changes'][0]['before'] == 'A（A）'
    assert earlier['items'][0]['changes'][0]['after'] == 'B（B）'
    allowed.remove('projects:read')
    assert 'TP-steps' not in http.get('history', params={'client_id':str(b.id)}).text


def test_ambiguous_source_children_do_not_collapse(api):
    db, http, a, b, target, _ = api
    for i in range(2):
        child = SubClient(id=uuid4(), parent_client_id=a.id, sub_client_code=f'A.00{i+1}',
                          client_name='同名', client_short_name='同名')
        db.add(child)
        project(db, 'translation', a, f'TP-child-{i}', child)
    db.commit()
    result = http.post('preview', json=plan(target, (a, 'projects:all')))
    assert result.status_code == 409 and '多个同名子客户' in result.text
    assert db.query(TranslationProject).filter_by(client_id=a.id).count() == 2


def test_confirmed_order_blocks_incompatible_manual_status(api):
    db, http, a, b, target, _ = api
    project(db, 'translation', a, 'TP-confirmed')
    db.execute(TranslationProject.__table__.update().values(project_status='confirmed'))
    b.client_status = 'inactive'
    db.commit()
    result = http.post('preview', json=plan(target, (a, 'remarks'), (b, 'client_status')))
    assert result.status_code == 409 and '合作中' in result.text
