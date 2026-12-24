
from starlette.concurrency import run_in_threadpool
import os
import uuid
from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from crud import get_translation_project, get_user_roles_with_role_names
from database import get_db
from annotation_models import AnnotationProject
from models import AppUser, ChatProjectAttachment, ChatProjectMessage
from chat_attachment_storage import remote_attachment_url, upload_remote_attachment, read_remote_attachment, read_attachment_url
from chat_history_search import ChatHistoryError, search_chat_history
from project_chat_crud import (
    acknowledge_chat_message,
    create_annotation_project_chat_message,
    create_project_chat_message,
    favorite_chat_message,
    get_chat_message_favorite_times,
    get_project_chat_settings,
    list_annotation_project_chat_messages,
    list_project_chat_messages,
    list_project_chat_messages_around,
    list_project_chat_messages_before,
    set_project_chat_settings,
    unacknowledge_chat_message,
    unfavorite_chat_message,
)
from routers.auth import get_current_user, require_module_access
from schemas import (
    AnnotationProjectChatMessageCreate,
    ProjectChatAcknowledgementItemResponse,
    ProjectChatAcknowledgementResponse,
    ProjectChatMessageCreate,
    ProjectChatMessageEditRequest,
    ProjectChatFavoriteResponse,
    ProjectChatMessageQueryResponse,
    ProjectChatMentionResponse,
    ProjectChatMessageResponse,
    ProjectChatAttachmentResponse,
    ProjectChatSettingsResponse,
    ProjectChatSettingsUpdateRequest,
)

def require_chat_access(request: Request, db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    from permission_service import user_has_permission
    from chat_access_service import require_member
    annotation = '/project-chat/annotation/' in request.url.path
    project_id = request.path_params.get('project_id')
    if project_id:
        kind = 'annotation' if annotation else 'translation'
        creating = annotation and request.url.path.endswith('/start')
        if kind == 'translation' and request.method == 'POST' and request.url.path.endswith('/settings'):
            creating = get_project_chat_settings(db, UUID(str(project_id))) is None
        if not creating:
            require_member(db, kind, UUID(str(project_id)), user)
    message_id = request.path_params.get('message_id')
    if message_id:
        try:
            message = db.get(ChatProjectMessage, UUID(str(message_id)))
            from chat_schema import phase_one_ready
            if message and phase_one_ready(db) and message.direct_conversation_id:
                from direct_chat_service import require_project
                require_project(db, message.direct_conversation_id, user)
                return
            annotation = bool(message and message.annotation_project_id)
            if message and (message.annotation_project_id or message.project_id):
                require_member(db, 'annotation' if annotation else 'translation', message.annotation_project_id or message.project_id, user)
        except ValueError:
            pass
    annotation_upload = request.url.path.rstrip('/').endswith('/project-chat/attachments')
    if annotation:
        from annotation_chat_service import can_view
        if can_view(db, user):
            return
    permission = 'projects:read' if annotation or annotation_upload or request.method in {'GET', 'HEAD', 'OPTIONS'} else 'workflow:operate'
    if not user_has_permission(db, user.id, permission):
        raise HTTPException(403, '没有项目沟通权限')


router = APIRouter(prefix='/project-chat', tags=['project_chat'], dependencies=[Depends(require_chat_access)])
from routers.annotation_chat import router as annotation_group_router
router.include_router(annotation_group_router)


MANAGE_ROLES = {'admin', '超级管理员', '项目经理'}
MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_SIGNATURES = {
    'image/jpeg': lambda value: value.startswith(b'\xff\xd8\xff'),
    'image/png': lambda value: value.startswith(b'\x89PNG\r\n\x1a\n'),
    'image/gif': lambda value: value.startswith((b'GIF87a', b'GIF89a')),
    'image/webp': lambda value: len(value) >= 12 and value[:4] == b'RIFF' and value[8:12] == b'WEBP',
}
IMAGE_EXTENSIONS = {
    'image/jpeg': '.jpg',
    'image/png': '.png',
    'image/gif': '.gif',
    'image/webp': '.webp',
}


def get_chat_upload_dir() -> Path:
    path = Path(os.getenv('CHAT_UPLOAD_DIR', 'data/chat_uploads')).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path



def _serialize_settings(project_id: UUID, settings, can_manage: bool) -> ProjectChatSettingsResponse:
    return ProjectChatSettingsResponse(
        project_id=project_id,
        enabled=bool(settings.enabled) if settings else False,
        enabled_by=settings.enabled_by if settings else None,
        enabled_at=settings.enabled_at if settings else None,
        updated_at=settings.updated_at if settings else None,
        can_manage=can_manage,
    )



def _serialize_message(
    message,
    project_type: str = 'translation',
    favorited_at: datetime | None = None,
    current_user_id: UUID | None = None,
) -> ProjectChatMessageResponse:
    from chat_time import api_time
    from annotation_chat_service import can_recall, can_edit
    from chat_topic_service import message_metadata
    mention_rows = sorted(
        getattr(message, 'mentions', None) or [],
        key=lambda item: (item.created_at is None, item.created_at or datetime.min, str(item.id)),
    )
    mentions = [
        ProjectChatMentionResponse(
            mentioned_user_id=mention.mentioned_user_id,
            mentioned_user_name=mention.mentioned_user_name,
        )
        for mention in mention_rows
    ]
    mention = mention_rows[0] if mention_rows else None
    attachment_links = getattr(message, 'attachment_links', None) or []
    acknowledgement_rows = sorted(
        getattr(message, 'acknowledgements', None) or [],
        key=lambda item: (item.created_at is None, item.created_at or datetime.min, str(item.id)),
    )
    acknowledgements = [
        ProjectChatAcknowledgementItemResponse(
            user_id=acknowledgement.user_id,
            user_name=acknowledgement.user_name,
            acknowledged_at=api_time(acknowledgement.created_at),
        )
        for acknowledgement in acknowledgement_rows
    ]
    attachments = [
        ProjectChatAttachmentResponse(
            id=link.attachment.id,
            original_name=link.attachment.original_name,
            content_type=link.attachment.content_type,
            file_size=link.attachment.file_size,
            created_at=api_time(link.attachment.created_at),
        )
        for link in attachment_links
        if link.attachment
    ]
    reply_data = None
    if project_type == 'translation' and message.reply_to_message_id and not message.recalled_at:
        from sqlalchemy.orm import object_session
        session = object_session(message)
        parent = session.get(ChatProjectMessage, message.reply_to_message_id) if session else None
        if parent and parent.project_id == message.project_id:
            reply_data = dict(id=str(parent.id), sender_name=parent.sender_name,
                content='消息已撤回' if parent.recalled_at else parent.content[:200] or '[附件]')
    return ProjectChatMessageResponse(
        reply=reply_data,
        **message_metadata(message, current_user_id),
        sequence_no=message.sequence_no,
        id=message.id,
        project_id=(message.direct_conversation_id if project_type == 'direct' else message.annotation_project_id if project_type == 'annotation' else message.project_id),
        project_type=project_type,
        sender_user_id=message.sender_user_id,
        sender_name=message.sender_name,
        content=(message.recall_label or '消息已撤回') if getattr(message, 'recalled_at', None) else message.content,
        content_json=None if getattr(message, 'recalled_at', None) else message.content_json,
        message_type=message.message_type,
        metadata=message.event_data or {},
        recalled_at=api_time(message.recalled_at),
        recall_label=message.recall_label,
        can_recall=can_recall(message,current_user_id),
        edited_at=None if getattr(message, 'recalled_at', None) else api_time(getattr(message, 'edited_at', None)),
        can_edit=can_edit(message, current_user_id),
        created_at=api_time(message.created_at),
        updated_at=api_time(message.updated_at),
        mentioned_user_id=mention.mentioned_user_id if mention else None,
        mentioned_user_name=mention.mentioned_user_name if mention else None,
        mentions=mentions,
        is_favorited=favorited_at is not None,
        favorited_at=api_time(favorited_at),
        acknowledgements=acknowledgements,
        acknowledgement_count=len(acknowledgements),
        is_acknowledged=any(item.user_id == current_user_id for item in acknowledgement_rows),
        attachments=[] if getattr(message, 'recalled_at', None) else attachments,
    )


def _serialize_acknowledgement_response(
    message_id: UUID,
    rows,
    current_user_id: UUID,
) -> ProjectChatAcknowledgementResponse:
    from chat_time import api_time
    acknowledgements = [
        ProjectChatAcknowledgementItemResponse(
            user_id=item.user_id,
            user_name=item.user_name,
            acknowledged_at=api_time(item.created_at),
        )
        for item in rows
    ]
    return ProjectChatAcknowledgementResponse(
        message_id=message_id,
        is_acknowledged=any(item.user_id == current_user_id for item in rows),
        acknowledgement_count=len(acknowledgements),
        acknowledgements=acknowledgements,
    )



def _require_project(db: Session, project_id: UUID):
    project = get_translation_project(db, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='项目不存在')
    return project


def _require_annotation_project(db: Session, project_id: UUID):
    project = db.get(AnnotationProject, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='标注项目不存在')
    return project



def _can_manage_chat(db: Session, user_id: UUID) -> bool:
    roles = set(get_user_roles_with_role_names(db, user_id))
    return not MANAGE_ROLES.isdisjoint(roles)


def _require_visible_message(db: Session, message_id: UUID) -> ChatProjectMessage:
    """按消息列表的可见性规则校验，避免通过消息 ID 越权收藏。"""
    message = db.query(ChatProjectMessage).filter(ChatProjectMessage.id == message_id).with_for_update().populate_existing().first()
    if message is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='消息不存在')
    if getattr(message, 'recalled_at', None):
        raise HTTPException(409, '消息已撤回')

    if message.annotation_project_id is not None:
        _require_annotation_project(db, message.annotation_project_id)
        return message

    from chat_schema import phase_one_ready
    if phase_one_ready(db) and message.direct_conversation_id is not None:
        # 成员校验由路由依赖 require_chat_access 在进入端点前完成。
        return message

    if message.project_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='消息不存在')
    _require_project(db, message.project_id)
    settings = get_project_chat_settings(db, message.project_id)
    if message.message_type == 'user' and not bool(settings and settings.enabled):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='消息不存在')
    return message


@router.get('/annotation/{project_id}/messages', response_model=ProjectChatMessageQueryResponse)
def list_annotation_messages_endpoint(
    project_id: UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    keyword: str | None = None,
    sender_user_id: UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    favorites_only: bool = False,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    _require_annotation_project(db, project_id)
    items, total = list_annotation_project_chat_messages(
        db,
        annotation_project_id=project_id,
        skip=skip,
        limit=limit,
        keyword=keyword,
        sender_user_id=sender_user_id,
        date_from=date_from,
        date_to=date_to,
        current_user_id=current_user.id,
        favorites_only=favorites_only,
    )
    favorite_times = get_chat_message_favorite_times(db, [item.id for item in items], current_user.id)
    return ProjectChatMessageQueryResponse(
        items=[
            _serialize_message(item, 'annotation', favorite_times.get(item.id), current_user.id)
            for item in items
        ],
        total=total,
        enabled=True,
        can_manage=False,
    )


@router.post('/{project_id}/messages/{message_id}/recall', response_model=ProjectChatMessageResponse)
def recall_translation_message(project_id: UUID, message_id: UUID, db: Session = Depends(get_db), current_user: AppUser = Depends(get_current_user)):
    from chat_access_service import require_member
    from annotation_chat_service import can_recall, chat_now
    require_member(db,'translation',project_id,current_user)
    _require_project(db,project_id)
    row=db.query(ChatProjectMessage).filter_by(id=message_id,project_id=project_id).with_for_update().first()
    if row is None: raise HTTPException(404,'消息不存在')
    if row.sender_user_id != current_user.id: raise HTTPException(403,'不能撤回他人的消息')
    if not row.recalled_at:
        if not can_recall(row,current_user.id): raise HTTPException(403,'只能撤回本人一小时内发送的消息')
        row.recalled_at=chat_now();row.recalled_by=current_user.id
        row.recall_label=f'{row.sender_name}撤回了一条消息';row.content='';row.content_json=None;row.updated_at=chat_now()
        db.commit()
        from notification_ws import broadcast_to_users
        from chat_access_service import member_ids
        recipients = member_ids(db, 'translation', project_id)
        broadcast_to_users(recipients, {'type': 'chat_sessions_changed'})
        broadcast_to_users(recipients, {
            'type': 'chat_remote_message_changed', 'projectType': 'translation',
            'projectId': str(project_id), 'messageId': str(row.id), 'kind': 'recall',
        })
    return _serialize_message(row,'translation',None,current_user.id)


@router.patch('/{project_id}/messages/{message_id}', response_model=ProjectChatMessageResponse)
def edit_translation_message(
    project_id: UUID,
    message_id: UUID,
    payload: ProjectChatMessageEditRequest,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    from chat_access_service import require_member, member_ids
    from annotation_chat_service import can_edit, chat_now
    from project_chat_crud import normalize_rich_text_json, rich_text_to_plain
    from chat_time import api_time
    from notification_ws import broadcast_to_users

    require_member(db, 'translation', project_id, current_user)
    _require_project(db, project_id)
    row = db.query(ChatProjectMessage).filter_by(id=message_id, project_id=project_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, '消息不存在')
    if row.sender_user_id != current_user.id:
        raise HTTPException(403, '不能编辑他人的消息')
    if row.recalled_at:
        raise HTTPException(409, '已撤回的消息不能编辑')
    if not can_edit(row, current_user.id):
        raise HTTPException(403, '只能编辑本人一小时内发送的普通消息')

    if payload.content_json is not None:
        next_json = normalize_rich_text_json(payload.content_json, chat_images=True)
        next_content = (rich_text_to_plain(next_json) if next_json else (payload.content or '')).strip()
    else:
        next_json = None
        next_content = (payload.content or '').strip()

    if not next_content and not row.attachment_links:
        raise HTTPException(422, '消息内容不能为空')

    if next_content != row.content or next_json != row.content_json:
        stamp = chat_now()
        row.content = next_content
        row.content_json = next_json
        row.edited_at = stamp
        row.updated_at = stamp
        db.commit()
        recipients = member_ids(db, 'translation', project_id)
        broadcast_to_users(recipients, {
            'type': 'chat_message_edited',
            'projectId': str(project_id),
            'projectType': 'translation',
            'messageId': str(row.id),
            'content': row.content,
            'contentJson': row.content_json,
            'editedAt': api_time(row.edited_at).isoformat() if row.edited_at else None,
            'updatedAt': api_time(row.updated_at).isoformat() if row.updated_at else None,
        })
        broadcast_to_users(recipients, {'type': 'chat_sessions_changed'})
    favorites = get_chat_message_favorite_times(db, [row.id], current_user.id)
    return _serialize_message(row, 'translation', favorites.get(row.id), current_user.id)


@router.post('/annotation/{project_id}/messages', response_model=ProjectChatMessageResponse, status_code=status.HTTP_201_CREATED)
def create_annotation_message_endpoint(
    project_id: UUID,
    payload: AnnotationProjectChatMessageCreate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    from annotation_chat_service import send_message, serialize_many
    return serialize_many(db, [send_message(db, project_id, current_user, payload)], current_user)[0]
@router.put('/messages/{message_id}/favorite', response_model=ProjectChatFavoriteResponse)
def favorite_message_endpoint(
    message_id: UUID,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    _require_visible_message(db, message_id)
    favorite = favorite_chat_message(db, message_id, current_user.id)
    return ProjectChatFavoriteResponse(
        message_id=message_id,
        is_favorited=True,
        favorited_at=favorite.created_at,
    )


@router.delete('/messages/{message_id}/favorite', response_model=ProjectChatFavoriteResponse)
def unfavorite_message_endpoint(
    message_id: UUID,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    _require_visible_message(db, message_id)
    unfavorite_chat_message(db, message_id, current_user.id)
    return ProjectChatFavoriteResponse(message_id=message_id, is_favorited=False)


@router.put('/messages/{message_id}/acknowledgement', response_model=ProjectChatAcknowledgementResponse)
def acknowledge_message_endpoint(
    message_id: UUID,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    message = _require_visible_message(db, message_id)
    try:
        _, rows = acknowledge_chat_message(db, message, current_user)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _serialize_acknowledgement_response(message_id, rows, current_user.id)


@router.delete('/messages/{message_id}/acknowledgement', response_model=ProjectChatAcknowledgementResponse)
def unacknowledge_message_endpoint(
    message_id: UUID,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    message = _require_visible_message(db, message_id)
    try:
        rows = unacknowledge_chat_message(db, message, current_user)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _serialize_acknowledgement_response(message_id, rows, current_user.id)


@router.post('/translation/{project_id}/files', response_model=ProjectChatAttachmentResponse, status_code=status.HTTP_201_CREATED)
async def upload_translation_file(project_id: UUID, request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    from chat_common_handlers import upload_chat_file
    from chat_access_service import require_member
    class Access:
        @staticmethod
        def require_project(db, project_id, user):
            require_member(db, 'translation', project_id, user)
    return await upload_chat_file(Access, 'translation', project_id, request, file, db, user)


@router.post('/attachments', response_model=ProjectChatAttachmentResponse, status_code=status.HTTP_201_CREATED)
async def upload_attachment_endpoint(
    request: Request,
    file: UploadFile = File(...),
    retention: str = Form('business'),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    if os.getenv('CHAT_UPLOADS_PAUSED', '').lower() in ('1', 'true'):
        raise HTTPException(503, '图片服务维护中，请稍后重试')
    remote_url = remote_attachment_url()
    from chat_file_types import (FILE_TYPES, MEDIA_TYPES, MEDIA_MAX_BYTES, validate_media,
                                 BINARY_TYPE, validate_chat_filename, validate_chat_content)
    suffix = Path(file.filename or '').suffix.lower()
    is_design = suffix in FILE_TYPES
    content_type = (file.content_type or '').lower()
    if retention == 'chat':
        validate_chat_filename(file.filename)
        image_types = {ext: mime for mime, ext in IMAGE_EXTENSIONS.items()}
        image_types['.jpeg'] = 'image/jpeg'
        content_type = image_types.get(suffix, content_type if not suffix else BINARY_TYPE)
        is_design = content_type not in IMAGE_SIGNATURES
    if is_design:
        content_type = FILE_TYPES.get(suffix, BINARY_TYPE)
    validator = IMAGE_SIGNATURES.get(content_type)
    if validator is None and not is_design:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail='支持图片、Word、Excel、PDF、ZIP等常见附件')

    from chat_image_policy import UPLOAD_MAX_BYTES, normalize_chat_image
    upload_limit = MEDIA_MAX_BYTES if suffix in MEDIA_TYPES else 20*1024*1024 if is_design else UPLOAD_MAX_BYTES if retention == 'chat' else MAX_IMAGE_BYTES
    content = await file.read(upload_limit + 1)
    if retention == "chat":
        validate_chat_content(content)
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='附件内容为空' if is_design else '图片内容为空')
    if len(content) > upload_limit:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail='音视频不能超过100MB' if suffix in MEDIA_TYPES else '附件不能超过20MB' if is_design else '单张聊天图片不能超过 20MB' if retention == 'chat' else '单张图片不能超过 10MB')
    if is_design:
        validate_media(suffix, content)
    if not is_design and not validator(content):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='图片格式与文件内容不匹配')

    if retention=='chat' and not is_design:
        import editor_screenshot_service
        if await run_in_threadpool(editor_screenshot_service.ready, db):
            from chat_screenshot_storage import save_attachment
            def save_screenshot():
                attachment=save_attachment(db,current_user,content,file.filename)
                return ProjectChatAttachmentResponse(id=attachment.id,original_name=attachment.original_name,content_type=attachment.content_type,file_size=attachment.file_size,created_at=attachment.created_at)
            return await run_in_threadpool(save_screenshot)

    if retention == 'chat' and not is_design:
        try:
            content, content_type = await run_in_threadpool(normalize_chat_image, content, content_type)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        file.filename = str(Path(file.filename or 'image').with_suffix(IMAGE_EXTENSIONS[content_type]))
    if remote_url:
        return await upload_remote_attachment(
            remote_url, content, file.filename, content_type,
            request.headers.get('authorization'), request.headers.get('x-chat-attachment-forwarded'), retention=retention,
        )

    def persist():
        storage_suffix = '.bin' if content_type == BINARY_TYPE else suffix if is_design else IMAGE_EXTENSIONS[content_type]
        storage_name = f'{uuid.uuid4().hex}{storage_suffix}'
        destination = get_chat_upload_dir() / storage_name
        destination.write_bytes(content)
        attachment = ChatProjectAttachment(
            uploaded_by=current_user.id,
            original_name=(file.filename or 'image')[:255],
            storage_name=storage_name,
            content_type=content_type,
            file_size=len(content),
        )
        db.add(attachment)
        try:
            db.commit()
            db.refresh(attachment)
        except Exception:
            db.rollback()
            destination.unlink(missing_ok=True)
            raise
        return ProjectChatAttachmentResponse(
            id=attachment.id,
            original_name=attachment.original_name,
            content_type=attachment.content_type,
            file_size=attachment.file_size,
            created_at=attachment.created_at,
        )
    return await run_in_threadpool(persist)


@router.get('/attachments/{attachment_id}')
async def read_attachment_endpoint(
    attachment_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    def prepare():
        from annotation_chat_service import authorize_attachment
        attachment = authorize_attachment(db, attachment_id, current_user)
        from chat_screenshot_storage import read_attachment
        stored=read_attachment(db,attachment)
        if stored is not None:return stored
        remote_url = read_attachment_url(lambda: get_chat_upload_dir() / attachment.storage_name)
        if remote_url:
            return ('remote', remote_url)
        path = get_chat_upload_dir() / attachment.storage_name
        if not path.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='图片文件不存在')
        return FileResponse(path, media_type=attachment.content_type, filename=attachment.original_name,
                            headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
    result = await run_in_threadpool(prepare)
    if isinstance(result, tuple) and result[0] == 'remote':
        from chat_attachment_storage import read_remote_attachment
        remote_url = result[1]
        return await read_remote_attachment(
            remote_url, attachment_id,
            request.headers.get('authorization'), request.headers.get('x-chat-attachment-forwarded'), allow_files=True,
        )
    return result


@router.get('/{project_id}/settings', response_model=ProjectChatSettingsResponse)
def get_settings_endpoint(
    project_id: UUID,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    _require_project(db, project_id)
    settings = get_project_chat_settings(db, project_id)
    return _serialize_settings(project_id, settings, _can_manage_chat(db, current_user.id))


@router.post('/{project_id}/settings', response_model=ProjectChatSettingsResponse)
def update_settings_endpoint(
    project_id: UUID,
    payload: ProjectChatSettingsUpdateRequest,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    _require_project(db, project_id)
    if not _can_manage_chat(db, current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='没有权限管理项目沟通')
    settings = set_project_chat_settings(db, project_id, payload.enabled, current_user.id)
    return _serialize_settings(project_id, settings, True)


def _history_bounds(date_from: str | None, date_to: str | None):
    try:
        return (
            datetime.fromisoformat(date_from) if date_from else None,
            datetime.fromisoformat(date_to) if date_to else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='日期格式无效') from exc


@router.get('/{project_id}/history')
def translation_history_endpoint(
    project_id: UUID,
    topic_id: UUID | None = None,
    kind: str = Query('all', pattern='^(all|image|link|file)$'),
    keyword: str | None = None,
    format_filters: str = '',
    sender_user_id: UUID | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    favorites_only: bool = False,
    cursor: str | None = None,
    limit: int = Query(30, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    _require_project(db, project_id)
    settings = get_project_chat_settings(db, project_id)
    parsed_from, parsed_to = _history_bounds(date_from, date_to)
    try:
        return search_chat_history(
            db,
            project_type='translation',
            project_id=project_id,
            user_id=current_user.id,
            kind=kind, format_filters=format_filters,
            keyword=keyword,
            sender_user_id=sender_user_id,
            date_from=parsed_from,
            date_to=parsed_to,
            favorites_only=favorites_only,
            cursor=cursor,
            limit=limit,
            include_user_messages=bool(settings and settings.enabled),
            topic_id=topic_id,
        )
    except ChatHistoryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get('/{project_id}/messages', response_model=ProjectChatMessageQueryResponse)
def list_messages_endpoint(
    project_id: UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    keyword: str | None = None,
    sender_user_id: UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    favorites_only: bool = False,
    around: UUID | None = None,
    before_created_at: datetime | None = None,
    before_id: UUID | None = None,
    open_unread: bool = False,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    _require_project(db, project_id)
    settings = get_project_chat_settings(db, project_id)
    can_manage = _can_manage_chat(db, current_user.id)
    chat_enabled = bool(settings and settings.enabled)
    boundary = None
    if open_unread and chat_enabled and not any((skip, around, before_created_at, before_id, keyword, sender_user_id, date_from, date_to, favorites_only)):
        from chat_receipt_read import first_unread_id
        boundary = around = first_unread_id(db, 'translation', project_id, current_user.id)
    if around is not None or (before_created_at is not None and before_id is not None):
        try:
            if around is not None:
                items, total, has_older, has_newer = list_project_chat_messages_around(
                    db, project_id, around, limit, chat_enabled,
                )
            else:
                items, has_older = list_project_chat_messages_before(
                    db, project_id, before_created_at, before_id, limit, chat_enabled,
                )
                total = len(items)
                has_newer = False
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        favorite_times = get_chat_message_favorite_times(db, [item.id for item in items], current_user.id)
        return ProjectChatMessageQueryResponse(
            items=[
                _serialize_message(item, favorited_at=favorite_times.get(item.id), current_user_id=current_user.id)
                for item in items
            ],
            total=total,
            enabled=chat_enabled,
            can_manage=can_manage,
            anchored=True,
            first_unread_id=boundary,
            has_older=has_older,
            has_newer=has_newer,
        )
    items, total = list_project_chat_messages(
        db,
        project_id=project_id,
        skip=skip,
        limit=limit,
        keyword=keyword,
        sender_user_id=sender_user_id,
        date_from=date_from,
        date_to=date_to,
        include_user_messages=chat_enabled,
        current_user_id=current_user.id,
        favorites_only=favorites_only,
    )
    favorite_times = get_chat_message_favorite_times(db, [item.id for item in items], current_user.id)
    return ProjectChatMessageQueryResponse(
        items=[
            _serialize_message(
                item,
                favorited_at=favorite_times.get(item.id),
                current_user_id=current_user.id,
            )
            for item in items
        ],
        total=total,
        enabled=chat_enabled,
        can_manage=can_manage,
    )


@router.post('/{project_id}/messages', response_model=ProjectChatMessageResponse, status_code=status.HTTP_201_CREATED)
def create_message_endpoint(
    project_id: UUID,
    payload: ProjectChatMessageCreate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    _require_project(db, project_id)
    try:
        message = create_project_chat_message(
            db,
            project_id=project_id,
            sender=current_user,
            content=payload.content,
            content_json=payload.content_json,
            mentioned_user_id=payload.mentioned_user_id,
            mentioned_user_ids=payload.mentioned_user_ids,
            mention_all=payload.mention_all,
            mention_managers=payload.mention_managers,
            mention_departments=payload.mention_departments,
            attachment_ids=payload.attachment_ids,
            topic_id=payload.topic_id,
            client_message_id=payload.client_message_id,
            reply_to_message_id=payload.reply_to_message_id,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _serialize_message(message, current_user_id=current_user.id)
