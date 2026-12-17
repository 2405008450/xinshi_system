"""财务须知的权限、存储隔离和栏目操作。只使用内存 SQLite 和临时附件目录。"""
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import JSON, MetaData, create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from database import get_db
from models import AppUser
from project_notice_models import ProjectNoticeAttachment, ProjectNoticeSection
import project_notice_service as sections
from routers import auth
from routers.project_notices import router
from tools.apply_finance_notices_migration import TABLES, apply_migration


BASE = '/project-notices/finance'


@pytest.fixture
def store(monkeypatch, tmp_path):
    import main  # 注册关联模型，测试应用不挂载业务启动钩子。
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    metadata = MetaData()
    users = AppUser.__table__.to_metadata(metadata)
    users.c.fixed_tasks.type = JSON()
    users.c.fixed_tasks.server_default = None
    users.indexes.clear()  # 用户目录索引使用 PostgreSQL 函数。
    ProjectNoticeSection.__table__.to_metadata(metadata).c.content_json.type = JSON()
    ProjectNoticeAttachment.__table__.to_metadata(metadata)
    metadata.create_all(engine)
    monkeypatch.setenv('PROJECT_NOTICE_UPLOAD_DIR', str(tmp_path))
    monkeypatch.setattr(sections, '_lock_structure', sections.require_ready)
    permissions = set()
    monkeypatch.setattr(auth, 'user_has_permission', lambda db, uid, code: code in permissions)
    monkeypatch.setattr(auth, 'get_user_permission_codes', lambda db, uid: list(permissions))
    app = FastAPI()
    app.include_router(router)
    with Session(engine) as db, TestClient(app) as client:
        app.dependency_overrides[get_db] = lambda: db
        assert client.get(BASE + '/tree').status_code == 401
        user = AppUser(id=uuid4(), username='finance-notice-test', full_name='测试编辑人',
                       password_hash='unused', fixed_tasks=[])
        db.add(user)
        db.commit()
        app.dependency_overrides[auth.get_current_user] = lambda: user
        yield client, permissions, engine
    engine.dispose()


def test_finance_notice_tables_and_permissions(store):
    client, permissions, engine = store
    permissions.update({'finance:write', 'projects:write'})
    assert client.get(BASE + '/tree').status_code == 403
    assert client.post(BASE + '/sections', json={'title': '财务流程'}).status_code == 403
    permissions.clear()
    permissions.add('projects:read')
    assert client.get(BASE + '/tree').status_code == 503
    original = set(inspect(engine).get_table_names())
    with engine.begin() as connection:
        apply_migration(connection)
        apply_migration(connection)
    assert set(inspect(engine).get_table_names()) == original | set(TABLES)
    assert client.get(BASE + '/tree').json() == []
    assert client.post(BASE + '/sections', json={'title': '财务流程'}).status_code == 403


def test_shared_finance_tree_search_content_and_attachments(store, tmp_path):
    client, permissions, engine = store
    with engine.begin() as connection:
        apply_migration(connection)
    permissions.update({'projects:read', 'projects:write'})
    root = client.post(BASE + '/sections', json={'title': '收款'}).json()
    child = client.post(BASE + '/sections', json={'title': '付款核对', 'parent_id': root['id']}).json()
    path = BASE + '/sections/' + child['id']
    assert client.get(BASE + '/tree').json()[0]['children'][0]['id'] == child['id']
    payload = {'content_json': {'type': 'doc', 'content': [{'type': 'paragraph', 'content': [
        {'type': 'text', 'text': '核实付款方式及账期'}]}]}}
    saved = client.put(path + '/content', json=payload).json()
    assert saved['updated_by_name'] == '测试编辑人'
    assert saved['updated_at'].endswith('+08:00')
    assert client.get(BASE + '/search', params={'keyword': '账期 付款'}).json()['total'] == 1
    files = path + '/attachments'
    upload = {'file': ('核对流程.pdf', b'sample', 'application/pdf')}
    record = client.post(files, files=upload).json()
    attachment = files + '/' + record['id']
    assert record['uploaded_at'].endswith('+08:00')
    assert len(list((tmp_path / 'finance').iterdir())) == 1
    with engine.begin() as connection:
        apply_migration(connection)
    for project in ('translation', 'interpretation', 'recruitment'):
        base = '/project-notices/' + project
        assert client.get(base + '/tree').json() == []
        assert client.get(path.replace(BASE, base)).status_code == 404
        assert client.get(attachment.replace(BASE, base)).status_code == 404
    permissions.remove('projects:write')
    assert client.get(path).json()['content_json'] == payload['content_json']
    assert client.get(attachment).content == b'sample'
    assert client.put(path + '/content', json=payload).status_code == 403
    assert client.post(files, files=upload).status_code == 403
    assert client.delete(attachment).status_code == 403
    assert client.delete(path).status_code == 403
    permissions.add('projects:write')
    assert client.delete(attachment).status_code == 204
    assert client.get(files).json() == []
    assert client.delete(path).status_code == 204
    assert client.get(BASE + '/tree').json()[0]['children'] == []
