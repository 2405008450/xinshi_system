"""正文附件使用既有受权存储；在二进制内保留文件名，无需变更数据库。"""
import json
import re
from pathlib import PurePosixPath

from chat_file_types import (FILE_TYPES, MEDIA_TYPES, validate_media, BINARY_TYPE,
                             validate_chat_filename, validate_chat_content)

EXTRA_FILE_TYPES = {'.rar': 'application/vnd.rar', '.7z': 'application/x-7z-compressed',
    '.rtf': 'application/rtf', '.md': 'text/markdown', '.json': 'application/json',
    '.xml': 'application/xml', '.ofd': 'application/ofd', '.psd': 'image/vnd.adobe.photoshop',
    '.eps': 'application/postscript'}
ATTACHMENT_TYPES = {**FILE_TYPES, **EXTRA_FILE_TYPES}
ORIGINAL_IMAGE_TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
                        '.gif': 'image/gif', '.webp': 'image/webp'}
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
STORAGE_TYPE = 'application/x-xinshi-attachment'
MAGIC = b'XINSHI-ATTACHMENT-1\n'


def pack_attachment(content, filename, *, image_original=False, chat_attachment=False):
    if chat_attachment:
        validate_chat_filename(filename)
        validate_chat_content(content)
    name = PurePosixPath(str(filename or '').replace('\\', '/')).name
    name = re.sub(r'[\x00-\x1f\x7f]', '', name).strip()
    if image_original and len(name) > 240:
        raise ValueError('合同文件名不能超过 240 个字符')
    name = filename if chat_attachment else name[:240]
    suffix = PurePosixPath(name).suffix.lower()
    if not content or len(content) > MAX_ATTACHMENT_BYTES:
        raise ValueError('附件须为20MB以内、非空的文件')
    mime = ATTACHMENT_TYPES.get(suffix, BINARY_TYPE if chat_attachment else None)
    if image_original and suffix in ORIGINAL_IMAGE_TYPES:
        from chat_image_policy import normalize_chat_image
        mime = ORIGINAL_IMAGE_TYPES[suffix]
        normalize_chat_image(content, mime, keep_original=True)
    if not mime:
        raise ValueError('不支持此附件格式，请选择办公文档、PDF、ZIP等常见文件')
    if suffix in MEDIA_TYPES:
        validate_media(suffix, content)
    metadata = json.dumps({'name': name, 'type': mime}, ensure_ascii=False).encode('utf-8')
    return MAGIC + metadata + b'\n' + content


def unpack_attachment(content):
    if not content.startswith(MAGIC):
        raise ValueError('附件数据无效')
    metadata, body = content[len(MAGIC):].split(b'\n', 1)
    info = json.loads(metadata)
    return body, info['type'], info['name']
