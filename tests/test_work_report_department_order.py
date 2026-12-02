"""部门排序必须先于分页，历史分类也参与同一排序；仅使用隔离 SQLite。"""
from datetime import date
from uuid import uuid4
from test_chat_participant_access import environment
from test_work_report_access import configure_user, report
import work_report_access as access


def test_statistics_and_feedback_group_before_pagination(environment, monkeypatch):
    from work_report_idle_statistics import statistics as idle
    from work_report_dinner import statistics as dinner
    import work_report_collaboration as feedback
    from department_models import Department
    db,(owner,first,last)=environment
    configure_user(db,owner)
    first.department='旧甲部';first.full_name='Z人员'
    last.department='B部门';last.full_name='A人员'
    db.add(Department(id=uuid4(),name='A部门',aliases=['旧甲部'],revision=1))
    db.commit()
    access.save_rule(db,owner,access.AccessRuleWrite(name='部门排序',viewer_ids=[owner.id],sender_ids=[first.id,last.id]))
    monkeypatch.setattr('hr_access.require_hr',lambda *args:None)
    for person,day in [(last,date(2026,11,30)),(first,date(2026,11,29)),(first,date(2026,11,28))]:
        row=report(db,person,day)
        db.add(feedback.ReportFeedback(id=uuid4(),report_id=row.id,author_id=owner.id,author_name=owner.full_name,item_snapshot={},item_key='report',content='隔离测试'))
    db.commit()
    for func in (idle,dinner):
        pages=[func(db,owner,date(2026,11,30),'week',sender_id=person.id)['items'][0] for person in (first,last)]
        assert [r['department_name'] for r in pages]==['A部门','B部门']
    assert idle(db,owner,date(2026,11,30),'week',page_size=1)['items'][0]['id']==str(first.id)
    assert feedback.feedback_inbox(db,owner,page=1,page_size=1)['items'][0]['department_name']=='A部门'
    assert feedback.feedback_inbox(db,owner,page=2,page_size=1)['items'][0]['report_date']==date(2026,11,28)
    assert feedback.feedback_inbox(db,owner,page=3,page_size=1)['items'][0]['department_name']=='B部门'


def test_legacy_categories_share_department_pagination(environment):
    from work_report_custom_categories import save_path,audit
    from work_report_categories import WorkReportCategory
    db,(owner,first,last)=environment
    configure_user(db,owner)
    first.department='A部门';last.department='B部门'
    db.add(WorkReportCategory(id=uuid4(),scope=str(first.id),parent='行政与后勤',name='旧分类'))
    db.commit()
    save_path(db,last,'行政与后勤','新分类','','')
    first_page=audit(db,owner,page_size=1)
    assert first_page['total']==2
    assert first_page['items'][0]['department_name']=='A部门'
    assert first_page['items'][0]['created_at'] is None
    assert audit(db,owner,page=2,page_size=1)['items'][0]['department_name']=='B部门'
