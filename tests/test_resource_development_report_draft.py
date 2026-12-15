"""每日工作保存同步日报及云端草稿；只使用内存 SQLite。"""
from datetime import date
from uuid import uuid4
from tests.test_chat_participant_access import environment
from resource_development_models import DevelopmentRecord
from resource_development_service import save_work, report_item
from resource_development_schemas import WorkWrite
from task_models import DailyReport,DailyReportItem
from task_service import preview_daily_report
from editor_drafts import EditorDraft

DAY=date(2026,12,2)

def work(user,revision=0,end='10:30'):
    return WorkWrite(work_date=DAY,owner_id=user.id,revision=revision,
                     periods=[dict(start='09:00',end=end)],deduction=10,completion_status='partial',explanation='继续联系人才')


def registration(owner, day=DAY, **statuses):
    return DevelopmentRecord(
        greeting_no=uuid4().hex, platform_id=uuid4(), full_name='测试资源',
        work_date=day, owner_id=owner.id, created_by=owner.id, updated_by=owner.id, **statuses,
    )


def test_registered_records_are_distinct_from_wechat_additions(environment):
    db, (user, other, _) = environment
    records = [registration(user) for _ in range(24)]
    db.add_all([*records, registration(other, wechat_status='已添加'),
                registration(user, date(2026, 12, 1), enterprise_status='已添加')])
    db.commit()
    assert report_item(db, user.id, DAY)['progress_content'].endswith(
        '开拓记录登记成功 24 条，其中已添加微信或企微 0 条')

    records[0].wechat_status = '已添加'
    records[1].enterprise_status = '已添加'
    records[2].wechat_status = records[2].enterprise_status = '已添加'
    records[3].wechat_status = '一次请求'
    records[3].contact_state = {'wechat': {'status': '已添加'}}
    db.commit()
    save_work(db, user, work(user))
    db.commit()
    expected = '开拓记录登记成功 24 条，其中已添加微信或企微 3 条'
    assert db.query(DailyReport).one().items[0].progress_content.endswith(expected)
    cloud = db.get(EditorDraft, (user.id, 'work-report', str(DAY)))
    assert cloud.payload['items'][0]['progress_content'].endswith(expected)


def test_old_summary_is_updated_only_in_editable_preview(environment):
    from daily_report_mail_models import DailyReportMailDelivery
    db, (user, _, _) = environment
    db.add(registration(user, wechat_status='已添加'))
    db.flush()
    save_work(db, user, work(user))
    report = db.query(DailyReport).one()
    original = '是否完成：部分完成\n完成情况说明：保留原说明\n开拓记录 1 条，添加成功 0 条'
    system = report.items[0]
    system.progress_content = original
    report.items.append(DailyReportItem(id=uuid4(), source_type='manual', task_type='非项目工作',
                                        task_name='手填任务', progress_content=original, sort_order=1))
    db.commit()

    items = preview_daily_report(db, user, DAY)['items']
    assert items[0]['progress_content'] == (
        '是否完成：部分完成\n完成情况说明：保留原说明\n开拓记录登记成功 1 条，其中已添加微信或企微 1 条')
    assert items[1]['progress_content'] == system.progress_content == original
    assert not db.dirty

    report.status = 'finalized'
    db.commit()
    assert preview_daily_report(db, user, DAY)['items'][0]['progress_content'] == original
    report.status = 'draft'
    db.add(DailyReportMailDelivery(id=uuid4(), report_id=report.id, status='sent'))
    db.commit()
    assert preview_daily_report(db, user, DAY)['items'][0]['progress_content'] == original


def test_first_save_creates_draft_and_cloud_without_confirming(environment):
    db,(user,_,_)=environment
    from sqlalchemy import event
    @event.listens_for(db,'before_flush')
    def required_draft_fields(session,*_):
        for entry in session.new:
            if isinstance(entry,EditorDraft):assert entry.updated_at is not None
    saved=save_work(db,user,work(user));db.commit()
    report=db.query(DailyReport).one();cloud=db.get(EditorDraft,(user.id,'work-report',str(DAY)))
    assert saved.report_draft_synced and report.status=='draft' and report.finalized_at is None
    assert len(report.items)==1 and report.items[0].duration_minutes==80
    assert '是否完成：部分完成\n完成情况说明：继续联系人才' in report.items[0].progress_content
    assert report.items[0].progress_content.endswith('当日暂无开拓记录')
    assert cloud.payload['report_date']==str(DAY)
    assert cloud.payload['items'][0]['duration_minutes']==80
    assert cloud.payload['_resourceDevelopmentBaseRevision']==0
    assert cloud.revision==1


def test_updates_keep_other_draft_fields_and_never_duplicate_resource_row(environment):
    db,(user,_,_)=environment
    manual={'source_type':'manual','task_name':'手填任务','progress_content':'保留手写内容','display_metadata':{'_feedback_key':'manual'}}
    cloud=EditorDraft(user_id=user.id,namespace='work-report',draft_key=str(DAY),revision=7,
                      payload={'report_date':str(DAY),'items':[manual],'dinner':{'eaten':False},'unfinished_tasks':[{'task_name':'明日任务'}],
                               'supplemental_note':'补充说明','idle_minutes':20,'idle_declaration_confirmed':True})
    db.add(cloud);db.commit()
    first=save_work(db,user,work(user));db.commit()
    assert cloud.revision==8 and cloud.payload['_resourceDevelopmentBaseRevision']==7
    second=save_work(db,user,work(user,first.revision,'11:00'));db.commit()
    assert second.report_draft_synced and cloud.revision==9
    assert cloud.payload['_resourceDevelopmentBaseRevision']==7
    assert cloud.payload['items'][0]==manual and len(cloud.payload['items'])==2
    assert cloud.payload['items'][1]['duration_minutes']==110
    assert cloud.payload['dinner']=={'eaten':False} and cloud.payload['unfinished_tasks']==[{'task_name':'明日任务'}]
    assert cloud.payload['supplemental_note']=='补充说明' and cloud.payload['idle_minutes']==20
    assert len(db.query(DailyReport).one().items)==1


def test_finalized_report_and_cloud_are_unchanged(environment):
    db,(user,_,_)=environment
    row=save_work(db,user,work(user));db.commit()
    report=db.query(DailyReport).one();report.status='finalized';db.commit()
    cloud=db.get(EditorDraft,(user.id,'work-report',str(DAY)));before=cloud.payload;revision=cloud.revision
    saved=save_work(db,user,work(user,row.revision,'11:00'));db.commit()
    assert saved.report_draft_synced is False
    assert report.items[0].duration_minutes==80 and cloud.payload==before and cloud.revision==revision


def test_sent_draft_and_other_owner_are_protected(environment,monkeypatch):
    from daily_report_mail_models import DailyReportMailDelivery
    db,(user,other,_)=environment
    row=save_work(db,user,work(user));db.commit()
    report=db.query(DailyReport).one()
    delivery=DailyReportMailDelivery(id=uuid4(),report_id=report.id,status='sent')
    db.add(delivery);db.commit()
    cloud=db.get(EditorDraft,(user.id,'work-report',str(DAY)));revision=cloud.revision
    saved=save_work(db,user,work(user,row.revision,'11:00'));db.commit()
    assert not saved.report_draft_synced and cloud.revision==revision
    delivery.status='failed';db.commit()
    monkeypatch.setattr('resource_development_service.can_delegate',lambda *_:False)
    other_input=work(user,saved.revision,'11:30').model_copy(update={'explanation':'他人填写的说明'})
    changed=save_work(db,other,other_input);db.commit()
    assert changed.duration_minutes==140 and changed.explanation=='继续联系人才'
    assert not changed.report_draft_synced and cloud.revision==revision


def test_save_endpoint_returns_draft_result_and_notifies_only_after_commit(environment,monkeypatch):
    from routers.resource_development import write_work
    db,(user,_,_)=environment
    events=[]
    monkeypatch.setattr('consultation_work_report.publish_report_update',lambda db,report:events.append((report.user_id,report.report_date,report.status)))
    result=write_work(work(user),db,user)
    assert result['report_draft_synced'] and result['work_date']==str(DAY)
    assert result['duration_minutes']==80 and result['id']
    assert events==[(user.id,DAY,'draft')]


def test_existing_database_manual_tasks_are_included_when_cloud_draft_is_missing(environment):
    from chat_time import now
    db,(user,_,_)=environment
    report=DailyReport(id=uuid4(),user_id=user.id,report_date=DAY,status='draft',generated_at=now().replace(tzinfo=None))
    report.items=[DailyReportItem(id=uuid4(),source_type='manual',task_type='非项目工作',task_name='已有任务',progress_content='原手填内容',duration_minutes=15,sort_order=0)]
    db.add(report);db.commit()
    save_work(db,user,work(user));db.commit()
    payload=db.get(EditorDraft,(user.id,'work-report',str(DAY))).payload
    assert len(payload['items'])==2 and payload['items'][0]['progress_content']=='原手填内容'
    assert payload['items'][1]['duration_minutes']==80
