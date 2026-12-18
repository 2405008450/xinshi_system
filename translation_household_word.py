"""从 Word 正文表格定位户口簿关系栏，只返回每页户主数量。"""
from zipfile import ZipFile

from lxml import etree

from translation_certificates import HOUSEHOLD_RELATION, compact, word_page_nodes


def word_household_counts(path) -> list[int | None]:
    """没有明确分页时合计为一项。None 表示该页未定位到关系栏，0 表示定位到但未填户主。"""
    with ZipFile(path) as archive:
        root = etree.fromstring(archive.read('word/document.xml'),
                                etree.XMLParser(resolve_entities=False, no_network=True))

    counts = [None]
    texts = {}
    for page, node in word_page_nodes(root):
        if page > len(counts):
            counts.append(None)
        if node.tag.endswith('}t') and node.text:
            cell = next(node.iterancestors('{*}tc'), None)
            if cell is not None:
                texts.setdefault(cell, {}).setdefault(page, []).append(node.text)

    # 按实际单元格顺序配对，保留空单元格。嵌套表格、内容控件也只和所属行配对。
    labels = {}
    for cell in root.iter('{*}tc'):
        row = next(cell.iterancestors('{*}tr'), None)
        if row is None:
            continue
        values = {page: compact(''.join(parts)) for page, parts in texts.get(cell, {}).items()}
        for page in labels.pop(row, ()):
            if values.get(page) == '户主':
                counts[page - 1] += 1
        for page, text in values.items():
            if text == HOUSEHOLD_RELATION:
                # 行末标签也已定位，不能回退到纯文本并误取下一行的值。
                counts[page - 1] = counts[page - 1] or 0
                labels.setdefault(row, []).append(page)
    return counts
