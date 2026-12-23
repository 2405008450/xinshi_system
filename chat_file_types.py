"""沟通附件格式、限额及音视频容器校验。"""
import re
import unicodedata
from fastapi import HTTPException

FILE_TYPES = {'.ai': 'application/postscript', '.pdf': 'application/pdf', '.txt': 'text/plain', '.csv': 'text/csv', '.zip': 'application/zip',
    '.doc': 'application/msword', '.xls': 'application/vnd.ms-excel', '.ppt': 'application/vnd.ms-powerpoint',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation'}
MEDIA_TYPES = {'.mp4': 'video/mp4', '.mp3': 'audio/mpeg', '.wav': 'audio/wav',
               '.m4a': 'audio/mp4', '.webm': 'video/webm'}
FILE_TYPES.update(MEDIA_TYPES)
FILE_TYPES.update({'.rar': 'application/vnd.rar', '.7z': 'application/x-7z-compressed',
    '.rtf': 'application/rtf', '.md': 'text/markdown', '.json': 'application/json',
    '.xml': 'application/xml', '.ofd': 'application/ofd', '.psd': 'image/vnd.adobe.photoshop', '.eps': 'application/postscript'})
MEDIA_MAX_BYTES = 100 * 1024 * 1024
FILE_HINT = '支持AI设计文件及其他普通附件，不允许程序、脚本、快捷方式等高风险文件。MP4、MP3、WAV、M4A、WebM最多100MB，其他文件最多20MB'
BINARY_TYPE = 'application/octet-stream'
BLOCKED_CHAT_EXTENSIONS = frozenset("""
exe com scr pif dll sys drv cpl ocx msi msp mst msix msixbundle appx appxbundle appinstaller
bat cmd ps1 ps1xml psm1 psd1 vbs vbe js jse wsf wsh wsc hta chm reg inf ins isp sct
lnk url scf website settingcontent-ms library-ms search-ms application gadget msc
sh bash zsh csh ksh fish command run desktop app pkg dmg deb rpm apk aab ipa jar jnlp
py pyw pyc pl rb php phar asp aspx jsp xll xlam docm dotm xlsm pptm ppsm ppam
""".split())


def validate_chat_filename(filename):
    name = unicodedata.normalize('NFKC', filename or '')
    if (not name or len(filename)>255 or len(name)>255 or name != name.rstrip(' .')
            or re.search(r'[/\\:<>"|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]',name)):
        raise HTTPException(415, '附件名称无效，请重命名后再发送')
    if '.' in name and name.rsplit('.',1)[1].lower() in BLOCKED_CHAT_EXTENSIONS:
        raise HTTPException(415, '不能发送程序、脚本、快捷方式或含宏文档等高风险附件')


def validate_chat_content(content):
    # 未知格式仅供下载，额外拦截改名后的常见可执行文件。
    if content.startswith((b'MZ', b'\x7fELF', b'\xfe\xed\xfa\xce', b'\xfe\xed\xfa\xcf',
                           b'\xce\xfa\xed\xfe', b'\xcf\xfa\xed\xfe', b'#!',
                           b'L\x00\x00\x00\x01\x14\x02\x00\x00\x00\x00\x00\xc0\x00\x00\x00\x00\x00\x00F')):
        raise HTTPException(415, '附件包含可执行程序、脚本或快捷方式，不能发送')


def validate_media(suffix, content):
    if suffix not in MEDIA_TYPES:
        return
    valid = False
    if suffix in {'.mp4', '.m4a'}:
        # ISO BMFF 必须有完整 ftyp 盒，不能只靠扩展名或 MIME 判断。
        size = int.from_bytes(content[:4], 'big')
        if len(content) >= 16 and content[4:8] == b'ftyp' and 16 <= size <= min(len(content), 4096) and size % 4 == 0:
            brands = {content[8:12], *(content[i:i+4] for i in range(16, size, 4))}
            allowed = {b'isom', b'iso2', b'iso5', b'iso6', b'mp41', b'mp42', b'avc1', b'M4V ', b'M4A ', b'M4B ', b'dash'}
            valid = bool(brands & allowed) and (suffix != '.m4a' or bool(brands & {b'M4A ', b'M4B ', b'isom', b'mp42'}))
    elif suffix == '.wav':
        valid = len(content) >= 44 and content[:4] == b'RIFF' and content[8:12] == b'WAVE' and b'fmt ' in content[12:4096]
    elif suffix == '.webm':
        valid = content.startswith(b'\x1a\x45\xdf\xa3') and b'\x42\x82\x84webm' in content[:4096]
    elif suffix == '.mp3':
        offset = 0
        if content.startswith(b'ID3') and len(content) >= 10:
            sizes = content[6:10]
            if any(v & 0x80 for v in sizes):
                raise HTTPException(415, 'MP3标签格式无效')
            offset = 10 + sum(v << shift for v, shift in zip(sizes, (21, 14, 7, 0)))
            if content[5] & 0x10:
                offset += 10
        header = content[offset:offset+4]
        valid = len(header) == 4 and header[0] == 255 and header[1] & 0xe0 == 0xe0 and header[1] & 0x18 != 0x08 and header[1] & 0x06 == 0x02 and header[2] >> 4 not in (0, 15) and header[2] & 0x0c != 0x0c
    if not valid:
        raise HTTPException(415, '音视频格式与内容不匹配或文件头无效')
