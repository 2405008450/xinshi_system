"""Word 户口簿关系栏必须保留单元格边界与原始页码。"""
from docx import Document
from docx.oxml import OxmlElement

from translation_household_word import word_household_counts


LABEL = '户主或与户主关系'


def counts(tmp_path, doc):
    path = tmp_path / '户口簿.docx'
    doc.save(path)
    return word_household_counts(path)


def add_row(doc, *values):
    cells = doc.add_table(rows=1, cols=len(values)).rows[0].cells
    for cell, text in zip(cells, values):
        cell.text = text
    return cells


def test_repeated_fields_and_split_text_are_combined_within_cells(tmp_path):
    doc = Document()
    label, value = add_row(doc, '户 主', '户')
    label.paragraphs[0].add_run('或与')
    label.add_paragraph('户主关系：')
    value.paragraphs[0].add_run('　主')
    add_row(doc, LABEL, '子', LABEL, '户主', LABEL, '户主')
    assert counts(tmp_path, doc) == [3]


def test_empty_or_non_head_cells_never_borrow_the_next_value(tmp_path):
    doc = Document()
    add_row(doc, LABEL, '', '户主')
    add_row(doc, LABEL, '　', '户主')
    add_row(doc, LABEL, '户主之子')
    add_row(doc, '户主姓名', '户主')
    assert counts(tmp_path, doc) == [0]


def test_last_cell_label_does_not_take_first_value_of_next_row(tmp_path):
    doc = Document()
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 1).text = LABEL
    table.cell(1, 0).text = '户主'
    assert counts(tmp_path, doc) == [0]


def test_page_numbers_follow_word_text_and_leave_unlocated_pages_for_fallback(tmp_path):
    doc = Document()
    doc.add_paragraph(LABEL + ' 户主')
    doc.add_page_break()
    doc.add_paragraph().add_run()._r.append(OxmlElement('w:lastRenderedPageBreak'))
    add_row(doc, LABEL, '子')
    label, _ = add_row(doc, LABEL, '户主')
    label.paragraphs[0].paragraph_format.page_break_before = True
    doc.add_page_break()
    add_row(doc, '关系说明', '户主')
    assert counts(tmp_path, doc) == [None, 0, 1, None]


def test_one_table_across_pages_uses_each_rows_own_page(tmp_path):
    doc = Document()
    table = doc.add_table(rows=3, cols=2)
    for i, relation in enumerate(('户主', '子', '户主')):
        label, value = table.rows[i].cells
        label.text, value.text = LABEL, relation
        if i == 1:
            label.paragraphs[0].runs[0]._r.insert(0, OxmlElement('w:lastRenderedPageBreak'))
    assert counts(tmp_path, doc) == [1, 1]
