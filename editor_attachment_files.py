"""正文附件使用既有受权存储；在二进制内保留文件名，无需变更数据库。"""
import json
import re
from pathlib import PurePosixPath

from chat_file_types import FILE_TYPES, MEDIA_TYPES, validate_media

EXTRA_FILE_TYPES = {'.rar': 'application/vnd.rar', '.7z': 'application/x-7z-compressed',
    '.rtf': 'application/rtf', '.md': 'text/markdown', '.json': 'application/json',
    '.xml': 'application/xml', '.ofd': 'application/ofd', '.psd': 'image/vnd.adobe.photoshop',
    '.eps': 'application/postscript'}
ATTACHMENT_TYPES = {**FILE_TYPES, **EXTRA_FILE_TYPES}
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
STORAGE_TYPE = 'application/x-xinshi-attachment'
MAGIC = b'XINSHI-ATTACHMENT-1\n'


def pack_attachment(content, filename):
    name = PurePosixPath(str(filename or '').replace('\\', '/')).name
    name = re.sub(r'[\x00-\x1f\x7f]', '', name).strip()[:240]
    suffix = PurePosixPath(name).suffix.lower()
    if suffix not in ATTACHMENT_TYPES:
        raise ValueError('不支持此附件格式，请选择办公文档、PDF、ZIP等常见文件')
    if not content or len(content) > MAX_ATTACHMENT_BYTES:
        raise ValueError('附件须为20MB以内、非空的文件')
    if suffix in MEDIA_TYPES:
        validate_media(suffix, content)
    metadata = json.dumps({'name': name, 'type': ATTACHMENT_TYPES[suffix]}, ensure_ascii=False).encode('utf-8')
    return MAGIC + metadata + b'\n' + content


def unpack_attachment(content):
    if not content.startswith(MAGIC):
        raise ValueError('附件数据无效')
    metadata, body = content[len(MAGIC):].split(b'\n', 1)
    info = json.loads(metadata)
    return body, info['type'], info['name']
