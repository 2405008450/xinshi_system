"""按文档中的出现位置统计图片。只读取包内资源，不解析外部链接。"""
from io import BytesIO
import posixpath
from zipfile import ZipFile

from lxml import etree

import document_local_ocr as ocr


def _word_images(path, *, numbered=False):
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        for name in sorted(names, key=lambda n: (n != 'word/document.xml', n)):
            if not name.startswith('word/') or not name.endswith('.xml'):
                continue
            folder, part = posixpath.split(name)
            rels = posixpath.join(folder, '_rels', part + '.rels')
            if rels not in names:
                continue
            targets = {
                node.get('Id'): posixpath.normpath(posixpath.join(folder, node.get('Target', ''))).lstrip('/')
                for node in etree.fromstring(archive.read(rels), parser)
                if node.get('Type', '').endswith('/image') and node.get('TargetMode') != 'External'
            }
            if not targets:
                continue
            root = etree.fromstring(archive.read(name), parser)
            if numbered and name == 'word/document.xml':
                from translation_certificates import word_page_nodes
                nodes = ((page, node) for page, node in word_page_nodes(root)
                         if node.tag.endswith(('}blip', '}imagedata')))
            else:
                nodes = ((None, node) for node in root.iter('{*}blip', '{*}imagedata'))
            for page, node in nodes:
                if any(parent.tag.endswith('}Fallback') and len(parent.getparent()) > 1
                       for parent in node.iterancestors()):
                    continue
                key = next((v for k, v in node.attrib.items() if k.endswith(('}embed', '}id'))), None)
                if key in targets:
                    yield page, '', lambda target=targets[key]: archive.read(target)


def _pdf_images(path, recognize):
    import pymupdf
    with pymupdf.open(path) as doc:
        for page in doc:
            images = page.get_image_info(xrefs=recognize)
            for info in images:
                box = pymupdf.Rect(info['bbox']) & (page.rect * page.derotation_matrix)
                if box.is_empty:
                    continue
                layer = page.get_text(clip=box) if recognize else ''

                def read():
                    if info.get('xref'):
                        return doc.extract_image(info['xref'])['image']
                    # 无 xref 的内联图片，按可见区域渲染。
                    scale = min(2, 2400 / max(box.width, box.height))
                    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=box).tobytes('png')

                yield page.number + 1, layer, read


def _normalize(text):
    return ''.join(text.casefold().split())


def _additional_text(text, layer):
    # 只消除同一图片区域内已经存在的文字层，其他区域的相同文字照常计数。
    existing = _normalize(layer)
    lines = []
    for line in text.splitlines():
        key = _normalize(line)
        if key and key in existing:
            existing = existing.replace(key, '', 1)
        else:
            lines.append(line)
    return '\n'.join(lines)


def inspect_images(path, result, mode, allow_ocr, statistics):
    """False 表示需要转到 OCR 进程。文件总数和页统计使用同一份增量。"""
    if result.pop('image_only_word', False) and mode == 'detect':
        mode = 'include'  # 纯扫描件沿用自动 OCR，避免把图片和整页重复计算。
    recognize = mode in ('ocr', 'include')
    heads = result.get('_household_counts')
    images = (_word_images(path, numbered=bool(result.get('page_counts')))
              if path.suffix.lower() == '.docx' else _pdf_images(path, recognize))
    rows, previews = [], []
    report = dict(items=rows, added_words=0, mode=mode, base_words=result['words'])
    try:
        for page, layer, read in images:
            if recognize and not allow_ocr:
                return False
            item = dict(page=page, words=None, status='pending')
            rows.append(item)
            if not recognize:
                continue
            try:
                from PIL import Image
                layout = {}
                with Image.open(BytesIO(read())) as image:
                    text, _ = (ocr.recognize_image(image, layout=layout) if heads is not None
                               else ocr.recognize_image(image))
            except Exception:
                item['status'] = 'failed'
                continue
            item.update(words=statistics(text)['words'], status='ok')
            if not text.strip():
                item['status'] = 'empty'
                continue
            previews.append(f'图 {len(rows)}\n{text}')
            # 证件识别与字数统计均只追加原文文字层没有的内容，避免号码栏重复计份。
            extra = _additional_text(text, layer)
            texts = result.setdefault('_texts', [])
            if heads is not None and extra and all(char in extra for char in '户主关系'):
                from translation_certificates import HOUSEHOLD_RELATION, compact, household_text_count
                index = page if page and page <= len(texts) else len(texts) + 1
                original = texts[index - 1] if index <= len(texts) else ''
                hits = layout.get('household_head_count') if _normalize(extra) == _normalize(text) else None
                if hits is not None or HOUSEHOLD_RELATION in compact(extra):
                    heads[index] = heads.get(index, household_text_count(original)) + (
                        household_text_count(extra) if hits is None else hits)
            if page and page <= len(texts):
                texts[page - 1] += '\n' + extra
            else:
                texts.append(extra)
            additional = statistics(extra)
            item['duplicate_words'] = max(0, item['words'] - additional['words'])
            if mode == 'include':
                for field, value in additional.items():
                    result[field] += value
                    if page and field in result['page_counts'][page - 1]:
                        result['page_counts'][page - 1][field] += value
                report['added_words'] += additional['words']
    except Exception:
        report['error'] = '图片检测未完成，请人工核对'
    finally:
        images.close()
    if rows or report.get('error'):
        result['embedded_images'] = report
    if previews:
        result.update(ocr_text='\n\n'.join(previews), ocr_used=True, review_required=True,
                      ocr_engine=ocr._engine_name or '本地 OCR')
    if not recognize and result.get('ocr_used'):
        report['scanned'] = True
        for row in rows:
            if row['page'] in result.get('ocr_pages', []):
                row['status'] = 'scanned'
        from collections import Counter
        by_page = Counter(row['page'] for row in rows)
        for row in rows:
            if row['status'] == 'scanned' and by_page[row['page']] == 1:
                row['words'] = result['page_counts'][row['page'] - 1]['words']
    if recognize and not result['words'] and not result['characters_no_spaces'] and not previews:
        result.update(status='needs_ocr', words=None, message='未识别到文字，请人工核验')
    return True
