"""合成的户口簿关系栏，无个人资料。"""
import numpy as np
import pymupdf
import pytest

from translation_household_layout import ocr_household_count, pdf_household_count

LABEL = '户主或与户主关系'


def test_pdf_reads_columns_instead_of_insertion_order():
    with pymupdf.open() as doc:
        page = doc.new_page()
        for x, y, text in [
            (165, 42, '户主'), (165, 80, '女'), (165, 140, '户主'),
            (20, 40, LABEL), (20, 80, LABEL), (20, 110, LABEL),
            (20, 170, '户主或与'), (20, 185, '户主关系'), (100, 178, '户主'),
            (320, 40, LABEL + '户主'), (320, 80, LABEL + '户主姓名'),
        ]:
            page.insert_text((x, y), text, fontname='china-s')
        assert pdf_household_count(page) == 3


@pytest.mark.parametrize('relation, expected', [
    ('户　主', 1), ('之子', 0), ('户主之子', 0), ('户主姓名', 0), ('户主签字', 0),
    (LABEL, 1),  # 第一栏空白，第二栏有值。
])
def test_ocr_nearest_right_value(relation, expected):
    texts = ['户主', relation, '户主', LABEL, '户主']
    boxes = np.array([[140, 12, 160, 22], [110, 12, 130, 22], [0, 10, 20, 20],
                      [24, 10, 104, 20], [110, 22, 130, 32]])
    assert ocr_household_count(texts, boxes) == expected


def test_ocr_two_line_label_and_fragmented_text_in_unordered_polygons():
    boxes = np.array([[[x, y], [x + w, y], [x + w, y + 10], [x, y + 10]] for x, y, w in [
        (66, 8, 10), (0, 15, 25), (56, 7, 10), (26, 15, 20), (0, 0, 40),
        (215, 10, 20), (126, 11, 60), (103, 11, 20),
    ]])
    texts = ['主', '户主', '户', '关系', '户主或与', '户主', '或与户主关 系：', '户 主']
    assert ocr_household_count(texts, boxes) == 2


def test_ocr_empty_field_does_not_use_another_row_or_column():
    assert ocr_household_count([LABEL, '户主', '户主', '户主'], [
        (10, 20, 90, 30), (95, 32, 115, 42), (95, 7, 115, 17), (210, 20, 230, 30),
    ]) == 0


def test_ocr_split_non_head_value():
    assert ocr_household_count([LABEL, '户主', '之子'], [
        (10, 20, 90, 30), (98, 20, 118, 30), (119, 20, 139, 30),
    ]) == 0


def test_ocr_neighboring_columns_split_into_characters():
    texts = list(LABEL * 2) + ['户', '主']
    boxes = [(x, 12, x + 10, 22) for x in range(0, 15 * len(texts), 15)]
    assert ocr_household_count(texts[::-1], boxes[::-1]) == 1
    assert ocr_household_count([LABEL + '户', '主'], [(0, 2, 90, 11), (90, 2, 100, 11)]) == 1


def test_ocr_merged_fields_and_repeated_boxes():
    text = LABEL + '：户 主 性别 男 ' + LABEL + ' 户主'
    assert ocr_household_count([text, text], [[0, 0, 260, 10]] * 2) == 2
    assert ocr_household_count([LABEL + '：户主的女儿'], [[0, 0, 120, 10]]) == 0


@pytest.mark.parametrize('boxes', [None, [], [None], [(0, 0)], [(2, 3, 2, 4)], [(0, 1, np.nan, 10)]])
def test_ocr_missing_layout_allows_text_fallback(boxes):
    assert ocr_household_count([LABEL], boxes) is None


def test_no_relation_label_returns_none():
    assert ocr_household_count(['户主姓名 户主'], [[0, 0, 100, 10]]) is None
    with pymupdf.open() as doc:
        assert pdf_household_count(doc.new_page()) is None
