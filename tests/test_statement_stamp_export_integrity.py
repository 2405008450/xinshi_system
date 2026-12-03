"""在隔离SQLite证明印章由导出环境决定，并阻止预览/导出印章不一致。"""
from io import BytesIO
import pytest
from pypdf import PdfReader
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup,imported
from models import AppUser
from routers import auth
from customer_statements import ensure_export_stamp
from fastapi import HTTPException


@pytest.mark.parametrize('format',['pdf','excel'])
def test_formal_preview_cannot_silently_export_without_stamp_for_any_account(setup,monkeypatch,format):
    http,db,clients,_,owner,_,_=setup
    monkeypatch.setenv('APP_ENV','production')
    state=imported(setup,['2026-10']);board=state['documents'][0]
    assert board['statement']['stamp_image']
    member=db.query(AppUser).filter_by(username='member').one()
    params={'revision':state['revision'],'board_ids':[board['id']],'expected_stamp':True}
    for actor in [owner,member]:
        http.app.dependency_overrides[auth.get_current_user]=lambda actor=actor:actor
        monkeypatch.setenv('APP_ENV','production')
        response=http.get(f'/translation-statement-workspaces/{clients[0].id}/{format}',params=params)
        assert response.status_code==200,response.text
        if format=='pdf':assert any(page.images for page in PdfReader(BytesIO(response.content)).pages)
        monkeypatch.setenv('APP_ENV','development')
        response=http.get(f'/translation-statement-workspaces/{clients[0].id}/{format}',params=params)
        assert response.status_code==409 and '当前导出服务未加载印章' in response.text
        # 开发环境合法的无章演示导出仍可使用；不能通过保护检查泄露正式印章。
        params['expected_stamp']=False
        response=http.get(f'/translation-statement-workspaces/{clients[0].id}/{format}',params=params)
        assert response.status_code==200
        if format=='pdf':assert not any(page.images for page in PdfReader(BytesIO(response.content)).pages)
        params['expected_stamp']=True


def test_export_guard_preserves_source_and_never_invents_or_replaces_a_stamp():
    missing={'stamp_image':None,'private_settings_available':False}
    with pytest.raises(HTTPException):ensure_export_stamp(missing,True)
    assert missing=={'stamp_image':None,'private_settings_available':False}
    custom={'stamp_image':'existing-custom-image'}
    ensure_export_stamp(custom,True)
    assert custom['stamp_image']=='existing-custom-image'
