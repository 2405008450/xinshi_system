"""项目转挂后同步工作报告等结构化项目展示字段。事务由客户梳理统一管理。"""
import json
from collections import defaultdict
from copy import deepcopy

from sqlalchemy import inspect

from client_conversion_sync import _linked_rows
from meeting_models import Meeting
from models import TranslationSubOrder
from personal_daily_task import PersonalDailyTask
from report_project_picker import PROJECT_MODELS
from resource_development_models import DevelopmentArrangementCell
from task_models import DailyReportItem
from workflow_extension_models import DevelopmentWorkProjects
from workflow_models import ProjectWorkbenchResponsibility, WorkflowInstance


def _links(db, tables, moves):
    """工作报告还可能只记录工作台责任 ID 或笔译母单、子单的工作流 ID。"""
    projects, responsibilities, workflows = defaultdict(list), {}, {}
    grouped = defaultdict(dict)
    for move in moves:
        grouped[move["module"]][move["project_id"]] = move
        projects[str(move["project_id"])].append(move)
    translation = grouped.pop("translation", {})
    if translation and WorkflowInstance.__tablename__ in tables:
        flow = WorkflowInstance
        for uid, pid in db.query(flow.id, flow.translation_project_id).filter(flow.translation_project_id.in_(translation)):
            workflows[str(uid)] = translation[pid]
        order = TranslationSubOrder
        if order.__tablename__ in tables:
            for uid, pid in db.query(flow.id, order.parent_project_id).join(
                order, flow.sub_order_id == order.id,
            ).filter(order.parent_project_id.in_(translation)):
                workflows[str(uid)] = translation[pid]
    role = ProjectWorkbenchResponsibility
    if role.__tablename__ in tables:
        for module, group in grouped.items():
            if module == "development":
                continue
            key = getattr(role, module + "_project_id")
            for uid, pid in db.query(role.id, key).filter(key.in_(group)):
                responsibilities[str(uid)] = group[pid]
    return projects, responsibilities, workflows


def _lookup(item, links, *, nested=False):
    projects, responsibilities, workflows = links
    if not isinstance(item, dict) or item.get("client_source") not in (None, "", "project"):
        return None
    if nested and item.get("project_id") and item.get("id") and item["project_id"] != item["id"]:
        return None
    project_id = item.get("project_id") or (item.get("id") if nested else None)
    kind = str(item.get("selected_project_type") or item.get("project_type") or "")
    candidates = projects.get(str(project_id), []) if project_id else None
    for field, mapping in (("project_responsibility_id", responsibilities), ("workflow_instance_id", workflows)):
        if not item.get(field):
            continue
        move = mapping.get(str(item[field]))
        if not move or (candidates is not None and move not in candidates):
            return None
        candidates = [move]
    if kind:
        model = PROJECT_MODELS.get(kind)
        module = model.__tablename__.removesuffix("_project") if model else kind
        candidates = [move for move in candidates or [] if move["module"] == module]
    return candidates[0] if candidates and len(candidates) == 1 else None


def _update_client(item, move, target):
    if not move:
        return
    source, old_sub, new_sub = move["source"], move["old_sub"], move["new_sub"]
    if item.get("client_id") and item["client_id"] != str(source.id):
        return
    if item.get("sub_client_id") and (not old_sub or item["sub_client_id"] != str(old_sub.id)):
        return

    # 笔译工作流用母客户。项目选择器优先展示子客户，不能把子客户快照换成母客户名称。
    old, new = (source, target) if item.get("workflow_instance_id") else (old_sub or source, new_sub or target)
    short = str(item.get("client_short_name") or "").strip()
    name = str(item.get("client_name") or "").strip()
    old_short = (old.client_short_name or old.client_name or "").strip()
    old_name = (old.client_name or old_short).strip()
    if (short and short != old_short) or (name and name not in (old_name, old_short)):
        return
    if short:
        item["client_short_name"] = new.client_short_name or new.client_name or ""
    if name:
        item["client_name"] = ((new.client_name or new.client_short_name) if name == old_name
                               else (new.client_short_name or new.client_name)) or ""
    if item.get("client_id"):
        item["client_id"] = str(target.id)
    if item.get("sub_client_id"):
        item["sub_client_id"] = str(new_sub.id) if new_sub else None


def _update(value, model, links, target):
    def projects(items):
        if isinstance(items, list):
            for item in items:
                _update_client(item, _lookup(item, links, nested=True), target)

    if model is Meeting:
        if isinstance(value, dict):
            projects(value.get("projects"))
            projects([value.get("project")])
        return
    if model in (DevelopmentArrangementCell, DevelopmentWorkProjects):
        projects(value)
        return
    if not isinstance(value, dict):
        return
    meta = value if model is DailyReportItem else value.get("display_metadata")
    if not isinstance(meta, dict) or meta.get("client_source") not in (None, "", "project"):
        return
    original_name = meta.get("client_name")
    _update_client(meta, _lookup(meta, links), target)
    items = meta.get("linked_projects")
    if not isinstance(items, list) or not items or not all(isinstance(p, dict) for p in items):
        return

    def generated():
        if meta.get("source") == "meeting":
            return "\n".join(str(p.get("client_name") or p.get("client_short_name") or "-") for p in items)
        if meta.get("source") == "resource_development":
            return "\n".join(str(p.get("client_short_name") or p.get("client_name") or "") for p in items)
        return None

    before = generated()
    projects(items)
    # 汇总名由项目列表自动拼接。另有关联客户 ID 的行只走上面的单项目核对。
    if before and original_name == before and not meta.get("client_id") and not meta.get("sub_client_id"):
        meta["client_name"] = generated()


def sync_project_reports(db, target, moves):
    if not moves:
        return {}
    db.flush()
    tables = set(inspect(db.connection()).get_table_names())
    links = _links(db, tables, moves)
    # 名称与客户 ID 仅做数据库粗筛。写入须匹配项目键，且加锁重读后再核实原客户。
    needles = set()
    for move in moves:
        for owner in (move["source"], move["old_sub"]):
            if owner:
                needles.add(str(owner.id))
                for name in (owner.client_short_name, owner.client_name):
                    if name and name.strip():
                        needles.update(json.dumps(name.strip(), ensure_ascii=ascii_)[1:-1] for ascii_ in (True, False))

    counts = {}
    for label, model, field in (
        ("工作报告", DailyReportItem, DailyReportItem.display_metadata),
        ("个人任务", PersonalDailyTask, PersonalDailyTask.report_row),
        ("会议安排", Meeting, Meeting.association),
        ("资源开拓安排", DevelopmentArrangementCell, DevelopmentArrangementCell.projects),
        ("资源开拓工作", DevelopmentWorkProjects, DevelopmentWorkProjects.projects),
    ):
        if model.__tablename__ not in tables:
            continue

        def updated(original):
            data = deepcopy(original)
            _update(data, model, links, target)
            return data

        counts[label] = 0
        for row in _linked_rows(db, model, field, needles, lambda v: updated(v) != v):
            original = getattr(row, field.key)
            data = updated(original)
            if data != original:
                setattr(row, field.key, data)
                counts[label] += 1
    db.flush()
    return counts
