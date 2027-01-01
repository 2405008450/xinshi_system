import hashlib
import hmac
import json
import os
import re
from io import BytesIO
from zipfile import BadZipFile, ZipFile
from datetime import timedelta
from uuid import UUID, uuid4
from urllib.parse import unquote
from fastapi import HTTPException
from sqlalchemy import inspect
from editor_screenshot_models import EditorScreenshot as Image, EditorScreenshotBlob as Blob, EditorScreenshotGrant as Grant
from chat_time import now, api_time

REFERENCE_RE=re.compile(r'screenshot://([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})')
SIGNED_REFERENCE_RE=re.compile(REFERENCE_RE.pattern+r'#([0-9a-fA-F]{64})')
MAX_INVOICE_FILE_BYTES = 10 * 1024 * 1024
MAX_DESIGN_FILE_BYTES = 20 * 1024 * 1024
CHAT_RETENTION = timedelta(days=90)
CHAT_EXPIRED_MESSAGE = '聊天截图已过期，文字记录仍保留'
SCREENSHOT_KINDS = ('business', 'chat')


def save_file(db, user_id, content, filename, retention='business', *, chat_attachment=False):
    from editor_attachment_files import pack_attachment, STORAGE_TYPE
    require_ready(db)
    if retention not in {'business', 'chat'}:
        raise ValueError('附件保留类型无效')
    packed = pack_attachment(content, filename, chat_attachment=chat_attachment or retention == 'chat')
    return _save_attachment(db, user_id, packed, STORAGE_TYPE, retention)


def save_design_file(db, user_id, content, filename, retention='business'):
    require_ready(db)
    if not str(filename or '').lower().endswith('.ai') or not content or len(content) > MAX_DESIGN_FILE_BYTES:
        raise ValueError('请选择20MB以内、非空的 .ai 文件')
    if retention not in {'business', 'chat'}:
        raise ValueError('附件保留类型无效')
    return _save_attachment(db, user_id, content, 'application/postscript', retention)


def _reference_keys():
    """新引用优先用截图专用密钥。历史密钥仅用于校验，不改变登录令牌配置。"""
    from routers.auth import SECRET_KEY
    primary = os.getenv('SCREENSHOT_SIGNING_KEY') or SECRET_KEY
    legacy = os.getenv('SCREENSHOT_PREVIOUS_SIGNING_KEY')
    return tuple(dict.fromkeys(key for key in (primary, SECRET_KEY, legacy) if key and key.strip()))


def _signature(uid, key):
    return hmac.new(key.encode(), b'editor-screenshot-reference:'+uid.bytes, hashlib.sha256).hexdigest()


def signed_reference(image_id):
    uid=UUID(str(image_id))
    signature=_signature(uid, _reference_keys()[0])
    return f'screenshot://{uid}#{signature}'


def valid_references(value):
    if isinstance(value,bytes):value=value.decode('utf-8',errors='ignore')
    if not isinstance(value,str):value=json.dumps(value,ensure_ascii=False,default=str)
    matches = SIGNED_REFERENCE_RE.findall(value)
    if not matches:
        return set()
    keys = _reference_keys()
    verified = set()
    for raw, signature in matches:
        uid = UUID(raw)
        if any(hmac.compare_digest(_signature(uid,key),signature.lower()) for key in keys):
            verified.add(uid)
    return verified


INLINE_SCREENSHOT_RE = re.compile(rf'!\[截图\]\(({SIGNED_REFERENCE_RE.pattern})\)')


def validate_ordered_screenshots(text):
    """Allow only signed, inline screenshot references in narrative fields."""
    def remove_valid(match):
        reference = match.group(1)
        return '' if valid_references(reference) else match.group()

    remainder = INLINE_SCREENSHOT_RE.sub(remove_valid, text or '').lower()
    if any(fragment in remainder for fragment in ('screenshot://', 'data:image/', '<img')):
        raise ValueError('截图引用无效，请使用编辑框插入截图')
    return text


def references(value):
    if isinstance(value,bytes):value=value.decode('utf-8',errors='ignore')
    if not isinstance(value,str):value=json.dumps(value,ensure_ascii=False,default=str)
    return {UUID(match) for match in REFERENCE_RE.findall(value)}


def request_references(value):
    text=value.decode('utf-8',errors='ignore') if isinstance(value,bytes) else str(value)
    for _ in range(3):
        text=unquote(text).replace('\\/','/')
        text=re.sub(r'\\u([0-9a-fA-F]{4})',lambda match:chr(int(match[1],16)),text)
    return references(text)


def ready(db):
    inspector=inspect(db.connection())
    return all(inspector.has_table(name) for name in (Image.__tablename__,Blob.__tablename__,Grant.__tablename__))


def require_ready(db):
    if not ready(db):raise HTTPException(503,'统一截图功能尚未完成数据库初始化')


def permitted_ids(db,user_id,ids,tokens=()):
    ids=set(ids)
    if not ids:return set()
    require_ready(db)
    granted=set()
    valid=[]
    for token in tokens:
        try:valid.append(UUID(str(token)))
        except ValueError:continue
    if valid:
        for grant in db.query(Grant).filter(Grant.id.in_(valid),Grant.user_id==user_id,Grant.expires_at>now()):
            granted.update(UUID(uid) for uid in grant.image_ids)
    # 表情库复用字节存储，但不能通过截图授权读取或转换为业务截图。
    authorized = Image.uploaded_by == user_id
    if granted:
        authorized = authorized | Image.id.in_(ids & granted)
    return {uid for uid, in db.query(Image.id).filter(
        Image.id.in_(ids), Image.retention_kind.in_(SCREENSHOT_KINDS), authorized)}


def grant(db,user_id,ids):
    # 只有经过业务接口授权、实际返回的记录才会生成读取授权；写入前会校验引用归属。
    row=Grant(id=uuid4(),user_id=user_id,image_ids=sorted(str(uid) for uid in ids),expires_at=now()+timedelta(minutes=10))
    db.add(row);db.commit();return str(row.id),int(api_time(row.expires_at).timestamp())


def save_image(db,user_id,content,content_type,retention='business', *, commit=True):
    require_ready(db)
    if retention not in {'business','chat'}:raise ValueError('截图保留类型无效')
    if retention == 'chat':
        from chat_image_policy import normalize_chat_image
        data, mime = normalize_chat_image(content, content_type)
    else:
        from mail_inline_image_service import normalize_uploaded_image
        data,mime,*_=normalize_uploaded_image(content,content_type)
    return _save_attachment(db, user_id, data, mime, retention, commit=commit)


def save_invoice_file(db, user_id, content, extension):
    require_ready(db)
    if len(content) > MAX_INVOICE_FILE_BYTES:
        raise ValueError('发票文件最大支持 10 MB')
    if extension == 'pdf':
        if not re.match(rb'%PDF-\d\.\d[\r\n]', content) or not content.rstrip().endswith(b'%%EOF'):
            raise ValueError('文件不是有效的 PDF')
    else:
        try:
            with ZipFile(BytesIO(content)) as archive:
                if not archive.getinfo('OFD.xml').file_size:
                    raise ValueError('文件不是有效的 OFD')
        except (BadZipFile, KeyError) as error:
            raise ValueError('文件不是有效的 OFD') from error
    return _save_attachment(db, user_id, content, f'application/{extension}', 'business')


def store_blob(db, data, mime):
    """按内容去重，引用和事务由调用方管理。"""
    # PDF兼容AI可能与发票PDF字节相同，单独按类型去重，避免错误识别为发票。
    digest=hashlib.sha256((mime.encode()+b'\0' if mime=='application/postscript' else b'')+data).hexdigest()
    dialect=db.get_bind().dialect.name
    if dialect in {'postgresql','sqlite'}:
        if dialect=='postgresql':from sqlalchemy.dialects.postgresql import insert
        else:from sqlalchemy.dialects.sqlite import insert
        db.execute(insert(Blob).values(sha256=digest,content=data,content_type=mime,byte_size=len(data)).on_conflict_do_nothing())
    elif not db.get(Blob,digest):db.add(Blob(sha256=digest,content=data,content_type=mime,byte_size=len(data)))
    return digest


def _save_attachment(db, user_id, data, mime, retention, *, commit=True):
    digest = store_blob(db, data, mime)
    created = now()
    row = Image(id=uuid4(), blob_sha256=digest, uploaded_by=user_id, retention_kind=retention,
                created_at=created, expires_at=created + CHAT_RETENTION if retention == 'chat' else None)
    db.add(row)
    if commit:
        db.commit()
    return {'id':str(row.id),'reference':signed_reference(row.id),'size':len(data),'contentType':mime}


def check_chat_reference(db,user,image_id,message_id,kind=None):
    from models import ChatProjectMessage
    # 复用逐条消息的现有参与权限，不允许通过截图接口绕过会话隔离。
    if kind=='discussion':
        from discussion_chat_models import DiscussionMessage
        try:message=db.get(DiscussionMessage,int(message_id))
        except ValueError:message=None
    else:
        try:message=db.get(ChatProjectMessage,UUID(str(message_id)))
        except ValueError:message=None
    if message is None:raise HTTPException(404,'会话消息不存在')
    if kind=='discussion':project_id=message.room_id
    else:
        kind='annotation' if message.annotation_project_id else 'direct' if message.direct_conversation_id else 'translation'
        project_id=message.annotation_project_id or message.direct_conversation_id or message.project_id
    if kind=='direct':
        import direct_chat_service
        direct_chat_service.require_project(db,project_id,user)
    else:
        from chat_access_service import require_member
        require_member(db,kind,project_id,user)
    if message.recalled_at or image_id not in (valid_references(message.content)|valid_references(getattr(message,'content_json',None))):raise HTTPException(404,'截图不属于该消息')
    image = db.get(Image, image_id)
    if not image or image.retention_kind not in SCREENSHOT_KINDS:
        raise HTTPException(404, '截图不属于该消息')
    if message.created_at and api_time(message.created_at)<=now()-CHAT_RETENTION:raise HTTPException(410,CHAT_EXPIRED_MESSAGE)


def clean_expired_grants(db):
    if ready(db):db.query(Grant).filter(Grant.expires_at<now()).delete(synchronize_session=False);db.commit()


def promote_business_references(db,ids):
    if ids:
        db.query(Image).filter(Image.id.in_(ids),Image.retention_kind=='chat',Image.blob_sha256.isnot(None),(Image.expires_at.is_(None))|(Image.expires_at>now())).update({Image.retention_kind:'business',Image.expires_at:None},synchronize_session=False)


def cleanup(db):
    """只清理过期聊天图片字节与短期授权，不删除消息和业务图片。"""
    if not ready(db):return
    db.query(Image).filter(Image.retention_kind=='chat',Image.expires_at<=now(),Image.blob_sha256.isnot(None)).update({Image.blob_sha256:None},synchronize_session='fetch')
    db.query(Blob).filter(~Blob.sha256.in_(db.query(Image.blob_sha256).filter(Image.blob_sha256.isnot(None)))).delete(synchronize_session=False)
    db.query(Grant).filter(Grant.expires_at<now()).delete(synchronize_session=False)
    db.commit()
