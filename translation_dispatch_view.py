"""笔译财务及工作台的内部派稿关联，客户计价树、单据及历史快照不含派稿信息。"""
from uuid import UUID

from sqlalchemy import and_, or_, select

from business_time import business_iso
from manuscript_dispatch_numbers import numbers_ready
from manuscript_models import ManuscriptArrangement as Line, ManuscriptDispatch as Batch
from manuscript_models import ManuscriptDispatchNumber as Number
from search_matching import keyword_contains, keyword_ilike, search_terms


def _active():
    return (Line.status.in_(("ready", "failed", "sent")),
            Batch.confirmed_at.is_not(None), Batch.status != "cancelled")


def matching_project_ids(pattern):
    """项目列表及财务列表只匹配当前可见派稿，已取消记录仍可在稿件安排中追溯。"""
    return (select(Line.translation_project_id)
            .join(Number, Number.arrangement_id == Line.id)
            .join(Batch, Batch.id == Line.dispatch_id)
            .where(*_active(), keyword_ilike(Number.dispatch_order_no, pattern)))


def task_number_match(base, term):
    """任务表关联到实际安排目标，防止只按母单 ID 命中兄弟子单。"""
    return and_(
        base.c.project_type == "translation", base.c.source.in_(("project", "assigned")),
        select(Number.arrangement_id).join(Line, Line.id == Number.arrangement_id)
        .join(Batch, Batch.id == Line.dispatch_id)
        .where(*_active(), Line.translation_project_id == base.c.project_id,
               Line.sub_order_id.is_not_distinct_from(base.c.task_child_id),
               keyword_contains(Number.dispatch_order_no, term))
        .correlate(base).exists(),
    )


def attach_dispatch_orders(db, rows, *, keyword=None):
    """只查当前页中的订单。同一译员的不同批次分别保留，不参与客户金额聚合。"""
    if not rows or not numbers_ready(db):
        return
    visible = {}
    stack = list(rows)
    while stack:
        row = stack.pop()
        if not row.get("id") or not row.get("root_id"):
            continue
        key = (UUID(str(row["root_id"])), UUID(str(row["id"])))
        visible[key] = row
        stack.extend(row.get("children") or [])

    if not visible:
        return
    parents = {root for root, owner in visible if root == owner}
    children = {owner for root, owner in visible if root != owner}
    scope = [
        and_(Line.translation_project_id.in_(parents), Line.sub_order_id.is_(None)),
        Line.sub_order_id.in_(children),
    ]
    # 按完整派稿号检索时，即使子单已折叠或在其他分页，也能从母单直达匹配的子单。
    targets = {term.upper() for term in search_terms(keyword) if term.startswith("rc") and "-tp" in term}
    if targets:
        scope.append(and_(Line.translation_project_id.in_(parents), Number.dispatch_order_no.in_(targets)))

    statement = (
        select(Number, Line.status, Line.translator_name_snapshot, Line.order_no_snapshot)
        .select_from(Number)
        .join(Line, Line.id == Number.arrangement_id)
        .join(Batch, Batch.id == Line.dispatch_id)
        .where(or_(*scope), *_active())
        .order_by(Number.assigned_at, Number.sequence_no, Number.dispatch_order_no)
    )
    for number, status, name, project_no in db.execute(statement):
        root = number.translation_project_id
        child = number.sub_order_id
        owner = visible.get((root, child or root))
        entry = {
            "id": str(number.arrangement_id), "dispatch_order_no": number.dispatch_order_no,
            "status": status, "translator_name_snapshot": name,
            "translation_project_id": str(root), "sub_order_id": str(child) if child else None,
            "entity_type": "suborder" if child else "project", "order_no_snapshot": project_no,
            "number_record": {
                "previous_order_no": number.previous_order_no, "reason": number.reason,
                "assigned_at": business_iso(number.assigned_at), "recorded_at": business_iso(number.recorded_at),
            },
        }
        if owner is not None:
            owner.setdefault("dispatch_orders", []).append(entry)
        # 默认母单页会在浏览器端隐藏原始树中的子单，因此即便 children 已加载也返回命中提示。
        if child and number.dispatch_order_no in targets and (root, root) in visible:
            visible[root, root].setdefault("matched_child_dispatch_orders", []).append(entry)


def finance_order_response(db, result):
    if result and result.get("item"):
        attach_dispatch_orders(db, [result["item"]])
    return result


def attach_task_dispatches(db, items):
    """同一订单可有多个内部任务，一次读取后共享该订单的有效派稿。"""
    owners = {}
    targets = []
    for row in items:
        if (row.get("project_type") != "translation" or row.get("source") not in ("project", "assigned")
                or row.get("target_deleted") or not row.get("project_id")):
            continue
        root = str(row["project_id"])
        owner = str(row.get("sub_order_id") or root)
        entry = owners.setdefault((root, owner), {"id": owner, "root_id": root})
        targets.append((row, entry))
    attach_dispatch_orders(db, list(owners.values()))
    for row, entry in targets:
        if entry.get("dispatch_orders"):
            row["dispatch_orders"] = entry["dispatch_orders"]
