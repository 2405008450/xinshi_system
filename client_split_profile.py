"""客户拆分的档案资料。转移保留原标识，双选为新客户建立独立副本。"""
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import inspect

import client_contact_people as people
from client_account_manager import ClientAccountManager
from client_acquisition_source import ClientAcquisitionSource
from client_consolidation import PROFILE, REGION, STATUS, TEXTS
from client_consolidation_contacts import _visible, contact_display, contact_label, plain_text
from client_consolidation_extras import _FIELDS, _MODULES
from client_followup_actions import (
    FollowUpAction, FollowUpActionItem, FollowUpActionPlan, FollowUpItemTime,
    active_action_condition, history as record_action_item,
)
from client_followups import ClientFollowUp
from customer_requirements import CustomerRequirement
from models import ClientContact, ClientAddress, ClientCooperation
from translation_customer_type import ClientCustomerType


_BASIC = ('client_status', 'field_level1', 'field_level2')
_FIELDS_BY_SECTION = {
    '基本信息': {k: PROFILE[k] for k in _BASIC},
    '客户地域': REGION, '其他资料': TEXTS,
}


def _rows(db, model, uid, lock, *conditions):
    q = db.query(model).filter(model.client_id == uid, *conditions)
    if hasattr(model, 'id'):
        q = q.order_by(model.id)
    if lock:
        q = q.populate_existing().with_for_update(of=model)
    return q.all()


def _contacts(db, client, lock):
    rows = _rows(db, people.ClientContactPerson, client.id, lock, people.ClientContactPerson.is_active.is_(True))
    rows.sort(key=lambda p: (p.position, p.id))
    owner = SimpleNamespace(contact_names=[], manager_contact=client.manager_contact)
    people.attach_details(db, owner, rows)
    return list(zip(rows, owner.contact_people))


def _entry(key, section, label, value, raw):
    return dict(key=key, section=section, label=label, value=value, raw=raw)


def _records(db, client, lock):
    """每条可见记录及其需同时改挂的关联行，历史已删除的行动不再分配。"""
    uid = client.id
    tables = set(inspect(db.connection()).get_table_names())
    for model, field, section, label in (
        (ClientCustomerType, 'customer_type', '基本信息', '客户类型'),
        (ClientAcquisitionSource, 'manual_source', '基本信息', '客户来源（人工填写）'),
        (ClientAccountManager, 'source_name', '客户经理', '档案客户经理'),
    ):
        if model.__tablename__ not in tables:
            continue
        for row in _rows(db, model, uid, lock):
            value = getattr(row, field)
            if plain_text(value):
                key = f'profile:{field}:{getattr(row, "id", uid)}'
                yield _entry(key, section, label, plain_text(value), value), [row]

    if CustomerRequirement.__tablename__ in tables:
        for row in _rows(db, CustomerRequirement, uid, lock, CustomerRequirement.source_project_id.is_(None)):
            value = plain_text(row.content)
            if value:
                label = f'{_MODULES.get(row.module, row.module)} · {_FIELDS.get(row.field, row.field)}'
                yield _entry(f'requirement:{row.id}', '客户要求', label, value, row.content), [row]

    if ClientContact.__tablename__ in tables:
        for row in _rows(db, ClientContact, uid, lock):
            raw = [row.contact_name, row.visit_type, row.visit_date, row.description, row.client_attitude,
                   row.follow_up_date, row.follow_up_status, row.remarks, row.manager_contact, row.updated_at]
            parts = [plain_text(x) for x in raw[:-2] if x]
            if row.manager_contact and db.info.get('client_contacts_visible'):
                parts.append(plain_text(row.manager_contact))
            if any(parts) or row.manager_contact or row.visit_count or row.follow_up_count:
                label = f'外勤记录 · {row.contact_name or row.visit_date or "未署名"}'
                value = ' · '.join(filter(None, parts)) or '外勤记录（联系方式已隐藏）'
                yield _entry(f'visit:{row.id}', '外勤管理', label, value, raw), [row]

    if ClientFollowUp.__tablename__ not in tables:
        return
    if lock and FollowUpActionItem.__tablename__ in tables:
        # 与编辑、清空行动使用同一把锁，避免复制期间变更负责人或删除行动。
        owned = db.query(FollowUpActionItem.action_id).filter_by(client_id=uid)
        db.query(FollowUpAction.id).filter(FollowUpAction.id.in_(owned), active_action_condition()).order_by(
            FollowUpAction.id).with_for_update(of=FollowUpAction).all()
    followups = {r.id: r for r in _rows(db, ClientFollowUp, uid, lock)}
    if FollowUpActionItem.__tablename__ in tables:
        # 行动中的客户和档案中的跟进记录为同一条业务信息，必须一起分配。
        active = db.query(FollowUpAction.id).filter(active_action_condition())
        for row in _rows(db, FollowUpActionItem, uid, lock, FollowUpActionItem.action_id.in_(active)):
            linked = followups.pop(row.follow_up_id, None)
            if row.follow_up_id and not linked:
                raise HTTPException(409, '跟进行动与档案跟进的客户不一致，请先核对跟进记录')
            label = f'跟进行动 · {row.followed_on} · {row.followed_by}'
            value = '\n'.join(filter(None, map(plain_text, (row.customer_description, row.content))))
            raw = [row.action_id, row.revision, row.customer_description, row.content, row.follow_up_id,
                   linked.content if linked else None]
            yield _entry(f'action:{row.id}', '客户跟进', label, value or '已加入行动，待填写跟进情况',
                         raw), [row, linked] if linked else [row]
        if followups:
            for (uid,) in db.query(FollowUpActionItem.follow_up_id).filter(
                    FollowUpActionItem.follow_up_id.in_(list(followups))):
                followups.pop(uid, None)
    for row in followups.values():
        if plain_text(row.content):
            label = f'{row.followed_on} · {row.followed_by}'
            yield _entry(f'followup:{row.id}', '客户跟进', label, plain_text(row.content), row.content), [row]


def items(db, client, user, *, lock=False):
    if lock:
        for model in (ClientAddress, ClientCooperation):
            _rows(db, model, client.id, True)
    for section, fields in _FIELDS_BY_SECTION.items():
        for field, label in fields.items():
            value = getattr(client, field)
            if plain_text(value):
                display = STATUS.get(value, value) if field == 'client_status' else value
                yield _entry('field:' + field, section, label, plain_text(display), value)
    contacts = _contacts(db, client, lock)
    for row, raw in contacts:
        visible = _visible(db, raw)
        yield _entry(f'contact:{row.id}', '客户联系人', contact_label(visible),
                     contact_display(visible), [raw, row.position])
    if not contacts and plain_text(client.manager_contact):
        method = client.manager_contact
        yield _entry('field:manager_contact', '基本信息', '联系方式',
                     plain_text(method) if db.info.get('client_contacts_visible') else '联系方式已隐藏', method)
    for item, _ in _records(db, client, lock):
        yield item


def _copy_record(row, target_id):
    """只复制列值，不复用关系对象、原记录主键或外勤登记的幂等键。"""
    fields = {col.key: getattr(row, col.key) for col in inspect(row).mapper.column_attrs
              if col.key not in ('client_id', 'id', 'idempotency_key')}
    if hasattr(row, 'id'):
        fields['id'] = uuid4()
    return type(row)(client_id=target_id, **fields)


def _copy_actions(db, pairs, user):
    # 先保存独立的档案跟进副本，再引用新 ID。之后任一方编辑或清空都不影响另一方。
    db.flush()
    plans = {plan.action_id: plan for plan in db.query(FollowUpActionPlan).filter(
        FollowUpActionPlan.action_id.in_([old.action_id for old, _ in pairs])).populate_existing().with_for_update()}
    for old, new in pairs:
        new.revision = 1
        if old.time_record:
            new.time_record = FollowUpItemTime(followed_at=old.time_record.followed_at)
        db.add(new)
        plan = plans.get(old.action_id)
        if plan and (leader := plan.assignments.get(str(old.id))):
            plan.assignments = {**plan.assignments, str(new.id): leader}
            plan.revision += 1
    db.flush()
    for _, new in pairs:
        record_action_item(db, new, None, user)


def transfer(db, source, target, selected_keys, user, stamp, *, shared_keys=()):
    if any(key.startswith('contact:') for key in shared_keys):
        raise HTTPException(422, '客户联系人只能分配给一家客户')
    for key in selected_keys:
        if key.startswith('field:'):
            field = key.split(':', 1)[1]
            setattr(target, field, getattr(source, field))
            if key in shared_keys:
                continue
            reset = '' if field in ('detailed_address', 'full_address', 'cooperation_info') else None
            setattr(source, field, 'pending' if field == 'client_status' else reset)
    if any(key.startswith('contact:') for key in selected_keys):
        contacts = _contacts(db, source, False)
        # 首位联系人的旧摘要只随本人移动，不能由下一位联系人继承。
        source.manager_contact = None
        counts = {source: 0, target: 0}
        for row, record in contacts:
            owner = target if f'contact:{row.id}' in selected_keys else source
            if not counts[owner]:
                owner.manager_contact = people.primary_contact_summary(record.get('contact_method')) or None
            row.client_id, row.position = owner.id, counts[owner]
            counts[owner] += 1
    actions = []
    for item, rows in _records(db, source, False):
        if item['key'] not in selected_keys:
            continue
        if item['key'] in shared_keys:
            original = rows[0]
            rows = [_copy_record(row, target.id) for row in rows]
            if isinstance(original, FollowUpActionItem):
                new = rows.pop(0)
                new.follow_up_id = rows[0].id if rows else None
                actions.append((original, new))
            db.add_all(rows)
        for row in rows:
            row.client_id = target.id
            if isinstance(row, ClientContact):
                row.client_code, row.client_name = target.client_code, target.client_name
                row.client_short_name = target.client_short_name
                row.updated_at = stamp.replace(tzinfo=None)
            if isinstance(row, FollowUpActionItem):
                row.revision += 1
    if actions:
        _copy_actions(db, actions, user)
