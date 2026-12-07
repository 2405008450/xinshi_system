from uuid import uuid4
from copy import deepcopy
import pytest
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed
import interpretation_invoice_requests as workflow
from business_invoice_notification_titles import present
from interpretation_customer_finance import InterpretationCustomerFinance
from models import AppNotification


@pytest.mark.parametrize('module,label',[('interpretation','口译'),('annotation','标注'),('recruitment','招聘')])
@pytest.mark.parametrize('suffix,kind',[('开票需求','invoice_request'),('开票需求已收到','invoice_request_received'),('开票完成','invoice_completed'),('发票已收到','invoice_received')])
def test_notice_uses_request_module(module,label,suffix,kind):
    request=dict(id=str(uuid4()),module=module,snapshot=dict(client_name='演示客户',month='2026-12',sender='演示用户'))
    notice=workflow.notice(str(uuid4()),request,'口译'+suffix,kind)
    assert notice.title==label+suffix and notice.notification_type==kind


def test_old_annotation_notice_is_presented_without_updating_stored_title(environment):
    db,(user,*_)=environment;client,_,_=seed(db)
    uid=uuid4();request=dict(id=str(uid),module='annotation',snapshot=dict(client_name='演示客户',month='2026-12',sender='演示用户'))
    row=InterpretationCustomerFinance(client_id=client.id,payload={'_oral_invoice_requests':{str(uid):request}},revision=1)
    notice=workflow.notice(str(user.id),request,'口译开票需求已收到','invoice_request_received');notice.title='口译开票需求已收到'
    db.add_all([row,notice]);db.commit();original=deepcopy(row.payload)
    rendered=present(db,[notice])
    assert rendered[0].title=='标注开票需求已收到'
    assert notice.title=='口译开票需求已收到' and row.payload==original and not db.dirty
    assert db.get(AppNotification,notice.id).title=='口译开票需求已收到'
