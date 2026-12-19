"""合同附件使用隔离 SQLite。"""
from io import BytesIO
from urllib.parse import unquote
from uuid import UUID

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import Image
import pytest

import editor_screenshot_service as attachments
from contract_attachments import validate_contract_files
from editor_screenshot_models import EditorScreenshot
from tests.test_chat_participant_access import environment


@pytest.fixture
def files_api(environment, monkeypatch):
    from routers.editor_screenshots import router
    from database import get_db
    from routers.auth import get_current_user
    db, users = environment
    monkeypatch.setattr('routers.auth.get_user_permission_codes',
                        lambda db, uid: ['clients:write'] if uid == users[0].id else ['projects:read'])
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: users[0]
    return TestClient(app), db, users


def test_contract_files_preserve_names_order_and_originals(files_api):
    client, db, (owner, *_) = files_api
    image = BytesIO()
    Image.new('RGB', (40, 20), 'red').save(image, 'PNG')
    samples = [('合同 #1&+2.pdf', b'%PDF-1.4\n%%EOF'), ('原件.png', image.getvalue()), ('附件.docx', b'word')]
    refs = []
    for name, body in samples:
        res = client.post('/editor-screenshots/contract-file', files={'file': (name, body)})
        assert res.status_code == 201, res.text
        saved = res.json()
        ref = saved['reference']
        uid = UUID(saved['id'])
        assert attachments.valid_references(ref) == {uid}
        assert unquote(ref.split('&name=')[1]) == name
        image_row = db.get(EditorScreenshot, uid)
        assert image_row.retention_kind == 'business' and image_row.expires_at is None
        download = client.get('/editor-screenshots/' + saved['id'])
        assert download.status_code == 200 and download.content == body
        assert unquote(download.headers['X-Editor-Attachment-Name']) == name
        refs.append(ref)
    assert validate_contract_files(db, refs, actor_id=owner.id) == refs
    db.info['number_actor'] = owner.id
    assert validate_contract_files(db, [refs[1], refs[0], refs[1]]) == [refs[1], refs[0]]
    assert validate_contract_files(db, [refs[1].split('&name=')[0] + '&name=another.exe']) == [refs[1]]
    assert validate_contract_files(db, []) == []


def test_only_business_files_with_access_can_be_saved(files_api):
    client, db, (owner, member, *_) = files_api
    from routers.auth import get_current_user
    res = client.post('/editor-screenshots/contract-file', files={'file': ('合同.pdf', b'%PDF-1.4\n%%EOF')})
    ref = res.json()['reference']
    uid = UUID(res.json()['id'])
    client.app.dependency_overrides[get_current_user] = lambda: member
    assert client.post('/editor-screenshots/contract-file', files={'file': ('other.pdf', b'x')}).status_code == 403
    assert client.get('/editor-screenshots/' + str(uid)).status_code == 403
    with pytest.raises(HTTPException) as denied:
        validate_contract_files(db, [ref], actor_id=member.id)
    assert denied.value.status_code == 403
    assert validate_contract_files(db, [ref], actor_id=member.id, existing=[ref]) == [ref]
    grant, _ = attachments.grant(db, member.id, {uid})
    db.info['editor_screenshot_grants'] = [grant]
    assert validate_contract_files(db, [ref], actor_id=member.id) == [ref]
    assert client.get('/editor-screenshots/' + str(uid), headers={'X-Screenshot-Grants': grant}).status_code == 200
    chat = attachments.save_file(db, owner.id, b'notes', 'chat.doc', retention='chat')
    for bad in [chat['reference'], ref.split('#')[0], 'file://local', ' ', None]:
        with pytest.raises(HTTPException) as invalid:
            validate_contract_files(db, [bad], actor_id=owner.id)
        assert invalid.value.status_code == 422


@pytest.mark.parametrize('filename', ['not-a-scan.png', 'not-a-document.exe'])
def test_contract_rejects_invalid_upload(files_api, filename):
    client, _, _ = files_api
    res = client.post('/editor-screenshots/contract-file', files={'file': (filename, b'invalid')})
    assert res.status_code == 422
