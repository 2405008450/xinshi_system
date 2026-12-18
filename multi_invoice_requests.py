"""跨项目类型的合开发票。需求、回执和凭证仍保存在现有财务记录中。"""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from annotation_progress_time import business_now
from database import get_db
from invoice_lifecycle_state import write_invoice
from invoice_parties import INVOICE_TYPES, SUBJECTS, InvoiceType, SubjectKey, profile, subject
from invoice_request_numbers import consume
import invoice_settlement_units as settlement
from invoice_workflow import recipient_settings_by_subject
from models import Client
from routers.auth import require_any_permission


router = APIRouter(prefix='/multi')
write = require_any_permission('projects:write', 'finance:write')


class UnitRef(settlement.UnitRef):
    module: settlement.Module


class Selection(BaseModel):
    unit_refs: list[UnitRef] = Field(min_length=1, max_length=100)


class Send(Selection):
    request_number: str | None = Field(default=None, max_length=30)
    issuer_mode: Literal['one'] = 'one'
    subject_key: SubjectKey
    invoice_type: InvoiceType = 'electronic_normal'
    tax_rate: Literal[1, 3, 6] | None = None
    buyer_choices: dict[str, int] = Field(default_factory=dict)
    settings_revision: int = Field(ge=0)
    expected_user_ids: list[UUID] = Field(min_length=1, max_length=500)
    project_revisions: dict[str, int]
    idempotency_key: UUID
    note: str = Field(default='', max_length=2000)


class CombinedInvoice(Selection):
    invoice_status: Literal['unissued', 'partial', 'issued']
    proofs: str = Field(default='', max_length=20000)
    customer_sent: bool = False


def _client(refs):
    if len({ref.client_id for ref in refs}) != 1:
        raise HTTPException(422, '合开发票请选择同一个母客户，子客户可以不同')
    if len({(ref.module, ref.unit_id) for ref in refs}) != len(refs):
        raise HTTPException(422, '请勿重复选择同一结算单元')
    return refs[0].client_id


def _lock_client(db, client_id):
    if not db.query(Client.id).filter_by(id=client_id).with_for_update().first():
        raise HTTPException(404, '开票客户不存在')


def _resolve(db, user, refs):
    """每类只读取一次完整账本。同一个单元号在不同项目类型下可以重复。"""
    client_id = _client(refs)
    expected = {(ref.module, ref.unit_id): ref.version for ref in refs}
    result = {}
    for module in sorted({ref.module for ref in refs}):
        items = settlement.ledger(db, user, module, client_id=client_id)
        selected = [unit for unit in items if str(unit.get('client_id')) == str(client_id)
                    and (module, str(unit['id'])) in expected]
        for unit in settlement.present(db, module, selected):
            key = (module, str(unit['id']))
            if key in result or unit['invoice_version'] != expected[key]:
                raise HTTPException(409, '单据、金额或发票已变化，请重新加载')
            if unit.get('invoice_required') is not True or not unit.get('ledger_root_ids'):
                raise HTTPException(422, '请先确认所选结算单元都需要开票')
            if unit['unit_invoice'].get('pending_adjustment'):
                raise HTTPException(409, '请先处理已有作废或红冲需求')
            result[key] = unit
    if result.keys() != expected.keys():
        raise HTTPException(409, '所选结算单元或所属客户已变化，请重新加载')
    return result


def _amount(unit):
    amounts = unit.get('ledger_amounts') or {}
    if unit.get('ledger_pending') or not amounts:
        raise HTTPException(422, '请补全所选结算单元的开票金额')
    if len(amounts) != 1:
        raise HTTPException(422, '不同币种请分开发票')
    code, value = next(iter(amounts.items()))
    try:
        amount = Decimal(str(value))
        if not code or not amount.is_finite() or amount <= 0 or amount != amount.quantize(Decimal('.01')):
            raise InvalidOperation
    except InvalidOperation:
        raise HTTPException(422, '请核实所选结算单元的开票金额和币种')
    return code, amount


def _buyers(db, client_id, resolved):
    children = sorted({str(member['sub_client_id']) for unit in resolved.values()
                       for member in unit.get('audit_projects') or unit.get('items') or [unit]
                       if member.get('sub_client_id')})
    parent = profile(db, client_id)
    choices = []
    for info in [parent, *(profile(db, client_id, UUID(child)) for child in children)]:
        for party in info.get('parties') or [info['party']]:
            if (party.get('title') or '').strip() and party not in choices:
                choices.append(party)
    return parent, choices


def _preview(db, user, refs, subject_key=None):
    client_id = _client(refs)
    resolved = _resolve(db, user, refs)
    parent, buyers = _buyers(db, client_id, resolved)
    subjects = [subject(db, key) for key in SUBJECTS]
    # 既有前端用整数作预览版本。把抬头顺序和主体版本纳入校验，避免同一下标指向新抬头。
    revision = int(sha256(json.dumps([buyers, subjects], sort_keys=True).encode()).hexdigest()[:12], 16)
    projects, months = [], []
    total, currency = Decimal(0), None
    for ref in refs:
        unit = resolved[ref.module, ref.unit_id]
        code, amount = _amount(unit)
        if currency and currency != code:
            raise HTTPException(422, '不同币种请分开发票')
        currency, total = code, total + amount
        members = unit.get('audit_projects') or unit.get('items') or [unit]
        months.extend(month for month in unit.get('ledger_months', []) if month)
        orders = list(dict.fromkeys(m['order_no'] for m in members if m.get('order_no')))
        names = list(dict.fromkeys(m['project_name'] for m in members if m.get('project_name')))
        label = unit.get('ledger_label') or unit.get('project_name') or ''
        projects.append(dict(
            id=str(uuid5(NAMESPACE_URL, f'invoice-unit:{ref.module}:{ref.unit_id}')),
            module=ref.module, revision=revision, client_id=str(client_id), client_name=parent['client_name'],
            anchor_id=unit['ledger_root_ids'][0], order_no='、'.join(orders) or label,
            project_name='、'.join(names) or label, settlement_unit=settlement.request_scope(unit, ref.module),
            totals={code: format(amount, '.2f')}, required=True, buyer_group=str(client_id),
            buyer_options=buyers, buyer=buyers[0] if buyers else {}, default_subject=parent['subject_key'],
            invoice_type=parent['invoice_type']))
    recipients = recipient_settings_by_subject(db)
    config = recipients[subject_key or parent['subject_key'] or 'guangzhou']
    return dict(mode='multi', module='multi', projects=projects, month='、'.join(dict.fromkeys(months)),
                client_name=parent['client_name'], totals={currency: format(total, '.2f')},
                subjects=subjects, recipient_settings=recipients, **config), resolved


@router.post('/preview')
def preview(data: Selection, db=Depends(get_db), user=Depends(write)):
    return _preview(db, user, data.unit_refs)[0]


def _freeze(snapshot, data, user):
    ids = [row['id'] for row in snapshot['recipients']]
    if data.settings_revision != snapshot['settings_revision'] or set(map(str, data.expected_user_ids)) != set(ids):
        raise HTTPException(409, '开票接收人设置已变化，请重新加载')
    if data.project_revisions != {p['id']: p['revision'] for p in snapshot['projects']}:
        raise HTTPException(409, '开票资料已变化，请重新加载')
    rate = None
    if data.invoice_type.endswith('_special'):
        rate = data.tax_rate
        if rate not in ({6} if data.subject_key == 'guangzhou' else {1, 3}):
            raise HTTPException(422, '请按开票主体选择专票税率')
    for project in snapshot['projects']:
        index = data.buyer_choices.get(project['buyer_group'], 0)
        buyers = project.pop('buyer_options')
        if not 0 <= index < len(buyers):
            raise HTTPException(422, '请先选择客户开票抬头')
        project['buyer'] = buyers[index]
    issuer = next(item for item in snapshot.pop('subjects') if item['key'] == data.subject_key)
    snapshot.pop('recipient_settings')
    snapshot.update(issuer_mode='one', subject=issuer, invoice_type=INVOICE_TYPES[data.invoice_type],
                    tax_rate=rate, note=data.note, sender=user.full_name or user.username, recipient_ids=ids)


def _store(db, user, row, request):
    from interpretation_invoice_requests import save
    # 特殊结算的发票也会更新同一行的工作区，所以在所有单元处理完毕后再合并需求。
    before = deepcopy(row.payload)
    payload = deepcopy(before)
    payload.setdefault('_oral_invoice_requests', {})[request['id']] = request
    save(db, user, row, before, payload)
    db.flush()


@router.post('/send')
def send(data: Send, db=Depends(get_db), user=Depends(write)):
    from interpretation_customer_finance import InterpretationCustomerFinance
    from interpretation_invoice_requests import value, notice, commit_notices
    client_id = _client(data.unit_refs)
    _lock_client(db, client_id)
    row = db.query(InterpretationCustomerFinance).filter_by(client_id=client_id).with_for_update().populate_existing().first()
    submission = data.model_dump(mode='json')
    if row:
        for existing in row.payload.get('_oral_invoice_requests', {}).values():
            if existing.get('idempotency_key') == str(data.idempotency_key):
                if existing['created_by'] != str(user.id) or existing['submission'] != submission:
                    raise HTTPException(409, '发送标识不匹配')
                return value(existing, user, db)
    snapshot, resolved = _preview(db, user, data.unit_refs, data.subject_key)
    _freeze(snapshot, data, user)
    if row is None:
        row = InterpretationCustomerFinance(client_id=client_id, payload={}, revision=0)
        db.add(row)
        db.flush()
    request_id = str(uuid4())
    snapshot['request_number'] = consume(db, user, data.request_number, request_id)
    versions = settlement.record_issue_request(db, user, snapshot['projects'], snapshot, request_id, 'multi',
                                               resolved=resolved)
    request = dict(module='multi', id=request_id, anchor_id=snapshot['projects'][0]['anchor_id'],
                   created_by=str(user.id), created_at=business_now().isoformat(), revision=1,
                   recipients=snapshot['recipient_ids'], snapshot=snapshot, versions=versions,
                   request_receipts={}, completion_receipts={}, completed_by=None,
                   idempotency_key=str(data.idempotency_key), submission=submission)
    _store(db, user, row, request)
    notices = [notice(uid, request, f"多类项目开票需求 · {snapshot['request_number']}", 'invoice_request')
               for uid in request['recipients']]
    db.add_all(notices)
    commit_notices(db, notices)
    return value(request, user, db)


def lock_request(db, uid):
    """调用方检查财务权限或接收人身份。按客户、客户财务记录的顺序锁定。"""
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance
    client_id = db.query(Finance.client_id).filter(
        Finance.payload['_oral_invoice_requests'][str(uid)]['module'].as_string() == 'multi').scalar()
    if not client_id:
        raise HTTPException(404, '合开需求不存在')
    _lock_client(db, client_id)
    row = db.query(Finance).filter_by(client_id=client_id).with_for_update().populate_existing().one()
    return row, deepcopy(row.payload['_oral_invoice_requests'][str(uid)])


def persist(db, user, row, request):
    request['revision'] += 1
    _store(db, user, row, request)


def _current(db, user, request):
    refs = [UnitRef(**item['settlement_unit'], version=request['versions'][item['id']])
            for item in request['snapshot']['projects']]
    resolved = _resolve(db, user, refs)
    for unit in resolved.values():
        invoice = unit['unit_invoice']
        if invoice.get('multi_request_id') != request['id'] or invoice.get('request_number') != request['snapshot']['request_number']:
            raise HTTPException(409, '该发票已进入新的开票需求')
        if invoice.get('invoice_status') in ('voided', 'red_credited') and not invoice.get('pending_issue_request'):
            raise HTTPException(409, '已作废或红冲的发票请重新发送开票需求')
    return resolved


def _save_invoice(db, user, row, request, data):
    from invoice_proof_deletions import log_request_deletion
    from statement_special_documents import validate_invoice_proofs
    if data.invoice_status not in ('issued', 'partial', 'unissued'):
        raise HTTPException(422, '作废和红冲请通过相应需求办理')
    proofs = data.proofs if data.proofs.strip() else ''
    validate_invoice_proofs(db, proofs)
    resolved = _current(db, user, request)
    now = business_now()
    who = dict(name=user.full_name or user.username, at=now.isoformat())
    old = next(iter(request.get('invoices', {}).values()), {})
    if not proofs:
        log_request_deletion(request, user, old.get('proofs'))
    for project in request['snapshot']['projects']:
        scope = project['settlement_unit']
        unit = resolved[scope['module'], scope['unit_id']]
        fields = dict(invoice_status=data.invoice_status, proofs=proofs)
        if hasattr(data, 'customer_sent'):
            fields['customer_sent'] = data.customer_sent
        invoice = write_invoice(unit['unit_invoice'], fields, user, now)
        invoice.update(actor_name=who['name'], updated_at=who['at'])
        if unit.get('invoice_scope') == 'special':
            invoice['status'] = invoice['invoice_status']
        settlement.store_lifecycle(db, user, scope['module'], unit, invoice)
        request['versions'][project['id']] = settlement.version(unit, invoice)
        request.setdefault('invoices', {})[project['id']] = dict(
            **fields, **who, subject_key=request['submission']['subject_key'])
    persist(db, user, row, request)


def save_combined(db, user, request_id, data, *, module=None, commit=True):
    """财务窗口从任一选中单元保存。校验发起版本，并核对同一需求中其余单元的版本。"""
    row, request = lock_request(db, request_id)
    members = {(p['module'], p['settlement_unit']['unit_id']): p for p in request['snapshot']['projects']}
    if isinstance(data, settlement.UnitWrite):
        refs = [UnitRef(module=module, client_id=row.client_id, unit_id=data.unit_id, version=data.version)]
    else:
        refs = data.unit_refs
    if _client(refs) != row.client_id:
        raise HTTPException(409, '合开发票客户已变化')
    for ref in refs:
        project = members.get((ref.module, ref.unit_id))
        if not project or request['versions'][project['id']] != ref.version:
            raise HTTPException(409, '开票需求或发票已变化，请重新加载')
    _save_invoice(db, user, row, request, data)
    units = _current(db, user, request)
    items = []
    for key, unit in units.items():
        items.append({**unit, 'module': key[0]})
    if commit:
        db.commit()
    return {'items': items}


@router.put('/request/{uid}/invoice')
def save_invoice(uid: UUID, data: CombinedInvoice, db=Depends(get_db), user=Depends(write)):
    return save_combined(db, user, uid, data)
