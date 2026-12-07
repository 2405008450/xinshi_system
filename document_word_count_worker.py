"""单文件隔离统计进程，防止损坏的 Office 文件阻塞服务。

支持两种运行方式：
1. 单次 CLI 模式：python document_word_count_worker.py <path> <hidden> <extra>
2. 常驻服务模式：python document_word_count_worker.py --serve
   通过 stdin/stdout JSONL 复用 Python 解释器、解析库与本地 OCR 模型。
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile
from file_word_counter import count_text
from file_word_extractors import _extract_docx_content, _extract_xlsx_content, _extract_pptx_content, _extract_txt_content

from document_local_ocr import IMAGE_EXTENSIONS
from wps_document_conversion import TARGETS, copy_compatible_package, convert_with_wps
from document_page_counts import page_metadata

EXTENSIONS = IMAGE_EXTENSIONS | {'.docx', '.xlsx', '.pptx', '.pdf', '.txt'} | TARGETS.keys()
LEGACY_OFFICE_EXTENSIONS = set(TARGETS)
POLICY = 'file-text-v5-pages-wps'
DEFER_OCR_STATUS = '__defer_ocr__'

STATISTIC_FIELDS = ('words', 'characters_no_spaces', 'cjk_chars_korean_words', 'foreign_words', 'characters_with_spaces')


def find_libreoffice():
    executable = os.getenv('LIBREOFFICE_PATH') or shutil.which('soffice') or shutil.which('libreoffice')
    if not executable:
        for candidate in (
            Path('C:/Program Files/LibreOffice/program/soffice.com'),
            Path('C:/Program Files/LibreOffice/program/soffice.exe'),
        ):
            if candidate.is_file():
                return str(candidate)
    return executable


def text_statistics(text):
    """沿用原工具的中日韩候选口径；外文包含非中日韩各文字体系的词数。"""
    metrics = count_text(text, include_candidate_chars=False)
    return dict(
        words=metrics.word_count,
        characters_no_spaces=metrics.non_space_chars,
        characters_with_spaces=metrics.raw_chars,
        cjk_chars_korean_words=metrics.han_count + metrics.kana_count + metrics.hangul_count + metrics.cjk_punct_count,
        foreign_words=sum(
            getattr(metrics, key)
            for key in (
                'latin_word_count',
                'mixed_latin_number_count',
                'cyrillic_word_count',
                'arabic_word_count',
                'greek_word_count',
                'hebrew_word_count',
                'thai_word_count',
            )
        ),
    )


def count_ocr_file(path):
    from document_local_ocr import extract
    result = extract(path)
    if not result['text'].strip():
        return dict(status='needs_ocr', words=None, message='未识别到文字，请人工核验')
    return dict(
        status='counted',
        **text_statistics(result['text']),
        pages=result['pages'],
        hidden_words=0,
        extra_words=0,
        policy=POLICY,
        ocr_used=result['ocr_used'],
        ocr_engine=result['ocr_engine'],
        ocr_pages=result['ocr_pages'],
        review_required=result['review_required'],
        ocr_text=result['text'] if result['ocr_used'] else '',
        message='本地 OCR 完成，请核对识别文本' if result['ocr_used'] else '',
    )


def _count_pdf_file(path, allow_ocr=True):
    try:
        import pymupdf
    except ImportError:
        pymupdf = None

    if pymupdf is not None:
        with pymupdf.open(path) as document:
            if document.needs_pass and not document.authenticate(''):
                raise ValueError('加密 PDF 无法读取，请先解除密码')
            page_texts = []
            needs_ocr = False
            for page in document:
                text = page.get_text() or ''
                page_texts.append(text)
                if len(text.strip()) < 40 and page.get_images():
                    needs_ocr = True
                    break
            page_count = len(document)
        if needs_ocr:
            if not allow_ocr:
                return dict(status=DEFER_OCR_STATUS)
            return count_ocr_file(path)
        text = '\n'.join(page_texts)
        if not text.strip():
            return dict(status='needs_ocr', message='未提取到文字，请核验空白文档或扫描内容', words=None)
        return dict(
            status='counted',
            **text_statistics(text),
            pages=page_count,
            hidden_words=0,
            extra_words=0,
            policy=POLICY,
        )

    from pypdf import PdfReader
    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(''):
        raise ValueError('加密 PDF 无法读取，请先解除密码')
    page_texts = [page.extract_text() or '' for page in reader.pages]
    if any(len(text.strip()) < 40 and page.images for text, page in zip(page_texts, reader.pages)):
        if not allow_ocr:
            return dict(status=DEFER_OCR_STATUS)
        return count_ocr_file(path)
    text = '\n'.join(page_texts)
    if not text.strip():
        return dict(status='needs_ocr', message='未提取到文字，请核验空白文档或扫描内容', words=None)
    return dict(
        status='counted',
        **text_statistics(text),
        pages=len(reader.pages),
        hidden_words=0,
        extra_words=0,
        policy=POLICY,
    )


def _count_local_file(path, include_hidden=False, include_extra=False, allow_ocr=True, extraction_mode='full'):
    suffix = path.suffix.lower()
    if suffix not in EXTENSIONS:
        raise ValueError('不支持的文件类型')
    if extraction_mode not in {'full', 'pages_only'}:
        raise ValueError('无效的提取模式')
    if extraction_mode == 'pages_only' and suffix not in LEGACY_OFFICE_EXTENSIONS:
        metadata = page_metadata(path)
        return dict(status='counted', words=None, policy=POLICY, extraction_mode=extraction_mode,
                    ocr_used=False, message=metadata['page_note'], **metadata)
    if suffix in IMAGE_EXTENSIONS:
        if not allow_ocr:
            return dict(status=DEFER_OCR_STATUS)
        return count_ocr_file(path)
    if suffix in LEGACY_OFFICE_EXTENSIONS:
        executable = find_libreoffice()
        with tempfile.TemporaryDirectory(prefix='xinshi-count-convert-') as temporary:
            directory = Path(temporary)
            target_suffix = TARGETS[suffix]
            target = directory / (path.stem + target_suffix)
            if copy_compatible_package(path, target) or (not executable and convert_with_wps(path, target)):
                return count_file(target, include_hidden, include_extra, allow_ocr=allow_ocr, extraction_mode=extraction_mode)
            if not executable:
                raise ValueError('WPS／旧版 Office 文件需要 LibreOffice 或可用的 Windows WPS 转换组件；请安装 LibreOffice，或另存为 DOCX/XLSX/PPTX 后重试')
            conversion = subprocess.run(
                [
                    executable,
                    '-env:UserInstallation=' + (directory / 'profile').as_uri(),
                    '--headless',
                    '--convert-to',
                    target_suffix[1:],
                    '--outdir',
                    str(directory),
                    str(path),
                ],
                capture_output=True,
                timeout=60,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            if conversion.returncode or not target.exists():
                raise ValueError('旧格式转换失败，请检查文件是否损坏或被加密')
            return count_file(target, include_hidden, include_extra, allow_ocr=allow_ocr, extraction_mode=extraction_mode)
    if suffix in {'.docx', '.xlsx', '.pptx'}:
        with ZipFile(path) as archive:
            if sum(info.file_size for info in archive.infolist()) > 512 * 1024 * 1024:
                raise ValueError('Office 解压内容超过 512 MB 限制')
    if suffix == '.pdf':
        return _count_pdf_file(path, allow_ocr=allow_ocr)
    extractor = {
        '.docx': _extract_docx_content,
        '.xlsx': _extract_xlsx_content,
        '.pptx': _extract_pptx_content,
        '.txt': _extract_txt_content,
    }[suffix]
    content = extractor(path)
    items = [item for item in content.items if include_hidden or not item.is_hidden]
    main = '\n'.join(item.text for item in items if not item.is_extra)
    extra = '\n'.join(item.text for item in items if item.is_extra)
    hidden = '\n'.join(item.text for item in content.items if item.is_hidden and not item.is_extra)
    if not (main + extra).strip() and content.image_count and suffix in {'.docx', '.pptx'}:
        if not allow_ocr:
            return dict(status=DEFER_OCR_STATUS)
        executable = find_libreoffice()
        if not executable:
            raise ValueError('扫描 Office 文件需要本机 LibreOffice 渲染后 OCR，请配置 LIBREOFFICE_PATH')
        with tempfile.TemporaryDirectory(prefix='xinshi-scan-office-') as temporary:
            directory = Path(temporary)
            subprocess.run(
                [
                    executable,
                    '-env:UserInstallation=' + (directory / 'profile').as_uri(),
                    '--headless',
                    '--convert-to',
                    'pdf',
                    '--outdir',
                    str(directory),
                    str(path),
                ],
                capture_output=True,
                check=True,
                timeout=60,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            pdf = directory / (path.stem + '.pdf')
            if not pdf.is_file():
                raise ValueError('扫描 Office 渲染 PDF 失败')
            return count_ocr_file(pdf)
    if not (main + extra).strip():
        return dict(status='needs_ocr', message='未提取到可编辑文字，空白或扫描文件需人工核验', words=None)
    statistics = text_statistics(main)
    main_words = content.portable_word_count if (suffix == '.docx' and content.portable_word_count is not None) else statistics['words']
    extra_statistics = text_statistics(extra) if extra else {field: 0 for field in STATISTIC_FIELDS}
    if include_extra:
        statistics = {key: statistics[key] + extra_statistics[key] for key in STATISTIC_FIELDS}
    statistics['words'] = main_words + (extra_statistics['words'] if include_extra else 0)
    hidden_words = count_text(hidden, include_candidate_chars=False).word_count if hidden else 0
    return dict(
        status='counted',
        **statistics,
        **page_metadata(path),
        hidden_words=hidden_words,
        extra_words=extra_statistics['words'],
        policy=POLICY,
    )


def count_file(path, include_hidden=False, include_extra=False, allow_ocr=True, extraction_mode='full'):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in EXTENSIONS:
        raise ValueError('不支持的文件类型')
    def inspect(local):
        result = _count_local_file(local, include_hidden, include_extra, allow_ocr=allow_ocr, extraction_mode=extraction_mode)
        suffix = local.suffix.lower()
        if suffix not in LEGACY_OFFICE_EXTENSIONS and 'page_note' not in result:
            if suffix == '.pdf' and result.get('pages') is not None:
                metadata = dict(pages=result['pages'], page_unit='pages', page_note='PDF 页数')
            elif suffix in IMAGE_EXTENSIONS and result.get('pages') is not None:
                metadata = dict(pages=result['pages'], page_unit='image_frames', page_note='图片帧数／TIFF 页数')
            else:
                metadata = page_metadata(local)
            if result.get('pages') is None:
                result['pages'] = metadata['pages']
            result.setdefault('page_unit', metadata['page_unit'])
            result.setdefault('page_note', metadata['page_note'])
        return result
    # UNC 共享文件先单次顺序拷贝到本地临时目录，避免 ZipFile/openpyxl/pymupdf 在 SMB 上反复随机 seek。
    if str(path).startswith('\\\\') and suffix != '.txt':
        with tempfile.TemporaryDirectory(prefix='xinshi-unc-stage-') as temporary:
            staged = Path(temporary) / ('source' + suffix)
            shutil.copyfile(path, staged)
            return inspect(staged)
    return inspect(path)


def _serve_forever():
    """常驻 JSONL 服务：把原始 stdout 保留为协议通道，将 C/Python 层 stdout 重定向到 stderr 防止日志污染。"""
    protocol_fd = os.dup(1)
    os.dup2(2, 1)
    protocol_out = os.fdopen(protocol_fd, 'w', encoding='utf-8', buffering=1)
    sys.stdout = sys.stderr
    try:
        for line in sys.stdin:
            payload = line.strip()
            if not payload:
                continue
            try:
                request = json.loads(payload)
                result = count_file(
                    request['path'],
                    bool(request.get('include_hidden', False)),
                    bool(request.get('include_extra', False)),
                    allow_ocr=bool(request.get('allow_ocr', True)),
                    extraction_mode=request.get('extraction_mode', 'full'),
                )
            except Exception as exc:
                result = dict(status='failed', message=str(exc), words=None)
            protocol_out.write(json.dumps(result, ensure_ascii=False) + '\n')
            protocol_out.flush()
    finally:
        protocol_out.close()


if __name__ == '__main__':
    if len(sys.argv) >= 2 and sys.argv[1] == '--serve':
        _serve_forever()
    else:
        try:
            result = count_file(sys.argv[1], sys.argv[2] == '1', sys.argv[3] == '1')
        except Exception as exc:
            result = dict(status='failed', message=str(exc), words=None)
        print(json.dumps(result, ensure_ascii=False))
