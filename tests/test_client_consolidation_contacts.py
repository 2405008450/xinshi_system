"""客户梳理联系人回归，仅使用内存 SQLite。"""
from uuid import uuid4

import pytest
from fastapi import HTTPException

from client_consolidation_contacts import contact_display, contact_label, contacts, merge_contacts, plan_contacts
from client_contact_people import replace_details
from models import Client
from schemas import ClientContactPersonInput
from tests.test_chat_participant_access import environment


@pytest.fixture
def pair(environment):
    db, users = environment
    db.autoflush = False
    db.info["client_contacts_visible"] = True
    source, target = [Client(id=uuid4(), client_code=code, client_name=code) for code in ("FROM", "TO")]
    db.add_all([source, target])
    db.flush()
    return db, users[0].id, source, target


def _save(db, owner, *records):
    replace_details(db, owner, [ClientContactPersonInput(**item) for item in records])
    db.flush()


def test_preview_merge_preserves_order_fields_and_signed_attachments(pair):
    db, actor, source, target = pair
    photo = f"![截图](screenshot://{uuid4()}#{'c' * 64})"
    document = f"[附件](discussion-file://{uuid4()})"
    _save(db, target, {"name": "Ann", "contact_method": "手机：123", "description": photo},
          {"name": "保留", "company": "原公司", "company_wechat": "公司手机03"})
    _save(db, source, {"name": "ann", "job_title": "经理", "department": "市场部", "company": "新公司",
                       "contact_method": "手机:123\n手机：456\n邮箱：a@example.org\n其他：其他值",
                       "company_wechat": "公司手机01", "description": document},
          {"name": "新联系人", "description": "新增", "contact_method": "微信：abc"},
          {"name": "未选中", "description": "不合并"})
    db.commit()
    original = contacts(db, target)
    source_before = contacts(db, source)
    selected = source_before[:2]
    expected = plan_contacts(db, target, selected)
    assert contacts(db, target) == original
    assert [item["name"] for item in expected] == ["Ann", "保留", "新联系人"]
    assert expected[0] == dict(selected[0], name="Ann", description=f"{photo}\n{document}",
                               contact_method="手机：123\n手机：456\n邮箱：a@example.org\n其他：其他值")
    assert expected[1] == original[1]
    assert expected[2] == selected[1]
    assert merge_contacts(db, target, selected, actor) == 2
    db.expire_all()
    assert target.client_manager is None and target.manager_contact == "手机：123"
    assert contacts(db, target) == expected
    assert merge_contacts(db, target, selected, actor) == 0
    assert contacts(db, source) == source_before
    db.rollback()
    assert contacts(db, target) == original


def test_legacy_both_sides_and_omitted_inactive_contacts(pair):
    db, actor, source, target = pair
    target.client_manager, target.manager_contact = "旧名", "原号码"
    source.client_manager, source.manager_contact = "新名", "新号码"
    db.flush()
    assert contacts(db, source) == contacts(db, target) == []
    _save(db, target, {"name": "旧名", "contact_method": "原号码"})
    _save(db, source, {"name": "新名", "contact_method": "新号码"})
    assert merge_contacts(db, target, contacts(db, source), actor) == 1
    assert [row["contact_method"] for row in contacts(db, target)] == ["原号码", "新号码"]
    _save(db, target, {"name": "旧名", "contact_method": "原号码"})
    assert [row["name"] for row in contacts(db, target)] == ["旧名"]


@pytest.mark.parametrize(("key", "first", "second"), [
    ("company", "甲", "乙"), ("job_title", "主任", "经理"), ("department", "客户部", "人事部"),
    ("company_wechat", "公司手机1", "公司手机2"), ("contact_method", "手机:123", "手机：456"),
    ("contact_method", "a@example.org", "邮箱：b@example.org"), ("contact_method", "111", "222"),
])
def test_conflicts_block_entire_merge_before_any_mutation(pair, key, first, second):
    db, actor, source, target = pair
    _save(db, target, {"name": "甲", key: first})
    _save(db, source, {"name": "新增"}, {"name": "甲", key: second})
    before = contacts(db, target)
    for operation in (lambda: plan_contacts(db, target, contacts(db, source)),
                      lambda: merge_contacts(db, target, contacts(db, source), actor)):
        with pytest.raises(HTTPException) as error:
            operation()
        assert error.value.status_code == 409 and "同名联系人" in error.value.detail
        assert contacts(db, target) == before


def test_restricted_source_never_copies_or_exposes_private_fields(pair):
    db, actor, source, target = pair
    _save(db, source, {"name": "甲", "company_wechat": "来源微信", "contact_method": "手机：222", "company": "新公司"},
          {"name": "乙", "company_wechat": "其他微信", "contact_method": "手机：333"})
    _save(db, target, {"name": "甲", "company_wechat": "目标微信", "contact_method": "手机：111"},
          {"name": "乙", "company_wechat": "已停用", "contact_method": "手机：444"})
    _save(db, target, {"name": "甲", "company_wechat": "目标微信", "contact_method": "手机：111"})
    unfiltered = contacts(db, source)
    db.info["client_contacts_visible"] = False
    assert all("company_wechat" not in item and "contact_method" not in item for item in contacts(db, source))
    preview = plan_contacts(db, target, unfiltered)
    assert "手机" not in str(preview) and "微信" not in str(preview)
    assert merge_contacts(db, target, unfiltered, actor) == 2
    assert contacts(db, target) == preview
    db.info["client_contacts_visible"] = True
    first, second = contacts(db, target)
    assert first["company"] == "新公司"
    assert (first["contact_method"], first["company_wechat"]) == ("手机：111", "目标微信")
    assert (second["contact_method"], second["company_wechat"]) == ("", "")


def test_restricted_legacy_target_keeps_phone_when_converted_to_directory(pair):
    db, actor, source, target = pair
    source.client_manager, source.manager_contact = "甲", "来源号码"
    target.client_manager, target.manager_contact = "乙", "历史号码"
    db.flush()
    assert contacts(db, source) == contacts(db, target) == []
    _save(db, target, {"name": "乙", "contact_method": "历史号码"})
    _save(db, source, {"name": "甲", "contact_method": "来源号码"})
    db.info.pop("client_contacts_visible")
    assert merge_contacts(db, target, contacts(db, source), actor) == 1
    db.info["client_contacts_visible"] = True
    assert [item["contact_method"] for item in contacts(db, target)] == ["历史号码", ""]


def test_display_is_plain_text_and_omits_internal_ids():
    uid = str(uuid4())
    item = {"name": " 甲 ", "job_title": "", "department": "测试部", "id": uid,
            "description": f"<img src=x>![截图](screenshot://{uid}#{'a' * 64}) [附件](discussion-file://{uid})"}
    assert contact_label(item) == "甲"
    preview = contact_display(item)
    assert "测试部" in preview and "职位" not in preview
    assert "[截图]" in preview and "[附件]" in preview
    assert "<" not in preview and uid not in preview and "a" * 64 not in preview


def test_long_descriptions_never_truncated(pair):
    db, actor, source, target = pair
    _save(db, target, {"name": "甲", "description": "原" * 5000})
    _save(db, source, {"name": "甲", "description": "加"})
    with pytest.raises(HTTPException) as error:
        merge_contacts(db, target, contacts(db, source), actor)
    assert "说明" in error.value.detail
    assert contacts(db, target)[0]["description"] == "原" * 5000
