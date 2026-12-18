"""用合成文档验证户口簿整份统计、逐页计数和任意选页重算。"""
from types import SimpleNamespace

from docx import Document
from PIL import Image
import pymupdf
import pytest

import document_local_ocr as ocr
from document_word_count_worker import count_file
from translation_certificates import classify_pages

LABEL = '户主或与户主关系'
NUMBER = '公民身份号码 123456'


def _check(path, heads, **options):
    result = count_file(path, certificate_name=path.name, **options)
    assert result['status'] == 'counted'
    rows = result['page_counts']
    assert result['pages'] == len(rows) == len(heads)
    assert not result.get('identity_groups')
    assert '_texts' not in result and '_household_counts' not in result
    assert result['certificate'] == classify_pages(path.name, rows)
    assert result['certificate']['category'] == '户口簿'
    assert result['certificate']['documents'] == result['documents'] == max(1, min(sum(heads), len(rows)))
    for row, count in zip(rows, heads):
        feature = row['certificate_features']
        assert feature.get('household_head_count', 0) == count
        assert LABEL in feature['keywords'] and '公民身份号码' not in feature['keywords']
        assert 'id_number_count' not in feature and '123456' not in str(feature)
        assert row['certificate'] == classify_pages(path.name, [row])
        assert row['certificate']['category'] == '户口簿'
        assert row['certificate']['documents'] == 1
        assert row['certificate']['review'] is (count > 1)
    for field in ('words', 'characters_no_spaces', 'foreign_words', 'cjk_chars_korean_words'):
        assert result[field] == sum(row[field] for row in rows)
    return result


def _native_page(pdf, fields):
    page = pdf.new_page()
    for x, y, text in [*fields, (20, 180, NUMBER)]:
        page.insert_text((x, y), text, fontname='china-s')


def test_pdf_uses_positions_not_reading_order_and_preserves_raw_hits(tmp_path):
    path = tmp_path / '材料.pdf'
    with pymupdf.open() as pdf:
        _native_page(pdf, [(150, 40, '户主'), (20, 40, LABEL),
                           (150, 90, '户主'), (20, 83, '户主或与'), (20, 98, '户主关系')])
        _native_page(pdf, [(20, 40, LABEL), (150, 85, '户主')])  # 下一行的值不能填补空栏。
        _native_page(pdf, [(150, 40, '户主'), (20, 40, LABEL)])
        _native_page(pdf, [(20, 40, LABEL), (150, 40, '女')])
        pdf.save(path)
    result = _check(path, [2, 0, 1, 0])
    assert not result['certificate']['review']
    rows = result['page_counts']
    assert classify_pages(path.name, rows[:2]) == dict(category='户口簿', documents=2, review=False)
    assert classify_pages(path.name, rows[::2])['review']
    plain = count_file(path)
    assert 'certificate' not in plain and plain['words'] == result['words']


def test_docx_count_only_adjacent_value_in_the_same_table_row_and_page(tmp_path):
    path = tmp_path / '材料.docx'
    doc = Document()
    for index, values in enumerate([('户 主', '户主'), ('',), ('户主之子',)]):
        if index:
            doc.add_page_break()
        doc.add_paragraph(NUMBER)
        table = doc.add_table(rows=len(values), cols=3)
        for row, value in zip(table.rows, values):
            row.cells[0].text = '户主或与\n户主关系'
            row.cells[1].text = value
            row.cells[2].text = '户主'  # 即使相邻单元格为空，也不能跨格提取。
    doc.save(path)
    result = _check(path, [2, 0, 0])
    assert result['documents'] == 2 and not result['certificate']['review']


def test_id_number_on_registration_card_does_not_merge_it_into_id_pages(tmp_path):
    path = tmp_path / '身份证.pdf'
    with pymupdf.open() as pdf:
        _native_page(pdf, [])  # 此页只有公民身份号码。
        _native_page(pdf, [(150, 40, '户主'), (20, 40, LABEL)])
        _native_page(pdf, [(150, 40, '子'), (20, 40, LABEL)])
        _native_page(pdf, [(150, 40, '户主'), (20, 40, LABEL)])
        pdf.save(path)
    result = count_file(path, certificate_name=path.name)
    assert result['certificate']['category'] == '身份证' and result['documents'] == 1
    assert result['certificate']['review'] and '出生' in result['certificate']['review_reasons'][0]
    assert result['identity_groups'] == [[2, 3, 4]]
    assert classify_pages(path.name, result['page_counts'][1:]) == dict(
        category='户口簿', documents=2, review=False)


@pytest.fixture
def paddle(monkeypatch):
    # 先输出值再输出标签，纯文本会计 0。按位置第一栏是户主，第二栏为空。
    def predict(_pixels):
        data = dict(rec_texts=['户主', '户主', LABEL, LABEL, NUMBER],
                    rec_boxes=[[140, 12, 164, 24], [140, 78, 164, 90], [10, 12, 104, 24],
                               [10, 44, 104, 56], [10, 105, 180, 117]], rec_scores=[.99] * 5)
        return [SimpleNamespace(json={'res': data})]

    monkeypatch.setattr(ocr, '_engine', SimpleNamespace(predict=predict))
    monkeypatch.setattr(ocr, '_engine_name', 'PaddleOCR/PP-OCRv5_mobile')


def test_multiframe_ocr_counts_each_frame_once(tmp_path, paddle):
    path = tmp_path / '材料.tiff'
    frames = [Image.new('RGB', (200, 130), color) for color in ('white', 'grey')]
    frames[0].save(path, save_all=True, append_images=frames[1:])
    result = _check(path, [1, 1])
    assert result['ocr_pages'] == [1, 2] and result['documents'] == 2


@pytest.mark.parametrize('mode', ['detect', 'include', 'ocr'])
def test_ocr_pdf_combines_native_and_scanned_pages(tmp_path, paddle, mode):
    path = tmp_path / '材料.pdf'
    image = tmp_path / 'scan.png'
    Image.new('RGB', (200, 130), 'white').save(image)
    with pymupdf.open() as pdf:
        _native_page(pdf, [(150, 40, '户主'), (20, 40, LABEL)])
        page = pdf.new_page(width=200, height=130)
        page.insert_image(page.rect, filename=str(image))
        _native_page(pdf, [(20, 40, LABEL), (150, 85, '户主')])
        pdf.save(path)
    result = _check(path, [1, 1, 0], image_mode=mode)
    assert result['ocr_used'] and NUMBER in result['ocr_text']
    assert result['documents'] == 2 and not result['certificate']['review']
    if mode == 'detect':
        assert result['ocr_pages'] == [2]


def test_docx_table_and_embedded_ocr_share_the_correct_page(tmp_path, paddle):
    path = tmp_path / '材料.docx'
    image = tmp_path / 'scan.png'
    Image.new('RGB', (200, 130), 'white').save(image)
    doc = Document()
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = LABEL
    table.cell(0, 1).text = '户主'
    doc.add_picture(str(image))
    doc.add_page_break()
    doc.add_paragraph(NUMBER)
    doc.add_table(rows=1, cols=2).cell(0, 0).text = LABEL
    doc.save(path)
    result = _check(path, [2, 0], image_mode='include')
    assert result['ocr_used'] and not result['certificate']['review']
