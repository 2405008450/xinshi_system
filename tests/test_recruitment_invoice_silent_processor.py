"""欧阳招聘开票处理范围与熊旺一致，权限不会变成通知订阅。"""
from uuid import UUID,uuid4
import pytest
from fastapi import HTTPException
import business_finance as business
import business_finance_source as sources
import interpretation_customer_finance as oral
import interpretation_invoice_requests as requests
from models import AppNotification
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed


def test_jinglin_handles_xiongwang_recruitment_requests_without_notifications(environment,monkeypatch):
    db,(sender,receiver,jinglin)=environment
    receiver.username='xiongwang';receiver.full_name='熊旺'
    jinglin.username='jinglin';jinglin.full_name='欧阳靖琳';db.commit()
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    monkeypatch.setattr(requests,'profile',lambda *_:{'party':{'title':'测试客户'},'parties':[{'title':'测试客户'}],'subject_key':'guangzhou','invoice_type':'electronic_normal'})
    monkeypatch.setattr(requests,'subject',lambda db,key:{'key':key,'name':'测试主体','party':{}})
    monkeypatch.setattr(requests,'batch_settings',lambda *_:{'revision':1,'users':[{'id':str(receiver.id),'name':receiver.full_name}],'user_ids':[str(receiver.id)]})
    monkeypatch.setattr('invoice_workflow.recipient_settings_by_subject',lambda *_:{})
    monkeypatch.setattr(requests,'commit_notices',lambda db,notices:db.commit())
    _,_,project=seed(db)
    payload=business.record(db,'recruitment',project.id).payload
    payload['salary_pricing']=False;payload['rates'][0].update(amount='100',quantity=1)
    payload['settlement'].update(invoice_required=True,tax_basis='incl_tax')
    business.append(db,'recruitment',project,payload,sender);db.commit()
    token=sources.MODULE.set('recruitment')
    try:
        sent=requests.send(project.id,requests.Send(subject_key='guangzhou',expected_user_ids=[receiver.id],settings_revision=1,project_revisions={str(project.id):1},idempotency_key=uuid4()),db,sender)
        uid=UUID(sent['id'])
        opened=requests.read(uid,db,jinglin)
        assert opened['can_process'] and not opened['is_recipient']
        assert opened['recipients']==[str(receiver.id)]
        assert requests.history(project.id,db,jinglin)['items'][0]['id']==str(uid)
        with pytest.raises(HTTPException) as early:
            requests.update(uid,requests.Action(revision=1,action='upload',project_id=project.id,proofs='发票附件'),db,jinglin)
        assert early.value.status_code==409
        received=requests.update(uid,requests.Action(revision=1,action='receive'),db,jinglin)
        assert received['has_received_request']
        assert received['request_receipts'][str(jinglin.id)]['name']=='欧阳靖琳'
        uploaded=requests.update(uid,requests.Action(revision=2,action='upload',project_id=project.id,proofs='发票附件'),db,jinglin)
        assert uploaded['invoices'][str(project.id)]['name']=='欧阳靖琳'
        done=requests.update(uid,requests.Action(revision=3,action='complete'),db,jinglin)
        assert done['completed_by']['name']=='欧阳靖琳'
        assert done['recipients']==[str(receiver.id)]
        requests.update(uid,requests.Action(revision=4,action='receive_completion'),db,sender)
        assert db.query(AppNotification).filter_by(recipient_user_id=jinglin.id).count()==0
        assert db.query(AppNotification).filter_by(recipient_user_id=receiver.id).count()>0
        assert business.record(db,'recruitment',project.id).payload['invoice']['proofs']=='发票附件'
    finally:sources.MODULE.reset(token)


def test_silent_processing_does_not_expand_other_people_modules_or_recipients(environment,monkeypatch):
    db,(jinglin,bear,other)=environment
    jinglin.username='jinglin';bear.username='xiongwang';db.commit()
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    request={'module':'recruitment','recipients':[str(bear.id)]}
    assert requests.can_process(db,jinglin,request)
    assert not requests.can_process(db,other,request)
    assert not requests.can_process(db,jinglin,{**request,'module':'annotation'})
    assert not requests.can_process(db,jinglin,{**request,'module':'interpretation'})
    assert not requests.can_process(db,jinglin,{**request,'recipients':[str(other.id)]})
    jinglin.is_active=False
    assert not requests.can_process(db,jinglin,request)
    jinglin.is_active=True
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:False)
    assert not requests.can_process(db,jinglin,request)
