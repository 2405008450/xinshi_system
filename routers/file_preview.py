"""已授权文件的临时内容预览；不持久化、不调用外部在线预览服务。"""
from io import BytesIO
from pathlib import PurePosixPath
import re
import zipfile
from xml.etree import ElementTree as ET
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from routers.auth import get_current_user

router = APIRouter(prefix='/file-preview', tags=['文件预览'], dependencies=[Depends(get_current_user)])


def document_sections(content, name):
    try:
        archive = zipfile.ZipFile(BytesIO(content))
    except zipfile.BadZipFile:
        raise HTTPException(422, '该格式无法生成文本预览，可下载原文件；旧版Office文件请另存为docx、xlsx或pptx')
    members = archive.namelist()
    if len(members) > 10000:
        raise HTTPException(422, '文件包含的条目过多')
    extension = PurePosixPath(name.lower()).suffix
    if extension == '.zip':
        return [{'title': '压缩包文件目录', 'content': '\n'.join(members[:2000])}]
    paths = ([p for p in members if p == 'word/document.xml'] if extension == '.docx' else
             [p for p in members if re.fullmatch(r'ppt/slides/slide\d+\.xml', p)] if extension == '.pptx' else
             [p for p in members if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', p)] if extension == '.xlsx' else [])
    if not paths:
        raise HTTPException(422, '该格式暂不支持内容预览，请下载原文件')
    def xml(path):
        with archive.open(path) as stream:
            raw = stream.read(2*1024*1024+1)
        if len(raw) > 2*1024*1024 or b'<!DOCTYPE' in raw.upper():
            raise HTTPException(422, '预览内容过大或包含不受支持的XML声明')
        return ET.fromstring(raw)
    strings = []
    if extension == '.xlsx' and 'xl/sharedStrings.xml' in members:
        strings = [''.join(node.itertext()) for node in xml('xl/sharedStrings.xml')]
    result = []
    for index, path in enumerate(sorted(paths, key=lambda p: int(re.search(r'(\d+)\.xml$', p).group(1)) if re.search(r'(\d+)\.xml$', p) else 0)[:50]):
        root = xml(path)
        if extension == '.xlsx':
            lines = []
            for row in root.iter():
                if row.tag.rsplit('}', 1)[-1] != 'row':
                    continue
                values = []
                for cell in row:
                    value = next((node.text or '' for node in cell.iter() if node.tag.rsplit('}', 1)[-1] in ('v', 't')), '')
                    if cell.get('t') == 's' and value.isdigit() and int(value) < len(strings):
                        value = strings[int(value)]
                    values.append(value)
                lines.append('\t'.join(values))
            text = '\n'.join(lines)
        else:
            text = '\n'.join(''.join(node.itertext()) for node in root.iter() if node.tag.rsplit('}', 1)[-1] == 'p')
        result.append({'title': ('正文' if extension == '.docx' else f'第 {index+1} 页 / 工作表'), 'content': text[:500000]})
    return result


@router.post('/document')
async def preview(file: UploadFile = File(...)):
    try:
        content = await file.read(25*1024*1024+1)
        if len(content) > 25*1024*1024:
            raise HTTPException(422, '预览文件最大25MB')
        return {'sections': document_sections(content, file.filename or '')}
    except (ET.ParseError, RuntimeError, zipfile.BadZipFile):
        raise HTTPException(422, '文件内容无法解析，请下载原文件')
    finally:
        await file.close()
