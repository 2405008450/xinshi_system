"""沟通附件远程转发；只连接管理员配置的 HTTPS 附件服务。"""
import os
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from schemas import ProjectChatAttachmentResponse

SERVICE_ERROR = '附件服务暂不可用，请稍后重试'
TIMEOUT = httpx.Timeout(connect=5, read=300, write=300, pool=5)


def remote_attachment_url():
    mode = os.getenv('CHAT_STORAGE_MODE', 'local').strip().lower()
    if mode == 'local':
        return None
    if mode != 'remote':
        raise HTTPException(503, '附件存储模式配置错误')
    return attachment_origin_url(os.getenv('CHAT_REMOTE_ORIGIN', ''))


def attachment_origin_url(origin):
    origin = origin.strip().rstrip('/')
    try:
        parsed = urlsplit(origin)
        valid = (parsed.scheme == 'https' and parsed.hostname and not parsed.username
                 and not parsed.password and not parsed.path and not parsed.query
                 and not parsed.fragment and parsed.port in (None, 443))
    except ValueError:
        valid = False
    if not valid:
        raise HTTPException(503, '附件远程服务地址配置错误')
    return origin + '/api/project-chat/attachments'


def read_attachment_url(local_path):
    remote = remote_attachment_url()
    if remote:
        return remote
    local_path = local_path() if callable(local_path) else local_path
    if local_path.is_file():
        return None
    # 仅为本机缺失的历史附件提供只读源站；不改变上传目的地。
    origin = os.getenv('CHAT_READ_FALLBACK_ORIGIN', '').strip()
    return attachment_origin_url(origin) if origin else None



def make_client():
    # 不读取机器上的代理配置，不跟随重定向，避免凭证发送给其他地址。
    return httpx.AsyncClient(timeout=TIMEOUT, verify=True, follow_redirects=False, trust_env=False)


def request_headers(authorization, forwarded):
    if forwarded:
        raise HTTPException(503, '附件服务转发配置形成循环')
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, '登录凭证无效或已过期')
    return {'Authorization': authorization, 'X-Chat-Attachment-Forwarded': '1', 'Accept-Encoding': 'identity'}


def check_response(response, expected):
    if response.status_code == expected:
        return
    # 本机已经校验用户登录；上游 401 表示服务间认证失败，不能让前端据此清除本机登录。
    if response.status_code == 401:
        raise HTTPException(502, '云端附件服务认证失败，请联系管理员检查两端登录配置')
    details = {403: '没有访问附件的权限',
               404: '附件不存在或文件缺失', 413: '图片最多20MB，音视频最多100MB，其他文件最多20MB',
               415: '附件格式不支持或文件内容无效', 400: '附件请求无效'}
    raise HTTPException(response.status_code if response.status_code in details else 503,
                        details.get(response.status_code, SERVICE_ERROR))


async def upload_remote_attachment(url, content, filename, content_type, authorization, forwarded, *, retention=None):
    headers = request_headers(authorization, forwarded)
    try:
        async with make_client() as client:
            response = await client.post(url, headers=headers,
                                         files={'file': (filename or 'image', content, content_type)},
                                         data={'retention': retention} if retention else None)
            check_response(response, 201)
            # 不返回上游任意响应，验证现有附件契约后再交给前端。
            return ProjectChatAttachmentResponse.model_validate(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(503, SERVICE_ERROR) from exc


async def read_remote_attachment(url, attachment_id: UUID, authorization, forwarded, allow_files=False):
    from chat_attachment_auth import credentials,clear
    headers = request_headers(credentials(url,authorization), forwarded)
    client = make_client()
    response = None

    async def close():
        if response is not None:
            await response.aclose()
        await client.aclose()

    try:
        request = client.build_request('GET', f'{url}/{attachment_id}', headers=headers)
        response = await client.send(request, stream=True)
        if allow_files and response.status_code==401:
            clear(url,authorization)
            from urllib.parse import urlsplit
            parsed=urlsplit(url)
            raise HTTPException(409,{'code':'attachment_cloud_login_required','message':'请登录云端附件服务后重试','origin':f'{parsed.scheme}://{parsed.netloc}'})
        check_response(response, 200)
        content_type = response.headers.get('content-type', '').split(';')[0].lower()
        allowed = {'image/png', 'image/jpeg', 'image/gif', 'image/webp'}
        if allow_files:
            from chat_file_types import FILE_TYPES, BINARY_TYPE
            allowed.update(FILE_TYPES.values())
            allowed.add(BINARY_TYPE)
        if content_type not in allowed:
            raise HTTPException(503, SERVICE_ERROR)
    except BaseException as exc:
        await close()
        if isinstance(exc, httpx.HTTPError):
            raise HTTPException(503, SERVICE_ERROR) from exc
        raise

    async def chunks():
        try:
            async for chunk in response.aiter_raw():
                yield chunk
        finally:
            await close()

    # 保留长度让客户端识别中途断流，禁止共享代理缓存带鉴权的图片。
    result_headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'}
    for name in ('content-length', 'content-disposition'):
        if name in response.headers:
            result_headers[name] = response.headers[name]
    return StreamingResponse(chunks(), media_type=content_type, headers=result_headers,
                             background=BackgroundTask(close))
