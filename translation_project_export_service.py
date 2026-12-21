"""笔译项目 Excel 导出。"""

from __future__ import annotations

import re
from datetime import date, datetime
from io import BytesIO
from typing import Any, Callable, Iterable, Iterator, Sequence

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from project_export_excel import ExportColumn, _safe_text, _cell_value, _make_sheet, _append_row
from crud import get_translation_projects
from manuscript_models import ManuscriptArrangement, ManuscriptArrangementFile, ManuscriptDispatch
from search_matching import matches_keywords, search_terms


EXPORT_BATCH_SIZE = 500
EXPORT_MAX_ROWS_PER_SHEET = 50_000

TIME_FIELD_LABELS = {
    "customer_reception_time": "客户接单时间",
    "customer_deadline_time": "客户交稿时间",
    "created_at": "创建时间",
}

STATUS_LABELS = {
    "cost_calculation": "计算费用",
    "simple_requirement": "简单需求",
    "source_file_simple_requirement": "原文件+简单需求",
    "initial_consultation": "初步咨询",
    "pending": "待确认",
    "pending_confirmation": "待确认",
    "confirmed": "已确认",
    "in_progress": "已确认",
    "organized": "已整理",
    "arranged": "已安排",
    "translator_assigned": "已排译员",
    "sent_to_translator": "已发译员",
    "translator_returned": "译员发回",
    "special_checked": "已专检",
    "typeset": "已排版",
    "special_checked_typeset": "已专检排版",
    "reviewed": "已审核",
    "sent_to_client": "已发客户",
    "completed": "已发客户",
    "client_feedback": "客户反馈",
    "feedback_sent_to_client": "反馈后发客户",
    "cancelled": "已取消",
    "terminated": "已取消",
    "partially_cancelled": "已部分取消",
    "paused": "已暂停",
}

WORD_COUNT_DIMENSIONS = (
    ("company", "我司统计"),
    ("customer", "客户统计"),
    ("preliminary", "预统计（不用以计算费用）"),
    ("translator_estimate", "译员预估"),
)
WORD_COUNT_METRICS = (
    ("words", "字数"),
    ("characters_no_spaces", "字符数（不计空格）"),
    ("cjk_chars_korean_words", "中文字符和朝鲜语单词"),
    ("foreign_words", "外文字数"),
    ("documents", "份数"),
    ("pages", "页数"),
)
WORD_COUNT_METRIC_LABELS = dict(WORD_COUNT_METRICS)

class TranslationExportEmptyError(ValueError):
    """所选条件没有可导出的母订单。"""


class TranslationExportLimitError(ValueError):
    """某个工作表超过安全导出行数。"""


def _read(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _attr(name: str) -> Callable[[Any], Any]:
    return lambda item: _read(item, name)


def _project_file_name(project: Any) -> Any:
    """项目名称仅取真实文件名，历史业务摘要不作为回退值。"""
    value = _read(project, "source_file_name")
    return value if value is not None and str(value).strip() else None


def _status_label(value: Any) -> str | None:
    if value in (None, ""):
        return None
    return STATUS_LABELS.get(str(value), str(value))


def _role_name(project: Any, role_code: str) -> str:
    for assignment in _read(project, "role_assignments", []) or []:
        if _read(assignment, "role_code") != role_code:
            continue
        return _read(assignment, "assignee_name") or "角色池"
    return "角色池"


def _assigned_translators(item: Any) -> str | None:
    assignments = _read(item, "assigned_translators", []) or []
    values = []
    for assignment in assignments:
        name = _read(assignment, "translator_name") or ""
        scope = _read(assignment, "translation_scope") or ""
        if name:
            values.append(f"{name}（{scope}）" if scope else name)
    if values:
        return "\n".join(values)
    return _read(item, "translator_name") or None


def _dispatch_numbers(item: Any) -> str | None:
    return "\n".join(
        f"{_read(row, 'translator_name') or '译员'}：{_read(row, 'dispatch_order_no')}"
        for row in (_read(item, "assigned_translators") or []) if _read(row, "dispatch_order_no")
    ) or None


def _translator_return_times(item: Any) -> str | None:
    values = []
    for assignment in _read(item, "assigned_translators", []) or []:
        return_time = _read(assignment, "translator_return_time")
        if not return_time:
            continue
        name = _read(assignment, "translator_name") or "译员"
        if isinstance(return_time, (date, datetime)):
            display_time = return_time.strftime("%Y-%m-%d %H:%M")
        else:
            display_time = str(return_time)
        values.append(f"{name}：{display_time}")
    return "\n".join(values) or None


def _translator_completion_remarks(item: Any) -> str | None:
    values = []
    for assignment in _read(item, "assigned_translators", []) or []:
        remarks = _read(assignment, "completion_remarks")
        if remarks:
            name = _read(assignment, "translator_name") or "译员"
            values.append(f"{name}：{remarks}")
    return "\n".join(values) or None


def _word_count_value(item: Any, dimension: str, metric: str) -> Any:
    matrix = _read(item, "word_count_matrix", {}) or {}
    values = _read(matrix, dimension, {}) or {}
    return _read(values, metric)


def _word_count_columns(dimensions=WORD_COUNT_DIMENSIONS) -> list[ExportColumn]:
    return [
        ExportColumn(
            f"{dimension_label}-{metric_label}",
            lambda item, dimension=dimension, metric=metric: _word_count_value(item, dimension, metric),
            kind="integer",
            width=18 if metric not in {"characters_no_spaces", "cjk_chars_korean_words"} else 24,
        )
        for dimension, dimension_label in dimensions
        for metric, metric_label in WORD_COUNT_METRICS
    ]


PROJECT_COLUMNS = [
    ExportColumn("订单号", _attr("order_no"), "identifier", 18),
    ExportColumn("项目名称", _project_file_name, "filename", 36),
    ExportColumn("邮件主题预览", _attr("email_subject_preview"), width=36),
    ExportColumn("项目子类型", _attr("service_content"), width=24),
    ExportColumn("任务类型", _attr("task_type")),
    ExportColumn("来源咨询 ID", _attr("consultation_id"), "identifier", 38),
    ExportColumn("客户全称", _attr("client_name"), width=32),
    ExportColumn("客户简称", _attr("client_short_name"), width=24),
    ExportColumn("客户编号", _attr("client_code"), "identifier", 18),
    ExportColumn("子客户全称", _attr("sub_client_name"), width=32),
    ExportColumn("子客户简称", _attr("sub_client_short_name"), width=24),
    ExportColumn("子客户编号", _attr("sub_client_code"), "identifier", 20),
    ExportColumn("客户单号", _attr("customer_order_no"), "identifier", 20),
    ExportColumn("项目经理", _attr("project_manager_name")),
    ExportColumn("项目专员", lambda item: _role_name(item, "project_specialist")),
    ExportColumn("项目助理", lambda item: _role_name(item, "project_assistant")),
    ExportColumn("排版专员", lambda item: _role_name(item, "layout_specialist")),
    ExportColumn("客户经理", lambda project: _read(project, "client_manager") or "未登记"),
    ExportColumn("客户联系人", _attr("contact_name")),
    ExportColumn("客户联系方式", _attr("manager_contact"), width=24),
    ExportColumn("状态", lambda item: _status_label(_read(item, "project_status")), width=16),
    ExportColumn("文本类型", _attr("file_type_secondary")),
    ExportColumn("翻译文本领域一级", _attr("project_file_translation_domain_level1"), width=22),
    ExportColumn("翻译文本领域二级", _attr("project_file_translation_domain_level2"), width=22),
    ExportColumn("文件类型一级", _attr("project_file_type_level1")),
    ExportColumn("文件类型二级", _attr("project_file_type_level2")),
    ExportColumn("文件格式", _attr("project_file_format")),
    ExportColumn("文件属性一级", _attr("project_file_attribute_level1")),
    ExportColumn("文件属性二级", _attr("project_file_attribute_level2")),
    ExportColumn("文件属性三级", _attr("project_file_attribute_level3")),
    ExportColumn("文件难度", _attr("project_file_difficulty")),
    ExportColumn("合同类型", _attr("project_contract_type")),
    ExportColumn("合同状态", _attr("project_contract_status")),
    ExportColumn("需提供报价单", lambda item: "是" if _read(item, "quotation_required", False) else "否", width=16),
    ExportColumn("报价单状态", _attr("quotation_status")),
    ExportColumn("报价单路径", _attr("quotation_path"), width=38),
    ExportColumn("客户专业要求", _attr("customer_requirement_professional"), width=36),
    ExportColumn("客户特殊要求", _attr("customer_requirement_special"), width=36),
    ExportColumn("翻译方向", _attr("language_pair"), width=24),
    ExportColumn("优先级", _attr("priority"), width=14),
    *_word_count_columns(),
    ExportColumn("客户接单时间", _attr("customer_reception_time"), "datetime", 20),
    ExportColumn("客户交稿时间", _attr("customer_deadline_time"), "datetime", 20),
    ExportColumn("发客户时间", _attr("sent_to_client_time"), "datetime", 20),
    ExportColumn("PM确认人 ID", _attr("pm_confirmed_by"), "identifier", 38),
    ExportColumn("客户反馈", _attr("client_feedback"), width=36),
    ExportColumn("大项目经理确认", _attr("major_project_manager_confirmation"), width=24),
    ExportColumn("已分配译员", _assigned_translators, width=28),
    ExportColumn("译员派稿单号", _dispatch_numbers, width=44),
    ExportColumn("译员回稿时间", _translator_return_times, width=28),
    ExportColumn("译员任务完成情况", _translator_completion_remarks, width=36),
    ExportColumn("译员分配时间", _attr("translator_assignment_time"), "datetime", 20),
    ExportColumn("译员交付进度", _attr("translator_delivery_progress"), "percent", 16),
    ExportColumn("审校前 QC", _attr("pre_review_qc_progress"), "percent", 14),
    ExportColumn("审校 1", _attr("review1_progress"), "percent", 12),
    ExportColumn("审校 2", _attr("review2_progress"), "percent", 12),
    ExportColumn("审校后 QC", _attr("post_review_qc_progress"), "percent", 14),
    ExportColumn("排版进度", _attr("layout_progress"), "percent", 14),
    ExportColumn("整合进度", _attr("consolidation_progress"), "percent", 14),
    ExportColumn("创建时间", _attr("created_at"), "datetime", 20),
    ExportColumn("更新时间", _attr("updated_at"), "datetime", 20),
]

SUB_ORDER_COLUMNS = [
    ExportColumn("母订单号", lambda pair: _read(pair[0], "order_no"), "identifier", 18),
    ExportColumn("项目名称", lambda pair: _project_file_name(pair[0]), "filename", 36),
    ExportColumn("子订单号", lambda pair: _read(pair[1], "sub_order_no"), "identifier", 20),
    ExportColumn("子订单文件名称", lambda pair: _read(pair[1], "sub_project_name"), "filename", 36),
    ExportColumn("状态", lambda pair: _status_label(_read(pair[1], "status")), width=16),
    ExportColumn("文本类型", lambda pair: _read(pair[1], "file_type_secondary")),
    ExportColumn("翻译方向", lambda pair: _read(pair[1], "language_pair"), width=24),
    ExportColumn("优先级", lambda pair: _read(pair[1], "priority"), width=14),
    *[
        ExportColumn(
            column.label,
            lambda pair, getter=column.getter: getter(pair[1]),
            column.kind,
            column.width,
        )
        for column in _word_count_columns()
    ],
    ExportColumn("客户交稿时间", lambda pair: _read(pair[1], "customer_deadline_time"), "datetime", 20),
    ExportColumn("发客户时间", lambda pair: _read(pair[1], "sent_to_client_time"), "datetime", 20),
    ExportColumn("客户反馈", lambda pair: _read(pair[1], "client_feedback"), width=36),
    ExportColumn("已分配译员", lambda pair: _assigned_translators(pair[1]), width=28),
    ExportColumn("译员派稿单号", lambda pair: _dispatch_numbers(pair[1]), width=44),
    ExportColumn("译员回稿时间", lambda pair: _translator_return_times(pair[1]), width=28),
    ExportColumn("译员任务完成情况", lambda pair: _translator_completion_remarks(pair[1]), width=36),
    ExportColumn("译员分配时间", lambda pair: _read(pair[1], "translator_assignment_time"), "datetime", 20),
    ExportColumn("译员交付进度", lambda pair: _read(pair[1], "translator_delivery_progress"), "percent", 16),
    ExportColumn("审校前 QC", lambda pair: _read(pair[1], "pre_review_qc_progress"), "percent", 14),
    ExportColumn("审核进度（旧字段）", lambda pair: _read(pair[1], "review_progress"), "percent", 18),
    ExportColumn("审校 1", lambda pair: _read(pair[1], "review1_progress"), "percent", 12),
    ExportColumn("审校 2", lambda pair: _read(pair[1], "review2_progress"), "percent", 12),
    ExportColumn("审校后 QC", lambda pair: _read(pair[1], "post_review_qc_progress"), "percent", 14),
    ExportColumn("排版进度", lambda pair: _read(pair[1], "layout_progress"), "percent", 14),
    ExportColumn("整合进度", lambda pair: _read(pair[1], "consolidation_progress"), "percent", 14),
    ExportColumn("网络文件路径", lambda pair: _read(pair[1], "network_file_path"), width=38),
    ExportColumn("备注", lambda pair: _read(pair[1], "remarks"), width=36),
    ExportColumn("创建时间", lambda pair: _read(pair[1], "created_at"), "datetime", 20),
    ExportColumn("更新时间", lambda pair: _read(pair[1], "updated_at"), "datetime", 20),
]

CHARGE_COLUMNS = [
    ExportColumn("母订单号", lambda item: _read(item[0], "order_no"), "identifier", 18),
    ExportColumn("项目名称", lambda item: _project_file_name(item[0]), "filename", 36),
    ExportColumn("子订单号", lambda item: _read(item[1], "sub_order_no"), "identifier", 20),
    ExportColumn("子订单文件名称", lambda item: _read(item[1], "sub_project_name"), "filename", 36),
    ExportColumn("收费项目", lambda item: _read(item[2], "item_name"), width=18),
    ExportColumn("计价模式", lambda item: "按数量" if _read(item[2], "pricing_mode") == "metric" else "固定收费", width=14),
    ExportColumn(
        "客户工作量口径",
        lambda item: WORD_COUNT_METRIC_LABELS.get(
            _read(item[2], "metric_type"), _read(item[2], "metric_type")
        ),
        width=24,
    ),
    ExportColumn("数量", lambda item: _read(item[2], "quantity"), "integer", 16),
    ExportColumn("每计价单位", lambda item: _read(item[2], "unit_size"), "decimal", 16),
    ExportColumn("单价", lambda item: _read(item[2], "unit_price"), "decimal", 16),
    ExportColumn("币种", lambda item: _read(item[2], "currency"), width=10),
    ExportColumn("计算金额", lambda item: _read(item[2], "calculated_amount"), "money", 16),
    ExportColumn("最终金额", lambda item: _read(item[2], "final_amount"), "money", 16),
    ExportColumn("备注", lambda item: _read(item[2], "remarks"), width=36),
]


def _reconciliation_detail(item: tuple[Any, Any | None]) -> Any:
    return item[1]


def _reconciliation_business_order_no(item: tuple[Any, Any, Any | None]) -> Any:
    return _read(_reconciliation_detail(item), "sub_order_no") or _read(item[0], "order_no")


def _effective_file_name(project: Any, detail: Any) -> Any:
    """按订单层级返回显式文件名称，并回退到同层级的最近有效派稿快照。"""
    primary = (
        _read(detail, "sub_project_name")
        if _read(detail, "sub_order_no")
        else _project_file_name(project)
    )
    if primary is not None and str(primary).strip():
        return primary
    snapshot = _read(detail, "reconciliation_file_names")
    return snapshot if snapshot is not None and str(snapshot).strip() else None


def _reconciliation_file_name(item: tuple[Any, Any, Any | None]) -> Any:
    project, detail = item[:2]
    return _effective_file_name(project, detail)


def _effective_customer_name(project: Any) -> Any:
    return _read(project, "sub_client_name") or _read(project, "client_name")


def _effective_customer_code(project: Any) -> Any:
    return _read(project, "sub_client_code") or _read(project, "client_code")


def _detail_value(item: tuple[Any, Any, Any | None], field: str) -> Any:
    project, detail = item[:2]
    value = _read(detail, field)
    return value if value not in (None, "") else _read(project, field)


def _charge_value(item: tuple[Any, Any, Any | None], field: str) -> Any:
    return _read(item[2], field) if item[2] is not None else None


def _charge_metric_label(item: tuple[Any, Any, Any | None]) -> Any:
    value = _charge_value(item, "metric_type")
    return WORD_COUNT_METRIC_LABELS.get(value, value)


def _effective_customer_short_name(project: Any) -> Any:
    return _read(project, "sub_client_short_name") or _read(project, "client_short_name")


def _translator_business_order_no(item: tuple[Any, Any, Any]) -> str | None:
    # 只取该译员明细关联的正式派稿号。项目号在独立列保留，缺号时不借用或重新分配。
    number = str(_read(item[2], "dispatch_order_no") or "").strip()
    return number if re.fullmatch(r"RC[0-9]{6,}-TP[0-9]{6}-[0-9]{2,}", number) else None


def _translator_project_name(item: tuple[Any, Any, Any]) -> Any:
    project, detail, assignment = item
    return _read(assignment, "dispatch_file_name") or _effective_file_name(project, detail)


def _order_business_status(item: tuple) -> Any:
    project, detail = item[:2]
    status = _read(detail, "status") if _read(detail, "sub_order_no") else None
    return _status_label(status or _read(project, "project_status"))


def _translator_dispatch_status(item: tuple[Any, Any, Any]) -> str:
    # 同一项目下可以同时有已发和未发的派稿，项目状态不能作为译员接稿、结算的依据。
    status = _read(item[2], "status")
    label = {"sent": "已发送", "ready": "待发送", "failed": "发送失败"}.get(status, "状态未知")
    if not _translator_business_order_no(item):
        return f"{label}（缺少有效派稿单号，待核对）"
    return label if status == "sent" else f"{label}（结算前请核对）"


def _translator_actual_quantity(item: tuple[Any, Any, Any]) -> str | None:
    actual = _read(item[2], "actual", {}) or {}
    values = []
    for metric, label in WORD_COUNT_METRICS:
        value = _read(actual, metric)
        if value is not None:
            values.append(f"{label}：{value}")
    return "；".join(values) or None


RECONCILIATION_COLUMNS = [
    ExportColumn("订单号", _reconciliation_business_order_no, "identifier", 20),
    ExportColumn("项目名称", _reconciliation_file_name, "filename", 36),
    ExportColumn("客户全称", lambda item: _effective_customer_name(item[0]), width=32),
    ExportColumn("客户编号", lambda item: _effective_customer_code(item[0]), "identifier", 20),
    ExportColumn("客户接单时间", lambda item: _read(item[0], "customer_reception_time"), "datetime", 20),
    ExportColumn("客户交稿时间", lambda item: _detail_value(item, "customer_deadline_time"), "datetime", 20),
    ExportColumn("翻译方向", lambda item: _detail_value(item, "language_pair"), width=24),
    ExportColumn("字数", lambda item: _word_count_value(item[1], "customer", "words"), "integer", 16),
    ExportColumn("含税单价", lambda item: _charge_value(item, "unit_price_incl_tax"), "decimal", 16),
    ExportColumn("不含税单价", lambda item: _charge_value(item, "unit_price_excl_tax"), "decimal", 16),
    ExportColumn("含税总价", lambda item: _charge_value(item, "total_incl_tax"), "money", 16),
    ExportColumn("不含税总价", lambda item: _charge_value(item, "total_excl_tax"), "money", 16),
    ExportColumn("账单月份", lambda item: _charge_value(item, "billing_month"), width=14),
    ExportColumn("备注", lambda item: _charge_value(item, "remarks"), width=36),
    ExportColumn("收费项目", lambda item: _charge_value(item, "item_name"), width=18),
    ExportColumn("工作量口径", _charge_metric_label, width=24),
    ExportColumn("每计价单位", lambda item: _charge_value(item, "unit_size"), "decimal", 16),
    ExportColumn("币种", lambda item: _charge_value(item, "currency"), width=10),
    ExportColumn("计费数量", lambda item: _charge_value(item, "quantity"), "integer", 16),
    ExportColumn(
        "计价模式",
        lambda item: {"metric": "按数量", "fixed": "固定收费"}.get(
            _charge_value(item, "pricing_mode"), _charge_value(item, "pricing_mode")
        ),
        width=14,
    ),
    ExportColumn("母订单号", lambda item: _read(item[0], "order_no"), "identifier", 20),
    ExportColumn("客户单号", lambda item: _read(item[0], "customer_order_no"), "identifier", 20),
    ExportColumn("客户简称", lambda item: _effective_customer_short_name(item[0]), width=24),
    ExportColumn("项目经理", lambda item: _read(item[0], "project_manager_name")),
    ExportColumn("状态", _order_business_status, width=16),
    ExportColumn("订单备注", lambda item: _read(item[1], "remarks"), width=36),
    # 字数独立于收费项导出，固定收费和待补记录也保留已有统计；子订单不借用母订单数据。
    *[
        ExportColumn(
            column.label,
            lambda item, getter=column.getter: getter(item[1]),
            column.kind,
            column.width,
        )
        for column in _word_count_columns(WORD_COUNT_DIMENSIONS[:2])
    ],
]


PENDING_RECONCILIATION_COLUMNS = [
    *RECONCILIATION_COLUMNS,
    ExportColumn("缺失原因", lambda item: item[3], width=48),
]


TRANSLATOR_RECONCILIATION_COLUMNS = [
    ExportColumn("订单号", _translator_business_order_no, "identifier", 30),
    ExportColumn("项目订单号", _reconciliation_business_order_no, "identifier", 24),
    ExportColumn("客户单号", lambda item: _read(item[0], "customer_order_no"), "identifier", 20),
    ExportColumn("项目名称", _translator_project_name, "filename", 36),
    ExportColumn("客户简称", lambda item: _effective_customer_short_name(item[0]), width=24),
    ExportColumn("状态", _order_business_status, width=16),
    ExportColumn("派稿状态", _translator_dispatch_status, width=30),
    ExportColumn("翻译方向", lambda item: _read(item[2], "dispatch_language_pair") or _detail_value(item, "language_pair"), width=24),
    ExportColumn("译员", lambda item: _read(item[2], "translator_name"), width=18),
    ExportColumn("需翻译部分", lambda item: _read(item[2], "translation_scope"), width=28),
    ExportColumn("实际数量", _translator_actual_quantity, width=38),
    ExportColumn("译员计价方式", lambda item: _read(item[2], "translator_pricing_method"), width=18),
    ExportColumn("译员单价", lambda item: _read(item[2], "translator_unit_price"), "decimal", 16),
    ExportColumn("译员总价", lambda item: _read(item[2], "translator_total_price"), "money", 16),
    ExportColumn("译员结账方式", lambda item: _read(item[2], "settlement_method"), width=18),
    ExportColumn("派稿补充要求", lambda item: _read(item[2], "remarks"), width=36),
    ExportColumn("任务完成情况", lambda item: _read(item[2], "completion_remarks"), width=36),
]


def translation_projects_to_xlsx(
    batches: Iterable[Sequence[Any]],
    *,
    max_rows_per_sheet: int = EXPORT_MAX_ROWS_PER_SHEET,
    contacts_visible: bool = True,
) -> bytes:
    """把已挂载关联数据的项目批次写成母订单、子订单和收费明细工作表。"""
    workbook = Workbook(write_only=True)
    project_columns = PROJECT_COLUMNS if contacts_visible else [
        column for column in PROJECT_COLUMNS if column.label not in {'客户联系人', '客户联系方式', '邮件主题预览'}
    ]
    project_sheet = _make_sheet(workbook, "母订单", project_columns)
    sub_order_sheet = _make_sheet(workbook, "子订单", SUB_ORDER_COLUMNS)
    charge_sheet = _make_sheet(workbook, "子订单客户收费", CHARGE_COLUMNS)
    project_count = 0
    sub_order_count = 0
    charge_count = 0

    try:
        for batch in batches:
            for project in batch:
                project_count += 1
                if project_count > max_rows_per_sheet:
                    raise TranslationExportLimitError(
                        f"母订单超过 {max_rows_per_sheet} 行，请缩小时间范围"
                    )
                _append_row(project_sheet, project_columns, project)
                sub_orders = sorted(
                    _read(project, "sub_orders", []) or [],
                    key=lambda item: str(_read(item, "sub_order_no") or ""),
                )
                for sub_order in sub_orders:
                    sub_order_count += 1
                    if sub_order_count > max_rows_per_sheet:
                        raise TranslationExportLimitError(
                            f"子订单超过 {max_rows_per_sheet} 行，请缩小时间范围"
                        )
                    _append_row(sub_order_sheet, SUB_ORDER_COLUMNS, (project, sub_order))
                    for charge in _read(sub_order, "customer_charge_items", []) or []:
                        charge_count += 1
                        if charge_count > max_rows_per_sheet:
                            raise TranslationExportLimitError(
                                f"子订单客户收费超过 {max_rows_per_sheet} 行，请缩小时间范围"
                            )
                        _append_row(charge_sheet, CHARGE_COLUMNS, (project, sub_order, charge))

        if not project_count:
            raise TranslationExportEmptyError("所选范围内没有可导出的数据")
    except Exception:
        # write_only 工作表使用流式 XML writer；提前失败时保存到废弃缓冲区以完整关闭 writer。
        try:
            workbook.save(BytesIO())
        except Exception:
            pass
        raise

    project_sheet.auto_filter.ref = f"A1:{get_column_letter(len(PROJECT_COLUMNS))}{project_count + 1}"
    sub_order_sheet.auto_filter.ref = f"A1:{get_column_letter(len(SUB_ORDER_COLUMNS))}{sub_order_count + 1}"
    charge_sheet.auto_filter.ref = f"A1:{get_column_letter(len(CHARGE_COLUMNS))}{charge_count + 1}"
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _reconciliation_entities(project: Any) -> Iterator[tuple[Any, Any]]:
    """母订单自身有收费项时保留；子订单始终按订单号稳定展开。"""
    sub_orders = sorted(
        _read(project, "sub_orders", []) or [],
        key=lambda item: str(_read(item, "sub_order_no") or ""),
    )
    if _read(project, "customer_charge_items", []) or not sub_orders:
        yield project, project
    for sub_order in sub_orders:
        yield project, sub_order


def _missing_reconciliation_fields(item: tuple[Any, Any, Any | None]) -> list[str]:
    project, _detail, charge = item
    missing = []
    for label, value in (
        ("项目名称", _reconciliation_file_name(item)),
        ("客户全称", _effective_customer_name(project)),
        ("客户编号", _effective_customer_code(project)),
    ):
        if value in (None, ""):
            missing.append(label)
    if charge is None:
        missing.append("客户收费项")
        return missing
    if not _charge_value(item, "billing_month"):
        missing.append("账单月份")
    if _charge_value(item, "pricing_mode") == "metric":
        for label, field in (
            ("计费数量", "quantity"),
            ("含税单价", "unit_price_incl_tax"),
            ("不含税单价", "unit_price_excl_tax"),
        ):
            if _charge_value(item, field) is None:
                missing.append(label)
    for label, field in (
        ("含税总价", "total_incl_tax"),
        ("不含税总价", "total_excl_tax"),
    ):
        if _charge_value(item, field) is None:
            missing.append(label)
    return missing


def _reconciliation_items(project: Any) -> Iterator[tuple[tuple[Any, Any, Any], list[str]]]:
    for project_item, detail in _reconciliation_entities(project):
        charges = list(_read(detail, "customer_charge_items", []) or [])
        if not charges:
            item = (project_item, detail, None)
            yield item, _missing_reconciliation_fields(item)
            continue
        for charge in charges:
            item = (project_item, detail, charge)
            yield item, _missing_reconciliation_fields(item)


def translation_reconciliation_to_xlsx(
    batches: Iterable[Sequence[Any]],
    *,
    max_rows_per_sheet: int = EXPORT_MAX_ROWS_PER_SHEET,
) -> bytes:
    """按客户收费项生成正式对账单，并把资料不完整的记录分流到待补清单。"""
    workbook = Workbook(write_only=True)
    reconciliation_sheet = _make_sheet(workbook, "对账单", RECONCILIATION_COLUMNS)
    pending_sheet = _make_sheet(workbook, "待补数据", PENDING_RECONCILIATION_COLUMNS)
    project_count = 0
    reconciliation_count = 0
    pending_count = 0

    try:
        for batch in batches:
            for project in batch:
                project_count += 1
                for item, missing in _reconciliation_items(project):
                    if missing:
                        pending_count += 1
                        if pending_count > max_rows_per_sheet:
                            raise TranslationExportLimitError(
                                f"待补数据超过 {max_rows_per_sheet} 行，请缩小时间范围"
                            )
                        _append_row(
                            pending_sheet,
                            PENDING_RECONCILIATION_COLUMNS,
                            (*item, "；".join(f"缺少{label}" for label in missing)),
                        )
                    else:
                        reconciliation_count += 1
                        if reconciliation_count > max_rows_per_sheet:
                            raise TranslationExportLimitError(
                                f"对账单超过 {max_rows_per_sheet} 行，请缩小时间范围"
                            )
                        _append_row(reconciliation_sheet, RECONCILIATION_COLUMNS, item)

        if not project_count:
            raise TranslationExportEmptyError("所选范围内没有可导出的数据")
    except Exception:
        # write_only 工作表使用流式 XML writer；提前失败时保存到废弃缓冲区以完整关闭 writer。
        try:
            workbook.save(BytesIO())
        except Exception:
            pass
        raise

    reconciliation_sheet.auto_filter.ref = (
        f"A1:{get_column_letter(len(RECONCILIATION_COLUMNS))}{reconciliation_count + 1}"
    )
    pending_sheet.auto_filter.ref = (
        f"A1:{get_column_letter(len(PENDING_RECONCILIATION_COLUMNS))}{pending_count + 1}"
    )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _translator_reconciliation_entities(project: Any) -> Iterator[tuple[Any, Any]]:
    """依次展开母订单和子订单；没有有效译员安排的对象不会产生导出行。"""
    yield project, project
    for sub_order in sorted(
        _read(project, "sub_orders", []) or [],
        key=lambda item: str(_read(item, "sub_order_no") or ""),
    ):
        yield project, sub_order


def _translator_reconciliation_items(
    project: Any,
    *,
    translator_name: str | None = None,
    translator_ids: set[str] | None = None,
    dispatch_order_nos: set[str] | None = None,
) -> Iterator[tuple[Any, Any, Any]]:
    normalized_ids = translator_ids or set()
    normalized_numbers = {value.lower() for value in (dispatch_order_nos or ())}

    def assignment_order(assignment):
        number = str(_read(assignment, "dispatch_order_no") or "")
        prefix, _, sequence = number.rpartition("-")
        return (str(_read(assignment, "translator_name") or ""), prefix,
                int(sequence) if sequence.isdecimal() else 0, str(_read(assignment, "arrangement_id") or ""))

    for project_item, detail in _translator_reconciliation_entities(project):
        assignments = sorted(_read(detail, "assigned_translators", []) or [], key=assignment_order)
        for assignment in assignments:
            if normalized_numbers and str(_read(assignment, "dispatch_order_no") or "").lower() not in normalized_numbers:
                continue
            if translator_name and not matches_keywords(_read(assignment, "translator_name"), translator_name):
                continue
            if normalized_ids and str(_read(assignment, "translator_id")) not in normalized_ids:
                continue
            yield project_item, detail, assignment


def translation_translator_reconciliation_to_xlsx(
    batches: Iterable[Sequence[Any]],
    *,
    translator_name: str | None = None,
    translator_ids: set[str] | None = None,
    dispatch_order_nos: set[str] | None = None,
    max_rows_per_sheet: int = EXPORT_MAX_ROWS_PER_SHEET,
) -> bytes:
    """每条有效派稿单独导出，保留同一订单下同一译员的不同批次。"""
    workbook = Workbook(write_only=True)
    sheet = _make_sheet(workbook, "译员对账单", TRANSLATOR_RECONCILIATION_COLUMNS)
    row_count = 0

    try:
        for batch in batches:
            for project in batch:
                for item in _translator_reconciliation_items(
                    project,
                    translator_name=translator_name,
                    translator_ids=translator_ids,
                    dispatch_order_nos=dispatch_order_nos,
                ):
                    row_count += 1
                    if row_count > max_rows_per_sheet:
                        raise TranslationExportLimitError(
                            f"译员对账单超过 {max_rows_per_sheet} 行，请缩小时间范围"
                        )
                    _append_row(sheet, TRANSLATOR_RECONCILIATION_COLUMNS, item)

        if not row_count:
            raise TranslationExportEmptyError("所选范围内没有可导出的有效译员安排")
    except Exception:
        # write_only 工作表使用流式 XML writer；提前失败时保存到废弃缓冲区以完整关闭 writer。
        try:
            workbook.save(BytesIO())
        except Exception:
            pass
        raise

    sheet.auto_filter.ref = (
        f"A1:{get_column_letter(len(TRANSLATOR_RECONCILIATION_COLUMNS))}{row_count + 1}"
    )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _project_batches(
    db: Session,
    *,
    keyword: str | None,
    field_filters: dict,
    sort: str | None,
) -> Iterator[Sequence[Any]]:
    skip = 0
    while True:
        projects = get_translation_projects(
            db,
            skip=skip,
            limit=EXPORT_BATCH_SIZE,
            keyword=keyword,
            field_filters=field_filters,
            sort=sort,
        )
        if not projects:
            return
        _attach_reconciliation_file_names(db, projects)
        yield projects
        if len(projects) < EXPORT_BATCH_SIZE:
            return
        skip += EXPORT_BATCH_SIZE


def _attach_reconciliation_file_names(db: Session, projects: Sequence[Any]) -> None:
    """批量附加最近有效派稿中的文件快照；不触碰 UNC 实际目录。"""
    project_ids = [_read(project, "id") for project in projects if _read(project, "id")]
    if not project_ids:
        return
    rows = (
        db.query(
            ManuscriptDispatch.id,
            ManuscriptDispatch.translation_project_id,
            ManuscriptDispatch.sub_order_id,
            ManuscriptArrangementFile.file_name,
        )
        .join(ManuscriptArrangement, ManuscriptArrangement.dispatch_id == ManuscriptDispatch.id)
        .join(ManuscriptArrangementFile, ManuscriptArrangementFile.arrangement_id == ManuscriptArrangement.id)
        .filter(
            ManuscriptDispatch.translation_project_id.in_(project_ids),
            ManuscriptDispatch.status != "cancelled",
            ManuscriptDispatch.confirmed_at.is_not(None),
            ManuscriptArrangement.status != "cancelled",
        )
        .order_by(
            ManuscriptDispatch.confirmed_at.desc(),
            ManuscriptDispatch.created_at.desc(),
            ManuscriptArrangementFile.relative_path.asc(),
        )
        .all()
    )
    latest_dispatch = {}
    names = {}
    for dispatch_id, project_id, sub_order_id, file_name in rows:
        key = (project_id, sub_order_id)
        if key not in latest_dispatch:
            latest_dispatch[key] = dispatch_id
        if latest_dispatch[key] != dispatch_id or not str(file_name or "").strip():
            continue
        names.setdefault(key, [])
        if file_name not in names[key]:
            names[key].append(file_name)

    for project in projects:
        project.reconciliation_file_names = "、".join(names.get((project.id, None), [])) or None
        for sub_order in _read(project, "sub_orders", []) or []:
            sub_order.reconciliation_file_names = (
                "、".join(names.get((project.id, sub_order.id), [])) or None
            )


def create_translation_project_export(
    db: Session,
    *,
    keyword: str | None,
    field_filters: dict,
    sort: str | None,
) -> bytes:
    """复用列表查询分批读取全部命中项目并生成 XLSX。"""
    return translation_projects_to_xlsx(
        _project_batches(
            db,
            keyword=keyword,
            field_filters=field_filters,
            sort=sort,
        ),
        contacts_visible=getattr(db,'info',{}).get('client_contacts_visible',True),
    )


def create_translation_reconciliation_export(
    db: Session,
    *,
    keyword: str | None,
    field_filters: dict,
    sort: str | None,
) -> bytes:
    """复用列表查询分批读取全部命中项目并生成对账单 XLSX。"""
    return translation_reconciliation_to_xlsx(
        _project_batches(
            db,
            keyword=keyword,
            field_filters=field_filters,
            sort=sort,
        )
    )


def create_translation_translator_reconciliation_export(
    db: Session,
    *,
    keyword: str | None,
    field_filters: dict,
    sort: str | None,
) -> bytes:
    """复用项目列表筛选，按当前有效译员安排生成对账单 XLSX。"""
    translator_name_descriptor = field_filters.get("translator_name") or {}
    translator_id_descriptor = field_filters.get("translator_id") or {}
    translator_name = (
        str(translator_name_descriptor.get("value") or "").strip()
        if translator_name_descriptor.get("op") == "contains"
        else None
    )
    raw_translator_ids = translator_id_descriptor.get("value") or []
    if not isinstance(raw_translator_ids, (list, tuple, set)):
        raw_translator_ids = [raw_translator_ids]
    translator_ids = {
        str(value)
        for value in raw_translator_ids
        if value not in (None, "")
    }
    # 列表按母项目检索。指定完整派稿号时，避免把同项目的其他译员或批次一并导出。
    dispatch_order_nos = {
        term for term in search_terms(keyword) if re.fullmatch(r".+-tp[0-9]{6}-[0-9]{2,}", term)
    }
    return translation_translator_reconciliation_to_xlsx(
        _project_batches(
            db,
            keyword=keyword,
            field_filters=field_filters,
            sort=sort,
        ),
        translator_name=translator_name,
        translator_ids=translator_ids,
        dispatch_order_nos=dispatch_order_nos,
    )
