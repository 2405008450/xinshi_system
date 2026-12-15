"""AI 对接隔离测试：内存 SQLite 与 httpx MockTransport，无外部 HTTP。"""
import json
import os
import tempfile
from pathlib import Path
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4
os.environ['DATABASE_URL'] = 'sqlite://'
os.environ['LOCAL_SCHEMA_MIGRATIONS_ENABLED'] = 'false'
os.environ.setdefault('SECRET_KEY', 'isolated-ai-sync-test-key')
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import CompileError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from ai_translation_platform_client import AITranslationPlatformClient, AIPlatformError
from translation_ai_sync_languages import parse_language_pair, resolve_language, supported_languages
from translation_ai_sync_models import TranslationProjectAiSync
import workflow_models  # 注册旧模型关系，不启动服务。
import annotation_models
import interpretation_models
import recruitment_models
import resource_models
import manuscript_models
import task_models
import annotation_ops_models
import resource_request_models
from models import AppUser, Base, TranslationProject
from routers import translation_ai_sync as routes

class Remote:
    def __init__(self):
        self.calls = []; self.identifier = str(uuid4()); self.task_id = 'isolated-import-task'
        self.project = {'id': self.identifier, 'name': '测试项目', 'source_language': 'zh-CN', 'target_language': 'en-US', 'files': [], 'progress': 0}
        self.fail_get = False
        self.client = AITranslationPlatformClient(base_url='https://ai.invalid', username='test-user', password='test-only', transport=httpx.MockTransport(self.handle))
    def handle(self, request):
        self.calls.append(request); path = request.url.path
        if path == '/api/auth/login': return httpx.Response(200, json={'access_token': 'isolated-token', 'token_type': 'bearer'})
        if path == '/api/workflow-templates': return httpx.Response(200, json=[{'id': 'default', 'name': '测试工作流'}])
        if path == '/api/translation-memory/collections': return httpx.Response(200, json=[])
        if path == '/api/term-bases': return httpx.Response(200, json=[])
        if path == '/api/glossary-bases': return httpx.Response(200, json=[])
        if path == '/api/file-records/upload-capabilities': return httpx.Response(200, json={'document_parse_modes': ['auto'], 'supported_extensions': ['.docx']})
        if path == '/api/projects' and request.method == 'GET':
            return httpx.Response(200, json={'items': []})
        if path == '/api/projects' and request.method == 'POST':
            self.project.update(json.loads(request.content)); return httpx.Response(200, json=self.project)
        if path == f'/api/projects/{self.identifier}':
            if request.method == 'PATCH': self.project.update(json.loads(request.content))
            elif self.fail_get: return httpx.Response(503, json={'detail': '隔离模拟平台不可达'})
            return httpx.Response(200, json=self.project)
        if path.endswith('/source-document'): return httpx.Response(200, json={'task_id': self.task_id, 'status': 'pending'})
        if path == f'/api/import-tasks/{self.task_id}': return httpx.Response(200, json={'task_id': self.task_id, 'status': 'completed', 'progress': 100})
        raise AssertionError(f'未预期请求：{request.method} {request.url}')
    def matching(self, method, path): return [r for r in self.calls if r.method == method and r.url.path == path]

@pytest.fixture
def case(monkeypatch):
    monkeypatch.delenv('AI_TRANSLATION_PLATFORM_SSO_SECRET', raising=False)
    from database import get_db
    from routers import auth
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    # 旧模型含 JSONB 与 PostgreSQL 默认值，隔离库只保留列型和主键。
    with engine.begin() as connection:
        for table in Base.metadata.tables.values():
            columns = []
            for column in table.columns:
                try: kind = column.type.compile(dialect=engine.dialect)
                except CompileError: kind = 'JSON' if 'JSON' in str(column.type) else 'TEXT'
                columns.append(f'"{column.name}" {kind}')
            columns.append('PRIMARY KEY (' + ','.join(f'"{column.name}"' for column in table.primary_key.columns) + ')')
            connection.execute(text(f'CREATE TABLE "{table.name}" (' + ','.join(columns) + ')'))
    db = Session(engine, expire_on_commit=False)
    actor = AppUser(id=uuid4(), username='isolated-owner', password_hash='disabled', is_active=True)
    project = TranslationProject(id=uuid4(), order_no='TP-AI-ISOLATED', project_name='隔离项目.docx', language_pair='中文→英语', customer_deadline_time=datetime(2026, 12, 20, 15, 30), customer_requirement_professional='医学术语准确', customer_requirement_special='保留格式', created_by=actor.id, created_at=datetime(2026, 12, 3, 10), updated_at=datetime(2026, 12, 3, 10))
    db.add_all([actor, project]); db.commit(); remote = Remote()
    app = FastAPI(); app.include_router(routes.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[auth.get_current_user] = lambda: actor
    app.dependency_overrides[routes.get_client] = lambda: remote.client
    permissions = {'projects:read', 'projects:write'}
    monkeypatch.setattr(auth, 'user_has_permission', lambda session, uid, code: code in permissions)
    with TestClient(app) as client:
        yield SimpleNamespace(db=db, actor=actor, project=project, remote=remote, client=client, app=app, permissions=permissions, engine=engine, url=f'/translation-projects/{project.id}/ai-sync')
    db.close(); engine.dispose()

@pytest.mark.parametrize('value,expected', [('简中','zh-CN'),('繁中','zh-TW'),('香港中文','zh-HK'),('拉美西语','es-419'),('ar-MSA','ar-SA'),('阿拉伯语','ar-SA'),('nb-NO','no-NO'),('sr-Latn','sr-RS'),('sr-Cyrl','sr-RS'),('fr-CA','fr-FR')])
def test_language_aliases(value, expected): assert resolve_language(value) == expected

def test_multitarget_proofreading_unknown():
    result = parse_language_pair('中文→英语、日语（校对）')
    assert result['source_language'] == 'zh-CN'
    assert result['target_languages'] == ['en-US','ja-JP']
    assert parse_language_pair('简中→繁中；简中→拉美西语')['target_languages'] == ['zh-TW','es-419']
    result = parse_language_pair('未知语言→英语')
    assert not result['source_language'] and (result['unrecognized'] or result['warnings'])
    assert resolve_language('未知语言') is None and supported_languages()

def test_client_token_cache_401_retry():
    logins = []; attempts = []
    def handle(request):
        if request.url.path.endswith('/auth/login'):
            logins.append(request); return httpx.Response(200, json={'access_token':f'token-{len(logins)}'})
        attempts.append(request.headers.get('authorization'))
        return httpx.Response(401 if len(attempts)==2 else 200, json=[])
    client = AITranslationPlatformClient(base_url='https://ai.invalid',username='test',password='test',transport=httpx.MockTransport(handle))
    client.list_workflow_templates(); client.list_workflow_templates(); client.list_workflow_templates()
    assert len(logins)==2
    assert attempts==['Bearer token-1','Bearer token-1','Bearer token-2','Bearer token-2']
    assert client.project_url('project-id')=='https://ai.invalid/projects/project-id'

def test_options_defaults_configuration_degrade(case):
    response=case.client.get('/translation-projects/ai-sync/options'); assert response.status_code==200,response.text
    data=response.json(); assert data['configured'] and data['available'] and data['languages'] and data['workflow_templates']
    response=case.client.get(case.url); assert response.status_code==200,response.text
    data=response.json(); assert data['binding'] is None
    assert data['defaults']['default_name']=='TP-AI-ISOLATED 隔离项目.docx'
    assert data['defaults']['source_language']=='zh-CN'
    assert '医学术语准确' in data['defaults']['translation_guidelines'] and '保留格式' in data['defaults']['translation_guidelines']
    case.app.dependency_overrides[routes.get_client]=lambda: AITranslationPlatformClient(base_url='',username='',password='')
    response=case.client.get('/translation-projects/ai-sync/options'); assert response.status_code==200
    assert not response.json()['configured'] and response.json()['configuration_message']

def test_create_update_failure_unbind_timezone(case):
    response=case.client.post(case.url+'/project',json={}); assert response.status_code==200,response.text
    assert case.db.query(TranslationProjectAiSync).count()==1
    response=case.client.post(case.url+'/project',json={'name':'更新后的项目','access_level':'private','translation_guidelines':'新规范','deadline':'2026-12-20T07:30:00Z'})
    assert response.status_code==200,response.text
    assert len(case.remote.matching('POST','/api/projects'))==1 and case.remote.project['name']=='更新后的项目'
    assert case.remote.project['translation_guidelines']=='新规范'
    state=case.client.get(case.url).json()
    assert state['binding']['last_synced_at'].endswith('+08:00') and state['binding']['created_at'].endswith('+08:00')
    case.remote.fail_get=True; response=case.client.get(case.url)
    assert response.status_code==200 and response.json()['binding'] and response.json()['remote_error']
    response=case.client.delete(case.url+'/binding'); assert response.status_code==200,response.text
    assert case.db.query(TranslationProjectAiSync).count()==0 and not any(r.method=='DELETE' for r in case.remote.calls)

def test_local_upload_auto_create_and_task(case):
    response=case.client.post(case.url+'/upload',files=[('files',('原文.docx',b'isolated-docx','application/octet-stream')),('files',('附件.txt',b'second','text/plain'))],data={'project_options':'{}','threshold':'0.75','target_languages':['en-US','ja-JP']})
    assert response.status_code==200,response.text
    assert response.json()['task_id']==case.remote.task_id and case.db.query(TranslationProjectAiSync).count()==1
    uploads=[r for r in case.remote.calls if r.url.path.endswith('/source-document')]
    assert len(uploads)==1 and b'isolated-docx' in uploads[0].content and b'second' in uploads[0].content
    assert 'multipart/form-data' in uploads[0].headers['content-type']
    response=case.client.get('/translation-projects/ai-sync/import-tasks/'+case.remote.task_id)
    assert response.status_code==200,response.text
    assert response.json()['status']=='completed'

def test_permissions_missing_project(case):
    case.permissions.remove('projects:write')
    assert case.client.get(case.url).status_code==200
    assert case.client.post(case.url+'/project',json={}).status_code==403
    assert case.client.delete(case.url+'/binding').status_code==403
    assert case.client.get(f'/translation-projects/{uuid4()}/ai-sync').status_code==404

def test_summary_batch_and_missing_table_transaction(case):
    case.client.post(case.url+'/project',json={})
    other=TranslationProject(id=uuid4(),order_no='TP-AI-OTHER',project_name='未同步项目'); case.db.add(other); case.db.commit()
    selects=[]
    def inspect_query(connection,cursor,statement,params,context,many):
        if statement.lstrip().upper().startswith('SELECT') and 'translation_project_ai_sync' in statement: selects.append(statement)
    event.listen(case.engine,'before_cursor_execute',inspect_query)
    try:
        rows=routes.attach_ai_sync_summaries(case.db,[case.project,other])
        assert len(selects)==1 and rows[0].ai_sync['synced'] and not rows[1].ai_sync['synced']
        assert rows[0].ai_sync['last_synced_at'].endswith('+08:00')
        TranslationProjectAiSync.__table__.drop(case.db.connection()); case.db.commit()
        routes.attach_ai_sync_summaries(case.db,[case.project,other])
        assert not case.project.ai_sync['synced'] and case.db.query(TranslationProject).count()==2
    finally: event.remove(case.engine,'before_cursor_execute',inspect_query)
def test_unc_whitelist_project_membership_and_legal_push(case, monkeypatch, tmp_path):
    from pathlib import Path
    root = r'\\isolated\share'
    project_path = root + r'\project'
    source = tmp_path / 'project'; source.mkdir()
    (source / '原文.docx').write_bytes(b'safe-shared-document')
    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS', root)
    case.project.network_file_path = project_path; case.db.commit()
    monkeypatch.setattr(routes, '_assert_plain_unc_path', routes.validate_managed_path)
    def mapped_path(value):
        value = str(value)
        assert value == project_path or value.startswith(project_path+'\\'), '测试禁止访问真实共享目录'
        suffix = value[len(project_path):].lstrip('\\')
        return source / suffix if suffix else source
    monkeypatch.setattr(routes, 'Path', mapped_path)
    state = case.client.get(case.url)
    assert state.status_code == 200, state.text
    assert state.json()['unc_files'][0]['name'] == '原文.docx'
    for selection in [r'..\secrets.docx', r'\\outside\share\secret.docx', root+r'\other\secret.docx']:
        response = case.client.post(case.url+'/upload-unc', json={'file_names':[selection]})
        assert response.status_code == 422, response.text
    assert not case.remote.matching('POST','/api/projects')
    response = case.client.post(case.url+'/upload-unc', json={'file_names':['原文.docx'], 'threshold':0.7})
    assert response.status_code == 200, response.text
    assert response.json()['task_id'] == case.remote.task_id
    upload = [r for r in case.remote.calls if r.url.path.endswith('/source-document')][0]
    assert b'safe-shared-document' in upload.content
    assert case.db.query(TranslationProjectAiSync).count() == 1


def test_list_page_and_legacy_endpoint_include_summary_and_degrade(case, monkeypatch):
    from routers import translation_projects as listing
    case.app.include_router(listing.router)
    monkeypatch.setattr(listing, 'get_translation_projects', lambda *a, **kw: [case.project])
    monkeypatch.setattr(listing, 'count_translation_projects', lambda *a, **kw: 1)
    case.client.post(case.url+'/project',json={})
    for url in ['/projects/translation/page','/projects/translation/']:
        response = case.client.get(url)
        assert response.status_code == 200,response.text
        data=response.json(); rows=data['items'] if isinstance(data,dict) else data
        assert rows[0]['ai_sync']['synced']
        assert rows[0]['ai_sync']['ai_project_id']==case.remote.identifier
        assert rows[0]['ai_sync']['last_synced_at'].endswith('+08:00')
    TranslationProjectAiSync.__table__.drop(case.db.connection()); case.db.commit()
    response=case.client.get('/projects/translation/page')
    assert response.status_code==200,response.text
    assert not response.json()['items'][0]['ai_sync']['synced']
    assert case.db.query(TranslationProject).count()==1


def test_migration_repeatable_only_new_table():
    from tools.apply_translation_ai_sync_migration import apply_migration
    from sqlalchemy import inspect
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        apply_migration(connection); apply_migration(connection)
        assert inspect(connection).get_table_names()==['translation_project_ai_sync']
    engine.dispose()
@pytest.fixture
def tmp_path():
    workspace = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='ai-sync-test-', dir=workspace) as directory:
        temporary = Path(directory).resolve()
        assert workspace in temporary.parents
        yield temporary
def test_created_mapping_survives_patch_failure_and_retry(case, monkeypatch):
    original = case.remote.client.update_project
    def unavailable(*args, **kwargs):
        raise AIPlatformError('隔离模拟规范同步失败', status_code=503)
    monkeypatch.setattr(case.remote.client, 'update_project', unavailable)
    response=case.client.post(case.url+'/project',json={})
    assert response.status_code==503,response.text
    binding=case.db.query(TranslationProjectAiSync).one()
    assert str(binding.ai_project_id)==case.remote.identifier and binding.sync_status=='error'
    monkeypatch.setattr(case.remote.client,'update_project',original)
    response=case.client.post(case.url+'/project',json={})
    assert response.status_code==200,response.text
    assert len(case.remote.matching('POST','/api/projects'))==1
    assert case.db.query(TranslationProjectAiSync).one().sync_status=='synced'


def test_multitarget_resources_rejected_before_project_creation(case):
    response=case.client.post(case.url+'/upload', files=[('files',('原文.txt',b'content','text/plain'))],
        data={'target_languages':['en-US','ja-JP'],'collection_ids':[str(uuid4())]})
    assert response.status_code==422,response.text
    assert not case.remote.matching('POST','/api/projects')
    assert case.db.query(TranslationProjectAiSync).count()==0
    response=case.client.get('/translation-projects/ai-sync/import-tasks/unknown-task')
    assert response.status_code==404


def test_options_remote_unreachable_and_schema_missing_write_fail_safely(case,monkeypatch):
    def unavailable(*args,**kwargs):
        raise AIPlatformError('隔离模拟平台不可达',status_code=503)
    monkeypatch.setattr(case.remote.client,'list_workflow_templates',unavailable)
    response=case.client.get('/translation-projects/ai-sync/options')
    assert response.status_code==200,response.text
    assert not response.json()['available'] and response.json()['message']
    TranslationProjectAiSync.__table__.drop(case.db.connection());case.db.commit()
    response=case.client.post(case.url+'/project',json={})
    assert response.status_code==503,response.text
    assert not case.remote.matching('POST','/api/projects')
    assert case.db.query(TranslationProject).count()==1


def test_unc_ancestor_reparse_and_executable_rejected(monkeypatch):
    root=r'\\isolated\share';monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS',root)
    monkeypatch.setattr(routes,'_is_reparse_point',lambda path: str(path).endswith('linked'))
    with pytest.raises(ValueError,match='父目录'):
        routes._assert_plain_unc_path(root+r'\linked\source.docx')
    with pytest.raises(ValueError,match='可执行'):
        routes._assert_plain_unc_path(root+r'\source.exe')


def test_sync_auto_binds_unique_remote_project_without_creating_draft(case, monkeypatch):
    existing_id = str(uuid4())
    draft_id = str(uuid4())
    remote_items = [
        {'id': draft_id, 'name': '[TP-AI-ISOLATED] 旧草稿', 'status': 'draft', 'progress': 0, 'file_count': 0},
        {
            'id': existing_id,
            'name': 'TPAI_ISOLATED_吉利_中译英'.replace('TPAI_ISOLATED', 'TP-AI-ISOLATED'),
            'status': 'in_progress',
            'progress': 42,
            'file_count': 3,
            'creator': '译员甲',
            'source_language': 'zh-CN',
            'target_language': 'en-US',
        },
    ]
    monkeypatch.setattr(case.remote.client, 'list_projects', lambda search=None, page=1, page_size=50: {'items': remote_items})
    monkeypatch.setattr(
        case.remote.client,
        'get_project',
        lambda project_id: {
            'id': existing_id,
            'name': 'TP-AI-ISOLATED_吉利_中译英',
            'status': 'in_progress',
            'progress': 42,
            'source_language': 'zh-CN',
            'target_language': 'en-US',
        },
    )
    synced = case.client.post(case.url + '/project', json={})
    assert synced.status_code == 200, synced.text
    assert synced.json()['binding']['ai_project_id'] == existing_id
    assert synced.json()['binding']['ai_project_name'] == 'TP-AI-ISOLATED_吉利_中译英'
    assert not case.remote.matching('POST', '/api/projects')
    assert not case.remote.matching('PATCH', f'/api/projects/{existing_id}')


def test_get_sync_status_auto_binds_unique_remote_and_respects_auto_bind_false(case, monkeypatch):
    existing_id = str(uuid4())
    monkeypatch.setattr(
        case.remote.client,
        'list_projects',
        lambda search=None, page=1, page_size=50: {
            'items': [{'id': existing_id, 'name': 'TP-AI-ISOLATED_自动关联', 'status': 'in_progress', 'progress': 66, 'file_count': 4}]
        },
    )
    monkeypatch.setattr(
        case.remote.client,
        'get_project',
        lambda project_id: {'id': existing_id, 'name': 'TP-AI-ISOLATED_自动关联', 'status': 'in_progress', 'progress': 66},
    )
    first = case.client.get(case.url)
    assert first.status_code == 200, first.text
    assert first.json()['binding']['ai_project_id'] == existing_id
    assert first.json()['remote_project']['progress'] == 66

    case.client.delete(case.url + '/binding')
    after_unbind = case.client.get(case.url, params={'auto_bind': 'false'})
    assert after_unbind.status_code == 200, after_unbind.text
    assert after_unbind.json()['binding'] is None
    assert len(after_unbind.json()['remote_candidates']) == 1


def test_sync_blocks_duplicate_creation_when_multiple_active_remote_projects_exist(case, monkeypatch):
    first_id, second_id = str(uuid4()), str(uuid4())
    remote_items = [
        {'id': first_id, 'name': 'TP-AI-ISOLATED_项目A', 'status': 'in_progress', 'progress': 40, 'file_count': 2},
        {'id': second_id, 'name': 'TP-AI-ISOLATED_项目B', 'status': 'in_progress', 'progress': 80, 'file_count': 5},
    ]
    monkeypatch.setattr(case.remote.client, 'list_projects', lambda search=None, page=1, page_size=50: {'items': remote_items})
    status_res = case.client.get(case.url)
    assert status_res.status_code == 200, status_res.text
    candidates = status_res.json()['remote_candidates']
    assert len(candidates) == 2 and candidates[0]['id'] == second_id

    blocked = case.client.post(case.url + '/project', json={})
    assert blocked.status_code == 409, blocked.text
    assert not case.remote.matching('POST', '/api/projects')

    forced = case.client.post(case.url + '/project', json={'force_create': True})
    assert forced.status_code == 200, forced.text
    assert len(case.remote.matching('POST', '/api/projects')) == 1


def test_bind_existing_remote_project_preserves_remote_name(case, monkeypatch):
    existing_id = str(uuid4())
    monkeypatch.setattr(
        case.remote.client,
        'get_project',
        lambda project_id: {
            'id': existing_id,
            'name': 'TP-202604-001_吉利_中译英',
            'status': 'in_progress',
            'progress': 55,
            'source_language': 'zh-CN',
            'target_language': 'en-US',
        },
    )
    response = case.client.post(case.url + '/bind', json={'ai_project_id': existing_id})
    assert response.status_code == 200, response.text
    binding = response.json()['binding']
    assert binding['ai_project_id'] == existing_id
    assert binding['ai_project_name'] == 'TP-202604-001_吉利_中译英'
    assert not case.remote.matching('POST', '/api/projects')
    assert not case.remote.matching('PATCH', f'/api/projects/{existing_id}')


def test_search_remote_candidates_returns_items(case, monkeypatch):
    existing_id = str(uuid4())
    monkeypatch.setattr(
        case.remote.client,
        'list_projects',
        lambda search=None, page=1, page_size=50: {
            'items': [{'id': existing_id, 'name': f'检索-{search}', 'status': 'draft', 'progress': 0, 'file_count': 0}]
        },
    )
    response = case.client.get(case.url + '/remote-candidates', params={'search': '吉利'})
    assert response.status_code == 200, response.text
    assert response.json()['items'][0]['name'] == '检索-吉利'


def test_create_project_forwards_custom_workflow_steps(case):
    payload = {
        'workflow_template_id': 'translate_review_proofread',
        'workflow_steps': [
            {'step_key': 'custom_first', 'name': '任意首步', 'step_type': 'custom'},
            {'step_key': 'review', 'name': '专业审校', 'step_type': 'review'},
            {'step_key': 'step_3', 'name': '终审质检', 'step_type': 'custom'},
        ],
    }
    response = case.client.post(case.url + '/project', json=payload)
    assert response.status_code == 200, response.text
    create_calls = case.remote.matching('POST', '/api/projects')
    assert len(create_calls) == 1
    sent = json.loads(create_calls[0].content)
    assert sent['workflow_template_id'] == 'translate_review_proofread'
    assert sent['workflow_steps'] == [
        {'step_key': 'translate', 'name': '翻译', 'step_type': 'translation'},
        {'step_key': 'review', 'name': '专业审校', 'step_type': 'review'},
        {'step_key': 'step_3', 'name': '终审质检', 'step_type': 'custom'},
    ]
    patch_calls = case.remote.matching('PATCH', f'/api/projects/{case.remote.identifier}')
    assert len(patch_calls) == 1
    assert 'workflow_steps' not in json.loads(patch_calls[0].content)


def test_create_project_rejects_empty_workflow_steps(case):
    empty_list = case.client.post(case.url + '/project', json={'workflow_template_id': 'translate', 'workflow_steps': []})
    assert empty_list.status_code == 422
    blank_name = case.client.post(
        case.url + '/project',
        json={'workflow_template_id': 'translate_review', 'workflow_steps': [{'name': '翻译'}, {'name': '   '}]},
    )
    assert blank_name.status_code == 422
    assert not case.remote.matching('POST', '/api/projects')


def test_create_project_proofread_template_allows_empty_languages(case):
    payload = {
        'workflow_template_id': 'proofread',
        'workflow_steps': [
            {'step_key': 'alignment', 'name': '对齐', 'step_type': 'alignment'},
            {'step_key': 'proofread', 'name': '校对', 'step_type': 'proofread'},
        ],
        'source_language': None,
        'target_language': None,
    }
    response = case.client.post(case.url + '/project', json=payload)
    assert response.status_code == 200, response.text
    create_calls = case.remote.matching('POST', '/api/projects')
    assert len(create_calls) == 1
    sent = json.loads(create_calls[0].content)
    assert sent['workflow_template_id'] == 'proofread'
    assert sent['source_language'] is None and sent['target_language'] is None
    assert sent['workflow_steps'] == [
        {'step_key': 'alignment', 'name': '对齐', 'step_type': 'alignment'},
        {'step_key': 'proofread', 'name': '校对', 'step_type': 'proofread'},
    ]


def test_client_ignores_env_proxy_by_default(monkeypatch):
    monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:7897')
    monkeypatch.delenv('AI_TRANSLATION_PLATFORM_TRUST_ENV', raising=False)
    direct = AITranslationPlatformClient(base_url='http://43.132.156.72', username='u', password='p')
    try:
        assert direct._http._trust_env is False
    finally:
        direct.close()
    monkeypatch.setenv('AI_TRANSLATION_PLATFORM_TRUST_ENV', 'true')
    proxied = AITranslationPlatformClient(base_url='http://43.132.156.72', username='u', password='p')
    try:
        assert proxied._http._trust_env is True
    finally:
        proxied.close()
