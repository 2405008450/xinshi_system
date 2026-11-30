"""ONLYOFFICE 原版式查看：短时数据库副本和受限签名，不授予原附件编辑权。"""
import logging,os,re,time
from datetime import timedelta
from sqlalchemy import Uuid,ForeignKey,DateTime,LargeBinary,String,select,func,text
from sqlalchemy.orm import mapped_column
from models import Base
from database import get_db
from chat_time import now
from urllib.parse import urlsplit
from uuid import uuid4
from fastapi import APIRouter,Depends,File,HTTPException,UploadFile,Response
from jose import jwt,JWTError
from routers.auth import get_current_user

router=APIRouter(prefix='/file-preview/office',tags=['文件预览'])
LIMIT=25*1024*1024;TOTAL=100*1024*1024;TTL=20*60

class FileOfficePreviewSession(Base):
    __tablename__='file_office_preview_session'
    id=mapped_column(String(32),primary_key=True)
    user_id=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=False)
    name=mapped_column(String(255),nullable=False)
    content=mapped_column(LargeBinary,nullable=False)
    expires_at=mapped_column(DateTime(timezone=True),nullable=False,index=True)

KINDS={'doc':'word','docx':'word','odt':'word','rtf':'word','xlsx':'cell','xls':'cell','ods':'cell','csv':'cell','ppt':'slide','pptx':'slide','odp':'slide'}


def settings():
    def origin(name):
        value=os.getenv(name,'').strip().rstrip('/')
        parts=urlsplit(value)
        if parts.scheme!='https' or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:raise HTTPException(503,'ONLYOFFICE 在线查看服务尚未配置，请联系管理员')
        return value
    secret=os.getenv('FILE_PREVIEW_OFFICE_JWT_SECRET') or os.getenv('ANNOTATION_OFFICE_JWT_SECRET','')
    if len(secret)<32:raise HTTPException(503,'ONLYOFFICE 在线查看服务尚未配置，请联系管理员')
    return origin('ANNOTATION_OFFICE_SERVER_ORIGIN'),origin('ANNOTATION_OFFICE_PUBLIC_ORIGIN'),secret



@router.post('/sessions')
async def create_session(file:UploadFile=File(...),user=Depends(get_current_user),db=Depends(get_db)):
    server,public,secret=settings()
    name=(file.filename or '文件').replace('\\','/').split('/')[-1][:255]
    extension=name.rsplit('.',1)[-1].lower()
    if extension not in KINDS:raise HTTPException(415,'此格式不支持 ONLYOFFICE 查看')
    content=await file.read(LIMIT+1)
    if len(content)>LIMIT:raise HTTPException(413,'在线查看文件不得超过25MB')
    if not content:raise HTTPException(422,'文件为空')
    identity=uuid4().hex
    if db.get_bind().dialect.name=='postgresql':db.execute(text('SELECT pg_advisory_xact_lock(731948)'))
    db.query(FileOfficePreviewSession).filter(FileOfficePreviewSession.expires_at<=now()).delete(synchronize_session=False)
    used=db.scalar(select(func.sum(func.length(FileOfficePreviewSession.content)))) or 0
    if used+len(content)>TOTAL:raise HTTPException(503,'在线查看暂时繁忙，请稍后重试')
    db.add(FileOfficePreviewSession(id=identity,user_id=user.id,name=name,content=content,expires_at=now()+timedelta(seconds=TTL)))
    db.commit()
    token=jwt.encode(dict(sub=identity,purpose='office-preview-download',exp=int(time.time())+TTL),secret,algorithm='HS256')
    config=dict(documentType=KINDS[extension],type='desktop',document=dict(fileType=extension,key=identity,title=name,url=f'{public}/api/file-preview/office/content/{identity}?token={token}',permissions=dict(edit=False,download=True,print=True,comment=False)),editorConfig=dict(mode='view',lang='zh-CN',user=dict(id=str(user.id),name=user.full_name or user.username),customization=dict(autosave=False)))
    config['token']=jwt.encode(config,secret,algorithm='HS256')
    return dict(server=server,config=config,expires_in=TTL)


@router.get('/content/{identity}')
def content(identity:str,token:str,db=Depends(get_db)):
    _,_,secret=settings()
    try:
        claims=jwt.decode(token,secret,algorithms=['HS256'])
        if claims.get('sub')!=identity or claims.get('purpose')!='office-preview-download':raise ValueError()
    except (JWTError,ValueError):raise HTTPException(403,'查看链接无效或已过期')
    value=db.get(FileOfficePreviewSession,identity)
    from chat_time import api_time
    if not value or api_time(value.expires_at)<=now():
        raise HTTPException(410,'查看会话已过期，请重新打开文件')
    return Response(value.content,media_type='application/octet-stream',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})



class PreviewAccessFilter(logging.Filter):
    def filter(self,record):
        if isinstance(record.args,tuple) and len(record.args)==5 and '/file-preview/office/content/' in str(record.args[2]):
            values=list(record.args);values[2]=re.sub(r'([?&]token=)[^& ]+',r'\1[REDACTED]',str(values[2]));record.args=tuple(values)
        return True
logging.getLogger('uvicorn.access').addFilter(PreviewAccessFilter())
