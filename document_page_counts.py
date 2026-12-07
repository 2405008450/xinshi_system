"""只读取容器页数元数据，不提取正文，不加载 OCR。"""
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile


def page_metadata(path):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == '.pdf':
        try:
            import pymupdf
            with pymupdf.open(path) as doc:
                return dict(pages=len(doc), page_unit='pages', page_note='PDF 页数')
        except ImportError:
            from pypdf import PdfReader
            return dict(pages=len(PdfReader(path).pages), page_unit='pages', page_note='PDF 页数')
    if suffix in {'.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp'}:
        from PIL import Image
        with Image.open(path) as image:
            return dict(pages=getattr(image, 'n_frames', 1), page_unit='image_frames', page_note='图片帧数／TIFF 页数')
    if suffix in {'.docx', '.xlsx', '.pptx'}:
        with ZipFile(path) as package:
            if suffix == '.xlsx':
                root = ET.fromstring(package.read('xl/workbook.xml'))
                sheets = root.findall('.//{*}sheet')
                return dict(pages=sum(sheet.get('state', 'visible') == 'visible' for sheet in sheets),
                            page_unit='worksheets', page_note='Excel 返回可见工作表数量，非打印页数（不含隐藏工作表）')
            if suffix == '.pptx':
                root = ET.fromstring(package.read('ppt/presentation.xml'))
                return dict(pages=len(root.findall('./{*}sldIdLst/{*}sldId')),
                            page_unit='slides', page_note='演示文稿返回幻灯片数量')
            pages = None
            if 'docProps/app.xml' in package.namelist():
                root = ET.fromstring(package.read('docProps/app.xml'))
                value = root.findtext('./{*}Pages')
                if value and value.isdigit() and int(value) > 0:
                    pages = int(value)
            return dict(pages=pages, page_unit='pages',
                        page_note='Word 页数读取文档属性，未重新排版；无法读取时留空，请人工核验')
    return dict(pages=None, page_unit='unknown', page_note='此格式无可直接读取的固定页数，请人工补填')
