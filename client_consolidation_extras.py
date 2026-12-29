"""客户梳理中的通用要求和开票档案。调用方负责客户读写授权、选择项重建及事务。"""
from datetime import timedelta

from fastapi import HTTPException
from pydantic import ValidationError

import customer_requirements as requirements
import invoice_parties as invoices
from annotation_progress_time import business_now
from client_consolidation_contacts import plain_text
from models import Client


_MODULES = {
    "translation": "笔译", "interpretation": "口译", "annotation": "标注", "recruitment": "招聘", 'development': '开发/AI',
}
_FIELDS = {
    "customerRequirementProfessional": "客户专业要求",
    "customerRequirementSpecial": "客户特殊要求",
    "interpreterSpecialRequirements": "客户要求",
    "potentialDemand": "（潜在）需求量",
    "remarks": "补充说明",
}
_INVOICE_FIELDS = {
    "title": "开票抬头 / 公司名称", "tax_number": "纳税人识别号", "address": "注册地址",
    "phone": "注册电话", "bank": "开户银行", "bank_account": "银行账号",
    "email": "收票邮箱", "remarks": "开票备注",
}


def _parties(profile):
    if not profile:
        return []
    # 历史档案只有顶层抬头。新版窗口也以顶层为准，其他抬头从 _parties[1] 开始。
    try:
        primary = invoices.party_value(profile)
        others = (profile.data.get("_parties") or [])[1:]
        return [primary, *(invoices.InvoiceParty.model_validate(p).model_dump() for p in others)]
    except (ValidationError, TypeError, AttributeError):
        raise HTTPException(422, "开票资料格式有误，请先在客户档案中核对开票信息。") from None


def _party_text(party):
    return "\n".join(f"{label}：{text}" for field, label in _INVOICE_FIELDS.items()
                     if (text := plain_text(party[field])))


def items(db, client, user) -> list[dict]:
    requirements.require_storage(db)
    invoices.require_ready(db)
    result = []
    model = requirements.CustomerRequirement
    rows = db.query(model).filter_by(client_id=client.id).order_by(model.added_at, model.id)
    for row in rows:
        # 与通用要求面板可见字段一致，不读取各项目本身的任务或岗位职责。
        if row.field not in requirements.PROJECT_FIELDS.get(row.module, {}):
            continue
        value = plain_text(row.content)
        if value:
            result.append({
                "key": f"extra:requirement:{row.id}", "section": f"通用要求 · {_MODULES[row.module]}",
                "label": _FIELDS[row.field], "value": value, "multiple": True,
                "selectable": len(row.content.strip()) <= 10000,
                "raw": {"module": row.module, "field": row.field, "content": row.content.strip()},
            })
    profile = db.get(invoices.ClientInvoiceProfile, client.id)
    for i, party in enumerate(_parties(profile), 1):
        value = _party_text(party)
        if value:
            result.append({
                "key": f"extra:invoice:{profile.revision}:{i}", "section": "开票资料",
                "label": f"客户开票信息 {i}", "value": value, "multiple": True,
                "selectable": True, "raw": party,
            })
    return result


def _requirement_key(module, field, content):
    return module, field, content.strip().replace("\r\n", "\n")


def _write_profile(db, target, profile, parties, user, now):
    if not profile:
        profile = invoices.ClientInvoiceProfile(client_id=target.id, revision=0)
        db.add(profile)
    # 保留本客户的内部配置。开票主体、发票类型和订单开票选择均不参加梳理。
    profile.data = {**(profile.data or {}), **parties[0], "_parties": parties}
    profile.revision += 1
    profile.updated_by = user.id
    profile.updated_at = now


def process(db, target, chosen, user, *, save=False) -> list[dict]:
    """仅接受由服务端 items 生成的选项。所有校验通过后才追加，外层统一提交并记录梳理历史。"""
    if not chosen:
        return []
    if save:
        if not db.query(Client.id).filter_by(id=target.id).with_for_update().first():
            raise HTTPException(404, "目标客户不存在")
    model = requirements.CustomerRequirement
    seen = set()
    if any(item["key"].startswith("extra:requirement:") for _, item in chosen):
        requirements.require_storage(db)
        seen = {_requirement_key(*row) for row in db.query(model.module, model.field, model.content)
                .filter_by(client_id=target.id)}
    parties = []
    profile = None
    if any(item["key"].startswith("extra:invoice:") for _, item in chosen):
        invoices.require_ready(db)
        query = db.query(invoices.ClientInvoiceProfile).filter_by(client_id=target.id)
        profile = (query.with_for_update().populate_existing() if save else query).first()
        parties = _parties(profile)

    changes = []
    additions = []
    invoice_changed = False
    for source, item in chosen:
        if source.id == target.id:
            raise HTTPException(422, "来源客户不能与目标客户相同")
        raw = item["raw"]
        if item["key"].startswith("extra:requirement:"):
            module, field, content = raw["module"], raw["field"], raw["content"]
            if (field not in requirements.PROJECT_FIELDS.get(module, {})
                    or not content or len(content) > 10000):
                raise HTTPException(422, "要求类别无效、内容为空或单条内容超过 10000 字")
            key = _requirement_key(module, field, content)
            if key in seen:
                continue
            seen.add(key)
            additions.append(raw)
            label = item["label"]
        elif item["key"].startswith("extra:invoice:"):
            if any(all(p[k].strip() == raw[k].strip() for k in _INVOICE_FIELDS) for p in parties):
                continue
            if parties and not any(value.strip() for value in parties[0].values()):
                parties[0] = raw
                index = 1
            else:
                parties.append(raw)
                index = len(parties)
            if len(parties) > 30:
                raise HTTPException(409, "目标客户的开票资料最多保留 30 组，请减少选择。")
            label = f"客户开票信息 {index}" + ("（默认）" if index == 1 else "")
            invoice_changed = True
        else:
            raise HTTPException(422, "无法识别所选的客户资料，请刷新后重试")
        changes.append({"section": item["section"], "label": label, "source_code": source.client_code,
                        "before": "", "after": item["value"]})

    if save and changes:
        now = business_now()
        # 原文中的附件签名须完整保留。新记录不引用其他客户的订单，避免建立跨客户项目关联。
        for i, raw in enumerate(additions):
            db.add(model(client_id=target.id, added_at=now + timedelta(microseconds=i), **raw))
        if invoice_changed:
            _write_profile(db, target, profile, parties, user, now)
        db.flush()
    return changes
