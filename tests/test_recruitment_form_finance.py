from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import event

import business_finance as finance
from recruitment_models import RecruitmentProject
from recruitment_service import create_recruitment_project
from routers.recruitment_projects import RecruitmentCreateWithFinance
from tests.test_chat_participant_access import environment


def test_finance_draft_saved_with_project(environment, monkeypatch):
    db, (actor, _, _) = environment
    monkeypatch.setattr('permission_service.user_has_permission', lambda *args: True)

    @event.listens_for(db, 'before_flush')
    def fill_ids(session, *_):
        for obj in session.new:
            if hasattr(obj, 'id') and obj.id is None:
                obj.id = uuid4()

    preview = finance.recruitment_draft(position_title='英语译员', headcount=2, db=db, user=actor)
    assert db.query(RecruitmentProject).count() == 0
    draft = preview['payload']
    draft.update(salary_pricing=False, explanation='招聘财务暂存')
    draft['rates'][0]['amount'] = '250'
    payload = RecruitmentCreateWithFinance(position_title='英语译员', headcount_min=2, finance_draft=draft)
    payload.finance_draft.revision = 1
    with pytest.raises(HTTPException, match='财务数据已更新'):
        create_recruitment_project(db, payload, actor.id)
    db.rollback()
    assert db.query(RecruitmentProject).count() == 0
    payload.finance_draft.revision = 0
    saved = create_recruitment_project(db, payload, actor.id)
    record = finance.record(db, 'recruitment', saved.id)
    assert record.revision == 1
    assert record.payload['explanation'] == '招聘财务暂存'
    assert record.payload['rates'][0]['quantity'] == '2'
