"""群聊与私聊共用稳定时间线与文件校验上传。"""
from starlette.concurrency import run_in_threadpool

from search_matching import keyword_ilike
import uuid
import os
from pathlib import Path
from uuid import UUID

from fastapi import Depends, File, HTTPException, Query, UploadFile, Request
from sqlalchemy.orm import Session


from database import get_db
from models import AppUser, ChatProjectMessage, ChatProjectMessageFavorite, ChatProjectAttachment
from routers.auth import get_current_user

def chat_timeline(service, project_id: UUID, before: int | None = None, after: int | None = None,
             around: UUID | None = None, limit: int = Query(30, ge=1, le=100), keyword: str = '',
             sender_user_id: UUID | None = None, favorites_only: bool = False,
             date_from: str | None = None, date_to: str | None = None,
             db: Session = Depends(get_db), user: AppUser = Depends(get_current_user), *, unread_kind=None):
    from datetime import datetime
    from chat_time import api_time
    service.require_project(db, project_id, user)
    query = service.message_query(db, project_id)
    if keyword.strip():
        query = query.filter(ChatProjectMessage.recalled_at.is_(None), keyword_ilike(ChatProjectMessage.content, '%' + keyword.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_') + '%', escape='\\'))
    if sender_user_id:
        query = query.filter(ChatProjectMessage.sender_user_id == sender_user_id)
    if favorites_only:
        query = query.join(ChatProjectMessageFavorite).filter(ChatProjectMessageFavorite.user_id == user.id, ChatProjectMessage.recalled_at.is_(None))
    try:
        if date_from:
            query = query.filter(ChatProjectMessage.created_at >= datetime.fromisoformat(date_from))
        if date_to:
            query = query.filter(ChatProjectMessage.created_at <= datetime.fromisoformat(date_to))
    except ValueError as exc:
        raise HTTPException(400, '日期格式无效') from exc
    boundary = None
    if unread_kind and before is None and after is None and not any((around, keyword, sender_user_id, favorites_only, date_from, date_to)):
        from chat_receipt_read import first_unread_id
        boundary = around = first_unread_id(db, unread_kind, project_id, user.id)
    if around:
        anchor = service.message_query(db, project_id).filter(ChatProjectMessage.id == around).first()
        if not anchor:
            raise HTTPException(404, '引用消息不存在')
        window_limit = limit + 1 if boundary else limit
        older = query.filter(ChatProjectMessage.sequence_no <= anchor.sequence_no).order_by(ChatProjectMessage.sequence_no.desc()).limit(window_limit).all()
        newer = query.filter(ChatProjectMessage.sequence_no > anchor.sequence_no).order_by(ChatProjectMessage.sequence_no).limit(window_limit).all()
        rows = list(reversed(older[:limit])) + newer[:limit]
    else:
        if before is not None:
            query = query.filter(ChatProjectMessage.sequence_no < before)
        if after is not None:
            query = query.filter(ChatProjectMessage.sequence_no > after)
        rows = query.order_by(ChatProjectMessage.sequence_no.asc() if after is not None else ChatProjectMessage.sequence_no.desc()).limit(limit).all()
        if after is None:
            rows.reverse()
    result = {'items': api_time(service.serialize_many(db, rows, user)), 'has_more': len(rows) >= limit}
    if boundary:
        result.update(first_unread_id=str(boundary), has_more=len(older) > limit, has_newer=len(newer) > limit)
    return result


from chat_file_types import (FILE_TYPES, MEDIA_TYPES, MEDIA_MAX_BYTES, FILE_HINT, BINARY_TYPE,
                             validate_media, validate_chat_filename, validate_chat_content)


async def upload_chat_file(service, scope, project_id: UUID, request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    from routers.project_chat import get_chat_upload_dir, IMAGE_SIGNATURES, IMAGE_EXTENSIONS
    await run_in_threadpool(service.require_project, db, project_id, user)
    if os.getenv('CHAT_UPLOADS_PAUSED', 'false').strip().lower() == 'true':
        raise HTTPException(503, '附件上传维护中，请稍后重试')
    validate_chat_filename(file.filename)
    suffix = Path(file.filename).suffix.lower()
    image_types = {v: k for k, v in IMAGE_EXTENSIONS.items()} | {'.jpeg': 'image/jpeg'}
    content_type = image_types.get(suffix) or FILE_TYPES.get(suffix, BINARY_TYPE)
    is_image = content_type in IMAGE_SIGNATURES
    max_bytes = MEDIA_MAX_BYTES if suffix in MEDIA_TYPES else 20 * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if not content or len(content) > max_bytes:
        raise HTTPException(413, '文件不能为空；' + FILE_HINT)
    validate_chat_content(content)
    validate_media(suffix, content)
    if is_image and not IMAGE_SIGNATURES[content_type](content):
        raise HTTPException(415, '图片格式与内容不匹配')
    if suffix == '.pdf' and not content.startswith(b'%PDF-'):
        raise HTTPException(415, 'PDF格式无效')
    if suffix in {'.zip', '.docx', '.xlsx', '.pptx'} and not content.startswith(b'PK'):
        raise HTTPException(415, '文件格式无效')
    if suffix in {'.doc', '.xls', '.ppt'} and not content.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'):
        raise HTTPException(415, 'Office文件格式无效')
    if suffix in {'.txt', '.csv'} and b'\x00' in content[:4096] and not content.startswith((b'\xff\xfe', b'\xfe\xff', b'\x00\x00\xfe\xff')):
        raise HTTPException(415, '文本文件格式无效')
    if is_image:
        import editor_screenshot_service
        if await run_in_threadpool(editor_screenshot_service.ready, db):
            from chat_screenshot_storage import save_attachment
            from chat_time import api_time
            def save_screenshot():
                row=save_attachment(db,user,content,file.filename,scope=scope,project_id=project_id)
                return {'id':row.id,'original_name':row.original_name,'content_type':row.content_type,'file_size':row.file_size,'created_at':api_time(row.created_at)}
            return await run_in_threadpool(save_screenshot)
    if is_image:
        from chat_image_policy import normalize_chat_image
        try:
            content, content_type = await run_in_threadpool(normalize_chat_image, content, content_type)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        suffix = IMAGE_EXTENSIONS[content_type]
        file.filename = str(Path(file.filename or 'image').with_suffix(suffix))
    from chat_attachment_storage import remote_attachment_url, upload_remote_attachment
    remote_url = remote_attachment_url()
    if remote_url:
        # 图片兼容旧云端接口；其他文件通过本次新增的云端文件接口保存。
        if scope == 'discussion':
            target = remote_url.removesuffix('/project-chat/attachments') + f'/chat/discussions/{project_id}/files'
        elif is_image and scope == 'annotation':
            target = remote_url
        elif scope == 'direct':
            target = remote_url.removesuffix('/project-chat/attachments') + f'/chat/direct/{project_id}/files'
        else:
            target = remote_url.removesuffix('/attachments') + f'/{scope}/{project_id}/files'
        result = await upload_remote_attachment(target, content, file.filename, content_type,
            request.headers.get('authorization'), request.headers.get('x-chat-attachment-forwarded'), **({'retention': 'chat'} if is_image else {}))
        def verify_forwarded():
            attachment = db.get(ChatProjectAttachment, result.id, populate_existing=True)
            if attachment is None or attachment.uploaded_by != user.id:
                raise HTTPException(502, '云端附件记录尚未同步，请稍后重试')
            if scope in {'annotation', 'direct'}:
                setattr(attachment, 'direct_conversation_id' if scope == 'direct' else 'annotation_project_id', project_id)
            db.commit()
            return result
        return await run_in_threadpool(verify_forwarded)
    def persist():
        storage_suffix = '.bin' if content_type == BINARY_TYPE else suffix
        name = (f'discussion_{project_id.hex}_' if scope == 'discussion' else '') + uuid.uuid4().hex + storage_suffix
        destination = get_chat_upload_dir() / name
        destination.write_bytes(content)
        binding = {('direct_conversation_id' if scope == 'direct' else 'annotation_project_id'): project_id} if scope in {'direct', 'annotation'} else {}
        attachment = ChatProjectAttachment(uploaded_by=user.id, **binding, original_name=Path(file.filename).name[:255],
            storage_name=name, content_type=content_type, file_size=len(content))
        db.add(attachment)
        try:
            db.commit()
            db.refresh(attachment)
        except Exception:
            db.rollback()
            destination.unlink(missing_ok=True)
            raise
        from chat_time import api_time
        return {'id': attachment.id, 'original_name': attachment.original_name, 'content_type': content_type,
                'file_size': len(content), 'created_at': api_time(attachment.created_at)}
    return await run_in_threadpool(persist)
