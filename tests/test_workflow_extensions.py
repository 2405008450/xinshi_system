"""扩展表与同步使用隔离 SQLite；不访问业务数据库。"""
from pathlib import Path
from uuid import uuid4
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from test_chat_participant_access import environment

@pytest.fixture
def setup(environment):
    db, users=environment
    from workflow_extension_models import ResumeProcessing,ResumeProcessingAction,DevelopmentWorkProjects,TechnicalTaskAttachment
    for model in (ResumeProcessingAction,ResumeProcessing,DevelopmentWorkProjects,TechnicalTaskAttachment):
        model.__table__.drop(db.connection(),checkfirst=True)
    from tools.apply_workflow_extensions_migration import apply_migration
    apply_migration(db.connection());apply_migration(db.connection());db.commit()
    return db,users

def test_resume_sync_and_actions_server_identity_and_versions(setup):
    db,(owner,other,_)=setup
    from workflow_extension_models import ResumeProcessing,ResumeProcessingAction
    from resource_models import ResourcePerson
    import resume_processing_service as service
    person=ResourcePerson(id=uuid4(),full_name='测试人',primary_phone='13800000000',resume_path=r'\\test\测试人')
    db.add(person);db.flush()
    row=service.sync_person(db,person,'招聘项目',uuid4(),actor_id=owner.id)
    source=row.source_id;db.commit()
    assert row.contacts=={'primary_phone':'13800000000'}
    service.sync_person(db,person,'招聘项目',source,actor_id=owner.id);db.commit()
    assert db.query(ResumeProcessing).count()==1
    result=service.save_action(db,owner,row.id,service.ActionWrite(name='核对简历',resume_path=person.resume_path,processed=True))
    action=db.get(ResumeProcessingAction,result[0]['id'])
    assert action.filled_by==action.processed_by==owner.id and action.filled_at and action.processed_at
    original=action.filled_at
    with pytest.raises(HTTPException):service.save_action(db,other,row.id,service.ActionWrite(name='冲突',revision=0),action.id)
    service.save_action(db,other,row.id,service.ActionWrite(name='复核',processed=False,revision=1),action.id)
    assert action.filled_by==owner.id and action.filled_at==original and action.processed_by is None
    service.save_action(db,other,row.id,service.ActionWrite(name='复核',processed=True,revision=2),action.id)
    assert action.processed_by==other.id

def test_required_candidate_fields():
    from recruitment_schemas import RecruitmentCandidateCreate
    from pydantic import ValidationError
    for values in ({},{'contact_info':'电话'},{'contact_info':' ','resume_path':r'\\test\a'}):
        with pytest.raises(ValidationError):RecruitmentCandidateCreate(candidate_name='测试',**values)

def test_source_custom_validation_and_contact_compaction():
    from resume_processing_service import ResumeWrite
    from pydantic import ValidationError
    with pytest.raises(ValidationError):ResumeWrite(full_name='测试',contacts={'primary_phone':'123'},source_kind='其他来源')
    row=ResumeWrite(full_name=' 测试 ',contacts={'primary_phone':'123','wechat':' '},source_kind='其他来源',source_other='其他网站')
    assert row.contacts=={'primary_phone':'123'} and row.full_name=='测试'


def test_candidate_updates_three_fields_in_master_and_resume_queue(setup):
    db,(user,_,_)=setup
    from resource_models import ResourcePerson
    from recruitment_models import RecruitmentProject,RecruitmentCandidate
    from recruitment_service import _sync_candidate_resource
    from workflow_extension_models import ResumeProcessing
    person=ResourcePerson(id=uuid4(),full_name='旧名',contact_info='旧联系方式',resume_path='旧路径')
    project=RecruitmentProject(id=uuid4(),order_no='HP-TEST',project_name='测试招聘')
    db.add_all([person,project]);db.flush()
    row=RecruitmentCandidate(id=uuid4(),project_id=project.id,person_id=person.id,candidate_name='新名',contact_info='13800000000',resume_path=r'\\test\新名')
    db.add(row);db.flush();_sync_candidate_resource(db,row,actor_id=user.id);db.commit()
    assert person.full_name=='新名' and person.contact_info==row.contact_info and person.resume_path==row.resume_path
    queue=db.query(ResumeProcessing).filter_by(source_kind='招聘项目',source_id=row.id).one()
    assert queue.full_name=='新名' and queue.updated_by==user.id and queue.resume_path==row.resume_path
    assert row.talent_synced


def test_development_work_multi_project_identity_and_specific_task_lines(setup,monkeypatch):
    from datetime import date
    from resource_development_schemas import WorkWrite
    import resource_development_service as service
    import report_project_picker
    db,(user,_,_)=setup
    kinds=['笔译项目','标注项目'];ids=[uuid4(),uuid4()]
    monkeypatch.setattr(report_project_picker,'resolve',lambda db,kind,identity:{'id':str(identity),'project_type':kind,'order_no':'ORDER-'+kind,'project_name':kind+'名称','client_name':kind+'客户'})
    monkeypatch.setattr(service,'lock_writes',lambda db:None)
    monkeypatch.setattr(service,'require_owner',lambda *args:None)
    monkeypatch.setattr(service,'audit',lambda *args:None)
    monkeypatch.setattr(service,'refresh_draft',lambda *args, **kwargs:None)
    row=service.save_work(db,user,WorkWrite(work_date=date(2026,11,30),owner_id=user.id,periods=[{'start':'09:00','end':'10:00'}],completed=False,explanation='继续跟进',projects=[{'project_type':kind,'id':identity} for kind,identity in zip(kinds,ids)]))
    db.commit()
    report=service.report_item(db,user.id,date(2026,11,30))
    assert '是否完成：否\n完成情况说明：继续跟进' in report['progress_content']
    assert report['result_content']=='' and report['duration_minutes']==60
    assert report['display_metadata']['order_no']=='ORDER-笔译项目\nORDER-标注项目'
    assert report['display_metadata']['client_name']=='笔译项目客户\n标注项目客户'
    assert len(report['display_metadata']['linked_projects'])==2


def test_office_preview_text_and_zip_do_not_extract_files():
    from io import BytesIO
    import zipfile
    from routers.file_preview import document_sections
    archive=BytesIO()
    with zipfile.ZipFile(archive,'w') as z:z.writestr('word/document.xml','<document><p><t>示例正文</t></p></document>')
    assert document_sections(archive.getvalue(),'test.docx')[0]['content']=='示例正文'
    assert 'word/document.xml' in document_sections(archive.getvalue(),'test.zip')[0]['content']
    malicious=BytesIO()
    with zipfile.ZipFile(malicious,'w') as z:z.writestr('word/document.xml','<!DOCTYPE x><document/>')
    with pytest.raises(HTTPException):document_sections(malicious.getvalue(),'bad.docx')


def test_resume_edit_does_not_grant_contact_visibility(setup,monkeypatch):
    db,(owner,other,_)=setup
    import talent_privacy
    import resume_processing_service as service
    from workflow_extension_models import ResumeProcessing
    from routers.workflow_extensions import protect,update
    monkeypatch.setattr(talent_privacy,'can_view_talent_contacts',lambda *_:False)
    data=service.ResumeWrite(full_name='权限测试',contacts={'primary_phone':'已知联系方式'},source_kind='其他来源',source_other='测试')
    result=service.save(db,owner,data)
    row=db.get(ResumeProcessing,result['id'])
    assert protect(db,owner,row)['contacts']=={'primary_phone':'******'}
    edited=update(row.id,service.ResumeWrite(full_name='只改姓名',contacts={'primary_phone':'******'},source_kind='其他来源',source_other='测试',revision=row.revision),db,other)
    assert edited['contacts']=={'primary_phone':'******'}
    assert row.contacts=={'primary_phone':'已知联系方式'}


def test_technical_attachments_upload_limits_cleanup_and_access(setup,monkeypatch,tmp_path):
    import asyncio
    from io import BytesIO
    from starlette.datastructures import UploadFile
    from routers import technical_task_files as files
    import technical_development as tech
    db,(owner,executor,outsider)=setup
    owner.department=executor.department='IT部';db.commit()
    task=tech.create_task(db,owner,tech.TaskCreate(name='附件验证',arranger_id=owner.id,executor_id=executor.id))
    monkeypatch.setattr(files,'directory',lambda:tmp_path)
    monkeypatch.setattr(files,'MAX_BYTES',8)
    result=asyncio.run(files.upload(task['id'],UploadFile(BytesIO(b'hello'),filename='../test.txt'),db,owner))
    assert result[0]['file_name']=='test.txt' and result[0]['size']==5
    assert len(list(tmp_path.iterdir()))==1
    response=files.download(task['id'],result[0]['id'],db,owner)
    assert Path(response.path).read_bytes()==b'hello'
    with pytest.raises(HTTPException) as large:asyncio.run(files.upload(task['id'],UploadFile(BytesIO(b'123456789'),filename='too-large.txt'),db,owner))
    assert large.value.status_code==422 and len(list(tmp_path.iterdir()))==1
    with pytest.raises(HTTPException) as denied:files.download(task['id'],result[0]['id'],db,outsider)
    assert denied.value.status_code==403


def test_new_interpreter_talent_enters_resume_processing(setup):
    db,(owner,_,_)=setup
    from resource_schemas import ResourcePersonCreate
    from resource_service import create_talent
    from workflow_extension_models import ResumeProcessing
    from sqlalchemy import event
    from resource_models import ResourcePerson
    # 内存表不带 PostgreSQL 的 UUID 服务端默认值。
    def local_uuid(_mapper,_connection,target):
        if target.id is None:target.id=uuid4()
    event.listen(ResourcePerson,'before_insert',local_uuid)
    try:
        person=create_talent(db,ResourcePersonCreate(full_name='新增口译人员',primary_phone='13800000003',resume_path='示例资料/新增口译人员',resume_processing_source='口译项目'),actor=owner)
    finally:event.remove(ResourcePerson,'before_insert',local_uuid)
    row=db.query(ResumeProcessing).filter_by(person_id=person.id,source_kind='口译项目').one()
    assert row.full_name==person.full_name and row.resume_path==person.resume_path
    assert row.contacts['primary_phone']=='13800000003'


@pytest.mark.parametrize('state,label,legacy',[('unset','未填写',None),('partial','部分完成',False),('complete','全部完成',True),('no','否',False)])
def test_four_completion_states_round_trip(setup,monkeypatch,state,label,legacy):
    from datetime import date
    from resource_development_schemas import WorkWrite
    import resource_development_service as service
    db,(user,_,_)=setup
    monkeypatch.setattr(service,'lock_writes',lambda db:None)
    monkeypatch.setattr(service,'require_owner',lambda *args:None)
    monkeypatch.setattr(service,'audit',lambda *args:None)
    monkeypatch.setattr(service,'refresh_draft',lambda *args, **kwargs:None)
    row=service.save_work(db,user,WorkWrite(work_date=date(2026,11,30),owner_id=user.id,completion_status=state,explanation='完成情况说明'))
    db.commit()
    assert row.completed is legacy
    assert service.work_result(db,user,row.work_date,user.id)['completion_status']==state
    assert f'是否完成：{label}\n完成情况说明：完成情况说明' in service.report_item(db,user.id,row.work_date)['progress_content']
