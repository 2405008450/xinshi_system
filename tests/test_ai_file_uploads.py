from uuid import UUID
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_chat_participant_access import environment
from editor_screenshot_models import EditorScreenshot as StoredFile, EditorScreenshotBlob as Blob
import editor_screenshot_service as service


def test_ai_editor_attachment_preserves_bytes_authorization_and_distinct_pdf_mime(environment):
    db,(owner,other,*_)=environment
    content=b'%PDF-1.7\nIllustrator compatible design\n%%EOF'
    pdf=service.save_invoice_file(db,owner.id,content,'pdf')
    saved=service.save_design_file(db,owner.id,content,'设计.AI')
    file=db.get(StoredFile,UUID(saved['id']));blob=db.get(Blob,file.blob_sha256)
    assert blob.content==content and blob.content_type=='application/postscript'
    assert db.query(Blob).count()==2
    assert service.permitted_ids(db,owner.id,{file.id})=={file.id}
    assert not service.permitted_ids(db,other.id,{file.id})
    with pytest.raises(ValueError):service.save_design_file(db,owner.id,b'','empty.ai')
    with pytest.raises(ValueError):service.save_design_file(db,owner.id,content,'wrong.exe')
    with pytest.raises(ValueError):service.save_design_file(db,owner.id,b'a'*(service.MAX_DESIGN_FILE_BYTES+1),'large.ai')


def test_ai_upload_and_thumbnail_read_download_as_file(environment):
    db,(owner,*_)=environment
    from routers.editor_screenshots import router
    from database import get_db
    from routers.auth import get_current_user
    app=FastAPI();app.include_router(router)
    app.dependency_overrides[get_db]=lambda:db;app.dependency_overrides[get_current_user]=lambda:owner
    client=TestClient(app);content=b'%!PS-Adobe-3.0\n%%Creator: Adobe Illustrator\n%%EOF'
    result=client.post('/editor-screenshots/design-file',files={'file':('画稿.AI',content,'application/octet-stream')},data={'retention':'business'})
    assert result.status_code==201,result.text
    saved=result.json();read=client.get('/editor-screenshots/'+saved['id'],params={'variant':'thumb'})
    assert read.status_code==200 and read.content==content
    assert read.headers['content-type']=='application/postscript'
    assert 'attachment' in read.headers['content-disposition'] and '.ai' in read.headers['content-disposition']


def test_shared_chat_and_form_attachment_allow_lists_include_ai():
    from chat_file_types import FILE_TYPES, FILE_HINT
    from company_management_attachment_service import ALLOWED_EXTENSIONS
    assert FILE_TYPES['.ai']=='application/postscript'
    assert '.ai' in ALLOWED_EXTENSIONS and 'AI' in FILE_HINT


def test_legacy_transfer_attachment_ai_upload_and_download(environment,monkeypatch,tmp_path):
    db,(owner,*_)=environment
    from routers.project_chat import router
    from database import get_db
    from routers.auth import get_current_user
    from sqlalchemy import event
    from models import ChatProjectAttachment
    from uuid import uuid4
    from chat_time import now
    # 内存fixture故意移除PostgreSQL默认值，此处模拟真实库的UUID/时间默认值。
    @event.listens_for(db,'before_flush')
    def sqlite_defaults(session,*_):
        for row in session.new:
            if isinstance(row,ChatProjectAttachment):
                if row.id is None:row.id=uuid4()
                if row.created_at is None:row.created_at=now().replace(tzinfo=None)
    monkeypatch.setenv('CHAT_STORAGE_MODE','local');monkeypatch.setenv('CHAT_UPLOAD_DIR',str(tmp_path));monkeypatch.setenv('CHAT_UPLOADS_PAUSED','false')
    app=FastAPI();app.include_router(router)
    app.dependency_overrides[get_db]=lambda:db;app.dependency_overrides[get_current_user]=lambda:owner
    client=TestClient(app);content=b'%!PS-Adobe-3.0\n%%Creator: Illustrator\n%%EOF'
    response=client.post('/project-chat/attachments',files={'file':('交接画稿.AI',content,'application/octet-stream')})
    assert response.status_code==201,response.text
    assert response.json()['content_type']=='application/postscript'
    downloaded=client.get('/project-chat/attachments/'+response.json()['id'])
    assert downloaded.status_code==200 and downloaded.content==content


def test_company_rich_text_ai_is_stored_without_image_conversion(monkeypatch,tmp_path):
    import company_management_image_service as images
    from types import SimpleNamespace
    from fastapi import UploadFile
    from io import BytesIO
    rows=[];section=SimpleNamespace(has_content=True,content_json=None)
    class Db:
        def add(self,row):row.id=UUID('11111111-1111-4111-8111-111111111111');rows.append(row)
        def flush(self):pass
        def rollback(self):pass
    monkeypatch.setattr(images,'require_section',lambda *a,**kw:section)
    monkeypatch.setattr(images,'expired_drafts',lambda *a:[])
    monkeypatch.setattr(images,'image_rows',lambda *a:SimpleNamespace(count=lambda:0))
    monkeypatch.setattr(images,'attachment_path',lambda name:tmp_path/name)
    monkeypatch.setattr(images,'commit_removed_images',lambda *a:None)
    monkeypatch.setattr(images,'serialize_attachment',lambda row:dict(id=row.id))
    content=b'%PDF-1.7\nIllustrator compatible design\n%%EOF'
    result=images._save_image(Db(),UUID(int=2),UploadFile(filename='图纸.AI',file=BytesIO(content)),UUID(int=3),content)
    assert rows[0].content_type=='application/postscript'
    assert (tmp_path/rows[0].storage_name).read_bytes()==content
    assert result['src'].endswith(str(rows[0].id))
