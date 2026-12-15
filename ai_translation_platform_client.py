"""AI 翻译平台 HTTP 适配器；凭据与 SSO 密钥仅从环境读取。"""
from collections import OrderedDict
import os
import threading
import time
from functools import lru_cache
import httpx

from translation_ai_sync_sso import (
    SsoActor,
    get_sso_secret,
    get_sso_ttl_seconds,
    is_valid_base_url,
    issue_sso_ticket,
)

MAX_USER_TOKEN_CACHE_SIZE = 512


class AIPlatformError(Exception):
    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class _ActorScopedClient:
    """将请求透明绑定到指定本系统操作人身份，兼容既有客户端方法签名。"""

    def __init__(self, client, actor: SsoActor | None):
        self._client = client
        self._actor = actor

    def __getattr__(self, name):
        return getattr(self._client, name)

    def list_workflow_templates(self):
        return self._client.list_workflow_templates(actor=self._actor)

    def list_memory_collections(self):
        return self._client.list_memory_collections(actor=self._actor)

    list_collections = list_memory_collections

    def list_term_bases(self):
        return self._client.list_term_bases(actor=self._actor)

    def list_glossary_bases(self):
        return self._client.list_glossary_bases(actor=self._actor)

    def upload_capabilities(self):
        return self._client.upload_capabilities(actor=self._actor)

    get_upload_capabilities = upload_capabilities

    def list_projects(self, search=None, page=1, page_size=50):
        return self._client.list_projects(search=search, page=page, page_size=page_size, actor=self._actor)

    def create_project(self, payload):
        return self._client.create_project(payload, actor=self._actor)

    def update_project(self, project_id, payload):
        return self._client.update_project(project_id, payload, actor=self._actor)

    def get_project(self, project_id):
        return self._client.get_project(project_id, actor=self._actor)

    def upload_source_documents(self, project_id, files, **params):
        return self._client.upload_source_documents(project_id, files, actor=self._actor, **params)

    def get_import_task(self, task_id):
        return self._client.get_import_task(task_id, actor=self._actor)

    def create_pretranslation_run(self, project_id, payload):
        return self._client.create_pretranslation_run(project_id, payload, actor=self._actor)

    def get_pretranslation_run(self, run_id):
        return self._client.get_pretranslation_run(run_id, actor=self._actor)

    def list_active_pretranslation_tasks(self, project_id):
        return self._client.list_active_pretranslation_tasks(project_id, actor=self._actor)

    def cancel_pretranslation_task(self, task_id):
        return self._client.cancel_pretranslation_task(task_id, actor=self._actor)


class AITranslationPlatformClient:
    def __init__(
        self,
        base_url=None,
        username=None,
        password=None,
        timeout=None,
        transport=None,
        sso_secret=None,
        sso_ttl_seconds=None,
    ):
        self.base_url = (base_url if base_url is not None else os.getenv('AI_TRANSLATION_PLATFORM_BASE_URL', '')).rstrip('/')
        self.username = username if username is not None else os.getenv('AI_TRANSLATION_PLATFORM_USERNAME', '')
        self.password = password if password is not None else os.getenv('AI_TRANSLATION_PLATFORM_PASSWORD', '')
        self.sso_secret = get_sso_secret(sso_secret)
        self.sso_ttl_seconds = get_sso_ttl_seconds(sso_ttl_seconds)
        try:
            self.timeout = float(timeout if timeout is not None else os.getenv('AI_TRANSLATION_PLATFORM_TIMEOUT_SECONDS', '30'))
            if not 0 < self.timeout <= 600:
                raise ValueError()
        except (ValueError, TypeError):
            self.timeout = 30
        trust_env = os.getenv('AI_TRANSLATION_PLATFORM_TRUST_ENV', '').strip().lower() in {'1', 'true', 'yes', 'on'}
        self._http = httpx.Client(timeout=self.timeout, transport=transport, follow_redirects=False, trust_env=trust_env)
        self._token = None
        self._token_deadline = 0
        self._user_tokens: OrderedDict[str, tuple[str, float]] = OrderedDict()
        self._lock = threading.Lock()

    def with_actor(self, actor: SsoActor | None):
        if actor is None or not self.sso_enabled():
            return self
        return _ActorScopedClient(self, actor)

    def sso_enabled(self) -> bool:
        return bool(is_valid_base_url(self.base_url) and self.sso_secret)

    def _service_account_configured(self) -> bool:
        return bool(is_valid_base_url(self.base_url) and self.username.strip() and self.password)

    def configuration_status(self):
        sso_ready = self.sso_enabled()
        service_ready = self._service_account_configured()
        configured = sso_ready or service_ready
        return {
            'configured': configured,
            'sso_enabled': sso_ready,
            'message': 'AI 翻译平台已配置' if configured else '请配置 AI 翻译平台地址、账号和密码（或 SSO 密钥）后使用同步功能',
        }

    @staticmethod
    def _decode(response):
        # 认证与服务端错误不透传正文，避免泄露敏感信息；4xx 业务校验仅提取简短 detail。
        if response.is_error:
            if response.status_code in (401, 403):
                detail = ''
                if response.status_code == 403:
                    try:
                        body = response.json()
                        raw_detail = body.get('detail') if isinstance(body, dict) else None
                        if isinstance(raw_detail, str):
                            detail = ' '.join(raw_detail.split())[:200]
                    except ValueError:
                        detail = ''
                message = detail or 'AI 翻译平台认证失败，请检查服务账号或单点登录配置'
                raise AIPlatformError(message, response.status_code)
            detail = ''
            if response.status_code in (400, 404, 409, 413, 422):
                try:
                    body = response.json()
                    raw_detail = body.get('detail') if isinstance(body, dict) else None
                    if isinstance(raw_detail, str):
                        detail = ' '.join(raw_detail.split())[:200]
                except ValueError:
                    detail = ''
            message = f'AI 翻译平台请求失败：{detail}' if detail else f'AI 翻译平台请求失败（HTTP {response.status_code}）'
            raise AIPlatformError(message, response.status_code)
        try:
            return response.json()
        except ValueError as exc:
            raise AIPlatformError('AI 翻译平台返回了无效响应') from exc

    def _authenticate_service_account(self, rejected_token=None):
        with self._lock:
            if self._token and self._token_deadline > time.monotonic() and (rejected_token is None or self._token != rejected_token):
                return self._token
            try:
                response = self._http.post(f'{self.base_url}/api/auth/login', json={'username': self.username, 'password': self.password})
                payload = self._decode(response)
            except httpx.HTTPError as exc:
                raise AIPlatformError('无法连接 AI 翻译平台，请稍后重试') from exc
            token = payload.get('access_token') if isinstance(payload, dict) else None
            if not isinstance(token, str) or not token:
                raise AIPlatformError('AI 翻译平台登录未返回有效令牌')
            self._token = token
            self._token_deadline = time.monotonic() + 300
            return token

    def _authenticate_actor(self, actor: SsoActor, rejected_token=None):
        cache_key = actor.user_id
        with self._lock:
            cached = self._user_tokens.get(cache_key)
            if cached and cached[1] > time.monotonic() and (rejected_token is None or cached[0] != rejected_token):
                self._user_tokens.move_to_end(cache_key)
                return cached[0]
            ticket = issue_sso_ticket(
                actor,
                purpose='service_exchange',
                secret=self.sso_secret,
                ttl_seconds=self.sso_ttl_seconds,
            )
            try:
                response = self._http.post(f'{self.base_url}/api/auth/sso/exchange', json={'ticket': ticket})
                payload = self._decode(response)
            except httpx.HTTPError as exc:
                raise AIPlatformError('无法连接 AI 翻译平台，请稍后重试') from exc
            token = payload.get('access_token') if isinstance(payload, dict) else None
            if not isinstance(token, str) or not token:
                raise AIPlatformError('AI 翻译平台单点登录未返回有效令牌')
            self._user_tokens[cache_key] = (token, time.monotonic() + 300)
            self._user_tokens.move_to_end(cache_key)
            while len(self._user_tokens) > MAX_USER_TOKEN_CACHE_SIZE:
                self._user_tokens.popitem(last=False)
            return token

    def _authenticate(self, rejected_token=None, actor: SsoActor | None = None):
        if actor is not None and self.sso_enabled():
            return self._authenticate_actor(actor, rejected_token=rejected_token)
        if not self._service_account_configured():
            raise AIPlatformError('请配置 AI 翻译平台服务账号或 SSO 密钥后重试', 503)
        return self._authenticate_service_account(rejected_token=rejected_token)

    def _request(self, method, path, *, actor: SsoActor | None = None, **kwargs):
        status = self.configuration_status()
        if not status['configured']:
            raise AIPlatformError(status['message'], 503)
        token = self._authenticate(actor=actor)
        positions = []
        for _, entry in kwargs.get('files', []):
            stream = entry[1]
            if hasattr(stream, 'tell') and hasattr(stream, 'seek'):
                positions.append((stream, stream.tell()))
        try:
            response = self._http.request(method, f'{self.base_url}{path}', headers={'Authorization': f'Bearer {token}'}, **kwargs)
            if response.status_code == 401:
                token = self._authenticate(rejected_token=token, actor=actor)
                for stream, position in positions:
                    stream.seek(position)
                response = self._http.request(method, f'{self.base_url}{path}', headers={'Authorization': f'Bearer {token}'}, **kwargs)
            return self._decode(response)
        except httpx.HTTPError as exc:
            raise AIPlatformError('无法连接 AI 翻译平台或请求超时，请稍后重试') from exc

    def list_workflow_templates(self, *, actor: SsoActor | None = None):
        return self._request('GET', '/api/workflow-templates', actor=actor)

    def list_memory_collections(self, *, actor: SsoActor | None = None):
        return self._request('GET', '/api/translation-memory/collections', actor=actor)

    list_collections = list_memory_collections

    def list_term_bases(self, *, actor: SsoActor | None = None):
        return self._request('GET', '/api/term-bases', actor=actor)

    def list_glossary_bases(self, *, actor: SsoActor | None = None):
        return self._request('GET', '/api/glossary-bases', actor=actor)

    def upload_capabilities(self, *, actor: SsoActor | None = None):
        return self._request('GET', '/api/file-records/upload-capabilities', actor=actor)

    get_upload_capabilities = upload_capabilities

    def list_projects(self, search=None, page=1, page_size=50, *, actor: SsoActor | None = None):
        params = {'page': page, 'page_size': page_size}
        if search and str(search).strip():
            params['search'] = str(search).strip()
        return self._request('GET', '/api/projects', params=params, actor=actor)

    def create_project(self, payload, *, actor: SsoActor | None = None):
        return self._request('POST', '/api/projects', json=payload, actor=actor)

    def update_project(self, project_id, payload, *, actor: SsoActor | None = None):
        return self._request('PATCH', f'/api/projects/{project_id}', json=payload, actor=actor)

    def get_project(self, project_id, *, actor: SsoActor | None = None):
        return self._request('GET', f'/api/projects/{project_id}', actor=actor)

    def upload_source_documents(self, project_id, files, *, actor: SsoActor | None = None, **params):
        allowed = {'threshold', 'collection_ids', 'term_base_id', 'source_language', 'target_language', 'target_languages', 'document_parse_mode'}
        data = {key: [str(item) for item in value] if isinstance(value, (list, tuple)) else str(value)
                for key, value in params.items() if key in allowed and value is not None}
        return self._request('POST', f'/api/projects/{project_id}/source-document', actor=actor, data=data, files=[('files', item) for item in files])

    def get_import_task(self, task_id, *, actor: SsoActor | None = None):
        return self._request('GET', f'/api/import-tasks/{task_id}', actor=actor)

    def create_pretranslation_run(self, project_id, payload, *, actor: SsoActor | None = None):
        return self._request('POST', f'/api/projects/{project_id}/pretranslation-runs', json=payload, actor=actor)

    def get_pretranslation_run(self, run_id, *, actor: SsoActor | None = None):
        return self._request('GET', f'/api/pretranslation-runs/{run_id}', actor=actor)

    def list_active_pretranslation_tasks(self, project_id, *, actor: SsoActor | None = None):
        return self._request('GET', f'/api/projects/{project_id}/pretranslation-tasks/active', actor=actor)

    def cancel_pretranslation_task(self, task_id, *, actor: SsoActor | None = None):
        return self._request('POST', f'/api/pretranslation-tasks/{task_id}/cancel', actor=actor)

    def project_url(self, project_id):
        return f'{self.base_url}/projects/{project_id}' if self.base_url else None

    def close(self):
        self._http.close()


@lru_cache(maxsize=1)
def get_ai_translation_platform_client():
    return AITranslationPlatformClient()
