"""AI 翻译平台 HTTP 适配器；凭据仅从环境读取。"""
import os
import threading
import time
from functools import lru_cache
from urllib.parse import urlsplit
import httpx


class AIPlatformError(Exception):
    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class AITranslationPlatformClient:
    def __init__(self, base_url=None, username=None, password=None, timeout=None, transport=None):
        self.base_url = (base_url if base_url is not None else os.getenv('AI_TRANSLATION_PLATFORM_BASE_URL', '')).rstrip('/')
        self.username = username if username is not None else os.getenv('AI_TRANSLATION_PLATFORM_USERNAME', '')
        self.password = password if password is not None else os.getenv('AI_TRANSLATION_PLATFORM_PASSWORD', '')
        try:
            self.timeout = float(timeout if timeout is not None else os.getenv('AI_TRANSLATION_PLATFORM_TIMEOUT_SECONDS', '30'))
            if not 0 < self.timeout <= 600:
                raise ValueError()
        except (ValueError, TypeError):
            self.timeout = 30
        self._http = httpx.Client(timeout=self.timeout, transport=transport, follow_redirects=False)
        self._token = None
        self._token_deadline = 0
        self._lock = threading.Lock()

    def configuration_status(self):
        try:
            parsed = urlsplit(self.base_url)
            configured = bool(parsed.scheme in ('http', 'https') and parsed.netloc and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment and self.username.strip() and self.password)
        except ValueError:
            configured = False
        return {'configured': configured, 'message': 'AI 翻译平台已配置' if configured else '请配置 AI 翻译平台地址、账号和密码后使用同步功能'}

    @staticmethod
    def _decode(response):
        # 认证与服务端错误不透传正文，避免泄露敏感信息；4xx 业务校验仅提取简短 detail。
        if response.is_error:
            if response.status_code in (401, 403):
                raise AIPlatformError('AI 翻译平台认证失败，请检查服务账号配置', response.status_code)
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

    def _authenticate(self, rejected_token=None):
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

    def _request(self, method, path, **kwargs):
        if not self.configuration_status()['configured']:
            raise AIPlatformError(self.configuration_status()['message'], 503)
        token = self._authenticate()
        positions = []
        for _, entry in kwargs.get('files', []):
            stream = entry[1]
            if hasattr(stream, 'tell') and hasattr(stream, 'seek'):
                positions.append((stream, stream.tell()))
        try:
            response = self._http.request(method, f'{self.base_url}{path}', headers={'Authorization': f'Bearer {token}'}, **kwargs)
            if response.status_code == 401:
                token = self._authenticate(rejected_token=token)
                for stream, position in positions:
                    stream.seek(position)
                response = self._http.request(method, f'{self.base_url}{path}', headers={'Authorization': f'Bearer {token}'}, **kwargs)
            return self._decode(response)
        except httpx.HTTPError as exc:
            raise AIPlatformError('无法连接 AI 翻译平台或请求超时，请稍后重试') from exc

    def list_workflow_templates(self):
        return self._request('GET', '/api/workflow-templates')

    def list_memory_collections(self):
        return self._request('GET', '/api/translation-memory/collections')

    list_collections = list_memory_collections

    def list_term_bases(self):
        return self._request('GET', '/api/term-bases')

    def upload_capabilities(self):
        return self._request('GET', '/api/file-records/upload-capabilities')

    get_upload_capabilities = upload_capabilities

    def list_projects(self, search=None, page=1, page_size=50):
        params = {'page': page, 'page_size': page_size}
        if search and str(search).strip():
            params['search'] = str(search).strip()
        return self._request('GET', '/api/projects', params=params)

    def create_project(self, payload):
        return self._request('POST', '/api/projects', json=payload)

    def update_project(self, project_id, payload):
        return self._request('PATCH', f'/api/projects/{project_id}', json=payload)

    def get_project(self, project_id):
        return self._request('GET', f'/api/projects/{project_id}')

    def upload_source_documents(self, project_id, files, **params):
        allowed = {'threshold', 'collection_ids', 'term_base_id', 'source_language', 'target_language', 'target_languages', 'document_parse_mode'}
        data = {key: [str(item) for item in value] if isinstance(value, (list, tuple)) else str(value)
                for key, value in params.items() if key in allowed and value is not None}
        return self._request('POST', f'/api/projects/{project_id}/source-document', data=data, files=[('files', item) for item in files])

    def get_import_task(self, task_id):
        return self._request('GET', f'/api/import-tasks/{task_id}')

    def project_url(self, project_id):
        return f'{self.base_url}/projects/{project_id}' if self.base_url else None

    def close(self):
        self._http.close()


@lru_cache(maxsize=1)
def get_ai_translation_platform_client():
    return AITranslationPlatformClient()
