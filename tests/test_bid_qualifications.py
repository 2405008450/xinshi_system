from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import JSON, MetaData, create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from business_time import business_now
from database import get_db
from models import AppUser
from routers import auth, bid_qualifications
from tools.apply_bid_qualification_migration import apply_migration


def test_qualifications(monkeypatch):
    import main
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    metadata = MetaData()
    users = AppUser.__table__.to_metadata(metadata)
    users.c.fixed_tasks.type = JSON()
    users.c.fixed_tasks.server_default = None
    users.indexes.clear()
    metadata.create_all(engine)
    with engine.begin() as conn:
        apply_migration(conn)
        apply_migration(conn)
    app = FastAPI()
    app.include_router(bid_qualifications.router)
    permissions = {"projects:read"}
    monkeypatch.setattr(auth, "user_has_permission", lambda db, uid, code: code in permissions)
    path = "/bid-qualifications"
    with Session(engine) as db, TestClient(app) as client:
        actor, person = [AppUser(id=uuid4(), username=name, password_hash="unused", fixed_tasks=[])
                         for name in ["甲", "乙"]]
        db.add_all([actor, person])
        db.commit()
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[auth.get_current_user] = lambda: actor
        data = dict(name="证书A%_", scenario="AI技术", arranger_id=str(person.id), planned_on="2026-12-31")
        assert client.post(path, json=data).status_code == 403
        permissions.add("projects:write")
        for invalid in [dict(scenario="其他"), dict(name="  "), dict(creator_id=str(person.id)),
                        dict(scenario="无效"), dict(implementer_id=str(uuid4()))]:
            assert client.post(path, json={**data, **invalid}).status_code == 422
        for scenario in ["翻译", "翻译技术", "通用技术", "其他", "AI技术"]:
            response = client.post(path, json={**data, "scenario": scenario, "custom_scenario": "政府采购"})
            assert response.status_code == 201, response.text
        assert client.get(path, params={"size": 2, "page": 2}).json()["total"] == 5
        assert client.get(path, params={"keyword": "政府采购"}).json()["total"] == 1
        assert client.get(path, params={"keyword": "Axx"}).json()["total"] == 0
        row, = client.get(path, params={"keyword": "乙 ai 甲 a%_"}).json()["items"]
        assert row["custom_scenario"] is None and row["filled_on"] == business_now().date().isoformat()
        app.dependency_overrides[auth.get_current_user] = lambda: person
        payload = {**data, "version": row["version"], "completed_on": "2027-01-01"}
        url = path + "/" + row["id"]
        assert client.put(url, json=payload).status_code == 200
        assert client.put(url, json=payload).status_code == 409
        saved, = client.get(path, params={"keyword": "ai"}).json()["items"]
        assert saved["creator"] == "甲" and saved["completed_on"] == "2027-01-01"
    engine.dispose()
