"""云端附件登录只使用模拟 HTTPS；不读取生产凭证或调用生产登录。"""
import asyncio
from types import SimpleNamespace
from uuid import uuid4
import httpx
import pytest
from fastapi import HTTPException
from starlette.requests import Request
import chat_attachment_auth as bridge
import chat_attachment_storage as storage

@pytest.fixture(autouse=True)
def reset(monkeypatch):
    bridge._sessions.clear()
    monkeypatch.setenv('CHAT_STORAGE_MODE','local')
    monkeypatch.setenv('CHAT_READ_FALLBACK_ORIGIN','https://cloud.example.com')
    yield
    bridge._sessions.clear()

def request(token='local-session'):
    return Request({'type':'http','headers':[(b'authorization',('Bearer '+token).encode())]})

def mock(monkeypatch,handler):
    monkeypatch.setattr(storage,'make_client',lambda:httpx.AsyncClient(transport=httpx.MockTransport(handler),follow_redirects=False))

def test_same_user_login_is_bound_to_local_session_and_origin(monkeypatch):
    user=SimpleNamespace(id=uuid4(),username='current-user')
    def handler(req):
        if req.method=='POST':
            import json
            assert json.loads(req.content)=={'username':'current-user','password':'test-password','captcha_id':None,'captcha_code':None}
            assert req.url.path=='/api/auth/login/json'
            return httpx.Response(200,json={'access_token':'cloud-session','user_id':str(user.id)})
        assert req.headers['authorization']=='Bearer cloud-session'
        return httpx.Response(200,json={'user_id':str(user.id)})
    mock(monkeypatch,handler)
    result=asyncio.run(bridge.login(bridge.Login(password='test-password'),request(),user))
    assert result=={'connected':True,'origin':'https://cloud.example.com','username':'current-user'}
    assert storage.remote_attachment_url() is None
    assert bridge.credentials('https://cloud.example.com/api/chat/discussions/x/files','Bearer local-session')=='Bearer cloud-session'
    assert bridge.credentials('https://cloud.example.com/api/project-chat/attachments','Bearer other-session')=='Bearer other-session'
    assert bridge.credentials('https://other.example.com/api/project-chat/attachments','Bearer local-session')=='Bearer local-session'

def test_other_cloud_account_is_rejected(monkeypatch):
    mock(monkeypatch,lambda req:httpx.Response(200,json={'access_token':'wrong-user-token','user_id':str(uuid4())}))
    with pytest.raises(HTTPException) as failure:
        asyncio.run(bridge.login(bridge.Login(password='test-password'),request(),SimpleNamespace(id=uuid4(),username='current-user')))
    assert failure.value.status_code==403 and not bridge._sessions

def test_failed_login_preserves_local_login_and_captcha(monkeypatch):
    mock(monkeypatch,lambda req:httpx.Response(401,json={'detail':'密码错误'},headers={'x-login-captcha-required':'1'}))
    with pytest.raises(HTTPException) as failure:
        asyncio.run(bridge.login(bridge.Login(password='test-password'),request(),SimpleNamespace(id=uuid4(),username='current-user')))
    assert failure.value.status_code==400
    assert failure.value.detail['captcha_required'] is True and not bridge._sessions

def test_expired_remote_session_requests_login_without_local_logout(monkeypatch):
    bridge._sessions[bridge.key('https://cloud.example.com','Bearer local-session')]=('old-cloud-token',float('inf'))
    mock(monkeypatch,lambda req:httpx.Response(401))
    with pytest.raises(HTTPException) as failure:
        asyncio.run(storage.read_remote_attachment('https://cloud.example.com/api/project-chat/attachments',uuid4(),'Bearer local-session',None,allow_files=True))
    assert failure.value.status_code==409
    assert failure.value.detail['code']=='attachment_cloud_login_required' and not bridge._sessions

def test_remote_context_does_not_return_credentials(monkeypatch):
    mock(monkeypatch,lambda req:httpx.Response(200,json={'required':True}))
    result=asyncio.run(bridge.context(SimpleNamespace(username='current-user')))
    assert result=={'origin':'https://cloud.example.com','username':'current-user','captcha_required':True}
