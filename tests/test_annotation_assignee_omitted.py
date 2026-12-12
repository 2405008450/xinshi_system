"""移除项目表单人员录入后，未提交人员字段不能清空历史安排。"""
from types import SimpleNamespace
from uuid import uuid4
from tests.test_chat_participant_access import environment, project


def test_omitted_assignees_preserve_existing_rows_and_rates(environment, monkeypatch):
    db,(owner,*_)=environment
    from annotation_models import AnnotationProjectAssignee
    from annotation_ops_models import AnnotationAssigneeRate
    from annotation_schemas import AnnotationProjectUpdate
    import annotation_service as service
    row=project(db,owner)
    assigned=AnnotationProjectAssignee(id=uuid4(),person_id=uuid4(),sequence_no=1,assignment_role='annotator',assignment_status='assigned',custom_values={})
    row.assignees.append(assigned)
    assigned.rate=AnnotationAssigneeRate(id=uuid4(),amount=12,currency='CNY',unit='item')
    db.commit()
    monkeypatch.setattr(service,'_validate_write_references',lambda *args:None)
    monkeypatch.setattr(service,'_validate_annotation_assignees',lambda *args:(_ for _ in ()).throw(AssertionError('未提交人员字段不应重新校验历史人员')))
    payload=AnnotationProjectUpdate(project_name='仅修改项目名称')
    service._sync_nested(db,row,payload)
    db.flush()
    assert row.assignees==[assigned] and assigned.sequence_no==1
    assert assigned.rate.amount==12 and assigned.person_id


def test_explicit_empty_assignees_still_clears_rows(environment,monkeypatch):
    db,(owner,*_)=environment
    from annotation_models import AnnotationProjectAssignee
    from annotation_schemas import AnnotationProjectUpdate
    import annotation_service as service
    row=project(db,owner)
    row.assignees.append(AnnotationProjectAssignee(id=uuid4(),person_id=uuid4(),sequence_no=1,assignment_role='annotator',assignment_status='assigned',custom_values={}))
    db.commit()
    monkeypatch.setattr(service,'_validate_write_references',lambda *args:None)
    service._sync_nested(db,row,AnnotationProjectUpdate(assignees=[]))
    assert not row.assignees
