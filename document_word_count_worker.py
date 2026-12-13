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
POLICY = 'file-text-v6-page-counts'
DEFER_OCR_STATUS = '__defer_ocr__'

PAGE_FIELDS = ('words', 'characters_no_spaces', 'cjk_chars_korean_words', 'foreign_words')
STATISTIC_FIELDS = (*PAGE_FIELDS, 'characters_with_spaces')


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


def _page_statistics(page_count, parts, *, characters_with_spaces, include_extra=False):
    """对每个文本片段只统计一次。预置空页，保留原页码和原有额外内容开关。"""
    rows = [dict(page=page, **dict.fromkeys(PAGE_FIELDS, 0)) for page in range(1, page_count + 1)]
    extra_words = 0
    for page, text, is_extra in parts:
        if not text:
            continue
        values = text_statistics(text)
        if is_extra:
            extra_words += values['words']
            if not include_extra:
                continue
        row = rows[page - 1]
        for field in PAGE_FIELDS:
            row[field] += values[field]
    totals = {field: sum(row[field] for row in rows) for field in PAGE_FIELDS}
    return dict(**totals, characters_with_spaces=characters_with_spaces, extra_words=extra_words, page_counts=rows)


def _pdf_statistics(texts, length):
    parts = ((page, text, False) for page, text in enumerate(texts, 1))
    return _page_statistics(len(texts), parts, characters_with_spaces=length)


def count_ocr_file(path, *, include_page_counts=False):
    from document_local_ocr import extract
    result = extract(path, keep_pages=include_page_counts)
    if not result['text'].strip():
        return dict(status='needs_ocr', words=None, message='未识别到文字，请人工核验')
    if include_page_counts:
        statistics = _pdf_statistics(result['page_texts'], len(result['text']))
    else:
        statistics = dict(**text_statistics(result['text']), extra_words=0)
    return dict(
        status='counted',
        **statistics,
        pages=result['pages'],
        hidden_words=0,
        policy=POLICY,
        ocr_used=result['ocr_used'],
        ocr_engine=result['ocr_engine'],
        ocr_pages=result['ocr_pages'],
        review_required=result['review_required'],
        _texts=result.get('page_texts') or result['text'].split('\n\n'),
        ocr_text=result['text'] if result['ocr_used'] else '',
        message='本地 OCR 完成，请核对识别文本' if result['ocr_used'] else '',
    )


def _count_pdf_file(path, allow_ocr=True, *, per_image=False):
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
                if not per_image and len(text.strip()) < 40 and page.get_images():
                    needs_ocr = True
                    break
    else:
        from pypdf import PdfReader
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(''):
            raise ValueError('加密 PDF 无法读取，请先解除密码')
        page_texts = [page.extract_text() or '' for page in reader.pages]
        needs_ocr = any(len(text.strip()) < 40 and page.images for text, page in zip(page_texts, reader.pages))
    if needs_ocr:
        if not allow_ocr:
            return dict(status=DEFER_OCR_STATUS)
        return count_ocr_file(path, include_page_counts=True)
    if not per_image and not any(text.strip() for text in page_texts):
        return dict(status='needs_ocr', message='未提取到文字，请核验空白文档或扫描内容', words=None)
    return dict(
        status='counted',
        **_pdf_statistics(page_texts, sum(map(len, page_texts)) + len(page_texts) - 1),
        _texts=page_texts, pages=len(page_texts),
        hidden_words=0,
        policy=POLICY,
    )


def _count_local_file(path, include_hidden=False, include_extra=False, allow_ocr=True, extraction_mode='full', image_mode='detect', certificate_name=None):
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
                return count_file(target, include_hidden, include_extra, allow_ocr=allow_ocr, extraction_mode=extraction_mode, image_mode=image_mode, certificate_name=certificate_name)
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
            return count_file(target, include_hidden, include_extra, allow_ocr=allow_ocr, extraction_mode=extraction_mode, image_mode=image_mode, certificate_name=certificate_name)
    if suffix in {'.docx', '.xlsx', '.pptx'}:
        with ZipFile(path) as archive:
            if sum(info.file_size for info in archive.infolist()) > 512 * 1024 * 1024:
                raise ValueError('Office 解压内容超过 512 MB 限制')
    if suffix == '.pdf':
        return _count_pdf_file(path, allow_ocr=allow_ocr, per_image=image_mode in ('ocr', 'include'))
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
    image_only_word = suffix == '.docx' and content.image_count and not (main + extra).strip()
    if image_only_word and image_mode != 'off':
        # 图片型 Word 可以直接识别包内图片，无需依赖本机 Office 渲染。
        return dict(status='counted', **text_statistics(''), **page_metadata(path),
                    hidden_words=0, extra_words=0, policy=POLICY, image_only_word=True)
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
                    ('pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
                     if suffix == '.pptx' else 'pdf'),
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
            result = count_ocr_file(pdf, include_page_counts=suffix == '.pptx')
            if suffix == '.pptx' and result['status'] == 'counted' and result['pages'] != content.page_count:
                raise ValueError('演示文稿渲染页数与幻灯片数量不一致，请核验隐藏幻灯片或另存为 PDF 后重试')
            return result
    if not (main + extra).strip():
        return dict(status='needs_ocr', message='未提取到可编辑文字，空白或扫描文件需人工核验', words=None)
    if suffix == '.pptx':
        parts = ((item.page_number, item.text, item.is_extra) for item in items)
        statistics = _page_statistics(
            content.page_count, parts, include_extra=include_extra,
            characters_with_spaces=len(main) + (len(extra) if include_extra else 0),
        )
        texts = [''] * content.page_count
        for item in items:
            if item.page_number and (include_extra or not item.is_extra):
                texts[item.page_number - 1] += item.text
        return dict(status='counted', **statistics, **page_metadata(path), hidden_words=0, policy=POLICY, _texts=texts)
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
        _texts=[main], hidden_words=hidden_words,
        extra_words=extra_statistics['words'],
        policy=POLICY,
    )


def count_file(path, include_hidden=False, include_extra=False, allow_ocr=True, extraction_mode='full', image_mode='detect', certificate_name=None):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in EXTENSIONS:
        raise ValueError('不支持的文件类型')
    def inspect(local):
        result = _count_local_file(local, include_hidden, include_extra, allow_ocr=allow_ocr, extraction_mode=extraction_mode, image_mode=image_mode, certificate_name=certificate_name)
        if (extraction_mode == 'full' and image_mode != 'off' and local.suffix.lower() in {'.pdf', '.docx'}
                and result['status'] == 'counted'):
            from document_embedded_images import inspect_images
            if not inspect_images(local, result, image_mode, allow_ocr, text_statistics):
                return dict(status=DEFER_OCR_STATUS)
        texts = result.pop('_texts', [])
        if (certificate_name and extraction_mode == 'full' and local.suffix.lower() not in LEGACY_OFFICE_EXTENSIONS
                and result['status'] in ('counted', 'needs_ocr')):
            from translation_certificates import classify, word_pages
            pages = result.get('pages')
            if local.suffix.lower() == '.docx' and texts and '公民身份号码' in ''.join(''.join(texts).split()):
                parts = word_pages(local)
                if len(parts) > 1:
                    texts = parts + texts[1:]
            report = result.get('embedded_images') or {}
            uncertain = bool(report.get('error')) or any(item['status'] == 'failed' for item in report.get('items', []))
            result['certificate'] = classify(certificate_name, texts, pages, uncertain=uncertain)
        result['documents'] = (result.get('certificate') or {}).get('documents', 1) if result['status'] == 'counted' else None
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
                    image_mode=request.get('image_mode', 'detect'),
                    certificate_name=request.get('certificate_name'),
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
