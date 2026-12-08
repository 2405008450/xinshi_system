"""项目会话补充资料：四类项目、最新子客户、联系人脱敏及空值，仅隔离 SQLite。"""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from uuid import uuid4
import pytest
from tests.test_chat_participant_access import environment
from tests.test_project_delivery import delivery
from tests.test_translation_chat_delivery import chat_case
from project_conversation_context import complete_chat_body, project_fields


def child_data():
    return dict(sub_client_code='CHILD-001',client_name='子客户全称',client_short_name='子简称',
                english_name='Child & <Company>',english_short_name='Child',field_level1='科技',field_level2='软件',
                country='中国',province='广东',city='深圳',district='南山',client_status='active',
                cooperation_start_date=datetime(2026,12,2,10,30),remarks='子客户专属备注')


def add_child(db,project):
    from models import Client,SubClient
    from client_contact_people import ClientContactPerson,ClientContactPersonDetail,ClientContactPersonJobTitle,ClientContactPersonAffiliation
    from translation_customer_type import ClientCustomerType
    parent=project.client or Client(id=uuid4(),client_code='PARENT-CTX',client_name='母客户',client_short_name='母简称')
    child=SubClient(id=uuid4(),parent_client=parent,**child_data())
    child.full_address='广东省深圳市南山区';child.detailed_address='科技园1号'
    project.client=parent;project.sub_client=child;project.customer_order_no='CUSTOMER-PO-001'
    person=ClientContactPerson(id=uuid4(),sub_client_id=child.id,contact_name='联系人甲',normalized_name='联系人甲',is_active=True,position=0)
    db.add_all([parent,child,person,ClientContactPersonDetail(person_id=person.id,contact_method='secret-phone',description='项目联系人'),
                ClientContactPersonJobTitle(person_id=person.id,job_title='采购主管'),
                ClientContactPersonAffiliation(person_id=person.id,department='采购部',company='子客户公司'),
                ClientCustomerType(id=uuid4(),sub_client_id=child.id,customer_type='企业客户')])
    db.commit()
    return child


def assert_context(body,kind_label='服务内容'):
    for expected in ['客户单号/项目标识：CUSTOMER-PO-001',kind_label+'：','子客户编号：CHILD-001','子客户全称：子客户全称',
                     '子客户简称：子简称','子客户英文全称：Child & <Company>','子客户英文简称：Child','子客户类型：企业客户',
                     '子客户一级领域：科技','子客户二级领域：软件','子客户国家：中国','子客户省份：广东',
                     '子客户城市：深圳','子客户区县：南山','子客户完整地址：广东省深圳市南山区','子客户详细地址：科技园1号',
                     '子客户状态：合作中','子客户开始合作时间：2026年12月02日 10:30:00 +08:00','子客户备注：子客户专属备注',
                     '姓名：联系人甲','职位：采购主管','部门：采购部','公司：子客户公司','说明：项目联系人']:
        assert expected in body
    assert 'secret-phone' not in body
    assert body.count('子客户编号：')==1


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_each_project_dispatch_includes_complete_sub_client(delivery,module):
    from discussion_chat_models import DiscussionMessage
    db,users,projects,service=delivery
    project=projects[module];child=add_child(db,project)
    if module=='recruitment':project.position_title='技术人员';project.job_description='招聘服务'
    else:project.project_types=['audio_annotation' if module=='annotation' else 'business_escort'];project.task_description='完整服务要求'
    db.commit()
    service.send(db,users[0],module,project.id,uuid4())
    from models import ChatProjectMessage
    message_model=ChatProjectMessage if module=='annotation' else DiscussionMessage
    message=db.query(message_model).one()
    assert_context(message.content)
    child.remarks='更新后的子客户备注';db.commit()
    service.send(db,users[0],module,project.id,uuid4())
    assert any('子客户备注：更新后的子客户备注' in item.content for item in db.query(message_model))
    assert '子客户专属备注' in message.content


def test_translation_dispatch_and_html_snapshot_include_complete_sub_client(chat_case):
    from discussion_chat_models import DiscussionMessage
    db,actor,_,project,service=chat_case
    add_child(db,project)
    key=uuid4();service.send(db,actor,project.id,key)
    assert_context(db.query(DiscussionMessage).one().content,'项目子类型')
    html=db.query(service.TranslationChatDispatch).filter_by(request_key=key).one().snapshot['body_html']
    assert 'Child &amp; &lt;Company&gt;' in html and '<Company>' not in html
    assert '子客户备注' in html


def test_native_annotation_card_uses_same_fields_and_keeps_customer_order():
    from annotation_creation_chat import creation_card
    child=SimpleNamespace(**child_data(),customer_type='企业客户',full_address='地址',detailed_address='门牌',
                          contact_people=[dict(name='联系人甲',contact_method='secret-phone')])
    project=SimpleNamespace(order_no='AP-001',project_name='项目',project_types=['audio_annotation'],
        project_status='trial_preparation',client_short_name='客户',language_items_display='中文',
        task_submitted_at=None,customer_price_summary='1元',task_description='具体服务',
        customer_order_no='CUSTOMER-PO-001',sub_client=child)
    fields={row['label']:row['value'] for row in creation_card(project)['fields']}
    assert fields['客户单号/项目标识']=='CUSTOMER-PO-001'
    assert '具体服务' in fields['服务内容'] and fields['子客户英文简称']=='Child'
    assert 'secret-phone' not in fields['子客户联系人']


def test_no_sub_client_keeps_empty_fields_out_and_does_not_duplicate_existing_values():
    project=SimpleNamespace(service_content='翻译',customer_order_no='PO-1',sub_client=None)
    body='客户单号/项目标识：PO-1\n服务内容：翻译\n原正文'
    assert complete_chat_body(None,'translation',project,body)==body
    assert not any(label.startswith('子客户') for label,value in project_fields('translation',project))
    child=SimpleNamespace(cooperation_start_date=datetime(2026,12,1,18,30,tzinfo=timezone.utc))
    project.sub_client=child
    fields=dict(project_fields('translation',project))
    assert fields['子客户开始合作时间']=='2026年12月02日 02:30:00 +08:00'
