"""合同沿用业务附件的鉴权与长期存储，文件名从受保护的原件头部读取。"""
from pathlib import PurePosixPath
from urllib.parse import quote
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func

import editor_screenshot_service as attachments
from editor_attachment_files import (
    ATTACHMENT_TYPES, ORIGINAL_IMAGE_TYPES, STORAGE_TYPE, pack_attachment, unpack_attachment,
)
from editor_screenshot_models import EditorScreenshot, EditorScreenshotBlob

# 240 字符的 UTF-8 文件名、MIME 及封装标头，避免列表读取整份合同。
HEADER_BYTES = 2048


def _named_reference(reference, filename):
    return reference + '&name=' + quote(filename, safe='')


def save_contract_file(db, user_id, content, filename):
    """保留合同扫描件原图及文件名，控件无需取回全部二进制即可显示列表。"""
    attachments.require_ready(db)
    packed = pack_attachment(content, filename, image_original=True)
    _, _, name = unpack_attachment(packed[:HEADER_BYTES])
    result = attachments._save_attachment(db, user_id, packed, STORAGE_TYPE, 'business')
    result['reference'] = _named_reference(result['reference'], name)
    return result


def validate_contract_files(db, files, *, actor_id=None, existing=()):
    """仅可提交已获授权的附件，或保留当前业务记录原有附件，按上传顺序返回。"""
    if not files:
        return []
    requested = {}
    for value in files:
        plain = value.partition('&name=')[0] if isinstance(value, str) else ''
        verified = attachments.valid_references(plain) if attachments.SIGNED_REFERENCE_RE.fullmatch(plain) else set()
        if not verified:
            raise HTTPException(422, '合同附件引用无效，请重新上传')
        uid, = verified
        requested[uid] = plain.lower()

    actor_id = actor_id or db.info.get('number_actor')
    retained = attachments.valid_references(existing)
    with db.no_autoflush:
        attachments.require_ready(db)
        # 一次只查询每份原件的头部，未提交的客户端文件名不能决定真实文件名或格式。
        stored = db.query(
            EditorScreenshot.id, EditorScreenshot.uploaded_by,
            func.substr(EditorScreenshotBlob.content, 1, HEADER_BYTES),
        ).join(EditorScreenshotBlob, EditorScreenshot.blob_sha256 == EditorScreenshotBlob.sha256).filter(
            EditorScreenshot.id.in_(requested.keys()), EditorScreenshot.retention_kind == 'business',
            EditorScreenshot.expires_at.is_(None), EditorScreenshotBlob.content_type == STORAGE_TYPE,
        ).all()
        if len(stored) != len(requested):
            raise HTTPException(422, '合同文件不存在或不属于长期保存的业务附件，请重新上传')
        other = {uid for uid, owner, _ in stored if uid not in retained and owner != actor_id}
        if other and (actor_id is None or attachments.permitted_ids(
            db, UUID(str(actor_id)), other, db.info.get('editor_screenshot_grants', ())
        ) != other):
            raise HTTPException(403, '无权使用该合同附件，请重新打开原记录')

    for uid, _, header in stored:
        try:
            # PostgreSQL 的 bytea 表达式由 psycopg2 返回 memoryview。
            _, mime, filename = unpack_attachment(bytes(header))
            suffix = PurePosixPath(filename).suffix.lower()
            if mime != (ATTACHMENT_TYPES.get(suffix) or ORIGINAL_IMAGE_TYPES.get(suffix)):
                raise ValueError('unsupported type')
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(422, '合同附件格式无效，请重新上传') from error
        requested[uid] = _named_reference(requested[uid], filename)
    return list(requested.values())
