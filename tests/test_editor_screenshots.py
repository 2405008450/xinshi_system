"""统一截图的授权、到期和去重测试；仅连接隔离内存数据库。"""
from datetime import timedelta
from io import BytesIO
from uuid import UUID,uuid4
import pytest
from PIL import Image as PILImage
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
from test_chat_participant_access import environment,project
import editor_screenshot_service as service
from editor_screenshot_models import EditorScreenshot as Image,EditorScreenshotBlob as Blob


def png():
    buf=BytesIO();PILImage.new('RGB',(32,32),'blue').save(buf,'PNG');return buf.getvalue()


def test_project_chat_preserves_inline_rich_text_screenshots():
    from project_chat_crud import normalize_rich_text_json, rich_text_to_plain
    references = [service.signed_reference(uuid4()), service.signed_reference(uuid4())]
    nodes = []
    for text, reference in zip(('说明一', '说明二'), references):
        nodes.append({'type': 'paragraph', 'content': [{'type': 'text', 'text': text}]})
        nodes.append({'type': 'image', 'attrs': {'src': reference}})
    document = normalize_rich_text_json({'type': 'doc', 'content': nodes}, chat_images=True)
    plain = rich_text_to_plain(document)
    assert plain.index('说明一') < plain.index(references[0]) < plain.index('说明二') < plain.index(references[1])
    assert service.valid_references(plain) == {UUID(reference.split('://')[1].split('#')[0]) for reference in references}


def test_owner_grants_expire_and_are_account_scoped(environment):
    db,(owner,member,other)=environment
    saved=service.save_image(db,owner.id,png(),'image/png');uid=UUID(saved['id'])
    assert service.permitted_ids(db,owner.id,{uid})=={uid}
    assert not service.permitted_ids(db,member.id,{uid})
    token,_=service.grant(db,member.id,{uid})
    assert service.permitted_ids(db,member.id,{uid},[token])=={uid}
    assert not service.permitted_ids(db,other.id,{uid},[token])
    from editor_screenshot_models import EditorScreenshotGrant
    db.get(EditorScreenshotGrant,UUID(token)).expires_at=service.now()-timedelta(seconds=1);db.commit()
    assert not service.permitted_ids(db,member.id,{uid},[token])


def test_dedup_retention_promote_and_purge_do_not_delete_business_copy(environment):
    db,(owner,*_)=environment
    chat=service.save_image(db,owner.id,png(),'image/png','chat')
    business=service.save_image(db,owner.id,png(),'image/png','chat')
    service.promote_business_references(db,{UUID(business['id'])});db.commit()
    assert db.query(Blob).count()==1
    chatrow=db.get(Image,UUID(chat['id']));chatrow.expires_at=service.now()-timedelta(seconds=1);db.commit()
    service.cleanup(db)
    assert db.get(Image,chatrow.id).blob_sha256 is None
    assert db.get(Image,UUID(business['id'])).blob_sha256 and db.query(Blob).count()==1
    promoted=service.save_image(db,owner.id,png(),'image/png','chat')
    service.promote_business_references(db,{UUID(promoted['id'])});db.commit();db.expire_all()
    assert db.get(Image,UUID(promoted['id'])).expires_at is None


def test_only_expired_chat_bytes_removed_and_bad_images_rejected(environment):
    db,(owner,*_)=environment
    saved=service.save_image(db,owner.id,png(),'image/png','chat')
    db.get(Image,UUID(saved['id'])).expires_at=service.now()-timedelta(days=1);db.commit()
    service.cleanup(db)
    assert db.query(Image).count()==1 and db.query(Blob).count()==0
    with pytest.raises(ValueError):service.save_image(db,owner.id,b'notimage','image/png')


def test_cleanup_at_ninety_days(environment, monkeypatch):
    db, (owner, *_) = environment
    start = service.now()
    monkeypatch.setattr(service, 'now', lambda: start)
    uid = UUID(service.save_image(db, owner.id, png(), 'image/png', 'chat')['id'])
    for age in (30, 89, 90):
        monkeypatch.setattr(service, 'now', lambda age=age: start + timedelta(days=age))
        service.cleanup(db)
        assert bool(db.get(Image, uid).blob_sha256) == (age < 90)


def test_chat_image_requires_exact_message_and_participation(environment):
    db,(owner,member,outsider)=environment
    from models import ChatProjectMessage,AnnotationChatMember
    row=project(db,owner)
    db.add(AnnotationChatMember(project_id=row.id,user_id=member.id,last_read_sequence=0))
    image=service.save_image(db,owner.id,png(),'image/png','chat')
    message=ChatProjectMessage(id=uuid4(),annotation_project_id=row.id,sender_user_id=owner.id,sender_name='owner',content=image['reference'],message_type='user',sequence_no=1,created_at=service.now().replace(tzinfo=None))
    db.add(message);db.commit();uid=UUID(image['id'])
    service.check_chat_reference(db,member,uid,message.id)
    with pytest.raises(HTTPException):service.check_chat_reference(db,outsider,uid,message.id)
    with pytest.raises(HTTPException):service.check_chat_reference(db,member,uuid4(),message.id)
    from routers.editor_screenshots import capabilities
    assert capabilities(db, member)['chatRetentionDays'] == 90
    shot = db.get(Image, uid)
    assert shot.expires_at - shot.created_at == timedelta(days=90)
    message.created_at = (service.now() - timedelta(days=89)).replace(tzinfo=None)
    db.commit()
    service.check_chat_reference(db, member, uid, message.id)
    message.created_at = (service.now() - timedelta(days=90)).replace(tzinfo=None)
    db.commit()
    with pytest.raises(HTTPException) as error:service.check_chat_reference(db,member,uid,message.id)
    assert error.value.status_code==410


def test_middleware_blocks_foreign_reference_and_encoded_reflection(environment,monkeypatch):
    db,(owner,member,*_)=environment
    import editor_screenshot_middleware as middleware
    monkeypatch.setattr(middleware,'engine',db.get_bind())
    monkeypatch.setattr('routers.auth.get_user_from_token_value',lambda session,token:session.get(type(owner),owner.id if token=='owner' else member.id))
    app=FastAPI();app.add_middleware(middleware.EditorScreenshotMiddleware)
    @app.post('/business')
    def echo(body:dict):return body
    @app.get('/business')
    def get():return {'content':reference}
    reference=service.save_image(db,owner.id,png(),'image/png')['reference']
    client=TestClient(app)
    for value in (reference,reference.replace('screenshot','\\u0073creenshot')):
        assert client.post('/business',json={'content':value},headers={'Authorization':'Bearer member'}).status_code==403
    response=client.get('/business',headers={'Authorization':'Bearer member'})
    token=response.headers['x-screenshot-grant']
    assert client.post('/business',json={'content':reference},headers={'Authorization':'Bearer member','X-Screenshot-Grants':token}).status_code==200
    assert client.post('/business',json={'content':reference},headers={'Authorization':'Bearer owner'}).status_code==200
    # 旧版接口即使反射或保存了他人的图片编号，没有服务端签名也不能取得授权。
    reference=reference.split('#')[0]
    assert 'x-screenshot-grant' not in client.get('/business',headers={'Authorization':'Bearer member'}).headers


def test_upload_and_download_endpoints_and_expired_placeholder(environment):
    db,(owner,member,*_)=environment
    from routers.editor_screenshots import router
    from routers.auth import get_current_user
    from database import get_db
    app=FastAPI();app.include_router(router)
    app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[get_current_user]=lambda:owner
    client=TestClient(app)
    response=client.post('/editor-screenshots',files={'file':('screen.png',png(),'image/png')},data={'retention':'chat'})
    assert response.status_code==201
    uid=response.json()['id'];path=f'/editor-screenshots/{uid}'
    assert client.get(path).headers['content-type'].startswith('image/png')
    assert client.get(path).content == png()
    app.dependency_overrides[get_current_user]=lambda:member
    assert client.get(path).status_code==403
    token,_=service.grant(db,member.id,{UUID(uid)})
    assert client.get(path,headers={'X-Screenshot-Grants':token}).status_code==200
    db.get(Image,UUID(uid)).expires_at=service.now()-timedelta(seconds=1);db.commit()
    assert client.get(path,headers={'X-Screenshot-Grants':token}).status_code==410


def test_chat_upload_limits_capabilities_and_business_policy(environment):
    db, (owner, *_) = environment
    from routers.editor_screenshots import router
    from routers.auth import get_current_user
    from database import get_db
    from chat_image_policy import ORIGINAL_MAX_BYTES, UPLOAD_MAX_BYTES
    app = FastAPI(); app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: owner
    client = TestClient(app)
    caps = client.get('/editor-screenshots/capabilities').json()
    assert caps['maxBytes'] == 2 * 1024 * 1024
    assert caps['chatMaxUploadBytes'] == UPLOAD_MAX_BYTES
    assert caps['chatOriginalMaxBytes'] == ORIGINAL_MAX_BYTES
    original = png()
    large = original + b'\0' * (ORIGINAL_MAX_BYTES + 1 - len(original))
    response = client.post('/editor-screenshots', files={'file': ('large.png', large, 'image/png')}, data={'retention': 'chat'})
    assert response.status_code == 201
    assert response.json()['contentType'] == 'image/webp'
    assert response.json()['size'] <= ORIGINAL_MAX_BYTES
    assert client.post('/editor-screenshots', files={'file': ('large.png', large, 'image/png')}).status_code == 413
    assert client.post('/editor-screenshots', files={'file': ('large.png', b'x' * (UPLOAD_MAX_BYTES + 1), 'image/png')}, data={'retention': 'chat'}).status_code == 413
    business = service.save_image(db, owner.id, original, 'image/png')
    assert business['contentType'] == 'image/jpeg'  # 非聊天仍沿用邮件图片归一化。


@pytest.mark.parametrize('scope', ['annotation', 'direct', 'translation', 'discussion'])
def test_chat_file_entries_preserve_original_bytes(environment, scope):
    import asyncio
    from types import SimpleNamespace
    from starlette.datastructures import UploadFile
    from starlette.requests import Request
    from chat_common_handlers import upload_chat_file
    from chat_screenshot_storage import read_attachment
    from models import ChatProjectAttachment
    db, (owner, *_) = environment
    data = png()
    result = asyncio.run(upload_chat_file(SimpleNamespace(require_project=lambda *args: None), scope, uuid4(),
        Request({'type': 'http', 'headers': []}), UploadFile(BytesIO(data), filename='original.png'), db, owner))
    assert result['content_type'] == 'image/png' and result['file_size'] == len(data)
    assert read_attachment(db, db.get(ChatProjectAttachment, result['id'])).body == data


def test_chat_attachments_use_shared_blob_and_workflow_images_are_not_expired(environment):
    db,(owner,*_)=environment
    from chat_screenshot_storage import save_attachment,read_attachment,check_retention
    from models import ChatProjectAttachment
    row=save_attachment(db,owner,png(),'screen.png')
    assert row.storage_name.startswith('screenshot:') and read_attachment(db,row).body
    business=ChatProjectAttachment(id=uuid4(),uploaded_by=owner.id,storage_name='workflow.png',original_name='work.png',content_type='image/png',file_size=100,created_at=(service.now()-timedelta(days=100)).replace(tzinfo=None))
    db.add(business);db.commit()
    check_retention(db,business)
    from models import ChatProjectMessage,ChatProjectMessageAttachment
    from workflow_models import WorkflowHandoverAttachment
    message=ChatProjectMessage(id=uuid4(),sender_user_id=owner.id,sender_name='owner',content='旧交接图片',message_type='user',created_at=(service.now()-timedelta(days=90)).replace(tzinfo=None))
    db.add(message);db.flush()
    db.add_all([ChatProjectMessageAttachment(id=uuid4(),message_id=message.id,attachment_id=business.id),WorkflowHandoverAttachment(id=uuid4(),request_id=uuid4(),attachment_id=business.id)])
    db.commit();check_retention(db,business)


def test_rich_documents_accept_only_authenticated_screenshot_nodes():
    from annotation_notice_schemas import validate_tiptap_document
    from annotation_ops_schemas import ArrangementDailyNoteWrite
    from resource_request_schemas import ResourceRequestDailyNoteWrite
    document={'type':'doc','content':[{'type':'image','attrs':{'src':f'screenshot://{uuid4()}','alt':'截图'}}]}
    assert validate_tiptap_document(document)==document
    ArrangementDailyNoteWrite(content_json=document)
    ResourceRequestDailyNoteWrite(content_json=document)
    document['content'][0]['attrs']['src']='https://example.com/foreign.png'
    with pytest.raises(ValueError):validate_tiptap_document(document)


def test_expired_chat_image_cannot_be_promoted_back_to_permanent(environment):
    db,(owner,*_)=environment
    saved=service.save_image(db,owner.id,png(),'image/png','chat');uid=UUID(saved['id'])
    assert service.valid_references(saved['reference'])=={uid}
    assert not service.valid_references(saved['reference'].split('#')[0])
    row=db.get(Image,uid);row.expires_at=service.now()-timedelta(seconds=1);db.commit()
    service.promote_business_references(db,{uid});db.commit();db.expire_all()
    assert db.get(Image,uid).retention_kind=='chat'


def test_rotated_screenshot_key_verifies_only_known_signatures(monkeypatch):
    from project_chat_crud import normalize_rich_text_json
    uid = uuid4()
    previous = uuid4().hex
    monkeypatch.setenv('SCREENSHOT_SIGNING_KEY', previous)
    monkeypatch.delenv('SCREENSHOT_PREVIOUS_SIGNING_KEY', raising=False)
    old = service.signed_reference(uid)
    monkeypatch.setenv('SCREENSHOT_SIGNING_KEY', uuid4().hex)
    current = service.signed_reference(uid)
    assert current != old and not service.valid_references(old)
    monkeypatch.setenv('SCREENSHOT_PREVIOUS_SIGNING_KEY', previous)
    assert service.valid_references(old) == service.valid_references(current) == {uid}
    assert service.signed_reference(uid) == current
    assert not service.valid_references(old.replace(str(uid),str(uuid4())))
    service.validate_ordered_screenshots(f'![截图]({old})')
    doc = {'type':'doc','content':[{'type':'paragraph','content':[
        {'type':'image','attrs':{'src':old}}, {'type':'image','attrs':{'src':old+'extra'}}]}]}
    images = normalize_rich_text_json(doc,chat_images=True)['content'][0]['content']
    assert [node['attrs']['src'] for node in images] == [old]


def test_separate_backend_instances_share_image_bytes_and_grants(environment, monkeypatch, tmp_path):
    """不同工作目录、独立请求会话共享数据库，无需复制各实例的 uploads 目录。"""
    from fastapi import Depends, Request
    from sqlalchemy.orm import Session
    from database import get_db
    from routers.auth import get_current_user
    from routers.editor_screenshots import router
    import editor_screenshot_middleware as middleware

    db, (owner, member, outsider) = environment
    engine = db.get_bind()
    user_ids = {'owner': owner.id, 'member': member.id, 'outsider': outsider.id}
    monkeypatch.setattr(middleware, 'engine', engine)
    monkeypatch.setattr('routers.auth.get_user_from_token_value',
                        lambda session, token: session.get(type(owner), user_ids.get(token)))
    reference = ''

    def make_instance():
        app = FastAPI()
        app.add_middleware(middleware.EditorScreenshotMiddleware)
        app.include_router(router)

        def session():
            with Session(engine) as connection:
                yield connection

        def user(request: Request, connection=Depends(get_db)):
            return connection.get(type(owner), user_ids[request.headers['authorization'].removeprefix('Bearer ')])

        app.dependency_overrides[get_db] = session
        app.dependency_overrides[get_current_user] = user

        @app.get('/business-record')
        def record(current=Depends(get_current_user)):
            if current.id not in {owner.id, member.id}:
                raise HTTPException(403, '无权查看记录')
            return {'note': reference}

        return TestClient(app)

    first, second = make_instance(), make_instance()
    monkeypatch.delenv('SCREENSHOT_PREVIOUS_SIGNING_KEY', raising=False)
    monkeypatch.delenv('SCREENSHOT_SIGNING_KEY', raising=False)
    local_a, local_b = tmp_path / 'backend-a', tmp_path / 'backend-b'
    local_a.mkdir(); local_b.mkdir()
    monkeypatch.chdir(local_a)
    uploaded = first.post('/editor-screenshots', headers={'Authorization': 'Bearer owner'},
                          files={'file': ('screen.png', png(), 'image/png')})
    assert uploaded.status_code == 201
    reference = uploaded.json()['reference']
    image_id = uploaded.json()['id']
    path = f'/editor-screenshots/{image_id}'
    monkeypatch.chdir(local_b)
    assert second.get(path, headers={'Authorization': 'Bearer member'}).status_code == 403
    record = second.get('/business-record', headers={'Authorization': 'Bearer member'})
    grant = record.headers['x-screenshot-grant']
    headers = {'Authorization': 'Bearer member', 'X-Screenshot-Grants': grant}
    read_on_b = second.get(path, headers=headers)
    assert read_on_b.status_code == 200
    monkeypatch.chdir(local_a)
    read_on_a = first.get(path, headers=headers)
    assert read_on_a.status_code == 200 and read_on_a.content == read_on_b.content
    assert read_on_a.headers['cache-control'] == 'private, no-store'
    assert not list(local_a.iterdir()) and not list(local_b.iterdir())
    assert second.get('/business-record', headers={'Authorization': 'Bearer outsider'}).status_code == 403
    assert second.get(path, headers={'Authorization': 'Bearer outsider', 'X-Screenshot-Grants': grant}).status_code == 403

    # 密钥不一致时保持拒绝授权，不能为兼容多部署而绕过签名检查。
    monkeypatch.setattr('routers.auth.SECRET_KEY', 'isolated-test-different-instance-secret')
    assert 'x-screenshot-grant' not in second.get('/business-record', headers={'Authorization': 'Bearer member'}).headers

    # 两端登录密钥不同，只共享截图签名配置。
    from payment_proof_store import PaymentProofRead
    PaymentProofRead.__table__.create(engine,checkfirst=True)
    monkeypatch.setenv('SCREENSHOT_SIGNING_KEY', uuid4().hex)
    reference = service.signed_reference(image_id)
    monkeypatch.setattr('routers.auth.SECRET_KEY', uuid4().hex)
    monkeypatch.setattr('routers.auth.get_user_permission_codes',lambda *_:['finance:write'])
    db.add(PaymentProofRead(image_id=UUID(image_id),blob_sha256=db.get(Image,UUID(image_id)).blob_sha256,
                            document={'transactions':[]},read_by=owner.id))
    db.commit()
    member_headers = {'Authorization':'Bearer member'}
    history = path+'/payment-vision'
    assert second.get(history,headers=member_headers).status_code==403
    record = second.get('/business-record',headers=member_headers)
    member_headers['X-Screenshot-Grants']=record.headers['x-screenshot-grant']
    assert second.get(path,headers=member_headers).content==read_on_a.content
    assert second.get(history,headers=member_headers).json()['transactions']==[]
    assert second.get(history,headers={**member_headers,'Authorization':'Bearer outsider'}).status_code==403
    monkeypatch.setattr('routers.auth.get_user_permission_codes',lambda *_:[])
    assert second.get(history,headers=member_headers).status_code==403


def test_download_thumbnail_variant_and_etag_304(environment):
    db, (owner, *_) = environment
    from routers.editor_screenshots import router
    from routers.auth import get_current_user
    from database import get_db
    from PIL import Image as PilImage

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: owner
    client = TestClient(app)

    # 构造一张 1200x900 且体积大于 32KB 的 PNG，验证缩略图尺寸与体积显著下降。
    import random
    rng = random.Random(42)
    raw_rgb = rng.randbytes(1200 * 900 * 3)
    large_img = PilImage.frombytes('RGB', (1200, 900), raw_rgb)
    buf = BytesIO()
    large_img.save(buf, format='PNG')
    original_bytes = buf.getvalue()
    assert len(original_bytes) > 64 * 1024

    uploaded = client.post('/editor-screenshots', files={'file': ('big.png', original_bytes, 'image/png')}, data={'retention': 'chat'})
    assert uploaded.status_code == 201
    uid = uploaded.json()['id']

    thumb = client.get(f'/editor-screenshots/{uid}', params={'variant': 'thumb'})
    assert thumb.status_code == 200
    assert thumb.headers['content-type'] == 'image/webp'
    assert thumb.headers['cache-control'] == 'private, no-store'
    assert thumb.headers['vary'] == 'Authorization'
    assert thumb.headers.get('etag')
    assert len(thumb.content) < len(original_bytes) // 4
    with PilImage.open(BytesIO(thumb.content)) as parsed:
        assert max(parsed.width, parsed.height) <= 480

    # 带 ETag 再次请求时返回 304，零图片流量。
    not_modified = client.get(
        f'/editor-screenshots/{uid}',
        params={'variant': 'thumb'},
        headers={'If-None-Match': thumb.headers['etag']},
    )
    assert not_modified.status_code == 304
    assert not_modified.content == b''

    # 请求原图时 ETag 与缩略图不同且返回完整原字节。
    full = client.get(f'/editor-screenshots/{uid}')
    assert full.status_code == 200
    assert full.headers['etag'] != thumb.headers['etag']
    assert full.content == original_bytes


def test_direct_chat_screenshot_reference_allows_participants_and_isolates_outsider(environment):
    db, (owner, member, outsider) = environment
    from uuid import uuid4
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from database import get_db
    from models import ChatDirectConversation, ChatDirectMember, ChatProjectMessage
    from routers.auth import get_current_user
    from routers.editor_screenshots import router

    current_user = {'user': owner}
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: current_user['user']
    client = TestClient(app)

    uploaded = client.post('/editor-screenshots', files={'file': ('dm.png', png(), 'image/png')}, data={'retention': 'chat'})
    assert uploaded.status_code == 201
    uid = uploaded.json()['id']
    reference = uploaded.json()['reference']

    low, high = sorted((owner.id, member.id))
    conv = ChatDirectConversation(id=uuid4(), user_low_id=low, user_high_id=high)
    db.add(conv)
    db.flush()
    db.add_all([ChatDirectMember(conversation_id=conv.id, user_id=low), ChatDirectMember(conversation_id=conv.id, user_id=high)])
    from chat_time import now
    msg = ChatProjectMessage(
        id=uuid4(),
        direct_conversation_id=conv.id,
        sender_user_id=owner.id,
        sender_name=owner.full_name or owner.username,
        content=reference,
        message_type='user',
        created_at=now().replace(tzinfo=None),
    )
    db.add(msg)
    db.commit()

    for chat_kind in ('project', 'direct'):
        for viewer in (owner, member):
            current_user['user'] = viewer
            thumb = client.get(f'/editor-screenshots/{uid}', params={'chat_message_id': str(msg.id), 'chat_kind': chat_kind, 'variant': 'thumb'})
            assert thumb.status_code == 200
            full = client.get(f'/editor-screenshots/{uid}', params={'chat_message_id': str(msg.id), 'chat_kind': chat_kind})
            assert full.status_code == 200

    current_user['user'] = outsider
    denied = client.get(f'/editor-screenshots/{uid}', params={'chat_message_id': str(msg.id), 'chat_kind': 'direct', 'variant': 'thumb'})
    assert denied.status_code == 404

