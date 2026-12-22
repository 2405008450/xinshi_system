"""客户转换只跑内存 SQLite，无外连或实际消息。"""
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

from tests.test_chat_participant_access import environment
from client_conversions import Conversion, convert, adjust, overview, detail
from client_name_history import ClientNameHistory, read_history
from client_contact_people import replace_details
from translation_customer_type import save_client
from models import Client
from schemas import ClientContactPersonInput


@pytest.fixture()
def customer(environment):
    db, users = environment
    db.autoflush = False
    owner = Client(id=uuid4(), client_name="小林", client_short_name="小林",
                   client_code="CL-TEST", remarks="原有备注")
    db.add(owner)
    db.flush()
    save_client(db, owner, "个人客户")
    replace_details(db, owner, [ClientContactPersonInput(name="小林", contact_method="test@example.invalid",
                    company_wechat="演示手机", department="采购部")])
    db.commit()
    return db, users[0], owner


def to_entity(customer):
    db, user, owner = customer
    state = overview(owner.id, db)
    data = Conversion(version=state["version"], direction="person_to_entity", customer_type="企业客户",
                      client_short_name="演示", client_name="演示有限公司", full_address="演示路一号", reason="核对委托方")
    return data, convert(owner.id, data, db, user)


def test_conversions_and_privacy(customer):
    db, user, owner = customer
    data, result = to_entity(customer)
    assert result["current"]["contact_names"] == ["小林"]
    assert result["current"]["contact_people"][0]["company_wechat"] == "演示手机"
    assert result["current"]["contact_people"][0]["contact_method"] == "test@example.invalid"
    assert owner.remarks == "原有备注"
    with pytest.raises(HTTPException) as err:
        convert(owner.id, data, db, user)
    assert err.value.status_code == 409
    new = Conversion(version=result["version"], direction="entity_to_entity", customer_type="NGO",
                     client_short_name="公益", client_name="演示公益组织",
                     contact_people=[ClientContactPersonInput(name="小林"), ClientContactPersonInput(
                         name="小张", department="行政与财务部", contact_method="12345")])
    result = convert(owner.id, new, db, user)
    assert not result["current"]["contact_people"][0].get("company_wechat")
    assert not result["items"][1]["can_adjust"]
    record = UUID(result["items"][0]["id"])
    assert detail(owner.id, record, db)["before"]["full_address"] == "演示路一号"
    with pytest.raises(HTTPException):
        detail(uuid4(), record, db)
    personal = Conversion(version=result["version"], direction="entity_to_person", customer_type="个人客户",
                          client_short_name="小张", client_name="小张", source_contact="小张")
    with pytest.raises(HTTPException):
        convert(owner.id, personal.model_copy(update={"source_contact": "其他客户"}), db, user)
    result = convert(owner.id, personal, db, user)
    assert len(result["items"]) == 3
    assert result["current"]["contact_names"] == ["小张"]
    assert owner.manager_contact == "12345" and owner.client_code == "CL-TEST"
    assert result["current"]["contact_people"][0]["department"] == "行政与财务部"
    assert all(row["actor_name"] == user.full_name and row["occurred_at"].endswith("+08:00") for row in result["items"])
    db.info["client_contacts_visible"] = False
    assert "test@example.invalid" not in str(detail(owner.id, record, db))
    assert "12345" not in str(overview(owner.id, db))
    public = read_history(owner.id, "", 1, 10, db, user)
    assert public["total"] == 3 and "contact_people" not in str(public)


def test_adjust_rollback_and_idempotence(customer, monkeypatch):
    import client_conversion_sync as sync
    import client_conversion_chat as chat

    db, user, owner = customer
    _, result = to_entity(customer)
    key = UUID(result["items"][0]["id"])
    sent = []
    def business(db, client_id, old, new, **kw):
        assert (client_id, old, new) == (owner.id, "小林", "演示")
        owner.remarks = "模拟暂存"
        db.flush()
        return {"模拟": 1}
    def fail(*args, **kwargs):
        raise RuntimeError()
    monkeypatch.setattr(sync, "adjust_business_names", business)
    monkeypatch.setattr(chat, "adjust_client_chats", fail)
    monkeypatch.setattr(chat, "publish_client_chat_adjustment", lambda db: sent.append(True))
    with pytest.raises(RuntimeError):
        adjust(owner.id, key, db, user)
    assert owner.remarks == "原有备注" and not sent
    monkeypatch.setattr(chat, "adjust_client_chats", lambda *a, **kw: {"chat_count": 2, "notified_chat_id": "demo"})
    for i in range(2):
        item = adjust(owner.id, key, db, user)["items"][0]
        assert not item["can_adjust"] and item["adjustment"]["chat_count"] == 2
    assert sent == [True]
    assert db.query(ClientNameHistory).count() == 2
    assert read_history(owner.id, "", 1, 10, db, user)["total"] == 1


def test_restricted_writer_can_transfer_but_cannot_read_or_inject_methods(customer):
    db, user, owner = customer
    db.info["client_contacts_visible"] = False
    _, result = to_entity(customer)
    assert "test@example.invalid" not in str(result) and "演示手机" not in str(result)
    assert result["current"]["contact_names"] == ["小林"]
    data = Conversion(version=result["version"], direction="entity_to_entity", customer_type="企业客户",
                      client_name="另一家公司", client_short_name="另一家",
                      contact_people=[dict(name="小林", contact_method="不允许写入")])
    with pytest.raises(HTTPException) as exc:
        convert(owner.id, data, db, user)
    assert exc.value.status_code == 403
    person = Conversion(version=result["version"], direction="entity_to_person", customer_type="个人客户",
                        source_contact="小林", client_name="小林", client_short_name="小林")
    converted = convert(owner.id, person, db, user)
    assert "test@example.invalid" not in str(converted)
    db.info["client_contacts_visible"] = True
    contact = overview(owner.id, db)["current"]["contact_people"][0]
    assert contact["contact_method"] == "test@example.invalid" and contact["company_wechat"] == "演示手机"


def test_legacy_person_and_latest_adjustment_only(customer):
    db, user, owner = customer
    owner.client_short_name = "林先生"
    db.commit()
    _, result = to_entity(customer)
    assert result["current"]["contact_names"] == ["林先生"]
    assert result["current"]["contact_people"][0]["contact_method"] == "test@example.invalid"
    record = UUID(result["items"][0]["id"])
    personal = Conversion(version=result["version"], direction="entity_to_person", customer_type="个人客户",
                          source_contact="林先生", client_name="林先生", client_short_name="林先生")
    convert(owner.id, personal, db, user)
    with pytest.raises(HTTPException) as exc:
        adjust(owner.id, record, db, user)
    assert exc.value.status_code == 409
