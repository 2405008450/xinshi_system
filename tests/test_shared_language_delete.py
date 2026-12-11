from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_chat_participant_access import environment


def test_delete_shared_language_hides_catalog_but_preserves_history_and_requires_write(environment):
    from database import get_db
    from routers.auth import get_current_user
    from routers.project_languages import router, read_languages
    from routers.interpretation_projects import read_languages as interpretation_languages
    from interpretation_models import InterpretationLanguage, InterpretationLanguageAlias
    from models import RolePermission, TranslationProject, UserRole
    db, (owner, *_) = environment
    now = datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None)
    system = InterpretationLanguage(id=uuid4(), label='测试预置语种', language_type='language', is_custom=False, is_active=True, created_at=now, updated_at=now)
    custom = InterpretationLanguage(id=uuid4(), label='测试自定义语种', language_type='language', is_custom=True, is_active=True, created_at=now, updated_at=now)
    alias = InterpretationLanguageAlias(id=uuid4(), language_id=system.id, alias='测试别名', normalized_alias='测试别名', alias_type='other', is_active=True)
    history = TranslationProject(id=uuid4(), order_no='TP-LANGUAGE-HISTORY', language_pair='测试预置语种→测试自定义语种')
    db.add_all([system, custom, alias, history]); db.commit()
    app = FastAPI(); app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: owner
    with TestClient(app) as client:
        assert client.delete(f'/projects/languages/{system.id}').status_code == 403
        assert system.is_active
        role = db.query(UserRole).filter(UserRole.user_id == owner.id).first()
        db.add(RolePermission(id=uuid4(), role_id=role.role_id, permission_code='projects:write')); db.commit()
        for language in [system, custom]:
            assert client.delete(f'/projects/languages/{language.id}').status_code == 204
            assert client.delete(f'/projects/languages/{language.id}').status_code == 204
        assert client.delete(f'/projects/languages/{uuid4()}').status_code == 404
    db.expire_all()
    assert not db.get(InterpretationLanguage, system.id).is_active
    assert db.get(InterpretationLanguage, system.id).updated_by == owner.id
    assert db.get(InterpretationLanguageAlias, alias.id) is not None
    assert db.get(TranslationProject, history.id).language_pair == '测试预置语种→测试自定义语种'
    assert read_languages(db=db, include_inactive=False, keyword=None, limit=500) == []
    assert interpretation_languages(db=db, include_inactive=False) == []
    assert len(read_languages(db=db, include_inactive=True, keyword=None, limit=500)) == 2
