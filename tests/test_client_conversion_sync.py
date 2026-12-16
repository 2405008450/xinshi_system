"""客户转换同步仅在隔离数据库中验证。"""
from uuid import uuid4

from test_chat_participant_access import environment

import client_conversion_sync as sync


def test_linked_names_are_isolated_and_transactional(environment):
    db, _ = environment
    client_id, other, child = uuid4(), uuid4(), uuid4()
    old, new = '客户_%', '企业新称'
    contact = sync.ClientContact(id=uuid4(), client_id=client_id, client_short_name=old,
                                 client_name='全称', description=old)
    same = sync.ClientContact(id=uuid4(), client_id=other, client_short_name=old)
    requests = [
        sync.ResourceRequest(id=uuid4(), client_id=cid, sub_client_id=sub,
                             client_code_snapshot=code, client_short_name_snapshot=old)
        for cid, sub, code in ((client_id, None, 'A'), (other, None, 'A'),
                               (client_id, child, 'A.001'), (client_id, None, 'A.002'))
    ]
    db.add_all([sync.Client(id=client_id, client_code='A', client_short_name=new), contact, same, *requests])
    db.commit()
    counts = sync.adjust_business_names(db, client_id, old, new)
    assert counts['客户联络记录'] == counts['资源需求'] == 1
    assert (contact.client_short_name, contact.client_name, contact.description) == (new, '全称', old)
    assert same.client_short_name == old
    assert [r.client_short_name_snapshot for r in requests] == [new, old, old, old]
    assert not any(sync.adjust_business_names(db, client_id, old, new).values())
    db.rollback()
    assert requests[0].client_short_name_snapshot == contact.client_short_name == old


def test_names_in_structured_business_fields_only(environment):
    db, _ = environment
    uid, child, other = uuid4(), uuid4(), uuid4()
    old, new = '旧客户', '新客户'
    db.add(sync.Client(id=uid, client_code='A', client_short_name=new))
    projects = [model(id=uuid4(), client_id=uid) for model in (
        sync.Consultation, sync.TranslationProject, sync.InterpretationProject,
        sync.AnnotationProject, sync.RecruitmentProject)]
    projects.extend([sync.InterpretationProject(id=uuid4(), client_id=uid, sub_client_id=child),
                     sync.TranslationProject(id=uuid4(), client_id=other)])
    db.add_all(projects)
    links = [dict(id=str(p.id), client_short_name='更早的简称') for p in projects]
    names = [dict(id=str(cid), name=old) for cid in (uid, other)]
    report = sync.DailyReportItem(id=uuid4(), display_metadata={
        'client_id': str(uid), 'client_short_name': old, 'vocabulary_clients': names,
    }, task_name='旧客户、旧客户', progress_content=old)
    manual = sync.DailyReportItem(id=uuid4(), display_metadata={
        'client_id': str(uid), 'sub_client_id': str(child), 'client_short_name': old,
    })
    task = sync.PersonalDailyTask(id=uuid4(), report_row={
        'task_name': old, 'display_metadata': {'project_id': str(projects[1].id), 'client_short_name': old},
    })
    meeting = sync.Meeting(number=1, id=uuid4(), client_id=uuid4(),
                           association={'clients': names, 'record_history': names, 'project': links[0], 'projects': links})
    work = sync.DevelopmentWorkProjects(work_id=uuid4(), projects=links)
    db.add_all([report, manual, task, meeting, work])
    db.commit()
    counts = sync.adjust_business_names(db, uid, old, new, previous_names=['更早的简称'])
    assert counts['工作报告'] == counts['会议安排'] == counts['资源开拓工作'] == counts['个人任务'] == 1
    assert report.task_name == '新客户、旧客户'
    assert report.display_metadata['client_short_name'] == new
    assert manual.display_metadata['client_short_name'] == report.progress_content == task.report_row['task_name'] == old
    assert task.report_row['display_metadata']['client_short_name'] == new
    assert [entry['name'] for entry in meeting.association['clients']] == [new, old]
    assert meeting.association['record_history'] == names
    assert meeting.association['project']['client_short_name'] == new
    assert meeting.association['projects'] == work.projects
    assert [p['client_short_name'] for p in work.projects] == [new] * 5 + ['更早的简称'] * 2


def test_project_report_links_and_mixed_clients(environment):
    db, _ = environment
    uid, other = uuid4(), uuid4()
    old, new = '旧%_简称', '实体'
    project = sync.TranslationProject(id=uuid4(), client_id=uid)
    order = sync.TranslationSubOrder(id=uuid4(), parent_project_id=project.id)
    workflow = sync.WorkflowInstance(id=uuid4(), sub_order_id=order.id)
    annotation = sync.AnnotationProject(id=uuid4(), client_id=uid)
    resp = sync.ProjectWorkbenchResponsibility(id=uuid4(), annotation_project_id=annotation.id)
    rows = [sync.DailyReportItem(id=uuid4(), display_metadata=metadata) for metadata in (
        {'workflow_instance_id': str(workflow.id), 'client_short_name': old},
        {'project_responsibility_id': str(resp.id), 'client_short_name': old},
        {'project_id': str(project.id), 'client_id': str(other), 'client_short_name': old},
        {'client_id': str(uid), 'client_source': 'manual', 'client_name': old, 'client_short_name': ''},
        {'client_short_name': old},
        {'source': 'resource_development', 'linked_projects': [
            {'id': str(project.id), 'client_short_name': old}, {'id': str(uuid4()), 'client_short_name': old},
        ], 'client_name': old + '\n' + old},
    )]
    db.add_all([sync.Client(id=uid, client_code='A', client_short_name=new), project, order, workflow,
                annotation, resp, *rows])
    db.commit()
    assert sync.adjust_business_names(db, uid, old, new)['工作报告'] == 3
    assert [row.display_metadata['client_short_name'] for row in rows[:5]] == [new, new, old, '', old]
    assert rows[3].display_metadata['client_name'] == old
    assert rows[5].display_metadata['client_name'] == new + '\n' + old
