"""ONLYOFFICE 鉴权、签名和共享临时会话；仅隔离数据库。"""
import asyncio
from io import BytesIO
from starlette.datastructures import UploadFile
from jose import jwt
from fastapi import HTTPException
import pytest
from test_chat_participant_access import environment
import file_preview_office as office


def test_office_signed_session_and_no_auth_bypass(environment,monkeypatch):
    db,users=environment
    monkeypatch.setenv('ANNOTATION_OFFICE_SERVER_ORIGIN','https://office.example.test')
    monkeypatch.setenv('ANNOTATION_OFFICE_PUBLIC_ORIGIN','https://app.example.test')
    monkeypatch.setenv('FILE_PREVIEW_OFFICE_JWT_SECRET','x'*40)
    result=asyncio.run(office.create_session(UploadFile(BytesIO(b'doc-test'),filename='测试.docx'),users[0],db))
    config=result['config'];assert config['editorConfig']['mode']=='view' and config['document']['permissions']['edit'] is False
    from urllib.parse import urlsplit,parse_qs
    url=urlsplit(config['document']['url']);token=parse_qs(url.query)['token'][0];identity=url.path.split('/')[-1]
    assert office.content(identity,token,db).body==b'doc-test'
    with pytest.raises(HTTPException):office.content(identity,'fake',db)
    with pytest.raises(HTTPException):office.content('other',token,db)
    with pytest.raises(HTTPException):office.content(identity,config['token'],db)
    assert jwt.decode(config['token'],'x'*40,algorithms=['HS256'])['document']['key']==identity


def test_office_missing_configuration_is_explicit(monkeypatch):
    monkeypatch.delenv('FILE_PREVIEW_OFFICE_JWT_SECRET',raising=False);monkeypatch.delenv('ANNOTATION_OFFICE_JWT_SECRET',raising=False)
    with pytest.raises(HTTPException) as error:office.settings()
    assert error.value.status_code==503
