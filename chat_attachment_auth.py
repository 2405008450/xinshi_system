"""用户主动登录云端附件；凭证仅绑定当前本机登录会话，保存在有期限内存中。"""
import hashlib
import time
from urllib.parse import urlsplit
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,ConfigDict,Field,SecretStr
from routers.auth import get_current_user

router=APIRouter(prefix='/chat/attachment-auth',tags=['云端附件登录'])
_sessions={}
TTL=3600

def origin():
    import os
    from chat_attachment_storage import remote_attachment_url,attachment_origin_url
    url=remote_attachment_url() or attachment_origin_url(os.getenv('CHAT_READ_FALLBACK_ORIGIN',''))
    parsed=urlsplit(url)
    return f'{parsed.scheme}://{parsed.netloc}'

def key(origin_url,authorization):
    parsed=urlsplit(origin_url)
    return (f'{parsed.scheme}://{parsed.netloc}',hashlib.sha256((authorization or '').encode()).hexdigest())

def clear(origin_url,authorization):
    _sessions.pop(key(origin_url,authorization),None)

def credentials(origin_url,authorization):
    now=time.monotonic()
    for item,value in list(_sessions.items()):
        if value[1]<=now:_sessions.pop(item,None)
    value=_sessions.get(key(origin_url,authorization))
    return ('Bearer '+value[0]) if value else authorization

async def cloud_get(path):
    from chat_attachment_storage import make_client
    import httpx
    try:
        async with make_client() as client:
            response=await client.get(origin()+'/api/auth/'+path)
        if response.status_code!=200:raise HTTPException(502,'云端登录服务暂不可用')
        return response.json()
    except (httpx.HTTPError,ValueError):raise HTTPException(502,'无法连接云端登录服务，请稍后重试')

@router.get('/context')
async def context(user=Depends(get_current_user)):
    result=await cloud_get('captcha/required')
    return {'origin':origin(),'username':user.username,'captcha_required':bool(result.get('required'))}

@router.get('/captcha')
async def captcha(user=Depends(get_current_user)):
    result=await cloud_get('captcha')
    return {field:result[field] for field in ('captcha_id','image','expires_in')}

class Login(BaseModel):
    model_config=ConfigDict(extra='forbid')
    password:SecretStr=Field(min_length=1,max_length=1024)
    captcha_id:str|None=Field(default=None,max_length=500)
    captcha_code:str|None=Field(default=None,max_length=20)

@router.post('/login')
async def login(data:Login,request:Request,user=Depends(get_current_user)):
    import httpx
    from chat_attachment_storage import make_client
    target=origin()
    try:
        async with make_client() as client:
            response=await client.post(target+'/api/auth/login/json',json={'username':user.username,'password':data.password.get_secret_value(),'captcha_id':data.captcha_id,'captcha_code':data.captcha_code})
        if response.status_code!=200:
            try:payload=response.json()
            except ValueError:payload={}
            message=payload.get('detail')
            raise HTTPException(400,{'code':'cloud_attachment_login_failed','message':message if isinstance(message,str) else '云端登录失败，请核对密码或验证码','captcha_required':response.headers.get('x-login-captcha-required',response.headers.get('x-captcha-required','')).lower() in ('1','true')})
        result=response.json()
        token=result.get('access_token')
        if not isinstance(token,str) or not token or str(result.get('user_id'))!=str(user.id):
            raise HTTPException(403,'云端登录账号与当前本机账号不一致')
        # 使用云端会话接口复核账号；不信任未经验证的JWT内容。
        async with make_client() as client:
            session=await client.get(target+'/api/auth/session',headers={'Authorization':'Bearer '+token})
        if session.status_code!=200 or str(session.json().get('user_id'))!=str(user.id):
            raise HTTPException(403,'云端账号验证失败，请重新登录')
    except (httpx.HTTPError,ValueError):raise HTTPException(502,'无法完成云端登录，请稍后重试')
    if len(_sessions)>=128:
        oldest=min(_sessions,key=lambda item:_sessions[item][1]);_sessions.pop(oldest,None)
    _sessions[key(target,request.headers.get('authorization'))]=(token,time.monotonic()+TTL)
    return {'connected':True,'origin':target,'username':user.username}
