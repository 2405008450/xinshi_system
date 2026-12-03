"""说明只写入隔离财务 JSON，不修改项目价格或泄露内部说明到客户单据。"""
from copy import deepcopy
import json

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import business_finance as business
import business_finance_source as sources
from tests.test_business_finance_workspace import seed
from tests.test_chat_participant_access import environment


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_notes_partial_save_clear_and_statement_visibility(environment,monkeypatch,module):
    db,users=environment;actor=users[0]
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    _,annotation,recruitment=seed(db);project=annotation if module=='annotation' else recruitment
    before=deepcopy(business.record(db,module,project.id).payload)
    saved=business.save_notes(module,project.id,business.NotesWrite(revision=0,explanation='内部议价，不给客户'),db,actor)
    assert saved['payload']['explanation']=='内部议价，不给客户'
    assert saved['payload']['settlement']==before['settlement']
    saved=business.save_notes(module,project.id,business.NotesWrite(revision=1,customer_explanation='客户核对说明'),db,actor)
    assert saved['payload']['rates']==before['rates']
    assert saved['payload']['explanation']=='内部议价，不给客户'
    assert saved['payload']['settlement']['customer_explanation']=='客户核对说明'
    token=sources.MODULE.set(module)
    try:lines=sources.lines(project,saved['payload'],'legacy')
    finally:sources.MODULE.reset(token)
    assert lines and all(row['remarks']=='客户核对说明' for row in lines)
    assert '内部议价' not in json.dumps(lines,ensure_ascii=False)
    with pytest.raises(HTTPException) as conflict:
        business.save_notes(module,project.id,business.NotesWrite(revision=1,explanation='旧窗口覆盖'),db,actor)
    assert conflict.value.status_code==409
    cleared=business.save_notes(module,project.id,business.NotesWrite(revision=2,explanation='',customer_explanation=''),db,actor)
    assert cleared['payload']['explanation']=='' and cleared['payload']['settlement']['customer_explanation']==''
    history=business.latest(db,module,project.id)
    assert history.before['_ledger']['explanation']=='内部议价，不给客户'
    assert history.after['_ledger']['explanation']==''


def test_notes_require_write_permission_and_valid_partial_fields(environment,monkeypatch):
    db,users=environment;_,_,project=seed(db)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:False)
    with pytest.raises(HTTPException) as denied:
        business.save_notes('recruitment',project.id,business.NotesWrite(revision=0,explanation='说明'),db,users[0])
    assert denied.value.status_code==403
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    for values in ({'revision':0},{'revision':0,'explanation':None}):
        with pytest.raises(HTTPException) as invalid:business.save_notes('recruitment',project.id,business.NotesWrite(**values),db,users[0])
        assert invalid.value.status_code==422
    with pytest.raises(ValidationError):business.NotesWrite(revision=0,explanation='x'*5001)
    with pytest.raises(ValidationError):business.NotesWrite(revision=0,rates=[])
