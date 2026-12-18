"""客户梳理的联系人预览与合并。只写入目标客户，事务和操作记录由调用方统一处理。"""
import re
from html import unescape
from types import SimpleNamespace

from fastapi import HTTPException
from pydantic import ValidationError

import client_contact_people as people
from schemas import ClientContactPersonInput


_FIELDS = {
    "name": "联系人", "job_title": "职位", "department": "部门", "company": "所在公司",
    "contact_method": "联系方式", "company_wechat": "所在微信（即公司手机）", "description": "说明",
}
_PRIVATE = {"contact_method", "company_wechat"}


def _visible(db, record):
    allowed = db.info.get("client_contacts_visible", False)
    return {key: record.get(key) or "" for key in _FIELDS if allowed or key not in _PRIVATE}


def _read(db, client):
    rows = [p for p in people.owner_rows(db, client) if p.is_active] if people.ready(db) else []
    legacy = (client.client_manager or "").strip()
    # 沿用档案窗口的旧主联系人回退规则。临时载体避免把未脱敏资料挂到响应对象。
    owner = SimpleNamespace(contact_names=[legacy] if legacy else [], manager_contact=client.manager_contact)
    people.attach_details(db, owner, rows)
    return owner.contact_people


def contacts(db, client) -> list[dict]:
    return [_visible(db, item) for item in _read(db, client)]


def plain_text(value):
    text = unescape(str(value if value is not None else "")).strip()
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", "", text, flags=re.I | re.S)
    text = re.sub(r"</?[a-z][\w:-]*(?:\s+[^<>]*)?/?>", "", text, flags=re.I)
    text = re.sub(r"!?\[[^\[\]\n]*\]\(screenshot://[^\s)]*\)", "[截图]", text, flags=re.I)
    text = re.sub(r"\[[^\[\]\n]*\]\(discussion-file://[^\s)]*\)", "[附件]", text, flags=re.I)
    text = re.sub(r"(?:screenshot|discussion-file)://[^\s)]*", "[附件]", text, flags=re.I)
    text = re.sub(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", "", text, flags=re.I)
    return text.replace("<", "＜").replace(">", "＞").strip()


def contact_label(record) -> str:
    return plain_text(record.get("name")) or "联系人"


def contact_display(record) -> str:
    return "\n".join(f"{label}：{text}" for field, label in _FIELDS.items()
                     if (text := plain_text(record.get(field))))


def _conflict(record, field):
    raise HTTPException(409, f"同名联系人「{contact_label(record)}」的{_FIELDS[field]}不同，"
                             "请先核对资料。如为不同人员，请先修改姓名以便区分。")


def _method(line):
    # 与 ClientContactMethods.vue 一致，预设类型兼容半角冒号，其他类型用全角冒号。
    match = re.match(r"^([^：:]+)([：:])\s*(.+)$", line)
    if match:
        kind = match[1].strip().casefold()
        if match[2] == "：" or kind in ("手机", "邮箱", "微信", "固话", "whatsapp"):
            return kind, match[3].strip()
    if re.fullmatch(r"\S+@\S+", line):
        return "邮箱", line
    if re.fullmatch(r"(?:\+?86[- ]?)?1\d{10}", line):
        return "手机", line
    return "", line


def _merge_methods(current, incoming):
    before = {_method(line.strip()) for line in current["contact_method"].splitlines() if line.strip()}
    after = {_method(line.strip()): line for line in incoming.splitlines() if line.strip()}
    # 同一类型有共同值时，可并入另一份档案里多登记的号码。完全不同则需要人工核实。
    shared = {kind for kind, _ in before.intersection(after)}
    for kind, _ in after:
        if kind not in shared and any(old == kind for old, _ in before):
            _conflict(current, "contact_method")
    additions = [line for key, line in after.items() if key not in before]
    return "\n".join(filter(None, [current["contact_method"], *additions]))


def _combine(current, incoming):
    for key, value in incoming.items():
        if key == "name" or not value.strip():
            continue
        existing = current[key]
        if not existing.strip():
            current[key] = value
        elif existing.strip() == value.strip():
            continue
        elif key == "contact_method":
            current[key] = _merge_methods(current, value)
        elif key == "description":
            # 整块保留原说明及其中带签名的截图和附件引用，重复合并时不再追加。
            if f"\n{value}\n" not in f"\n{existing}\n":
                current[key] = f"{existing}\n{value}"
        else:
            _conflict(current, key)


def _plan(db, original, records):
    merged = {item["name"].strip().casefold(): _visible(db, item) for item in original}
    for item in records:
        incoming = _visible(db, item)
        key = incoming["name"].strip().casefold()
        if key in merged:
            _combine(merged[key], incoming)
        else:
            merged[key] = incoming
    if len(merged) > 100:
        raise HTTPException(409, "合并后将超过每个客户最多 100 位联系人的限制，请减少选择。")
    try:
        return [ClientContactPersonInput(**item) for item in merged.values()]
    except ValidationError as error:
        field = error.errors()[0]["loc"][0]
        raise HTTPException(409, f"合并后的联系人{_FIELDS[field]}不符合填写要求，请核对内容或长度。") from None


def plan_contacts(db, target, records) -> list[dict]:
    return [_visible(db, item.model_dump()) for item in _plan(db, _read(db, target), records)]


def merge_contacts(db, target, records, actor_id) -> int:
    """返回新增或补全的联系人数。actor_id 由上层用于整次梳理留痕。"""
    db.query(type(target).id).filter_by(id=target.id).with_for_update().one()
    original = _read(db, target)
    planned = _plan(db, original, records)
    changed = sum(i >= len(original) or _visible(db, original[i]) != _visible(db, item.model_dump())
                  for i, item in enumerate(planned))
    if not changed:
        return 0
    if not db.info.get("client_contacts_visible", False):
        # 旧主联系人首次转为名录时也要保留原号码。隐藏字段只采信目标数据库原值，
        # 新增联系人一律留空，不带入来源档案或同名已停用联系人的联系方式。
        for i, item in enumerate(planned):
            previous = original[i] if i < len(original) else {}
            item.contact_method = previous.get("contact_method") or ""
            item.company_wechat = previous.get("company_wechat") or ""
    try:
        people.replace_details(db, target, planned, system_transfer=True)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    db.flush()
    return changed
