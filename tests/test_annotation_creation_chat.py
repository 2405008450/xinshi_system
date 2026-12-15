from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4
import pytest
from test_chat_participant_access import environment, project
from test_chat_mentions_all import chat_env


def test_creation_defaults_start_with_zhao_and_are_separate_from_progress(environment,monkeypatch):
    db,(owner,member,outsider)=environment
    from annotation_progress_chat import options,save_defaults,MentionSelection
    monkeypatch.setattr('permission_service.user_has_permission',lambda db,uid,p:uid==owner.id)
    member.full_name='赵震锋';db.commit()
    assert options(db,owner,'creation')['automatic_user_ids']==[member.id]
    save_defaults(db,owner,MentionSelection(user_ids=[outsider.id]),'progress')
    save_defaults(db,owner,MentionSelection(user_ids=[member.id,owner.id]),'creation')
    assert options(db,owner,'creation')['automatic_user_ids']==[]
    assert set(options(db,owner,'creation')['user_ids'])=={str(member.id),str(owner.id)}
    assert options(db,owner,'progress')['user_ids']==[str(outsider.id)]


def test_task_images_are_owned_images_and_bind_to_exact_order(environment):
    db,(owner,member,*_)=environment
    from annotation_material_models import AnnotationMaterialUpload as Upload,AnnotationMaterialFile as Material
    from annotation_task_images import apply_images,image_rows,chat_attachments
    from models import ChatProjectAttachment
    row=project(db,owner,'AP-261007-001.001')
    upload=Upload(id=uuid4(),uploaded_by=owner.id,uploader_name='owner',original_name='task.png',storage_key=uuid4().hex,file_size=20,content_type='image/png',sha256='0'*64,created_at=datetime.utcnow(),expires_at=datetime.utcnow()+timedelta(days=1))
    db.add(upload);db.commit()
    with pytest.raises(ValueError):apply_images(db,row,[upload.id],member.id)
    db.rollback()
    apply_images(db,row,[upload.id,upload.id],owner.id);db.commit()
    assert row.task_image_upload_ids==[str(upload.id)]
    assert len(image_rows(db,row))==1 and db.query(Material).filter_by(project_id=row.id).count()==1
    apply_images(db,row,[upload.id],member.id)  # 已归属本项目的截图在编辑时可以保留。
    attachment_ids=chat_attachments(db,row,owner.id)
    attachment=db.get(ChatProjectAttachment,attachment_ids[0])
    assert attachment.annotation_project_id==row.id and attachment.storage_name.startswith('material:')
    other=project(db,owner,'AP-261007-002')
    with pytest.raises(ValueError):apply_images(db,other,[upload.id],owner.id)


def test_creation_card_has_all_nine_fields_and_sends_images_to_same_project(monkeypatch):
    from annotation_creation_chat import creation_card,send_creation
    from annotation_progress_chat import ProgressChatDelivery
    row=SimpleNamespace(id=uuid4(),order_no='AP-261022-001',project_name='示例项目',project_types=['audio_annotation'],project_status='trial_preparation',client_short_name='示例客户',language_items_display='中文→英语',task_submitted_at=None,customer_price_summary='¥0.5/条',task_description='任务文字',created_at=datetime(2026,10,22,15))
    card=creation_card(row)
    assert [f['label'] for f in card['fields']]==['订单号','项目名称','项目子类型','项目状态/进度','客户简称','语言方向','任务提交时间','客户单价','具体任务','服务内容']
    assert next(f['value'] for f in card['fields'] if f['label']=='具体任务')=='任务文字'
    calls=[];image=uuid4()
    monkeypatch.setattr('annotation_creation_chat.enqueue',lambda *args,**kwargs:calls.append((args,kwargs)))
    monkeypatch.setattr('annotation_creation_chat.chat_attachments',lambda *args:[image])
    send_creation(None,row,uuid4(),ProgressChatDelivery(send_to_chat=False));assert calls==[]
    send_creation(None,row,uuid4(),ProgressChatDelivery(send_to_chat=True))
    assert calls[0][0][1]==row.id and calls[0][1]['attachment_ids']==[image]
    assert calls[0][1]['content_json']==card
    assert '客户单价：¥0.5/条' in calls[0][1]['note']
    row.project_path=r'\\server\项目资料\标注测试'
    send_creation(None,row,uuid4(),ProgressChatDelivery(send_to_chat=True))
    assert calls[-1][1]['content_json']['fields'][-1]=={'label':'项目路径','value':row.project_path}
    assert calls[-1][1]['note'].count('项目路径：'+row.project_path)==1


@pytest.mark.parametrize('existing', [False, True])
@pytest.mark.parametrize('track', ['creation', 'customer'])
@pytest.mark.parametrize('by_department', [False, True])
def test_delivery_adds_selected_recipients_before_member_only_message_validation(chat_env, monkeypatch, existing, track, by_department):
    db, (owner, member, outsider) = chat_env
    from fastapi import HTTPException
    from models import AnnotationChatMember, ChatProjectMessage, ChatProjectMention
    from department_models import Department
    import annotation_progress_chat as delivery_service
    import chat_mention_recipients as recipients
    from annotation_creation_chat import send_creation
    row = project(db, owner, 'AP-CREATION-DELIVERY')
    if existing:
        db.add(AnnotationChatMember(project_id=row.id, user_id=owner.id, last_read_sequence=0))
        db.add(ChatProjectMessage(annotation_project_id=row.id, sender_user_id=owner.id, sender_name='owner', content='历史消息', message_type='user', sequence_no=7))
        db.commit()
    selection = dict(user_ids=[owner.id, member.id, member.id])
    if by_department:
        dept = Department(id=uuid4(), name='通知测试部门', aliases=[])
        db.add(dept); member.department = dept.name; db.commit()
        selection = dict(department_ids=[dept.id])
    actual_resolve = recipients.resolve_mentions
    def member_only(db, kind, cid, sender, explicit=(), mention_all=False):
        # 复现此前收紧 @ 后的成员校验：业务发送应先显式邀请通知对象。
        from chat_access_service import member_ids
        if not (set(explicit) - {sender.id}) <= member_ids(db, kind, cid):
            raise HTTPException(422, '只能提及当前会话成员')
        return actual_resolve(db, kind, cid, sender, explicit, mention_all)
    monkeypatch.setattr(recipients, 'resolve_mentions', member_only)
    delivery = delivery_service.ProgressChatDelivery(send_to_chat=True, **selection)
    if track == 'creation':
        send_creation(db, row, owner.id, delivery)
    else:
        delivery_service.enqueue(db, row.id, owner.id, delivery, track=track, note='项目进度', effective_on=None)
    db.flush()
    message = db.query(ChatProjectMessage).filter_by(annotation_project_id=row.id).order_by(ChatProjectMessage.sequence_no.desc()).first()
    if track == 'creation':
        assert message.content_json['type'] == 'annotation_creation'
    else:
        assert message.content == '项目进度\n\n【登记时自动发送】'
    assert {uid for uid, in db.query(AnnotationChatMember.user_id).filter_by(project_id=row.id)} == {owner.id, member.id}
    membership = db.get(AnnotationChatMember, (row.id, member.id))
    assert membership.last_read_sequence == (7 if existing else 0)
    assert db.query(ChatProjectMention).filter_by(message_id=message.id, mentioned_user_id=member.id).count() == 1
    # 送会话继续与保存业务数据共用事务，不能在发送函数中提前提交。
    db.rollback()
    assert db.get(AnnotationChatMember, (row.id, member.id)) is None


def test_creation_delivery_failure_rolls_back_new_project_and_invited_members(chat_env, monkeypatch):
    db, (owner, member, _) = chat_env
    from annotation_models import AnnotationProject
    from models import AnnotationChatMember, ChatProjectMessage, AppNotification
    from annotation_creation_chat import send_creation
    from annotation_progress_chat import ProgressChatDelivery
    import annotation_chat_service as chat
    row = AnnotationProject(id=uuid4(), order_no='AP-SAVE-ROLLBACK', project_name='隔离新增项目', created_by=owner.id)
    db.add(row); db.flush(); project_id = row.id
    def fail_send(session, pid, user, payload, **kwargs):
        assert session.get(AnnotationChatMember, (pid, member.id)) is not None
        assert kwargs['commit'] is False
        raise RuntimeError('隔离测试：发送失败')
    monkeypatch.setattr(chat, 'send_message', fail_send)
    with pytest.raises(RuntimeError):
        send_creation(db, row, owner.id, ProgressChatDelivery(send_to_chat=True, user_ids=[member.id]))
    db.rollback()
    assert db.get(AnnotationProject, project_id) is None
    assert db.query(AnnotationChatMember).count() == 0
    assert db.query(ChatProjectMessage).count() == 0
    assert db.query(AppNotification).count() == 0


def test_save_without_delivery_does_not_create_members_or_messages(chat_env):
    db, (owner, member, _) = chat_env
    from models import AnnotationChatMember, ChatProjectMessage
    from annotation_creation_chat import send_creation
    from annotation_progress_chat import ProgressChatDelivery
    row = project(db, owner)
    send_creation(db, row, owner.id, ProgressChatDelivery(send_to_chat=False, user_ids=[member.id]))
    assert db.query(AnnotationChatMember).count() == 0
    assert db.query(ChatProjectMessage).count() == 0


@pytest.mark.parametrize('emergency', [False, True])
def test_registration_merges_overview_and_mentions_and_reopening_does_not_resend(chat_env, monkeypatch, emergency):
    from annotation_creation_chat import send_creation
    from annotation_progress_chat import after_commit
    from annotation_schemas import AnnotationProjectCreate
    from models import ChatProjectMessage, ChatProjectMention, Client, Consultation
    from project_delivery import WARNING
    from routers.annotation_chat import start
    db, (owner, manager, extra) = chat_env
    row = project(db, owner)
    row.client = Client(id=uuid4(), client_code='CLIENT-TEST', client_name='客户', manager_contact='13800001234')
    row.client_manager_id = manager.id
    row.potential_demand = '500 小时'
    row.task_description = '测试任务'
    row.consultation_id = uuid4()
    db.add(Consultation(id=row.consultation_id, consultation_code='EQ-TEST', consultation_type='标注项目',
                        project_intake={'_project_supplement': '登记说明 13800001234'}))
    db.commit()
    monkeypatch.setattr('annotation_language_evidence.project_evidence_fields',
                        lambda *_: [('语种人才储备与转写评估', '西班牙语（拉丁美洲） 99.54%')])
    delivery = AnnotationProjectCreate(chat_delivery={
        'send_to_chat': True, 'include_project_recipients': True, 'emergency_notice': emergency,
        'user_ids': [owner.id, manager.id if emergency else extra.id], 'audience': [f'user:{extra.id}'],
    }).chat_delivery
    send_creation(db, row, owner.id, delivery)
    assert len(db.info['progress_chat_events']) == 1
    db.commit()
    after_commit(db)
    start(row.id, db, owner)
    start(row.id, db, manager)
    message = db.query(ChatProjectMessage).one()
    assert message.content_json['type'] == 'annotation_creation'
    assert (WARNING in message.content_json['title']) is emergency
    assert message.content.count('【登记时自动发送】') == 1
    assert message.content.count('西班牙语（拉丁美洲） 99.54%') == 1
    assert message.content.count('潜在需求量：500 小时') == 1
    assert message.content.count('登记说明 [联系方式受限]') == 1
    assert '13800001234' not in str(message.content_json)
    mentions = db.query(ChatProjectMention).filter_by(message_id=message.id).all()
    assert len(mentions) == 2
    assert {entry.mentioned_user_id for entry in mentions} == {manager.id, extra.id}


def test_registration_all_mentions_only_group_members(chat_env):
    from annotation_creation_chat import send_creation
    from annotation_progress_chat import CreationChatDelivery
    from chat_default_participant_models import AnnotationChatDefaultParticipant
    from models import AnnotationChatMember, ChatProjectMention, ChatProjectMessage
    db, (owner, default_member, outsider) = chat_env
    row = project(db, owner)
    db.add(AnnotationChatDefaultParticipant(user_id=default_member.id, updated_by=owner.id))
    db.commit()
    send_creation(db, row, owner.id, CreationChatDelivery(send_to_chat=True, audience=['all']))
    assert db.get(AnnotationChatMember, (row.id, outsider.id)) is None
    assert db.query(ChatProjectMessage).one().event_data['mention_all'] is True
    assert db.query(ChatProjectMention).one().mentioned_user_id == default_member.id


def test_delivery_cannot_bypass_existing_conversation_membership(chat_env):
    db, (owner, member, outsider) = chat_env
    from fastapi import HTTPException
    from models import AnnotationChatMember, ChatProjectMessage
    from annotation_progress_chat import enqueue, ProgressChatDelivery
    row = project(db, owner)
    db.add(AnnotationChatMember(project_id=row.id, user_id=outsider.id, last_read_sequence=0)); db.commit()
    with pytest.raises(HTTPException) as error:
        enqueue(db, row.id, owner.id, ProgressChatDelivery(send_to_chat=True, user_ids=[member.id]), track='creation', note='隔离测试', effective_on=None)
    assert error.value.status_code == 404
    assert db.get(AnnotationChatMember, (row.id, owner.id)) is None
    assert db.get(AnnotationChatMember, (row.id, member.id)) is None
    assert db.query(ChatProjectMessage).count() == 0
