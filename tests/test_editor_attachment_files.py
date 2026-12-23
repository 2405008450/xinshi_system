"""通用附件只使用隔离数据库，不连接业务数据库。"""
from uuid import UUID
from urllib.parse import unquote

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_chat_participant_access import environment
from editor_attachment_files import pack_attachment, unpack_attachment, MAX_ATTACHMENT_BYTES


@pytest.mark.parametrize('name', ['合同.doc', '合同.DOCX', '报价.xls', '报价.xlsx', '资料.pdf', '附件.zip', '画稿.ai', '资料.rar', '资料.7z', '说明.md'])
def test_file_round_trip_name_type_and_bytes(name):
    content = b'original bytes\x00\xff'
    body, mime, filename = unpack_attachment(pack_attachment(content, '../' + name))
    assert body == content and filename == name and '/' in mime


def test_reject_empty_oversize_and_unsupported():
    for name, body in [('file.docx', b''), ('file.pdf', b'x' * (MAX_ATTACHMENT_BYTES + 1)), ('file.exe', b'x'), ('file.docx.exe', b'x')]:
        with pytest.raises(ValueError):
            pack_attachment(body, name)


def test_authenticated_upload_download_retains_names_and_permissions(environment):
    from routers.editor_screenshots import router
    from database import get_db
    from routers.auth import get_current_user
    from editor_screenshot_models import EditorScreenshot, EditorScreenshotBlob
    import editor_screenshot_service as service
    db, (owner, other, *_) = environment
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: owner
    client = TestClient(app)
    for options, name in [({}, '客户合同.docx'), ({}, '项目报价.xlsx'), ({}, '资料.pdf'), ({}, '归档.zip'),
                          ({'retention': 'chat'}, '记忆库.tmx'), ({'chat_attachment': 'true'}, '词库.tbx')]:
        response = client.post('/editor-screenshots/file', data=options, files={'file': (name, b'original bytes', 'application/octet-stream')})
        assert response.status_code == 201, response.text
        saved = response.json()
        uid = UUID(saved['id'])
        assert service.valid_references(saved['reference']) == {uid}
        result = client.get('/editor-screenshots/' + saved['id'])
        assert result.status_code == 200 and result.content == b'original bytes'
        assert unquote(result.headers['X-Editor-Attachment-Name']) == name
        assert result.headers['content-disposition'].startswith('attachment;')
        assert db.get(EditorScreenshotBlob, db.get(EditorScreenshot, uid).blob_sha256).content_type == 'application/x-xinshi-attachment'
        app.dependency_overrides[get_current_user] = lambda: other
        assert client.get('/editor-screenshots/' + saved['id']).status_code == 403
        app.dependency_overrides[get_current_user] = lambda: owner


def test_mail_attachment_position_and_actual_mime_attachment(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import mail_inline_image_service as service
    import mail_service
    from test_mail_inline_images import _FakeSmtp, _settings
    from uuid import uuid4
    uid = uuid4()
    resource = SimpleNamespace(id=uid, original_name='合同.docx', storage_name='document.docx', content_type='application/octet-stream')
    (tmp_path / resource.storage_name).write_bytes(b'actual office bytes')
    monkeypatch.setattr(service, 'get_mail_inline_image_dir', lambda: tmp_path)
    body, parts = service.prepare_inline_mail(f'<p>说明一</p><a data-mail-image-id="{uid}">合同.docx</a><p>说明二</p>', '', [resource])
    assert body.index('说明一') < body.index('合同.docx') < body.index('说明二')
    assert 'href="cid:' in body
    monkeypatch.setattr(mail_service.smtplib, 'SMTP', _FakeSmtp)
    mail_service.send_text_email(to_emails=['test@example.com'], subject='附件测试', body='说明', html_body=body,
        inline_images=parts, message_id='<attachment-test@example.com>', settings=_settings())
    files = list(_FakeSmtp.last_message.iter_attachments())
    assert len(files) == 1 and files[0].get_filename() == '合同.docx'
    assert files[0].get_payload(decode=True) == b'actual office bytes'
    with pytest.raises(ValueError):
        service.sanitize_body_html(f'<a data-mail-image-id="{uuid4()}">越权</a>', '', [resource])
