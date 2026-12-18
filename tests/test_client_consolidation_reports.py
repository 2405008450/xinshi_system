"""项目展示转挂仅使用隔离 SQLite。"""
from copy import deepcopy
from uuid import uuid4

import pytest

from client_consolidation_reports import sync_project_reports
from meeting_models import Meeting
from models import Client, SubClient, TranslationSubOrder
from personal_daily_task import PersonalDailyTask
from resource_development_models import DevelopmentArrangementCell
from task_models import DailyReportItem
from tests.test_chat_participant_access import environment
from workflow_extension_models import DevelopmentWorkProjects
from workflow_models import ProjectWorkbenchResponsibility, WorkflowInstance


@pytest.fixture
def clients(environment):
    db, _ = environment
    db.autoflush = False
    old, new = [Client(id=uuid4(), client_code=code, client_name=code + "公司", client_short_name=code)
                for code in ("来源%_", "目标")]
    db.add_all([old, new])
    db.flush()
    return db, old, new


def _move(old, module="translation", old_sub=None, new_sub=None):
    return dict(source=old, project_id=uuid4(), module=module, old_sub=old_sub, new_sub=new_sub)


def _report(meta):
    return DailyReportItem(id=uuid4(), display_metadata=meta, task_name="标题", progress_content="来源%_", result_content="原文")


def test_only_matching_project_clients_are_reassigned_and_rollback_is_possible(clients):
    db, old, new = clients
    move = _move(old)
    meta = dict(project_id=str(move["project_id"]), selected_project_type="笔译项目", client_id=str(old.id),
                client_name=old.client_name, client_short_name=old.client_short_name, client_source="project",
                vocabulary_clients=[{"id": str(old.id), "name": old.client_short_name}])
    direct = _report(meta)
    task = PersonalDailyTask(id=uuid4(), report_row={"display_metadata": meta, "task_name": old.client_name})
    ignored = [_report(dict(meta, **change)) for change in (
        {"client_source": "manual"}, {"project_id": str(uuid4())}, {"project_id": None},
        {"client_id": str(uuid4())}, {"client_short_name": "不同客户"}, {"client_name": "人工输入"},
        {"sub_client_id": str(uuid4())}, {"selected_project_type": "新咨询对接"},
        {"workflow_instance_id": str(uuid4())}, {"selected_project_type": "标注项目"},
    )]
    before = [deepcopy(row.display_metadata) for row in ignored]
    db.add_all([direct, task, *ignored])
    db.commit()
    counts = sync_project_reports(db, new, [move])
    db.expire_all()
    assert counts["工作报告"] == counts["个人任务"] == 1
    expected = dict(meta, client_name=new.client_name, client_short_name=new.client_short_name, client_id=str(new.id))
    assert direct.display_metadata == task.report_row["display_metadata"] == expected
    assert (direct.progress_content, direct.result_content, direct.task_name) == ("来源%_", "原文", "标题")
    assert task.report_row["task_name"] == old.client_name
    assert [row.display_metadata for row in ignored] == before
    assert not any(sync_project_reports(db, new, [move]).values())
    db.rollback()
    assert direct.display_metadata == task.report_row["display_metadata"] == meta


@pytest.mark.parametrize("module", ["interpretation", "recruitment", "annotation"])
def test_responsibility_and_selected_project_use_subclient(clients, module):
    db, old, new = clients
    children = [SubClient(id=uuid4(), parent_client_id=owner.id, sub_client_code=owner.client_code + ".001",
                          client_name="分公司" + owner.client_code, client_short_name="分" + owner.client_code)
                for owner in (old, new)]
    move = _move(old, module, *children)
    role = ProjectWorkbenchResponsibility(id=uuid4(), **{module + "_project_id": move["project_id"]})
    linked = _report({"project_responsibility_id": str(role.id), "project_type": module,
                      "client_short_name": children[0].client_short_name})
    direct = _report({"project_id": str(move["project_id"]), "client_id": str(old.id),
                      "sub_client_id": str(children[0].id), "client_name": children[0].client_name})
    db.add_all([*children, role, linked, direct])
    assert sync_project_reports(db, new, [move])["工作报告"] == 2
    assert linked.display_metadata["client_short_name"] == children[1].client_short_name
    assert direct.display_metadata == {"project_id": str(move["project_id"]), "client_id": str(new.id),
                                       "sub_client_id": str(children[1].id), "client_name": children[1].client_name}


def test_translation_workflow_always_uses_parent_customer(clients):
    db, old, new = clients
    children = [SubClient(id=uuid4(), parent_client_id=owner.id, sub_client_code=owner.client_code + ".001",
                          client_short_name="同名分公司") for owner in (old, new)]
    move = _move(old, "translation", *children)
    order = TranslationSubOrder(id=uuid4(), parent_project_id=move["project_id"])
    parent = WorkflowInstance(id=uuid4(), translation_project_id=move["project_id"])
    sub = WorkflowInstance(id=uuid4(), sub_order_id=order.id)
    rows = [_report({"workflow_instance_id": str(flow.id), "client_short_name": old.client_short_name,
                     "client_name": old.client_name}) for flow in (parent, sub)]
    child = _report({"project_id": str(move["project_id"]), "client_id": str(old.id),
                     "sub_client_id": str(children[0].id), "client_short_name": "同名分公司"})
    db.add_all([*children, order, parent, sub, *rows, child])
    assert sync_project_reports(db, new, [move])["工作报告"] == 3
    for row in rows:
        assert row.display_metadata["client_short_name"] == new.client_short_name
        assert row.display_metadata["client_name"] == new.client_name
    assert child.display_metadata["sub_client_id"] == str(children[1].id)
    assert child.display_metadata["client_short_name"] == "同名分公司"


def test_linked_project_lists_keep_unrelated_entries_manual_names_and_meeting_history(clients):
    db, old, new = clients
    move = _move(old)
    links = [{"id": str(pid), "client_short_name": old.client_short_name, "client_name": old.client_name}
             for pid in (move["project_id"], uuid4())]
    manual = [{"id": str(old.id), "name": old.client_short_name}]
    meeting = Meeting(id=uuid4(), number=123, association={"project": links[0], "projects": links, "clients": manual,
                                                         "record_history": links})
    work = DevelopmentWorkProjects(work_id=uuid4(), projects=links)
    cell = DevelopmentArrangementCell(id=uuid4(), projects=links, targets=links)
    resource = _report({"source": "resource_development", "linked_projects": links,
                        "client_name": "\n".join([old.client_short_name] * 2)})
    report = _report({"source": "meeting", "linked_projects": links, "client_source": "project",
                      "client_name": "\n".join([old.client_name] * 2)})
    custom = _report({"source": "meeting", "linked_projects": links, "client_name": "人工说明"})
    db.add_all([meeting, work, cell, resource, report, custom])
    assert sync_project_reports(db, new, [move]) == {
        "工作报告": 3, "个人任务": 0, "会议安排": 1, "资源开拓安排": 1, "资源开拓工作": 1}
    db.expire_all()
    changed = dict(links[0], client_name=new.client_name, client_short_name=new.client_short_name)
    expected = [changed, links[1]]
    assert meeting.association == dict(project=changed, projects=expected, clients=manual, record_history=links)
    assert work.projects == cell.projects == expected
    assert cell.targets == links
    assert resource.display_metadata["client_name"] == f"{new.client_short_name}\n{old.client_short_name}"
    assert report.display_metadata["client_name"] == f"{new.client_name}\n{old.client_name}"
    assert custom.display_metadata["client_name"] == "人工说明"


def test_ambiguous_ids_and_explicit_manual_client_are_never_replaced(clients):
    db, old, new = clients
    move = _move(old)
    item = {"id": str(move["project_id"]), "client_name": old.client_name}
    conflict = dict(item, project_id=str(uuid4()))
    row = _report({"source": "meeting", "client_source": "manual",
                   "linked_projects": [item], "client_id": str(old.id), "client_name": old.client_name})
    meeting = Meeting(id=uuid4(), number=321, association={"project": conflict})
    db.add_all([row, meeting])
    assert not any(sync_project_reports(db, new, [move]).values())
    assert row.display_metadata["linked_projects"] == [item]
    assert meeting.association["project"] == conflict
