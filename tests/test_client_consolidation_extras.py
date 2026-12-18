"""客户梳理只复制通用要求和开票档案，在内存 SQLite 中验证。"""
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

import client_consolidation_extras as extras
from annotation_progress_time import business_now
from customer_requirements import CustomerRequirement, entries_query
from invoice_parties import ClientInvoiceProfile, InvoiceParty
from models import Client, TranslationProject
from system_change_audit import SystemChangeAudit, bind_actor
from tests.test_chat_participant_access import environment


@pytest.fixture
def clients(environment):
    db, users = environment
    rows = [Client(id=uuid4(), client_code=code, client_name=code) for code in ("来源甲", "来源乙", "目标")]
    db.add_all(rows)
    db.commit()
    return db, users[0], *rows


def test_general_only_preserves_signed_attachments_and_deduplicates_across_clients(clients):
    db, user, a, b, target = clients
    project = TranslationProject(id=uuid4(), order_no="TP-A", project_name="来源项目", client_id=a.id,
                                 customer_requirement_special="未写入通用要求的项目内容")
    db.add(project)
    attachment = f"![截图](screenshot://{uuid4()}#{'a' * 64})"
    now = business_now()
    records = [
        ("translation", "customerRequirementProfessional", "参照附件\n" + attachment),
        ("interpretation", "interpreterSpecialRequirements", "母语要求"),
        ("annotation", "potentialDemand", attachment),
        ("recruitment", "remarks", "已有要求"),
        ("translation", "customerRequirementProfessional", "修订后的术语规范"),
        ("interpretation", "taskDescription", "项目任务"),
        ("recruitment", "jobDescription", "项目岗位"),
    ]
    for i, (module, field, content) in enumerate(records):
        db.add(CustomerRequirement(client_id=a.id, module=module, field=field, content=content,
                                   added_at=now - timedelta(days=10-i), source_project_id=project.id,
                                   source_order_no=project.order_no))
    db.add(CustomerRequirement(client_id=b.id, module="translation", field="customerRequirementProfessional",
                               content=" 参照附件\r\n" + attachment))
    db.add(CustomerRequirement(client_id=target.id, module="recruitment", field="remarks", content="已有要求"))
    db.commit()
    bind_actor(db, user)
    items = extras.items(db, a, user)
    assert len(items) == 5
    assert len({x["section"] for x in items}) == 4
    assert all(x["multiple"] and x["selectable"] and x["value"] for x in items)
    assert attachment in json.dumps(items, ensure_ascii=False)
    assert all("screenshot://" not in x["value"] for x in items)
    chosen = [(a, item) for item in items] + [(b, extras.items(db, b, user)[0])]
    preview = extras.process(db, target, chosen, user)
    assert len(preview) == 4 and all(x["source_code"] == a.client_code for x in preview)
    assert not db.new and not db.dirty and db.query(SystemChangeAudit).count() == 0
    assert db.query(CustomerRequirement).filter_by(client_id=target.id).count() == 1

    assert extras.process(db, target, chosen, user, save=True) == preview
    assert extras.process(db, target, chosen, user, save=True) == []
    first, second = entries_query(db, target.id, "translation").all()
    assert first.content == records[4][2] and second.content == records[0][2]
    assert second.source_order_no is None and second.source_project_id is None
    assert project.client_id == a.id
    assert db.query(CustomerRequirement).filter_by(client_id=a.id).count() == len(records)
    assert db.query(SystemChangeAudit).filter_by(actor_id=user.id, resource=CustomerRequirement.__tablename__).count() == 4
    db.rollback()
    assert db.query(CustomerRequirement).filter_by(client_id=target.id).count() == 1


def test_invoice_whole_party_keeps_target_defaults_and_one_revision(clients):
    db, user, a, b, target = clients
    primary = InvoiceParty(title="目标原有", tax_number="原税号").model_dump()
    extra = InvoiceParty(title="甲", tax_number="甲税号", bank="甲银行", bank_account="0123").model_dump()
    source_data = {"title": "不选这套", "_parties": [{"title": "不选这套"}, extra],
                   "_subject_keys": ["shanghai"], "_invoice_type": "paper_normal"}
    row = ClientInvoiceProfile(client_id=target.id, subject_key="guangzhou", invoice_kind="special", revision=3,
                               data={**primary, "_subject_keys": ["guangzhou"], "_invoice_type": "paper_special"})
    db.add_all([row, ClientInvoiceProfile(client_id=a.id, data=source_data, subject_key="shanghai"),
                ClientInvoiceProfile(client_id=b.id, data=extra)])
    db.commit()
    bind_actor(db, user)
    chosen = [(a, extras.items(db, a, user)[1]), (b, extras.items(db, b, user)[0])]
    preview = extras.process(db, target, chosen, user)
    assert len(preview) == 1 and "银行账号：0123" in preview[0]["after"]
    assert row.revision == 3 and "_parties" not in row.data and not db.dirty
    assert extras.process(db, target, chosen, user, save=True) == preview
    # SQLite 的 DateTime 在重新查询时会丢掉时区，先核对写入值。
    assert row.updated_at.utcoffset() == timedelta(hours=8)
    assert extras.process(db, target, chosen, user, save=True) == []
    assert row.revision == 4 and row.updated_by == user.id
    assert row.data["_parties"] == [primary, extra] and row.data["title"] == "目标原有"
    assert row.subject_key == "guangzhou" and row.invoice_kind == "special"
    assert row.data["_subject_keys"] == ["guangzhou"] and row.data["_invoice_type"] == "paper_special"
    assert db.get(ClientInvoiceProfile, a.id).data == source_data
    assert db.query(SystemChangeAudit).filter_by(actor_id=user.id).one().resource == "client_invoice_profile"
    db.rollback()
    assert db.get(ClientInvoiceProfile, target.id).revision == 3


@pytest.mark.parametrize("empty_profile", [False, True])
def test_first_party_becomes_default_only_when_blank(clients, empty_profile):
    db, user, a, b, target = clients
    if empty_profile:
        db.add(ClientInvoiceProfile(client_id=target.id, data={"_invoice_type": "electronic_special"}))
    for source in (a, b):
        db.add(ClientInvoiceProfile(client_id=source.id, data={"title": source.client_name},
                                    subject_key="guangzhou", invoice_kind="special"))
    db.commit()
    selected = [(c, extras.items(db, c, user)[0]) for c in (a, b)]
    changes = extras.process(db, target, selected, user, save=True)
    assert len(changes) == 2
    row = db.get(ClientInvoiceProfile, target.id)
    assert row.data["title"] == a.client_name
    assert [p["title"] for p in row.data["_parties"]] == [a.client_name, b.client_name]
    assert row.invoice_kind is None and row.subject_key is None
    assert row.data.get("_invoice_type") == ("electronic_special" if empty_profile else None)


def test_limits_fail_before_any_partial_write(clients):
    db, user, a, _, target = clients
    parties = [{"title": str(i)} for i in range(30)]
    db.add(ClientInvoiceProfile(client_id=target.id, data={"title": "0", "_parties": parties}))
    db.add(ClientInvoiceProfile(client_id=a.id, data={"title": "超出数量"}))
    db.add(CustomerRequirement(client_id=a.id, module="translation", field="remarks", content="不得写入"))
    db.add(CustomerRequirement(client_id=a.id, module="recruitment", field="remarks", content="长" * 10001))
    db.commit()
    items = extras.items(db, a, user)
    selected = [(a, x) for x in items if x["selectable"]]
    for save in (False, True):
        with pytest.raises(HTTPException) as exc:
            extras.process(db, target, selected, user, save=save)
        assert exc.value.status_code == 409
        with pytest.raises(HTTPException) as exc:
            extras.process(db, target, [(a, x) for x in items if not x["selectable"]], user, save=save)
        assert exc.value.status_code == 422
        assert not db.new and not db.dirty and not db.query(CustomerRequirement).filter_by(client_id=target.id).count()
