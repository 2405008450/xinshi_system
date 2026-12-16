"""译员分批派稿的项目关联、结算和工作量隔离回归，仅使用内存 SQLite。"""
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

from fastapi import HTTPException
from openpyxl import load_workbook
import pytest
from sqlalchemy import event

import crud
from business_numbering import BusinessNumberDeletionHistory
from business_time import BUSINESS_TIMEZONE
from manuscript_dispatch_numbers import ensure_dispatch_numbers, former_suborder_file_name
from manuscript_models import ManuscriptArrangement, ManuscriptDispatch
from manuscript_service import get_arrangement_mail_preview
from models import TranslationProject, TranslationSubOrder, Translator
from schemas import AssignedTranslatorCompletionUpdate, ProjectAssignedTranslatorResponse
from tests.test_chat_participant_access import environment
from translation_list_projection import child_items, parse_fields, project_items
from translation_project_export_service import (
    create_translation_translator_reconciliation_export,
    translation_projects_to_xlsx,
    translation_reconciliation_to_xlsx,
    translation_translator_reconciliation_to_xlsx,
)
from word_count_models import WordCountMetric
from word_count_schemas import WordCountMatrixPatch, WordCountMatrixResponse
from word_count_service import get_word_count_matrix, patch_word_count_matrix


def _orders(db, *, child):
    root = TranslationProject(id=uuid4(), order_no="TP-261201-011", project_status="confirmed",
                              source_file_name="项目原文.docx", customer_order_no="PO-123")
    translator = Translator(id=uuid4(), translator_code="RC123456", translator_name="测试译员")
    db.add_all([root, translator])
    target = None
    if child:
        target = TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=root.order_no + ".001",
                                     sub_project_name="子稿.docx", status="confirmed")
        db.add(target)
    order_no = target.sub_order_no if target else root.order_no
    lines = []
    for seq, status in enumerate(("ready", "sent", "cancelled"), 1):
        # 同一项目跨天派稿，以项目编号中的 261201 延续同一流水。
        moment = datetime(2026, 12, 15 + seq, 10, 0, tzinfo=BUSINESS_TIMEZONE)
        ids = dict(translation_project_id=root.id, sub_order_id=target.id if target else None)
        batch = ManuscriptDispatch(id=uuid4(), **ids, status=status, confirmed_at=moment)
        line = ManuscriptArrangement(
            id=uuid4(), dispatch_id=batch.id, **ids, translator_id=translator.id,
            translator_name_snapshot=translator.translator_name, order_no_snapshot=order_no,
            created_at=moment, status=status, translation_scope=f"第{seq}部分",
            translator_total_price=Decimal(seq * 5),
        )
        lines.append(line)
        db.add_all([batch, line, WordCountMetric(id=uuid4(), arrangement_id=line.id, dimension="actual",
                                                metric_type="words", count_value=seq * 100)])
    db.flush()
    ensure_dispatch_numbers(db, lines, actor_id=None, assigned_at=None, migration_id=uuid4())
    db.commit()
    db.expunge_all()
    return root, target, lines


@pytest.mark.parametrize("child", [False, True])
def test_dispatch_numbers_remain_distinct_for_same_translator_and_order(environment, child):
    db, _ = environment
    root, target, lines = _orders(db, child=child)
    numbers = ["RC123456-TP261201-01", "RC123456-TP261201-02"]
    fields = parse_fields("assignedTranslators,wordCountMatrix")
    if child:
        data, = child_items(db, root.id, "assignedTranslators,wordCountMatrix")
    else:
        data, = project_items(db, crud.get_translation_projects(db, list_fields=fields), fields)
    assert [item["dispatch_order_no"] for item in data["assigned_translators"]] == numbers
    assert [item["dispatch_order_no"] for item in data["word_count_translators"]] == numbers
    assert [item["actual"]["words"] for item in data["word_count_translators"]] == [100, 200]
    assert "translator_total_price" not in str(data)

    matrix = get_word_count_matrix(db, "suborder" if child else "project", target.id if target else root.id)
    rows = WordCountMatrixResponse.model_validate(matrix).translators
    assert [(item.dispatch_order_no, item.actual.words) for item in rows] == list(zip(numbers, [100, 200]))

    crud._sync_assigned_translator_completions(db, [
        AssignedTranslatorCompletionUpdate(arrangement_id=lines[0].id, translator_total_price=7),
    ], project_id=root.id, sub_order_id=target.id if target else None)
    db.flush()
    db.expunge_all()
    keyword = f"{numbers[1].lower()} 项目原文"
    project, = crud.get_translation_projects(db, keyword=keyword)
    assert project.id == root.id and project.order_no == root.order_no
    detail = project.sub_orders[0] if target else project
    assignees = [ProjectAssignedTranslatorResponse.model_validate(row) for row in detail.assigned_translators]
    assert [row.dispatch_order_no for row in assignees] == numbers
    assert [row.translator_total_price for row in assignees] == [7, 10]
    assert crud.count_translation_projects(db, keyword=keyword) == 1
    assert crud.count_translation_projects(db, keyword="rc123456-TP261201-04") == 0

    project_book = load_workbook(BytesIO(translation_projects_to_xlsx([[project]])))
    sheet = project_book["子订单" if target else "母订单"]
    headers, values = list(sheet.values)
    row = dict(zip(headers, values))
    assert row["子订单号" if target else "订单号"] == (target.sub_order_no if target else root.order_no)
    assert row["译员派稿单号"] == "\n".join(f"测试译员：{number}" for number in numbers)

    def export(keyword):
        content = create_translation_translator_reconciliation_export(db, keyword=keyword, field_filters={}, sort=None)
        headers, *values = list(load_workbook(BytesIO(content))["译员对账单"].values)
        return [dict(zip(headers, row)) for row in values]

    records = export(root.order_no)
    assert [item["订单号"] for item in records] == numbers
    assert [item["状态"] for item in records] == ["已确认", "已确认"]
    assert [item["派稿状态"] for item in records] == ["待发送（结算前请核对）", "已发送"]
    assert [item["译员总价"] for item in records] == [7, 10]
    assert [item["实际数量"] for item in records] == ["字数：100", "字数：200"]
    assert [item["需翻译部分"] for item in records] == ["第1部分", "第2部分"]
    assert all(item["项目订单号"] == (target.sub_order_no if target else root.order_no) for item in records)
    assert all(item["客户单号"] == "PO-123" for item in records)
    assert export(numbers[1].lower()) == [records[1]]


def test_rebound_dispatch_keeps_each_filename_in_translator_statement_and_mail(environment):
    db, _ = environment
    root, _, lines = _orders(db, child=False)
    project = db.get(TranslationProject, root.id)
    project.project_name = root.source_file_name
    names = ["分稿一.zip", "分稿二&检查.zip"]
    saved_html = (
        f"<p>订单号：{root.order_no}.003.001</p>"
        "<p>项目名称：<strong>项目原文.docx</strong></p><p>另见项目原文.docx</p>"
        f"<p>附件：{root.order_no}.003.001.zip</p>"
    )
    for item, suffix, name in zip(lines[:2], [".002", ".003.001"], names):
        line = db.get(ManuscriptArrangement, item.id)
        line.entity_type = "project"
        line.project_name_snapshot = name
        line.number_record.previous_order_no = root.order_no + suffix
        if line.status == "sent":
            line.email_body_html = saved_html
    db.commit()
    db.expunge_all()

    content = create_translation_translator_reconciliation_export(
        db, keyword=root.order_no, field_filters={}, sort=None,
    )
    headers, *values = load_workbook(BytesIO(content))["译员对账单"].values
    records = [dict(zip(headers, row)) for row in values]
    assert [row["项目名称"] for row in records] == names
    assert [row["项目订单号"] for row in records] == [root.order_no] * 2
    assert [row["订单号"] for row in records] == ["RC123456-TP261201-01", "RC123456-TP261201-02"]
    customer = translation_reconciliation_to_xlsx([crud.get_translation_projects(db)])
    headers, row = load_workbook(BytesIO(customer))["待补数据"].values
    assert row[headers.index("项目名称")] == root.source_file_name

    first, second = (get_arrangement_mail_preview(db, line.id) for line in lines[:2])
    assert "项目名称：分稿一.zip" in first["body"] and "项目名称：分稿一.zip" in first["body_html"]
    assert "项目名称：分稿二&检查.zip" in second["body"]
    assert second["body_html"].startswith("<p>订单号：RC123456-TP261201-02</p>")
    assert f"<p>附件：{root.order_no}.003.001.zip</p>" in second["body_html"]
    assert "<strong>分稿二&amp;检查.zip</strong>" in second["body_html"]
    assert "另见项目原文.docx" in second["body_html"]
    assert db.get(ManuscriptArrangement, lines[1].id).email_body_html == saved_html
    assert not db.dirty


def test_archived_directions_are_per_dispatch_and_do_not_change_customer_documents(environment):
    db, _ = environment
    root, _, lines = _orders(db, child=False)
    project = db.get(TranslationProject, root.id)
    project.language_pair = "英语→德语"
    directions = ["中文→德语", "日语→德语"]
    saved = "<p>语种：<strong>英语→德语</strong></p><p>备注仍为英语→德语</p>"
    for seq, (item, language) in enumerate(zip(lines[:2], directions), 1):
        line = db.get(ManuscriptArrangement, item.id)
        line.entity_type = "project"
        line.project_name_snapshot = f"分稿{seq}.zip"
        line.number_record.previous_order_no = f"{root.order_no}.{seq:03d}"
        if line.status == "ready":
            line.email_body_html = saved
        db.add(BusinessNumberDeletionHistory(
            entity_type="translation_sub_order", entity_id=str(uuid4()),
            scope=f"translation_suborder:{root.id}", number=line.number_record.previous_order_no,
            snapshot={"dispatch_order_no": line.dispatch_order_no, "language_pair": language},
        ))
    db.commit()
    db.expunge_all()

    reads = []
    def record_history_read(_conn, _cursor, sql, *_args):
        if "FROM business_number_deletion_history" in sql:
            reads.append(sql)

    event.listen(db.get_bind(), "before_cursor_execute", record_history_read)
    try:
        content = create_translation_translator_reconciliation_export(
            db, keyword=root.order_no, field_filters={}, sort=None,
        )
    finally:
        event.remove(db.get_bind(), "before_cursor_execute", record_history_read)
    assert len(reads) == 1
    headers, *rows = load_workbook(BytesIO(content))["译员对账单"].values
    assert [row[headers.index("翻译方向")] for row in rows] == directions
    customer = translation_reconciliation_to_xlsx([crud.get_translation_projects(db)])
    headers, row = load_workbook(BytesIO(customer))["待补数据"].values
    assert row[headers.index("翻译方向")] == "英语→德语"
    first, second = (get_arrangement_mail_preview(db, item.id) for item in lines[:2])
    assert "语种：中文→德语" in first["body"]
    assert "<strong>中文→德语</strong>" in first["body_html"]
    assert "备注仍为英语→德语" in first["body_html"]
    assert "语种：日语→德语" in second["body_html"]
    assert db.get(ManuscriptArrangement, lines[0].id).email_body_html == saved
    assert not db.dirty


def test_archived_direction_requires_exact_project_suborder_type_and_dispatch(environment):
    db, _ = environment
    root, _, lines = _orders(db, child=False)
    db.get(TranslationProject, root.id).language_pair = "英语→德语"
    line = db.get(ManuscriptArrangement, lines[0].id)
    line.entity_type = "project"
    line.project_name_snapshot = "检查.zip"
    line.number_record.previous_order_no = root.order_no + ".002"
    base = dict(entity_type="translation_sub_order", scope=f"translation_suborder:{root.id}",
                number=line.number_record.previous_order_no,
                snapshot={"dispatch_order_no": line.dispatch_order_no, "language_pair": "中文→德语"})
    for mismatch in (
        {"scope": f"translation_suborder:{uuid4()}"},
        {"entity_type": "translation_project"},
        {"number": root.order_no + ".003"},
        {"snapshot": {"dispatch_order_no": "RC123456-TP261201-99", "language_pair": "中文→德语"}},
    ):
        db.add(BusinessNumberDeletionHistory(entity_id=str(uuid4()), **{**base, **mismatch}))
    db.commit()
    db.expunge_all()
    assert "语种：英语→德语" in get_arrangement_mail_preview(db, lines[0].id)["body"]
    content = create_translation_translator_reconciliation_export(
        db, keyword=root.order_no, field_filters={}, sort=None,
    )
    headers, *rows = load_workbook(BytesIO(content))["译员对账单"].values
    assert [row[headers.index("翻译方向")] for row in rows] == ["英语→德语", "英语→德语"]


@pytest.mark.parametrize("old_number,child,name", [
    ("TP-261201-011", False, "快照.zip"),
    ("TP-261201-011.002", True, "快照.zip"),
    ("TP-261201-011.002", False, "   "),
    ("TP-261201-011.002.zip", False, "快照.zip"),
    ("TP-261201-0110.002", False, "快照.zip"),
    ("TP-261201-012.002", False, "快照.zip"),
])
def test_ordinary_dispatch_does_not_override_project_name(old_number, child, name):
    line = ManuscriptArrangement(sub_order_id=uuid4() if child else None, project_name_snapshot=name)
    assert former_suborder_file_name(line, "TP-261201-011", old_number) is None


def test_cancelled_line_cannot_update_actual_workload_through_dispatch_matrix(environment):
    db, _ = environment
    root, _, lines = _orders(db, child=False)
    cancelled = lines[2]
    matrix = get_word_count_matrix(db, "project", root.id, dispatch_id=cancelled.dispatch_id)
    assert not matrix["translators"]
    payload = WordCountMatrixPatch(changes=[dict(
        scope="translator", dimension="actual", metric_type="words", arrangement_id=cancelled.id, value=999,
    )])
    with pytest.raises(HTTPException) as exc:
        patch_word_count_matrix(db, "project", root.id, payload, updated_by=None, dispatch_id=cancelled.dispatch_id)
    assert exc.value.status_code == 400
    assert db.query(WordCountMetric).filter_by(arrangement_id=cancelled.id).one().count_value == 300


def test_statement_preserves_full_sequence_beyond_two_digits():
    project = dict(order_no="TP-261201-011", assigned_translators=[
        dict(translator_name="同一译员", dispatch_order_no=f"RC123456-TP261201-{seq:02d}", status="failed")
        for seq in [100, 99]
    ])
    content = translation_translator_reconciliation_to_xlsx([[project]])
    headers, *values = list(load_workbook(BytesIO(content))["译员对账单"].values)
    assert [row[headers.index("订单号")] for row in values] == ["RC123456-TP261201-99", "RC123456-TP261201-100"]
    assert all(row[headers.index("派稿状态")] == "发送失败（结算前请核对）" for row in values)
