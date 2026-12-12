"""咨询新客户提示及四类会话；仅使用隔离 SQLite，禁用实际投递。"""
from types import SimpleNamespace
from uuid import uuid4
import pytest
from consultation_project_supplement import with_new_customer, project_supplement, new_customer_document
from tests.test_project_delivery import delivery
from tests.test_translation_chat_delivery import chat_case
from tests.test_chat_participant_access import environment


def test_supplement_keeps_existing_notes_and_does_not_duplicate_label():
    assert with_new_customer('原说明\n第二行') == '新客户\n原说明\n第二行'
    assert with_new_customer(with_new_customer('原说明')) == '新客户\n原说明'
    assert project_supplement(None, SimpleNamespace(remarks='原说明', consultation_id=None)) == '原说明'
    assert new_customer_document('普通项目正文') is None


@pytest.mark.parametrize('module', ['interpretation', 'annotation', 'recruitment'])
def test_consultation_project_send_contains_notes_and_red_label(delivery, module):
    db, users, projects, service = delivery
    from models import Consultation, ChatProjectMessage
    from discussion_chat_models import DiscussionMessage, DiscussionMessageFormat
    project = projects[module]
    consultation = Consultation(id=uuid4(), consultation_code='EQ-note-'+module, consultation_type=module,
        project_intake={'_project_supplement': '新客户\n保留的咨询补充说明'})
    db.add(consultation)
    project.consultation_id = consultation.id
    if hasattr(type(project), 'remarks'):
        project.remarks = '新客户\n保留的咨询补充说明'
    db.commit()
    key = uuid4()
    service.send(db, users[0], module, project.id, key)
    service.send(db, users[0], module, project.id, key)
    if module == 'annotation':
        message = db.query(ChatProjectMessage).filter_by(annotation_project_id=project.id).one()
        document = message.content_json
    else:
        message = db.query(DiscussionMessage).one()
        document = db.get(DiscussionMessageFormat, message.id).content_json
    assert message.content.count('新客户') == 1
    assert '保留的咨询补充说明' in message.content
    nodes = document['content'][0]['content']
    assert any(node.get('text') == '新客户' and node.get('marks') == [{'type':'textColor','attrs':{'color':'#dc2626'}}] for node in nodes)


def test_translation_consultation_red_label_and_existing_remarks(chat_case):
    db, actor, _, project, service = chat_case
    from discussion_chat_models import DiscussionMessage, DiscussionMessageFormat
    project.consultation_id = uuid4()
    project.remarks = '原有笔译说明'
    db.commit()
    service.send(db, actor, project.id, uuid4())
    message = db.query(DiscussionMessage).one()
    assert message.content.count('新客户') == 1 and '原有笔译说明' in message.content
    assert db.get(DiscussionMessageFormat, message.id).content_json


def test_recruitment_actual_preview_carries_notes_once(delivery, monkeypatch):
    import business_mail_service as mail
    from tests.test_business_mail import _settings
    # fixture 默认替换预览；这里使用真实正文生成器，邮件配置只保留隔离假值。
    from importlib.util import spec_from_file_location, module_from_spec
    spec = spec_from_file_location('_supplement_mail_preview', mail.__file__)
    original = module_from_spec(spec)
    spec.loader.exec_module(original)
    monkeypatch.setattr(original.SmtpSettings,'from_env',lambda:_settings())
    db, users, projects, _ = delivery
    project = projects['recruitment']
    project.consultation_id = uuid4()
    project.remarks = '新客户\n招聘补充说明'
    db.commit()
    preview = original.build_preview(db, 'recruitment', project_id=project.id, current_user=users[0])
    from project_conversation_context import complete_chat_body
    body = complete_chat_body(db,'recruitment',project,preview['body'])
    assert body.count('新客户') == 1 and body.count('招聘补充说明') == 1


def test_annotation_first_start_sends_notes_only_once(delivery):
    db, users, projects, _ = delivery
    from models import Consultation, ChatProjectMessage
    from routers.annotation_chat import start
    project = projects['annotation']
    consultation = Consultation(id=uuid4(), consultation_code='EQ-annotation-start', consultation_type='标注项目',
        project_intake={'_project_supplement':'新客户\n首次创建说明'})
    db.add(consultation)
    project.consultation_id = consultation.id
    db.commit()
    start(project.id, db, users[0])
    start(project.id, db, users[0])
    message = db.query(ChatProjectMessage).filter_by(annotation_project_id=project.id).one()
    assert '首次创建说明' in message.content and message.content_json


@pytest.mark.parametrize('module', ['translation','interpretation','annotation','recruitment'])
def test_confirmation_delivery_routes_each_module(monkeypatch, module):
    from routers.consultations import _send_confirmation_deliveries, ConsultationConfirmationFields
    import routers.consultations as route
    calls = []
    monkeypatch.setattr(route, '_send_confirmation_mail', lambda *a: None)
    monkeypatch.setattr('translation_chat_delivery.send', lambda *a, **kw: calls.append(('translation',a,kw)) or {'sent': True})
    monkeypatch.setattr('project_delivery.send', lambda *a, **kw: calls.append((a[2],a,kw)) or {'sent': True})
    fields = ConsultationConfirmationFields(expected_order_no='demo', send_project_chat=True, chat_request_key=uuid4(), supplementary_notes='新客户')
    _, chat, errors = _send_confirmation_deliveries(SimpleNamespace(rollback=lambda:None), object(), SimpleNamespace(id=uuid4()), {'project_type':module}, fields, object())
    assert not errors and chat['sent'] and calls[0][0] == module
