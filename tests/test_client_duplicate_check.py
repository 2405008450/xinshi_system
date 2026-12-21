"""客户主档新增和改名查重，使用隔离 SQLite，不访问业务库。"""
from uuid import uuid4
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event

from client_contact_people import ClientContactPerson
from client_duplicate_check import check, lock_names
from database import get_db
from models import Client, SubClient
from routers import auth, clients
from tests.test_chat_participant_access import environment


def owner(code, full, short, **values):
    return Client(id=uuid4(), client_code=code, client_name=full, client_short_name=short, **values)


@pytest.fixture
def api(environment, monkeypatch):
    db, users = environment

    @event.listens_for(db, "before_flush")
    def sqlite_ids(session, *_):
        for row in session.new:
            if isinstance(row, Client) and row.id is None:
                row.id = uuid4()

    app = FastAPI()
    app.include_router(clients.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[auth.get_current_user] = lambda: users[0]
    allowed = {"clients:read", "clients:write"}
    monkeypatch.setattr(auth, "user_has_permission", lambda db, uid, perm: perm in allowed)
    with TestClient(app) as http:
        yield db, users, http, allowed


def test_suggestions_and_access(api):
    db, _, http, allowed = api
    first = owner("IMP-DEMO", "女企业家协会", "女企业家协会")
    other = owner("CL-OLD", "其他客户", "其他企业", client_manager="陈经理", manager_contact="不要公开")
    legacy = owner("CL-LEGACY", "历史导入", "旧记录", client_manager="吴老师")
    db.add_all([first, other, legacy, ClientContactPerson(client_id=other.id, contact_name="黄女士",
                                                 normalized_name="黄女士", position=2),
                ClientContactPerson(client_id=first.id, contact_name="黄女士",
                                    normalized_name="黄女士", position=1, is_active=False)])
    db.commit()
    path = "/clients/duplicate-check"
    for params in ({"client_short_name":"广东女企协"}, {"client_name":"广东省女企业家协会"},
                   {"client_name":"协会 女企业家"}, {"client_short_name":"女企"}):
        result = http.get(path, params=params).json()
        assert result["exact_count"] == 0 and result["confirmation"] is None
        assert [item["client_code"] for item in result["items"]] == ["IMP-DEMO"]
    for params in ({"contact_names":'["黄女士"]'}, {"contact_names":["赵先生", "黄女士"]}):
        result = http.get(path, params=params).json()
        assert result["exact_count"] == 0 and result["total"] == 1
        assert result["items"][0]["reasons"] == ["客户联系人同名"]
        assert "不要公开" not in str(result)
    assert http.get(path, params={"contact_names":"陈经理"}).json()["total"] == 0
    assert http.get(path, params={"contact_names":"吴老师"}).json()["total"] == 0
    assert http.get(path).json()["items"] == []
    assert http.get(path, params={"contact_names":"[123]"}).status_code == 422
    allowed.remove("clients:read")
    assert http.get(path, params={"client_name":"协会"}).status_code == 403


def test_similarity_is_not_a_save_block_and_change_rechecks_duplicates(api):
    db, _, http, allowed = api
    first = owner("IMP-DEMO", "女企业家协会", "女企业家协会")
    db.add(first)
    db.commit()
    new = dict(client_code="CL-NEW", client_name="广东省女企业家协会", client_short_name="广东女企协")
    assert http.post("/clients/", json=new).status_code == 201
    changes = dict(client_name=new["client_name"], client_short_name=new["client_short_name"])
    result = http.get("/clients/duplicate-check", params=dict(changes, exclude_id=str(first.id))).json()
    assert result["exact_count"] == result["total"] == 1
    assert result["items"][0]["client_code"] == "CL-NEW"
    assert set(result["items"][0]["reasons"]) == {"客户全称相同", "客户简称相同"}
    path = f"/clients/{first.id}"
    blocked = http.put(path, json=changes)
    assert blocked.status_code == 409 and first.client_name == "女企业家协会"
    assert blocked.json()["detail"]["code"] == "client_duplicate"
    headers = {"X-Client-Duplicate-Confirmation":result["confirmation"]}
    allowed.remove("clients:write")
    assert http.put(path, headers=headers, json=changes).status_code == 403
    allowed.add("clients:write")
    assert http.put(path, headers=headers, json=changes).status_code == 200
    # 已有历史重名，后续只编辑其他资料时不反复要求确认。
    assert http.put(path, json=dict(changes, remarks="更新备注")).status_code == 200
    assert http.put(path, json={"remarks":"再次修改"}).status_code == 200


def test_confirmed_create_binds_both_names_actor_and_current_duplicate_set(api):
    db, users, http, _ = api
    db.add(owner("CL-A", "甲机构", "A B C"))
    db.commit()
    payload = dict(client_name="abc", client_short_name="甲一", client_code="CL-X")
    headers = {"X-Idempotency-Key":"demo-request-01"}
    response = http.post("/clients/", json=payload, headers=headers)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["exact_count"] == 1 and "已有简称" in detail["items"][0]["reasons"][0]
    key = "X-Client-Duplicate-Confirmation"
    headers[key] = detail["confirmation"]
    assert http.post("/clients/", json=dict(payload, client_short_name="甲二"), headers=headers).status_code == 409
    assert check(db, users[1].id, "abc", "甲一")["confirmation"] != headers[key]
    db.add(owner("CL-B", "甲二机构", "Ab　C"))
    db.commit()
    stale = http.post("/clients/", json=payload, headers=headers)
    assert stale.status_code == 409 and stale.json()["detail"]["exact_count"] == 2
    headers[key] = stale.json()["detail"]["confirmation"]
    confirmed = http.post("/clients/", json=payload, headers=headers)
    assert confirmed.status_code == 201
    del headers[key]
    retry = http.post("/clients/", json=payload, headers=headers)
    assert retry.status_code == 201 and retry.json()["id"] == confirmed.json()["id"]
    assert db.query(Client).count() == 3


def test_no_self_or_subclient_match_literal_names_and_priority(environment):
    db, users = environment
    first = owner("SELF", "A%_\\B", "独立档案")
    db.add_all([first, SubClient(id=uuid4(), parent_client_id=first.id, sub_client_code="DEMO.1",
                                 client_name="子企业", client_short_name="子企业")])
    db.add_all(owner(f"NEAR-{i}", f"演示机构{i}", f"演示{i}") for i in range(30))
    db.add(owner("Z-EXACT", "演示机构", "演示版"))
    db.commit()
    def find(name):
        return check(db, users[0].id, name, "", exclude_id=first.id)
    for name in ("独立档案", "子企业", "%_", ".*"):
        assert find(name)["total"] == 0
    result = find("演示机构")
    assert result["total"] == 31 and len(result["items"]) == 20 and result["exact_count"] == 1
    assert result["items"][0]["client_code"] == "Z-EXACT"
    db.add_all(owner(f"EXACT-{i}", "演示机构", f"示例{i}") for i in range(21))
    db.commit()
    result = find("演示机构")
    assert len(result["items"]) == result["exact_count"] == 22


def test_partial_rename_binds_unchanged_name_and_record(api):
    db, _, http, _ = api
    a, b = owner("CL-A", "甲公司", "甲"), owner("CL-B", "乙公司", "乙")
    db.add_all([a, b])
    db.commit()
    path = f"/clients/{a.id}"
    payload = {"client_short_name": "乙公司"}
    response = http.put(path, json=payload)
    assert response.status_code == 409
    conflict = response.json()["detail"]
    assert conflict["items"][0]["id"] == str(b.id)
    assert "已有全称" in conflict["items"][0]["reasons"][0]
    headers = {"X-Client-Duplicate-Confirmation": conflict["confirmation"]}
    # 同一组名称，创建不能复用修改时的确认值。
    create_payload = dict(payload, client_code="CL-C", client_name="甲公司")
    assert http.post("/clients/", json=create_payload, headers=headers).status_code == 409
    assert http.put(path, json=payload, headers=headers).status_code == 200
    assert a.client_name == "甲公司" and a.client_short_name == "乙公司"


def test_postgresql_name_locks_follow_the_same_order():
    db = Mock()
    db.get_bind.return_value.dialect.name = "postgresql"
    lock_names(db, "D E F", "abc")
    lock_names(db, "ABC", "def")
    lock_names(db, "DEF", "d　ef")
    calls = db.execute.call_args_list
    assert all("pg_advisory_xact_lock" in str(call.args[0]) for call in calls)
    assert [call.args[1]["name"] for call in calls] == ["abc", "def", "abc", "def", "def"]
