from invoice_status import InvoiceStatus
"""客户计价及订单树汇总；复用既有收费表，不更改数据库结构。"""
from typing import Annotated
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
import re
from hashlib import sha256
import json
from uuid import UUID, uuid4
from typing import Literal, Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import func, inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, joinedload, selectinload, object_session
from database import get_db
from models import TranslationProject, TranslationSubOrder, TranslationSubOrderChargeItem, Client, SubClient, AppUser
from routers.auth import get_current_user, require_permission, require_module_access, require_any_permission
from annotation_progress_time import business_now, business_datetime
import crud
import customer_translation_rates as rates
import translation_finance_audit as audit
import translation_quantity_basis as quantity_basis
import translation_rate_matching as rate_matching
import translation_payment_confirmation as confirmations
from translation_payment_filters import translation_page_payments
import translation_finance_notes as finance_notes
from translation_dispatch_view import attach_dispatch_orders, finance_order_response
import translation_billing_tax_mode as billing_tax
import translation_special_settlement as special_settlement
from translation_settlement_choices import record_project_choices
from translation_page_split_finance import (
    after_page_split, billable_children, check_page_split_finance, finish_source, role as split_role,
)
import sub_client_finance
from additional_service_fees import ServiceFees
from translation_payment_confirmation import PaymentConfirmationWrite
from translation_payment_service import ProjectPayment
from permission_service import user_has_permission
from statement_customer_groups import CustomerGroupMove
from customer_statement_progress import Progress,ProgressWrite

METRICS = {'characters_no_spaces','words','foreign_words','cjk_chars_korean_words','documents','pages'}


from translation_document_requirements import GROUPED_SETTLEMENT_MODES,QuotationDraft,DocumentNotes,PaymentMethod,SettlementMode,StatementScope,matches_statement_scope,payment_method,order_pricing_modes,save_order_pricing_mode,save_order_total_adjustment
from translation_project_invoices import InvoiceWrite, InvoiceCustomerSentWrite

class StatementSyncScope(BaseModel):
    client_id: UUID
    billing_month: str = Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')


class StatementCustomerSync(BaseModel):
    client_id: UUID
    revision: int = Field(ge=0)
    sync_document_requirements: bool = False
    document_fields: list[Literal['quotation_required','invoice_required']] | None = Field(default=None,max_length=2)


class DocumentConsistencyReview(BaseModel):
    model_config = ConfigDict(extra='forbid')
    snapshot: list[tuple[str, bool, bool, bool | None, str | None]]
    reason: str = Field(default='', max_length=2000)


class OrderTotalAdjustment(BaseModel):
    model_config = ConfigDict(extra='forbid')
    excl_tax: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    incl_tax: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    excl_discount: int | None = Field(default=None, ge=1, le=99)
    incl_discount: int | None = Field(default=None, ge=1, le=99)


class TableRateDraft(rates.RateInput):
    sync_direction_from: str | None = Field(default=None,max_length=255)
    review_confirmed: bool = False
    amount: Decimal | None = Field(default=None,ge=0,max_digits=14,decimal_places=4)


def reset_parent_amounts(db,user,project,parents,key,requested):
    ancestors=set()
    while key in parents:
        key=parents[key]
        ancestors.add(key)
    for uid in requested:
        parent=str(uid)
        entry=getattr(project,'order_total_adjustments',{}).get(parent)
        if parent not in ancestors or not entry or not aggregates_children(project,parent):
            raise HTTPException(409,'母单调整已变化，请刷新后重试')
        save_order_total_adjustment(db,project,parent,{'excl_tax':None,'incl_tax':None},entry['currency'],user.id)


class PriceWrite(BaseModel):
    reset_parent_amounts:list[UUID]=Field(default_factory=list,max_length=50)
    model_config = ConfigDict(extra='forbid')
    record_initial_finance: bool = False
    clear_finance: bool = False
    payment_confirmation: PaymentConfirmationWrite | None = None
    payment_draft: list[ProjectPayment] | None = Field(default=None,max_length=100)
    payment_version: str | None = None
    payment_method: SettlementMode | None = None
    billing_tax_mode: Literal['excl_tax','incl_tax'] | None = None
    quotation_required: bool | None = None
    invoice_required: bool | None = None
    statement_required: bool | None = None
    statement_sync: StatementSyncScope | None = None
    statement_customer_sync: StatementCustomerSync | None = None
    quotation_draft: QuotationDraft | None = None
    document_notes: DocumentNotes | None = None
    document_consistency_review: DocumentConsistencyReview | None = None
    documents_only: bool = False
    version: str
    order_id: UUID
    pricing_mode: Literal['metric','fixed'] = 'metric'
    order_pricing_mode: Literal['aggregate','metric','fixed'] | None = None
    amount: Decimal | None = Field(default=None,ge=0, max_digits=14, decimal_places=4)
    currency: str = Field(default='CNY', pattern=r'^[A-Z]{3}$')
    metric: str = 'characters_no_spaces'
    unit_size: Decimal = Field(default=Decimal('1'), gt=0, max_digits=14, decimal_places=4)
    adjusted_total: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    adjusted_total_incl_tax: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    total_adjustment: OrderTotalAdjustment | None = None
    explanation: str = Field(default='', max_length=5000)
    customer_explanation:str|None=Field(default=None,max_length=5000)
    billing_month: str | None = Field(default=None, pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
    additional_fees: ServiceFees | None = None
    prices: list[TableRateDraft | rates.RateInput] | None = Field(default=None,min_length=1,max_length=100)
    update_library: bool = False
    sync_confirmed: bool = False
    library_version: str | None = None


def primary(owner):
    rows = sorted(owner.customer_charge_items or [], key=lambda row: row.sequence_no or 0)
    return next((row for row in rows if row.item_name == '翻译费' and row.pricing_mode == 'metric'), next((row for row in rows if row.pricing_mode == 'metric'), next((row for row in rows if row.pricing_mode=='fixed'),None)))


def signature(row):
    if row is None:
        return None
    return (rates.order_unit_amount(row),
            row.currency or 'CNY', row.metric_type, Decimal(str(row.unit_size)).normalize() if row.unit_size is not None else None)


def hierarchy(project):
    owners = [project, *sorted(project.sub_orders or [], key=lambda row: row.sub_order_no)]
    numbers = {str(project.id): project.order_no, **{str(row.id): row.sub_order_no for row in owners[1:]}}
    by_number = {number: key for key, number in numbers.items()}
    parents = {str(row.id): by_number.get(row.sub_order_no.rsplit('.', 1)[0], str(project.id)) for row in owners[1:]}
    return owners, numbers, parents


def aggregates_children(project, key):
    owners, _, parents = hierarchy(project)
    return key in parents.values() and not any(str(owner.id) == key and split_role(owner) == 'source' for owner in owners)


def version(project):
    owners, numbers, parents = hierarchy(project)
    fields = []
    fields.append(getattr(project,'document_notes',{}))
    fields.append(getattr(project, 'document_consistency_review', None))
    fields.append(getattr(project, 'effective_invoice_required', None))
    fields.append(getattr(project, 'order_invoice_requirements', {}))
    fields.append(getattr(project, 'order_statement_requirements', {}))
    fields.append(getattr(project, 'billing_period', {}))
    fields.append(getattr(project, 'effective_quotation_required', None))
    fields.append(getattr(project, 'recorded_payment_method', None))
    fields.append(order_pricing_modes(object_session(project), project))
    fields.append(getattr(project,'order_total_adjustments',{}))
    fields.append(getattr(project,'additional_service_fees',{}))
    fields.append([bool(getattr(project,'quotation_required',False)),bool(getattr(project,'statement_required',True)),getattr(project,'quotation_draft',None)])
    for owner in owners:
        fields.append([str(owner.id), numbers[str(owner.id)], parents.get(str(owner.id)), str(owner.updated_at),
                       owner.word_count_matrix,
                       [[str(row.id), str(signature(row)),str(row.unit_price_excl_tax),str(row.unit_price_incl_tax),str(Decimal(str(row.total_excl_tax)).normalize()) if row.total_excl_tax is not None else None,str(Decimal(str(row.total_incl_tax)).normalize()) if row.total_incl_tax is not None else None,row.billing_month,row.remarks,str(row.updated_at)] for row in owner.customer_charge_items]])
        if split_role(owner):
            fields.append(owner.page_split)
    db=object_session(project)
    if db:
        if project.sub_client_id:
            preference=sub_client_finance.load(db,{project.sub_client_id}).get(project.sub_client_id)
            if preference:
                fields.append(('sub_client_finance',str(project.sub_client_id),preference.revision))
        import translation_certificate_rates as certificates
        if _pricing_client_name(project).strip() == certificates.CLIENT:
            prepare_certificate_prices(db, [project])
            fields.append(getattr(project, '_certificate_price_context', None))
        fields.append(billing_tax.modes(db,project.id))
        fields.append([rates.order_rates(db,owner,owner.language_pair or project.language_pair) for owner in owners])
        fields.append([(key,row.internal_note,row.customer_note,row.revision) for key,row in sorted(finance_notes.rows(db,project.id).items())])
    return sha256(json.dumps(fields, sort_keys=True, default=str).encode()).hexdigest()


def order_billing_month(order_no):
    match=re.match(r'^TP-(\d{8}|\d{6})-',str(order_no or '').strip().upper())
    if not match:return None
    digits=match[1]
    year,month=(digits[:4],digits[4:6]) if len(digits)==8 else ('20'+digits[:2],digits[2:4])
    return f'{year}-{month}' if 1<=int(month)<=12 else None


def effective_billing_month(project,owner=None):
    assigned = getattr(project, 'billing_period', {}).get('month')
    if assigned:
        return assigned
    month=order_billing_month(project.order_no)
    if month:return month
    row=primary(owner or project)
    if row and row.billing_month:return row.billing_month
    row=primary(project)
    return row.billing_month if row else None


def settlement_period_numbers(db, orders):
    """Use the current numbered board, including orders assigned before the board was split."""
    from translation_statement_status import settlement_workspace_snapshot

    client_ids = {client for _, client, _, _ in orders if client}
    if not client_ids:
        return {}
    snapshots = settlement_workspace_snapshot(db, client_ids)
    payload_cache = db.info.setdefault('settlement_workspace_payloads', {})
    for client, entry in snapshots.items():
        if client not in payload_cache:
            payload_cache[client] = entry['payload_meta']
    numbers = {}
    for order_id, client, month, assignment in orders:
        entry = snapshots.get(client)
        number = assignment.get('number') if assignment.get('month') == month else None
        if assignment.get('month') == month and assignment.get('board_id') and entry:
            board_info = entry['boards'].get(assignment['board_id'])
            if board_info and month in board_info[1]:
                number = board_info[0]
        if not number and not assignment.get('board_id') and entry:
            linked = entry['linked_periods'].get((str(order_id), month), ())
            number = next(iter(linked)) if len(linked) == 1 else None
            if len(linked) > 1:
                number = str(order_id)
        numbers[order_id] = number
    return numbers


def settlement_candidates(db, scopes):
    scopes = tuple(dict.fromkeys(scopes))
    cache = db.info.setdefault('_settlement_candidates_cache', {})
    missing_scopes = set(scopes).difference(cache)
    if not missing_scopes:
        result = []
        for scope in scopes:
            result.extend(cache.get(scope, ()))
        return result

    from customer_statement_defaults import CustomerTranslationFinanceDefault, finance_defaults_ready
    from translation_payment_filters import payment_record_condition, payment_candidate_flags
    from translation_document_requirements import TranslationProjectDocuments, ready as documents_ready
    from sqlalchemy import literal
    customer = func.coalesce(TranslationProject.client_id, SubClient.parent_client_id)
    query = db.query(TranslationProject.id, customer, TranslationProject.order_no,payment_record_condition(db),
                     TranslationProject.sub_client_id).outerjoin(
        SubClient, SubClient.id == TranslationProject.sub_client_id,
    ).filter(TranslationProject.annotation_migrated_at.is_(None), customer.in_({client for client, _ in missing_scopes}))
    if documents_ready(db):
        document = TranslationProjectDocuments.quotation_data
        if 'revenue_project_amount_cache' in db.info and db.get_bind().dialect.name=='postgresql':
            from sqlalchemy import JSON
            document = func.json_build_object('_billing_period',document['_billing_period'],
                '_payment_method',document['_payment_method'],'_paid_monthly_members',
                document['_paid_monthly_members'],type_=JSON)
        query = query.outerjoin(TranslationProjectDocuments, TranslationProjectDocuments.project_id == TranslationProject.id).add_columns(document)
    else:
        query = query.add_columns(literal(None))
    if finance_defaults_ready(db):
        query=query.outerjoin(CustomerTranslationFinanceDefault,CustomerTranslationFinanceDefault.client_id==customer).add_columns(CustomerTranslationFinanceDefault.payment_method)
    else:
        query=query.add_columns(literal(None))
    candidates = crud._apply_translation_project_filters(query, field_filters={
        'finance_billing_month': {'value': sorted({month for _, month in missing_scopes})},
    })
    records = []
    settings={}
    explicit_modes = {}
    for order_id, client, number, paid, sub_client_id, documents, default_mode in payment_candidate_flags(db, candidates):
        documents=documents or {}
        assignment = (documents or {}).get('_billing_period') or {}
        month=assignment.get('month') or order_billing_month(number)
        if (client,month) not in missing_scopes:
            continue
        records.append((order_id, client, month, assignment))
        recorded = documents.get('_payment_method')
        explicit_modes[order_id] = recorded
        mode = recorded or ('sub_client' if sub_client_id else default_mode)
        settings[order_id]=(bool(paid),mode,documents.get('_paid_monthly_members') or [],sub_client_id)
    periods = settlement_period_numbers(db, records)
    explicit_monthly_groups = {(client,month,periods.get(order_id)) for order_id,client,month,_ in records
                               if explicit_modes[order_id] in ('monthly','statement')}
    for order_id,client,month,_ in records:
        paid,mode,members,child_id = settings[order_id]
        if not paid and not explicit_modes[order_id] and (client,month,periods.get(order_id)) in explicit_monthly_groups:
            settings[order_id] = (paid,'monthly',members,child_id)
    grouped_new = {scope: [] for scope in missing_scopes}
    for order_id, client, month, _ in records:
        grouped_new[(client, month)].append((order_id, client, month, periods.get(order_id), *settings[order_id]))
    for scope, rows in grouped_new.items():
        cache[scope] = tuple(rows)
    result = []
    for scope in scopes:
        result.extend(cache.get(scope, ()))
    return result


def attach_monthly_payment_peers(db, projects):
    scopes = {}
    for project in projects:
        project.has_monthly_payment_peers = False
        project.in_explicit_monthly_group = False
        project.settlement_period_number = None
        project.settlement_party = 'sub_client' if project.sub_client_id else 'client'
        client_id,month = statement_client_id(project),effective_billing_month(project)
        if client_id and month:
            scopes.setdefault((client_id, month), []).append(project)
    if not scopes:
        return
    candidates=settlement_candidates(db,scopes)
    paid_members=set()
    paid_groups=set()
    for uid,client,month,period,paid,mode,members,_ in candidates:
        if paid and mode not in ('individual','sub_client','special'):
            paid_groups.add((client,month,period))
            paid_members.update((client,month,period,member) for member in members)
    unpaid_groups={}
    for uid,client,month,period,paid,mode,_,_ in candidates:
        if not paid and mode not in ('individual','sub_client','special'):
            unpaid_groups.setdefault((client,month,period),[]).append(str(uid))
    by_id={row[0]:row for row in candidates}
    for scope, orders in scopes.items():
        for project in orders:
            candidate=by_id.get(project.id)
            if not candidate:
                continue
            _,client,month,period,paid,mode,_,_=candidate
            project.settlement_period_number=period
            project.in_explicit_monthly_group = mode == 'monthly' and not getattr(project,'recorded_payment_method',None)
            if project.sub_client_id:
                workspace = db.info.get('settlement_workspace_payloads', {}).get(client)
                project.settlement_party = sub_client_finance.period_party(workspace, project.sub_client_id, month, period)
            group=(client,month,period)
            project.unpaid_monthly_member_ids=unpaid_groups.get(group,[])
            project.has_monthly_payment_peers=(*group,str(project.id)) in paid_members or (
                group not in paid_groups and not paid and len(project.unpaid_monthly_member_ids)>1
            )


def preserve_paid_monthly_members(db,project):
    from translation_document_requirements import _document_for_write,attach,ready
    if not ready(db):
        return
    attach(db,[project])
    attach_monthly_payment_peers(db,[project])
    members=getattr(project,'unpaid_monthly_member_ids',[])
    if payment_method(project)!='monthly' or str(project.id) not in members or len(members)<2:
        return
    document=_document_for_write(db,project.id)
    document.quotation_data={**(document.quotation_data or {}),'_paid_monthly_members':members}
    db.flush()


def statement_client_id(project):
    return project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)


def _pricing_client_name(project):
    # 仅关联子客户的旧拆页项目，预览、计价和保存均从同一母客户读取价目。
    if split_role(project) and not project.client_id and project.sub_client:
        from translation_certificate_rates import CLIENT
        if (getattr(project.sub_client.parent_client, 'client_short_name', None) or '').strip() == CLIENT:
            return CLIENT
    return getattr(project, 'client_short_name', None) or ''


def project_statement_client_id(db, project_id):
    return db.query(func.coalesce(TranslationProject.client_id, SubClient.parent_client_id)).outerjoin(
        SubClient, SubClient.id == TranslationProject.sub_client_id).filter(TranslationProject.id == project_id).scalar()


def statement_month_projects(db, client_id, month):
    query = db.query(TranslationProject).outerjoin(Client, TranslationProject.client_id == Client.id).outerjoin(
        SubClient, SubClient.id == TranslationProject.sub_client_id).filter(
        TranslationProject.annotation_migrated_at.is_(None),
        func.coalesce(TranslationProject.client_id, SubClient.parent_client_id) == client_id)
    return crud._apply_translation_project_filters(query, field_filters={'finance_billing_month': {'value': month}})


def settlement_group_key(project):
    method = payment_method(project)
    return (statement_client_id(project), effective_billing_month(project),
            getattr(project, 'settlement_period_number', None), method,
            project.sub_client_id if method == 'sub_client' else None)


def monthly_tax_projects(db, project):
    client_id, month = statement_client_id(project), effective_billing_month(project)
    if payment_method(project) not in GROUPED_SETTLEMENT_MODES or not client_id or not month:
        return [project]
    page = db.info.get('translation_page_payments')
    if page and settlement_group_key(project) in page.tax_groups:
        return page.tax_groups[settlement_group_key(project)]
    key = (client_id, month)
    cache = db.info.setdefault('translation_monthly_tax_projects', {})
    if key not in cache:
        from translation_document_requirements import attach as attach_documents, load_order_pricing_modes
        # 同月同客户的订单会被逐个汇总；关系与单据在此一次批量加载，避免每个订单各发十余条查询。
        candidates = statement_month_projects(db, client_id, month).options(
            joinedload(TranslationProject.client), joinedload(TranslationProject.sub_client),
            selectinload(TranslationProject.customer_charge_items),
            selectinload(TranslationProject.sub_orders).selectinload(TranslationSubOrder.customer_charge_items),
        ).order_by(TranslationProject.id).all()
        attach_documents(db, [candidate for candidate in candidates if candidate.id != project.id])
        load_charge_metadata(db, candidates)
        attach_monthly_payment_peers(db, candidates)
        load_order_pricing_modes(db, candidates)
        sub_client_finance.load(db, {candidate.sub_client_id for candidate in candidates if candidate.sub_client_id})
        cache[key] = candidates
    group = settlement_group_key(project)
    return [candidate for candidate in cache[key] if settlement_group_key(candidate) == group]


def _page_peer_ids(db, groups):
    """从已经读过的账期候选中挑出可能同组的母单，最终仍以 payment_method 的完整判断为准。"""
    scopes = {group[:2] for group in groups}
    candidates = settlement_candidates(db, scopes)
    ids = set()
    for uid, client, month, period, _, mode, _, sub in candidates:
        if mode in ('individual', 'special'):
            continue
        if mode == 'sub_client' and sub:
            key = (client, month, period, 'sub_client', sub)
        else:
            # 未指定模式的客户可能按同月项目数自动合并。
            key = (client, month, period, 'monthly', None)
        if key in groups:
            ids.add(uid)
    return ids


def preload_monthly_tax_projects(db, projects):
    """列表一次读取所有涉及账期的结算同组订单，避免每个客户/月份再查一遍。"""
    scopes = {(statement_client_id(project), effective_billing_month(project)) for project in projects
              if payment_method(project) in GROUPED_SETTLEMENT_MODES}
    cache = db.info.setdefault('translation_monthly_tax_projects', {})
    scopes = {scope for scope in scopes if all(scope) and scope not in cache}
    if not scopes:
        return
    from translation_document_requirements import attach as attach_documents, load_order_pricing_modes
    page = db.info.get('translation_page_payments')
    originals = {project.id:project for project in projects}
    if page:
        # 同月不同期、不同结算对象不需要读取全部子订单和工作量。
        groups = {settlement_group_key(p) for p in projects if payment_method(p) in GROUPED_SETTLEMENT_MODES
                  and (statement_client_id(p), effective_billing_month(p)) in scopes} - page.tax_groups.keys()
        if not groups:
            return
        missing = _page_peer_ids(db, groups) - originals.keys()
        candidates = (db.query(TranslationProject).options(*crud.translation_finance_loaders())
                      .filter(TranslationProject.id.in_(missing)).all()) if missing else []
    else:
        customer = func.coalesce(TranslationProject.client_id, SubClient.parent_client_id)
        query = db.query(TranslationProject).outerjoin(SubClient, SubClient.id == TranslationProject.sub_client_id).filter(
            TranslationProject.annotation_migrated_at.is_(None), customer.in_({client for client, _ in scopes}))
        query = crud._apply_translation_project_filters(query, field_filters={
            'finance_billing_month': {'value': sorted({month for _, month in scopes})},
        })
        candidates = query.options(
            joinedload(TranslationProject.client), joinedload(TranslationProject.sub_client),
            selectinload(TranslationProject.customer_charge_items),
            selectinload(TranslationProject.sub_orders).selectinload(TranslationSubOrder.customer_charge_items),
        ).order_by(TranslationProject.id).all()
    attach_documents(db, [project for project in candidates if project.id not in originals])
    candidates = [project for project in candidates
                  if (statement_client_id(project), effective_billing_month(project)) in scopes]
    attach_monthly_payment_peers(db, candidates)
    if page:
        candidates = [p for p in candidates if settlement_group_key(p) in groups]
    load_charge_metadata(db, candidates)
    load_order_pricing_modes(db, candidates)
    sub_client_finance.load(db, {candidate.sub_client_id for candidate in candidates if candidate.sub_client_id})
    from project_client_manager import attach as attach_managers
    attach_managers(db, 'translation', candidates)
    for project in candidates:
        crud._attach_project_client_fields(project)
    crud._attach_word_count_matrices(db, projects=candidates)
    attach_customer_price_defaults(db, candidates)
    db.info.setdefault('translation_monthly_tax_preloaded', set()).update(project.id for project in candidates)
    if page:
        # 当页母单的工作量、经理和明细已由列表批量取得，不重复读取。按完整组键缓存，不能覆盖整月。
        selected = [p for p in projects if settlement_group_key(p) in groups]
        db.info['translation_monthly_tax_preloaded'].update(p.id for p in selected)
        for key in groups:
            page.tax_groups[key] = []
        for project in sorted([*selected, *candidates], key=lambda p:p.id):
            page.tax_groups[settlement_group_key(project)].append(project)
        return
    grouped = {scope: [] for scope in scopes}
    for project in candidates:
        grouped[(statement_client_id(project), effective_billing_month(project))].append(project)
    cache.update(grouped)


def prime_invoice_tax_modes(db):
    # 与 latest_monthly_tax_mode 一样按更新时间、订单编号取首项。
    groups = {tuple(sorted(p.id for p in peers)) for peers in db.info['translation_page_payments'].tax_groups.values()
              if len(peers) > 1}
    if not groups or not billing_tax.ready(db):
        return
    model = billing_tax.TranslationBillingTaxMode
    ids = {uid for group in groups for uid in group}
    rows = db.query(model.order_id, model.mode).filter(model.order_id.in_(ids)).order_by(
        model.updated_at.desc(), model.order_id)
    ranks = {uid: (index, mode) for index, (uid, mode) in enumerate(rows)}
    cache = db.info.setdefault('translation_monthly_tax_modes', {})
    for group in groups:
        cache[group] = min((ranks[uid] for uid in group if uid in ranks), default=(0, None))[1]


def latest_monthly_tax_mode(db, peers):
    if not billing_tax.ready(db):
        return None
    ids = tuple(sorted(peer.id for peer in peers))
    cache = db.info.setdefault('translation_monthly_tax_modes', {})
    if ids in cache:
        return cache[ids]
    model = billing_tax.TranslationBillingTaxMode
    latest = db.query(model.mode).filter(model.order_id.in_(ids)).order_by(
        model.updated_at.desc(), model.order_id
    ).first()
    cache[ids] = latest[0] if latest else None
    return cache[ids]


def unified_tax_mode(db, project, node, stored, fallback):
    method = payment_method(project)
    if project.sub_client_id and getattr(project, 'settlement_party', None) == 'client':
        return fallback
    preference = (sub_client_finance.load(db, {project.sub_client_id}).get(project.sub_client_id)
                  if db is not None and project.sub_client_id else None)
    if preference and preference.tax_mode:
        return preference.tax_mode
    if method == 'special':
        return None
    peers = monthly_tax_projects(db, project) if db and method in GROUPED_SETTLEMENT_MODES else [project]
    choices = set(billing_tax.available(node))
    # 剩余页为未选版本的银行流水时，原单还没有税价。已匹配的拆页仍按含税价结算。
    if not choices and split_role(node) == 'source' and any(
            price.get('certificate_auto') for child in node['children'] for price in child['prices']):
        choices = {mode for child in node['children'] for mode in billing_tax.available(child)}
    if len(peers) > 1:
        key = ('available', tuple(sorted((peer.id, peer.updated_at) for peer in peers)))
        cache = db.info.setdefault('translation_monthly_tax_modes', {})
        if key not in cache:
            others = [peer for peer in peers if peer.id != project.id]
            preloaded = db.info.get('translation_monthly_tax_preloaded', set())
            pending = [peer for peer in others if peer.id not in preloaded]
            from project_client_manager import attach as attach_client_managers
            attach_client_managers(db, 'translation', [peer for peer in pending if '_project_client_manager' not in peer.__dict__])
            for peer in pending:
                crud._attach_project_client_fields(peer)
            if pending:
                crud._attach_word_count_matrices(db, projects=pending)
                attach_customer_price_defaults(db, pending)
            # 写入后的 flush 会清理计价附表缓存。按结算组补齐缺失项，避免遍历时逐单读取。
            load_charge_metadata(db, others)
            common = choices or {'incl_tax', 'excl_tax'}
            for peer in others:
                peer_node = tree(peer, summary_only=True, amounts_only=True, include_billing_tax_mode=False,
                                 include_version=False)['item']
                peer_choices = billing_tax.available(peer_node)
                if peer_choices:
                    common.intersection_update(peer_choices)
                    if not common:
                        break
            cache[key] = common
        choices = cache[key]
        if len(choices) == 1:
            return next(iter(choices))
        return latest_monthly_tax_mode(db, peers) or fallback
    if len(choices) == 1:
        return next(iter(choices))
    return billing_tax.order_mode(node, stored, fallback) or (
        fallback if node.get('children') else None
    )


def attach_settlement_tax_overrides(db, project, root):
    """手选值按写入范围回显，金额和单据需求继续使用订单的实际计费口径。"""
    method = payment_method(project)
    locked = bool(project.sub_client_id and project.settlement_party == 'client')
    override = root.get('billing_tax_mode')
    if locked:
        override = None
    elif method == 'sub_client':
        preference = sub_client_finance.load(db, {project.sub_client_id}).get(project.sub_client_id)
        override = preference.tax_mode if preference else None
    elif method == 'monthly':
        peers = monthly_tax_projects(db, project)
        if len(peers) > 1:
            override = latest_monthly_tax_mode(db, peers)
    for order in special_settlement.order_nodes(root):
        order['billing_tax_locked'] = locked
        order['billing_tax_mode_override'] = (
            order.get('billing_tax_mode') if method == 'special' and not locked else override
        )


def save_settlement_tax(db, user, project, owner, mode, *, clear_override=False):
    if mode is None and not clear_override:
        return []
    if project.sub_client_id and project.settlement_party == 'client':
        raise HTTPException(422, '当前账期采用客户结算设置，请在客户管理修改')
    if payment_method(project) == 'special':
        billing_tax.save(db, user, project, owner, mode)
        if owner.id == project.id:
            record_project_choices(db, {project.id: {'tax_mode': mode}}, user.id)
        return []
    if payment_method(project) == 'sub_client':
        sub_client_finance.write(db, project.sub_client_id, {'tax_mode':mode}, user.id)
        return []
    peers = monthly_tax_projects(db, project)
    if len(peers) > 1:
        ids = [peer.id for peer in peers]
        db.query(TranslationProject.id).filter(TranslationProject.id.in_(ids)).order_by(
            TranslationProject.id
        ).with_for_update().all()
    others = [peer for peer in peers if peer.id != project.id]
    for peer in others:
        crud._attach_project_client_fields(peer)
    crud._attach_word_count_matrices(db, projects=others)
    load_finance_details(db, others)
    affected = [(peer, audit.capture(peer)) for peer in others]
    for peer in peers:
        billing_tax.save(db, user, peer, peer, mode)
    record_project_choices(db, {
        peer.id: {'tax_mode': mode if peer.id == project.id else None} for peer in peers
    }, user.id)
    db.flush()
    return affected


def finish_settlement_tax(db, user, affected):
    for peer, before in affected:
        confirmations.recheck_after_fee_change(db, peer.id, user.id)
        audit.append(db, user, peer, before)


def sync_statement_month(db, project, scope, value, actor_id, method=None):
    from translation_document_requirements import TranslationProjectDocuments, attach as attach_documents, save as save_documents

    if statement_client_id(project) != scope.client_id or effective_billing_month(project) != scope.billing_month:
        raise HTTPException(409, '项目客户或账单月份已变化，请重新确认同步范围')
    targets = statement_month_projects(db, scope.client_id, scope.billing_month).filter(
        TranslationProject.id != project.id).order_by(TranslationProject.id).with_for_update(of=TranslationProject).populate_existing().all()
    if not targets:
        return 0
    attach_documents(db,targets)
    saved = {row.project_id: row for row in db.query(TranslationProjectDocuments).filter(
        TranslationProjectDocuments.project_id.in_([target.id for target in targets]))}
    changed = 0
    inherited = {}
    for target in targets:
        required = value if (method or payment_method(target))=='special' else None
        if required is None and method is None:
            continue
        existing = saved.get(target.id)
        if existing and (required is None or existing.statement_required is required) and (
            method is None or (existing.quotation_data or {}).get('_payment_method') == method):
            continue
        save_documents(db, target, statement_required=required, payment_method=method, actor_id=actor_id)
        inherited[target.id] = {key: None for key, setting in (
            ('statement_required', required), ('payment_method', method)
        ) if setting is not None}
        target.updated_at = business_now().replace(tzinfo=None)
        changed += 1
    record_project_choices(db, inherited, actor_id)
    return changed


def sync_statement_customer(db, project, scope, value, user, locked_client, payment_method=None, finance_values=None):
    from customer_statements import sync_project_statement_default

    if scope.client_id != locked_client or statement_client_id(project) != scope.client_id:
        raise HTTPException(409, '项目客户已变化，请重新确认客户默认设置')
    sync_project_statement_default(db, scope.client_id, scope.revision, value, user, payment_method, finance_values)


def reconcile_price_directions(node):
    """只修正本次读取的计价视图。原收费行留给审计，保存时才替换。"""
    prices = node['prices']
    if not prices or not node['language_pair']:
        return
    from translation_direction_service import stored_directions
    directions = stored_directions(node['language_pair'])
    if not directions:
        return
    stale = [p for p in prices if p['language_pair'] not in directions]
    if not stale:
        return
    kept = [p for p in prices if p['language_pair'] in directions]
    missing = [d for d in directions if not any(p['language_pair'] == d for p in kept)]
    node['recorded_prices'] = prices
    node['previous_price_directions'] = list(dict.fromkeys(p['language_pair'] for p in stale))
    node['prices'] = kept
    if prices[0] in stale:
        node.update(amount=None, adjusted_total=None, adjusted_total_incl_tax=None)
    for direction in missing:
        # 仅一对一时保留原计量口径。不能将旧金额、税额、参考价绑定带入新语种。
        source = stale[0] if len(stale) == len(missing) == 1 else {}
        subtype = source.get('project_subtype')
        types = node.get('project_subtypes') or []
        if types and subtype not in types:
            subtype = types[0] if len(types) == 1 else None
        kept.append(dict(id=source.get('id'), language_pair=direction, project_subtype=subtype,
                         currency=source.get('currency','CNY'), metric=source.get('metric','customer_auto'),
                         unit_size=source.get('unit_size','1'), amount=None, tax_prices={},
                         reference_id=None, reference_revision=None))


def tree(project, billing_month=None, *, summary_only=False, include_billing_tax_mode=True, include_version=True, amounts_only=False, include_payment_details=True):
    from customer_finance_sync import reference_tax
    import translation_certificate_rates as certificates
    client_name = _pricing_client_name(project)
    certificate_client = client_name.strip() == certificates.CLIENT
    owners, numbers, parents = hierarchy(project)
    db=object_session(project)
    amount_cache=db.info.get('revenue_project_amount_cache') if db is not None else None
    amounts_only=amounts_only or amount_cache is not None
    amount_key=(project.id,billing_month,include_billing_tax_mode)
    if amount_cache is not None and amount_key in amount_cache:
        from copy import deepcopy
        return {'item':deepcopy(amount_cache[amount_key]),'version':None}
    method = payment_method(project)
    settlement_party = getattr(project, 'settlement_party', 'sub_client' if project.sub_client_id else 'client')
    uses_parent_settings = bool(project.sub_client_id and settlement_party == 'client')
    document_defaults = getattr(project, 'customer_document_defaults', {})
    sub_documents = (sub_client_finance.document_settings(
        db.info.get('settlement_workspace_payloads', {}).get(statement_client_id(project)), project.sub_client_id
    ) if db is not None and project.sub_client_id and not uses_parent_settings else {})
    sub_finance = (sub_client_finance.load(db, {project.sub_client_id}).get(project.sub_client_id)
                   if db is not None and project.sub_client_id and not uses_parent_settings else None)
    explicit_modes=order_pricing_modes(db,project)
    total_adjustments=getattr(project,'order_total_adjustments',{})
    meta=rates.metadata(db,[charge.id for owner in owners for charge in owner.customer_charge_items]) if db else {}
    references=getattr(project,'customer_price_defaults',[])
    catalog, categories = None, {}
    if certificate_client and db is not None:
        if not hasattr(project, '_certificate_price_context'):
            prepare_certificate_prices(db, [project])
        catalog, categories = getattr(project, '_certificate_price_context', (None, {}))
    nodes = {}
    for owner in owners:
        key = str(owner.id); row = primary(owner)
        rate = signature(row)
        nodes[key] = dict(id=key,root_id=str(project.id),order_no=numbers[key],project_name=(project.source_file_name or project.project_name) if owner is project else owner.sub_project_name,
            pricing_mode=row.pricing_mode if row else 'metric',
            direct_pricing=False, fixed_pricing_from=None, _has_fixed_charge=bool(row and row.pricing_mode=='fixed'),
            client_short_name=client_name or project.client_name or '-',project_status=project.project_status if owner is project else owner.status,
            project_subtypes=__import__("translation_service_content").project_subtypes(getattr(owner,"service_content",None) or project.service_content),
            language_pair=owner.language_pair or project.language_pair, children=[], amount=str(rate[0]) if rate and rate[0] is not None else None,
            currency=rate[1] if rate else 'CNY',metric=rate[2] if rate else 'characters_no_spaces',unit_size=str(rate[3] or 1) if rate else '1',
            adjusted_total=str(row.total_excl_tax) if row and row.total_excl_tax is not None else None,
            adjusted_total_incl_tax=str(row.total_incl_tax) if row and row.total_incl_tax is not None else None,
            billing_month=effective_billing_month(project,owner),recorded_billing_month=row.billing_month if row else None,statement_required=bool(getattr(project,'statement_required',True)),
            quotation_required=bool(getattr(project,'effective_quotation_required',project.quotation_required)),invoice_requirement_override=getattr(project,'effective_invoice_required',None),quotation_draft=getattr(project,'quotation_draft',None),document_notes=dict(getattr(project,'document_notes',{}) or {}),invoice_data=getattr(project,'invoice_data',{}),statement_required_explicit=bool(getattr(project,'statement_required_explicit',False)),
            explanation=row.remarks or '' if row else '',word_count_matrix=owner.word_count_matrix)
        if amount_cache is None:
            from project_billing_periods import fields,translation_view
            nodes[key].update(fields(translation_view(project)))
        nodes[key]['additional_fees']=(getattr(project,'additional_service_fees',{}) or {}).get(key,{})
        nodes[key]['word_count_matrix_source']=getattr(owner,'word_count_matrix_source','project' if owner is project else 'suborder')
        if split_role(owner):
            nodes[key]['page_split'] = owner.page_split
        if not summary_only:nodes[key].update(finance_notes.values(db,project,owner,row))
        nodes[key]['word_count_sub_order_count']=getattr(owner,'word_count_sub_order_count',0)
        if key in categories:
            for name in ('certificate', 'certificate_category', 'project_file_id', 'certificate_applicable'):
                if name in categories[key]:
                    nodes[key][name] = categories[key][name]
        nodes[key]['prices']=rates.order_rates(db,owner,owner.language_pair or project.language_pair,meta) if db else []
        if amount_cache is None:
            from translation_price_review import notice
            nodes[key]['price_change_notice']=notice(db,[project.id])
        effective_client_id=project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
        nodes[key]['client_id']=str(effective_client_id) if effective_client_id else None
        nodes[key]['sub_client_id']=str(project.sub_client_id) if project.sub_client_id else None
        nodes[key]['settlement_party'] = settlement_party
        nodes[key]['document_sub_client_id'] = nodes[key]['sub_client_id'] if settlement_party == 'sub_client' else None
        nodes[key]['sub_client_invoice_required'] = sub_documents.get('invoice_required')
        nodes[key]['sub_client_statement_required'] = sub_finance.statement_required if sub_finance else None
        nodes[key]['sub_client_short_name']=getattr(project,'sub_client_short_name',None)
        nodes[key]['sub_client_name']=getattr(project,'sub_client_name',None)
        nodes[key]['sub_client_code']=getattr(project,'sub_client_code',None)
        nodes[key]['billing_period']=getattr(project,'billing_period',{})
        nodes[key]['client_manager']=getattr(project,'client_manager',None) or ''
        manager_id=getattr(project,'client_manager_id',None)
        nodes[key]['client_manager_id']=str(manager_id) if manager_id else None
        nodes[key]['payment_method']=method
        if project.sub_client_id and not uses_parent_settings:
            quotation_default = sub_finance.quotation_required if sub_finance else None
            nodes[key]['quotation_required'] = (quotation_default if quotation_default is not None
                                                else bool(project.quotation_required))
            if getattr(project, 'customer_document_sources', {}).get('invoice_required'):
                nodes[key]['invoice_requirement_override'] = None
        if uses_parent_settings:
            nodes[key]['quotation_required'] = bool(document_defaults.get('quotation_required'))
        if nodes[key]['payment_method']=='special' and owner is not project:
            nodes[key]['invoice_requirement_override']=getattr(project,'order_invoice_requirements',{}).get(key,nodes[key]['invoice_requirement_override'])
            nodes[key]['statement_required']=getattr(project,'order_statement_requirements',{}).get(key,nodes[key]['statement_required'])
        nodes[key]['has_monthly_payment_peers']=getattr(project, 'has_monthly_payment_peers', False)
        period_number = getattr(project, 'settlement_period_number', None)
        nodes[key]['settlement_period_number'] = period_number if isinstance(period_number, int) else None
        nodes[key]['statement_status']=getattr(owner,'statement_status',[])
        if owner is project:
            nodes[key]['customer_document_defaults']=getattr(project,'customer_document_defaults',{})
            nodes[key]['customer_document_sources']={**getattr(project,'customer_document_sources',{})}
            if payment_method(project)!='special':
                nodes[key]['customer_document_sources']['invoice_required']=False
            nodes[key]['customer_statements']=getattr(project,'customer_statements',[])
            if db and not summary_only and include_payment_details:
                from icbc_payment_reviews import with_project_reviews
                payment = getattr(project, 'payment_confirmation', None)
                if payment is None:
                    payment = confirmations.read(db,project.id)
                nodes[key]['payment_confirmation'] = with_project_reviews(db, project.id, {'confirmation': payment})['confirmation']
                from payment_deposit_refund import refund_fields
                nodes[key].update(refund_fields(payment))
            else:
                nodes[key]['payment_confirmation'] = None
            nodes[key]['statement_required']=bool(getattr(project,'statement_required',True))
            nodes[key]['updated_at']=business_datetime(project.updated_at).isoformat() if project.updated_at else None
    for key, parent in parents.items():
        nodes[parent]['children'].append(nodes[key])

    def calculate_base(node, inherited=None, fixed_from=None):
        requested = explicit_modes.get(node['id'])
        if node['children'] and requested == 'fixed':
            node.update(pricing_mode='fixed',direct_pricing=True)
        if fixed_from:
            node['fixed_pricing_from'] = fixed_from
            node['pricing_mode'] = 'fixed'
            node['direct_pricing'] = True
            node['prices'] = []
            if not node.pop('_has_fixed_charge'):
                node.update(adjusted_total=None, adjusted_total_incl_tax=None)
        else:
            node.pop('_has_fixed_charge')
        if node['children'] and not node['direct_pricing']:
            from translation_price_rollup import aggregate_node, apply_total_adjustment
            original_children=node['children'];included=[]
            legacy_source=node if node['prices'] and requested!='aggregate' else inherited
            for child in original_children:
                calculate(child,legacy_source)
                if not billing_month or child['matches_month']:included.append(child)
            matches=not billing_month or effective_billing_month(project)==billing_month
            aggregate_node(node,list(billable_children(included)))
            node['children'] = included
            apply_total_adjustment(node,total_adjustments.get(node['id']),matches or bool(included))
            node['matches_month']=matches or bool(included)
            return
        if node['pricing_mode']=='fixed':
            included=[]
            for child in node['children']:
                calculate(child, fixed_from=fixed_from or node['order_no'])
                if not billing_month or child['matches_month']:included.append(child)
            matches=not billing_month or effective_billing_month(project)==billing_month
            excl={node['currency']:node['adjusted_total']} if node['adjusted_total'] is not None and matches else {}
            incl={node['currency']:node['adjusted_total_incl_tax']} if node['adjusted_total_incl_tax'] is not None and matches else {}
            node.update(children=included,matches_month=matches or bool(included),totals=excl,adjusted_totals=dict(excl),totals_excl_tax=excl,totals_incl_tax=incl,incomplete=not excl and not incl,quantity=None,own_total=None)
            node.update(calculated_totals_excl_tax=excl,calculated_totals_incl_tax=incl)
            from translation_price_rollup import apply_total_adjustment, sum_child_amounts
            for kind in ('excl_tax','incl_tax'):
                field='totals_'+kind
                child_adjustments=sum_child_amounts(included,'adjusted_totals_'+kind)
                child_adjustments={currency:amount for currency,amount in child_adjustments.items() if currency not in node[field]}
                node['adjusted_totals_'+kind]=child_adjustments
                node[field]={**child_adjustments,**node[field]}
            node['adjusted_totals'].update(node['adjusted_totals_excl_tax'])
            apply_total_adjustment(node,total_adjustments.get(node['id']),matches)
            node['incomplete']=not (node['totals_excl_tax'] or node['totals_incl_tax'])
            return
        reconcile_price_directions(node)
        # 全拆后原单已没有可计价的证件，不能再套用普通参考价，也不缺单价。
        empty_source = (certificate_client and split_role(node) == 'source'
                        and node['page_split'].get('remaining_pages') == 0
                        and not node['prices'] and node['amount'] is None)
        if empty_source:
            node['page_split_without_charge'] = True
        allow_inheritance=not empty_source and node['id'] not in getattr(project,'cleared_price_orders',())
        if catalog and allow_inheritance:
            if not node['prices']:
                node['prices'] = certificates.automatic_prices(catalog, node)
            else:
                for price in node['prices']:
                    fill_certificate_price(catalog, node, price)
        if allow_inheritance and not node['direct_pricing'] and not node['prices'] and inherited:
            choices=set(str(node['language_pair'] or '').split('；'))
            node['prices']=[
                {**row,'id':None,'inherited':True,
                 'tax_prices':{**(row.get('tax_prices') or {}),'total_excl_tax':None,'total_incl_tax':None}}
                for row in inherited['prices'] if (not node['language_pair'] or row['language_pair'] in choices)
                and not (certificate_client and certificates.scoped(row))
            ]
        use_defaults = references and allow_inheritance
        if not node['prices'] and use_defaults:
            types=node.get('project_subtypes') or []
            matches=rate_matching.references_for_new_prices(references,(node['language_pair'] or '').split('；')[0],node['word_count_matrix'],types)
            node['prices']=[
                {**row,'project_subtype':row.get('project_subtype') or (types[0] if len(types)==1 else None),'id':None,'reference_id':row['id'],'reference_revision':row['revision'],'auto_reference':True,
                 'tax_prices':reference_tax(row) or {'unit_price_excl_tax':row['amount']}}
                for row in matches if len(matches)==1
            ]
        elif use_defaults:
            for price in node['prices']:
                if price['amount'] is not None or price.get('reference_id') or price.get('certificate_auto'):
                    continue
                reference=rate_matching.automatic_reference(references,price,node['word_count_matrix'])
                if reference:
                    price.update(amount=reference['amount'], reference_id=reference['id'], reference_revision=reference['revision'],auto_reference=True,
                                 tax_prices={**(reference_tax(reference) or {'unit_price_excl_tax':reference['amount']}),
                                             **{key:value for key,value in price['tax_prices'].items() if key.startswith('total_')}})
        amounts={};missing=False
        tax_amounts={'excl_tax':{},'incl_tax':{}}
        computed_tax={'excl_tax':{},'incl_tax':{}}
        adjusted_currencies={kind:set() for kind in tax_amounts}
        for price in node['prices']:
            if price.get('reference_id'):
                child_refs = getattr(project, 'sub_client_reference_ids', ())
                price['reference_scope'] = 'sub_client' if price['reference_id'] in child_refs else 'client'
            quantity,dimension,actual_metric,quantity_error=quantity_basis.resolve(node['word_count_matrix'],price['metric'])
            if price.get('needs_price_review'):
                price.update(quantity=quantity,quantity_dimension=dimension,quantity_metric=actual_metric,
                             quantity_error='计价条件有变动，请核实或修改原价',total=None)
                missing=True
                node['amount']=None
                continue
            price['quantity']=quantity
            price['quantity_dimension']=dimension;price['quantity_metric']=actual_metric;price['quantity_error']=quantity_error
            amount=None if quantity is None or price['amount'] is None else (Decimal(str(quantity))*Decimal(price['amount'])/Decimal(price['unit_size'])).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
            price['total']=str(amount) if amount is not None else None
            for kind, values in tax_amounts.items():
                tax = price.get('tax_prices') or {}
                total = tax.get('total_'+kind)
                if total is not None:
                    adjusted_currencies[kind].add(price['currency'])
                unit = tax.get('unit_price_'+kind)
                if unit is not None and quantity is not None:computed_tax[kind][price['currency']]=computed_tax[kind].get(price['currency'],Decimal(0))+Decimal(str(quantity))*Decimal(str(unit))/Decimal(price['unit_size'])
                if total is None and unit is not None and quantity is not None:
                    total = Decimal(str(quantity))*Decimal(str(unit))/Decimal(price['unit_size'])
                if total is not None:
                    values[price['currency']] = values.get(price['currency'],Decimal(0))+Decimal(str(total))

            if amount is None:missing=True
            else:amounts[price['currency']]=amounts.get(price['currency'],Decimal(0))+amount
        if not empty_source and not node['direct_pricing'] and node['amount'] is None and inherited and (not inherited['prices'] or node['prices']):
            for key in ('amount','currency','metric','unit_size'):
                node[key] = inherited[key]
            node['inherited'] = True
            node['billing_month'] = node['billing_month'] or inherited.get('billing_month')
        count = node['word_count_matrix'].get('customer', {}).get(node['metric'])
        node['quantity'] = count
        own = None if count is None or node['amount'] is None else (Decimal(str(count))*Decimal(node['amount'])/Decimal(node['unit_size'])).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
        if empty_source:
            own = Decimal('0.00')
            tax_amounts['incl_tax']['CNY'] = computed_tax['incl_tax']['CNY'] = own
        node['own_total'] = str(own) if own is not None else None
        totals, adjusted, incomplete = {}, {}, False
        original_children=[] if node['direct_pricing'] else node['children']
        included=[]
        if node['direct_pricing']:
            for child in node['children']:
                calculate(child,inherited)
                if not billing_month or child['matches_month']:included.append(child)
        for child in original_children:
            calculate(child, node if node['amount'] is not None else None)
            if billing_month and not child['matches_month']: continue
            included.append(child)
            incomplete |= child['incomplete']
            for key, value in child['totals'].items(): totals[key] = totals.get(key, Decimal(0))+Decimal(value)
            for key, value in child['adjusted_totals'].items(): adjusted[key] = adjusted.get(key, Decimal(0))+Decimal(value)
        matches=not billing_month or effective_billing_month(project)==billing_month
        if not original_children:
            incomplete = matches and (missing if node['prices'] else own is None)
            if matches and node['prices']:totals.update(amounts)
            elif matches and own is not None: totals[node['currency']] = own
            effective = Decimal(node['adjusted_total']) if node['adjusted_total'] is not None else own
            if matches and node['prices']:adjusted.update(amounts)
            if matches and effective is not None and (node['adjusted_total'] is not None or not node['prices']): adjusted[node['currency']] = effective
        elif node['adjusted_total'] is not None and matches:
            # 父级明确调整金额只覆盖本币种；其他币种仍单列。
            adjusted[node['currency']] = Decimal(node['adjusted_total'])
        for kind in tax_amounts:
            node['calculated_totals_'+kind]={currency:str(value.quantize(Decimal('.01'),rounding=ROUND_HALF_UP)) for currency,value in computed_tax[kind].items()}
            values = {} if original_children else tax_amounts[kind]
            if original_children:
                for child in included:
                    for currency, value in child.get('totals_'+kind,{}).items():
                        values[currency]=values.get(currency,Decimal(0))+Decimal(value)
            override=node.get('adjusted_total' if kind=='excl_tax' else 'adjusted_total_incl_tax')
            if override is not None and matches:
                values[node['currency']]=Decimal(override)
                adjusted_currencies[kind].add(node['currency'])
            node['totals_'+kind]={currency:str(value.quantize(Decimal('.01'),rounding=ROUND_HALF_UP)) for currency,value in values.items()}
            node['adjusted_totals_'+kind]={currency:value for currency,value in node['totals_'+kind].items()
                                          if matches and currency in adjusted_currencies[kind]}
        node.update(children=included,matches_month=matches or bool(included),totals={k:str(v) for k,v in totals.items()},adjusted_totals={k:str(v) for k,v in adjusted.items()},incomplete=incomplete)
        from translation_price_rollup import apply_total_adjustment
        apply_total_adjustment(node,total_adjustments.get(node['id']),matches)
    def calculate(node,*args,**kwargs):
        if split_role(node) == 'source':
            # 本文件只计剩余工作量。拆页单独计价，独立应用自己保存的税价与折扣。
            children = node['children']
            node['children'] = []
            calculate_base(node,*args,**kwargs)
            for child in children:
                calculate(child,*args,**kwargs)
                if not billing_month or child['matches_month']:
                    node['children'].append(child)
            node['matches_month'] |= bool(node['children'])
        else:
            calculate_base(node,*args,**kwargs)
        from additional_service_fees import apply_translation
        apply_translation(node)
    root=nodes[str(project.id)];calculate(root)
    def count_children(node):
        node['child_order_count'] = sum(1 + count_children(child) for child in node['children'])
        return node['child_order_count']

    count_children(root)
    if root['children'] and not amounts_only:
        order_directions={str(owner.id):owner.language_pair for owner in owners}
        root['missing_child_orders']=missing_child_order_fields(root,order_directions)
    if include_billing_tax_mode:
        from customer_statements import load_customer_tax_preferences
        client_id = statement_client_id(project)
        default_mode='incl_tax' if db and load_customer_tax_preferences(db,[client_id]).get(client_id) else 'excl_tax'
        stored=billing_tax.modes(db,project.id)
        billing_tax.attach(root,stored,default_mode,unified_tax_mode(db,project,root,stored,default_mode))
    for node in nodes.values():
        if split_role(node) == 'source':
            finish_source(node)
    if include_billing_tax_mode:
        if amounts_only:
            # 营收只遍历每笔含税口径的最终结果一次，只有同组的计税前树需要复用。
            return {'item':root,'version':None}
        from translation_project_invoices import invoice_required
        for node in nodes.values():
            if uses_parent_settings:
                node['invoice_requirement_override'] = document_defaults.get('invoice_required')
            node['invoice_required'] = invoice_required(node)
    if amounts_only:
        if amount_cache is not None:
            from copy import deepcopy
            amount_cache[amount_key]=deepcopy(root)
        return {'item':root,'version':None}
    # 对账单需求独立于计费税口径；完整详情及精简列表必须使用同一规则。
    # 没有客户/子客户明确设置时，沿用单据默认值（客户类型、付款状态及项目设置）。
    for node in nodes.values():
        if method != 'special' or project.sub_client_id:
            statement_default = (document_defaults.get('statement_required') if uses_parent_settings
                                 else sub_finance.statement_required if sub_finance else
                                 project.statement_required if getattr(project,'statement_required_explicit',False) else
                                 document_defaults.get('statement_required'))
            if statement_default is not None:
                node['statement_required'] = bool(statement_default)
    if root['payment_method']=='special' and any(node['statement_required'] for node in nodes.values() if not node.get('fixed_pricing_from')):
        root['has_statement_required_orders'] = True
    # 已实际形成对账单的项目/子订单，不再被客户默认值或税口径显示为“不需”。
    for node in nodes.values():
        if node.get('statement_status'):
            node['statement_required']=True
    if root['payment_method']=='special' and any(node['statement_required'] for node in nodes.values() if not node.get('fixed_pricing_from')):
        root['has_statement_required_orders']=True
    return {'item':root,'version':version(project) if include_version and not summary_only else None}


def effective_statement_requirements(db, projects):
    from translation_document_requirements import attach as attach_documents
    from translation_customer_type import attach as attach_customer_types
    from translation_statement_status import attach as attach_statement_status
    attach_customer_types(db, projects)
    attach_documents(db, projects)
    # 与财务列表一致：已有真实对账单的订单不能按历史需求值归入“无需”。
    attach_statement_status(db, projects)
    attach_monthly_payment_peers(db, projects)
    required = {}
    preferences=sub_client_finance.load(db,{project.sub_client_id for project in projects if project.sub_client_id})
    pending=[]
    for project in projects:
        if getattr(project,'statement_status',None):
            required[project.id]=True
            continue
        special = payment_method(project)=='special'
        if not special or project.sub_client_id:
            defaults=getattr(project,'customer_document_defaults',{})
            preference=preferences.get(project.sub_client_id)
            uses_parent=project.sub_client_id and getattr(project,'settlement_party',None)=='client'
            value=(defaults.get('statement_required') if uses_parent else
                   preference.statement_required if preference else
                   project.statement_required if getattr(project,'statement_required_explicit',False) else
                   defaults.get('statement_required'))
            if value is not None:
                # 特殊结算下已出单的子订单仍可覆盖“不需要”的客户默认值。
                if special and not value and any(getattr(child,'statement_status',None) for child in project.sub_orders):
                    pending.append(project)
                    continue
                required[project.id]=bool(value)
                continue
        # 普通结算没有订单级需求覆盖。特殊结算母单已需要对账时，
        # 子单即使全部不需要也不会改变结果。
        if not special or project.statement_required:
            required[project.id]=bool(project.statement_required)
            continue
        pending.append(project)
    if not pending:
        return required
    preload_monthly_tax_projects(db, pending)
    load_finance_details(db, pending, tax_only=True)
    crud._attach_word_count_matrices(db, projects=pending)
    from project_client_manager import attach as attach_managers
    attach_managers(db,'translation',pending)
    for project in pending:
        crud._attach_project_client_fields(project)
        root = tree(project, summary_only=True)['item']
        required[project.id] = root['statement_required'] or root.get('has_statement_required_orders', False)
    return required


def load_finance_details(db, projects, *, tax_only=False, include_billing_tax=True, include_price_defaults=True):
    from customer_statements import load_customer_tax_preferences

    project_ids = [project.id for project in projects]
    sub_client_finance.load(db, {project.sub_client_id for project in projects if project.sub_client_id})
    if include_billing_tax:
        load_customer_tax_preferences(db, [project.client_id for project in projects])
        billing_tax.load_modes(db, project_ids)
    if include_price_defaults:
        attach_customer_price_defaults(db, projects)
    if not tax_only:
        finance_notes.load_rows(db, project_ids)


def prepare_certificate_prices(db, projects):
    # 同一批母子单先取分类和客户价目，再计算各行及汇总；仅读取，不生成收费记录。
    import translation_certificate_rates as certificates
    targets = []
    catalogs = {}
    for project in projects:
        if _pricing_client_name(project).strip() != certificates.CLIENT:
            continue
        client_id = statement_client_id(project)
        if not client_id:
            continue
        if client_id not in catalogs:
            client = db.get(Client, client_id)
            catalogs[client_id] = certificates.catalog(db, client) if client else None
        if not catalogs[client_id]:
            continue
        root_id = str(project.id)
        children = [dict(id=str(child.id), root_id=root_id) for child in project.sub_orders]
        root = dict(id=root_id, root_id=root_id, client_short_name=certificates.CLIENT, children=children)
        targets.append(root)
        project._certificate_price_context = (catalogs[client_id], {node['id']:node for node in [root,*children]})
    certificates.attach_categories(db, targets)


def fill_certificate_price(catalog, node, price):
    from translation_certificate_rates import automatic_reference
    match = automatic_reference(catalog, node, price)
    if not match:
        return False
    price.update({**match, 'id':price.get('id')})
    return True


def attach_customer_price_defaults(db, projects):
    from chat_metadata_cache import get_or_load

    prepare_certificate_prices(db, projects)
    owners = {project.id: project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
              for project in projects}
    client_ids = sorted({key for key in owners.values() if key}, key=str)
    child_ids = sorted({p.sub_client_id for p in projects if p.sub_client_id}, key=str)
    references = {}
    child_references = {}
    if client_ids and rates.ready(db):
        def _load_rates():
            model = rates.CustomerTranslationRate
            query = db.query(model).filter(model.client_id.in_(client_ids), model.active.is_(True))
            refs = {}
            for row in query.filter(~model.rate_key.startswith('sub:')).all():
                refs.setdefault(row.client_id, []).append(rates.serialize(row))
            child_refs = {}
            if child_ids and rates.sub_rates_ready(db):
                scope = rates.SubClientTranslationRate
                for row, sub_id in query.join(scope, scope.rate_id == model.id).add_columns(scope.sub_client_id).filter(scope.sub_client_id.in_(child_ids)):
                    child_refs.setdefault((row.client_id, sub_id), []).append(rates.serialize(row))
            return refs, child_refs

        cache_key = (tuple(map(str, client_ids)), tuple(map(str, child_ids)))
        references, child_references = get_or_load(db, 'customer_rates', cache_key, _load_rates, ttl=30.0)
    for project in projects:
        client_id = owners[project.id]
        child_rates = child_references.get((client_id, project.sub_client_id), [])
        project.sub_client_reference_ids = {row['id'] for row in child_rates}
        project.customer_price_defaults = rates.project_rate_defaults(references.get(client_id, []), child_rates)


def missing_child_order_fields(root, order_directions):
    missing = {'language_pair': [], 'word_count': [], 'unit_price': []}
    root['price_direction_mismatches'] = []

    def visit(node):
        if node['children']:
            for child in node['children']:
                visit(child)
            if split_role(node) != 'source' or node.get('page_split_without_charge'):
                return

        directions = {value.strip() for value in (order_directions.get(node['id']) or '').split('；') if value.strip()}
        order_no = node['order_no']
        if not directions:
            missing['language_pair'].append(order_no)
        if matches_missing_fields(node, word_count=True):
            missing['word_count'].append(order_no)
        if node['pricing_mode'] != 'fixed':
            priced_directions = set()
            has_empty_rate = False
            for price in node['prices']:
                tax = price.get('tax_prices') or {}
                if any(value is not None for value in (price.get('amount'), tax.get('unit_price_excl_tax'), tax.get('unit_price_incl_tax'))):
                    priced_directions.add(price.get('language_pair'))
                else:
                    has_empty_rate = True
            if directions and (priced_directions - {None, ''}) - directions:
                root['price_direction_mismatches'].append(order_no)
            if not priced_directions or has_empty_rate or directions - priced_directions:
                missing['unit_price'].append(order_no)

    for child in root['children']:
        visit(child)
    return missing


def read(db, project_id, *, invoice_only=False, saved_order_id=None):
    # 保存后也会复用当前会话：通过公共查询批量刷新订单、收费及统计，避免逐个子单查询。
    project=crud.get_translation_project(db,project_id,refresh=True)
    if not project: raise HTTPException(404,'笔译项目不存在')
    attach_monthly_payment_peers(db,[project])
    attach_customer_price_defaults(db,[project])
    result=tree(project,include_version=not invoice_only)
    if saved_order_id is not None:
        # 复用已刷新的订单树，避免项目编辑窗口保存后再次拉取整份项目。
        from schemas import TranslationSubOrderChargeItemResponse
        owner = next((order for order in [project, *project.sub_orders] if order.id == saved_order_id), None)
        if owner is not None:
            result['saved_charge_items'] = [
                TranslationSubOrderChargeItemResponse.model_validate(row).model_dump(mode='json')
                for row in owner.customer_charge_items
            ]
    if invoice_only:
        # 发票展示不使用价格编辑版本、经理名册、客户参考价库或付款明细。
        # 发票自身的并发版本仍由 translation_project_invoices 根据实时状态生成。
        return {**result,'payment':{'version':None}}
    attach_settlement_tax_overrides(db, project, result['item'])
    from payment_plan_storage import translation_scope
    statement,_,projection=translation_scope(db,project)
    result['item']['payment_plan_statement_totals']=statement
    if projection:
        result['item']['payment_confirmation']={**result['item']['payment_confirmation'],**projection}
    from client_primary_managers import attach_finance_manager_roles
    attach_finance_manager_roles(db,[result['item']])
    from customer_statements import CustomerStatementPreference
    client_id=project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
    if client_id:
        preference=db.get(CustomerStatementPreference,client_id)
        result['item']['customer_preference_revision']=preference.revision if preference else 0
    result['document_consistency_review'] = getattr(project, 'document_consistency_review', None)
    from translation_payment_service import read as read_payments
    result['payment']=read_payments(db,project,plan_projection=projection)
    result['reference_prices']=rates.library(db,client_id) if client_id else {'ready':rates.ready(db),'items':[],'version':''}
    if client_id and project.sub_client_id:
        result['sub_client_reference_prices'] = rates.library(db, client_id, project.sub_client_id)
    return result


def document_consistency_rows(root):
    """Compare effective requirements for the mother order and all descendants."""
    values = []

    def visit(order, inherited_invoice=None, inherited_tax=None):
        invoice = inherited_invoice if order.get('fixed_pricing_from') else order.get('invoice_required')
        tax = inherited_tax if order.get('fixed_pricing_from') else order.get('effective_billing_tax_mode')
        values.append(dict(id=order['id'], order_no=order['order_no'], quotation=bool(order['quotation_required']),
                           statement=bool(order['statement_required']), invoice=invoice, tax=tax,
                           fixed_pricing_from=order.get('fixed_pricing_from'),
                           totals_excl_tax=order.get('totals_excl_tax', {}), totals_incl_tax=order.get('totals_incl_tax', {})))
        for child in order['children']:
            visit(child, invoice, tax)

    visit(root)
    return values


def save_document_consistency_review(db, user, project_id, submitted):
    from translation_document_requirements import save_consistency_review
    project = crud.get_translation_project(db, project_id, refresh=True)
    attach_monthly_payment_peers(db, [project])
    method = payment_method(project)
    rows = document_consistency_rows(tree(project, include_version=False)['item']) if method in (*GROUPED_SETTLEMENT_MODES,'statement') else []
    previous = project.document_consistency_review
    snapshot = [(row['id'], row['quotation'], row['statement'], row['invoice'], row['tax']) for row in rows]
    if any(row[1:] != snapshot[0][1:] for row in snapshot[1:]):
        reason = submitted.reason.strip()
        if submitted.snapshot != snapshot or not reason:
            raise HTTPException(409, dict(code='document_consistency_review', rows=rows,
                message='请核对各订单的单据需求和计费口径，统一设置或填写保留差异的理由'))
        review = {'method': method, 'snapshot': [list(value) for value in snapshot], 'reason': reason}
    else:
        review = None
    if previous != review:
        save_consistency_review(db, project, review, user.id)
        base = {'order_no': project.order_no, 'project_name': project.project_name}
        key = str(project_id)
        audit.append_snapshots(db, user, project_id,
            {key: {**base, 'document_consistency_review': previous}},
            {key: {**base, 'document_consistency_review': review}})


def payment_match_order(node):
    return {**{field:node[field] for field in (
        'id','order_no','project_name','totals_excl_tax','totals_incl_tax','billing_totals','incomplete','prices'
    )}, 'fixed_pricing_from':node.get('fixed_pricing_from'),
        **{key:node[key] for key in ('page_split','page_split_own') if key in node},
        'children':[payment_match_order(child) for child in node['children']]}


def settlement_order_details(order, node, inherited=None):
    fixed = node['fixed_pricing_from']
    aggregate = bool(node.get('price_aggregate'))
    order['price_aggregate'] = aggregate
    order['pricing_mode'] = node['pricing_mode']
    order['billing_tax_pending'] = bool(node.get('billing_tax_pending'))
    order['billing_tax_mode_override'] = node['billing_tax_mode_override']
    order['billing_tax_locked'] = node['billing_tax_locked']
    order['document_requirements'] = dict(
        quotation=node['quotation_required'], statement=node['statement_required'],
        invoice=inherited['invoice'] if fixed and inherited else node['invoice_required'],
        tax=inherited['tax'] if fixed and inherited else node['effective_billing_tax_mode'],
    )
    order['billing_tax_choices'] = (
        [] if aggregate or fixed else billing_tax.available(node)
    )
    for child, child_node in zip(order['children'], node['children']):
        settlement_order_details(child, child_node, order['document_requirements'])


def payment_summary(db, project, method=None, *, include_orders=False):
    """汇总母订单金额，已生成对账单以实际入账的账单为准。"""
    attach_monthly_payment_peers(db, [project])
    if method is None:
        method = payment_method(project)
        if method=='monthly' and tree(project,summary_only=True)['item']['statement_required']:
            method='statement'
    client_id, month = statement_client_id(project), effective_billing_month(project)
    result = dict(method=method, month=month, totals_excl_tax={}, totals_incl_tax={}, billing_totals={},
                  internal_notes=[], customer_notes=[], pending=False, board_name=None)
    if method in GROUPED_SETTLEMENT_MODES:
        result['order_count'] = 0
        if include_orders:
            result['orders'] = []
    if method in ('individual','special') or not client_id or not month or method=='sub_client' and not project.sub_client_id:
        return result

    def add_totals(field, amounts):
        totals = result[field]
        for currency, amount in amounts.items():
            totals[currency] = Decimal(totals.get(currency, 0)) + Decimal(amount)

    def add_notes(node, customer=True):
        for field, note in [('internal_notes', node.get('explanation')), ('customer_notes', node.get('customer_explanation') if customer else None)]:
            if note:
                result[field].append(f"{node['order_no']}  {note}")

    if method == 'statement':
        from customer_statement_workspace import StatementWorkspace, display_rows
        from translation_statement_status import attach as attach_statement_status
        attach_statement_status(db, [project])
        boards = getattr(project, 'statement_status', [])
        if len(boards) > 1:
            result.update(pending=True, message='项目关联多张对账单，请先核对实际付款对应的对账单。')
            return result
        if boards:
            link = boards[0]
            workspace = db.get(StatementWorkspace, UUID(link['client_id']))
            if workspace:
                board = next((entry for entry in workspace.payload['boards'] if entry['id'] == link['board_id']), None)
                if board and (payment_method(project)!='sub_client' or board.get('sub_client_id')==str(project.sub_client_id)):
                    _, lines = display_rows(workspace.payload, board)
                    result.update(board_name=board['name'], statement_projects=[])
                    roots = {}
                    for line in lines:
                        roots.setdefault(line['root_id'], set()).add(line['billing_month'])
                        if not line.get('counted_in_total', True):
                            continue
                        if line['subtotal'] is not None:
                            label = line.get('unit_label')
                            incl = label == '含税' if label in ('含税', '不含税') else board['tax_included']
                            add_totals('totals_incl_tax' if incl else 'totals_excl_tax', {line['currency']: line['subtotal']})
                            add_totals('billing_totals', {line['currency']: line['subtotal']})
                        else:
                            result['pending'] = True
                        if line.get('remarks'):
                            result['customer_notes'].append(f"{line['order_no']}  {line['remarks']}")
                    for order in db.query(TranslationProject).filter(TranslationProject.id.in_([UUID(key) for key in roots])).order_by(TranslationProject.order_no):
                        charge = primary(order)
                        add_notes({'order_no': order.order_no, **finance_notes.values(db, order, order, charge)}, customer=False)
                        result['statement_projects'].append(dict(id=str(order.id), order_no=order.order_no,
                            project_name=order.project_name, billing_month='、'.join(sorted(roots[str(order.id)]))))
                    return result

    fields = {'finance_client_ids': {'value': [str(client_id)]}, 'finance_billing_month': {'value': month}}
    # 汇总只需要客户、子单和收费明细。原调用走完整项目读取器，会额外预加载译员、项目负责人、角色和文件关系，
    # 在同月项目较多时把一次 payment-summary 放大成大量无关 SQL。
    projects = crud.get_translation_projects(db, limit=None, field_filters=fields, finance_only=True)
    attach_monthly_payment_peers(db, projects)
    period = project.settlement_period_number
    requested_group = settlement_group_key(project)
    projects = [peer for peer in projects if peer.id == project.id or (
        peer.settlement_period_number == period and
        (settlement_group_key(peer) == requested_group if requested_group[3]=='sub_client' else payment_method(peer)=='monthly')
    )]
    load_charge_metadata(db, projects)
    load_finance_details(db, projects)
    for peer in projects:
        node = tree(peer, include_version=False)['item']
        if method=='statement' and peer.id != project.id and not node['statement_required']:
            continue
        for field in ('totals_excl_tax', 'totals_incl_tax', 'billing_totals'):
            add_totals(field, node[field])
        result['pending'] |= node['incomplete'] or not node['billing_totals']
        add_notes(node)
        if method in GROUPED_SETTLEMENT_MODES:
            result['order_count'] += 1
            if include_orders:
                attach_settlement_tax_overrides(db, peer, node)
                order = payment_match_order(node)
                settlement_order_details(order, node)
                result['orders'].append(order)
    if method in GROUPED_SETTLEMENT_MODES and include_orders:
        from translation_payment_filters import attach_payment_status, settlement_payment_states
        attach_payment_status(db, {'items':result['orders']}, check_amount=False,
                              settlement_states=settlement_payment_states(db,projects))
        from payment_deposit_refund import refund_fields
        for order in result['orders']:
            if order.get('possible_deposit_refund'):
                result.update(refund_fields(order))
                break
    if method == 'statement':
        result['message'] = '对账单尚未生成，当前按本月需对账单的项目预估。'
    return result


def charge_write_metadata(db, charge_ids):
    """供订单保存和参考价同步共用。完整加载可写行，缺失才新增。"""
    import pricing_scope_metadata as scope
    directions, bases, scopes = {}, {}, {}
    for offset in range(0, len(charge_ids), 4000):
        ids = charge_ids[offset:offset + 4000]
        directions.update(rates.metadata(db, ids))
        if quantity_basis.ready(db):
            model = quantity_basis.TranslationChargeQuantityBasis
            bases.update((r.charge_id, r) for r in db.query(model).filter(model.charge_id.in_(ids)))
        if scope.ready(db):
            model = scope.PricingScopeMetadata
            scopes.update((r.entity_id, r) for r in db.query(model).filter(
                model.kind == 'translation_charge', model.entity_id.in_(ids)))
    return directions, bases, scopes


def load_charge_metadata(db,projects):
    from pricing_scope_metadata import read_many
    read_many(db,'translation_price_change',[project.id for project in projects])
    ids=[charge.id for project in projects for owner in [project,*project.sub_orders] for charge in owner.customer_charge_items]
    for offset in range(0,len(ids),4000):
        batch=ids[offset:offset+4000]
        rates.metadata(db,batch)
        quantity_basis.metadata(db,batch)
        read_many(db,'translation_charge',batch)


def client_subtotals(db, filters):
    query=db.query(TranslationProject).options(joinedload(TranslationProject.client),joinedload(TranslationProject.sub_client),selectinload(TranslationProject.customer_charge_items),
        selectinload(TranslationProject.sub_orders).selectinload(TranslationSubOrder.customer_charge_items)).outerjoin(Client,TranslationProject.client_id==Client.id).outerjoin(SubClient,TranslationProject.sub_client_id==SubClient.id).filter(TranslationProject.annotation_migrated_at.is_(None))
    projects=crud._apply_translation_project_filters(query,**filters).all()
    from translation_document_requirements import load_order_pricing_modes
    load_order_pricing_modes(db, projects)
    sub_client_finance.load(db, {project.sub_client_id for project in projects if project.sub_client_id})
    crud._attach_word_count_matrices(db,projects=projects)
    load_charge_metadata(db,projects)
    # 小计还包括当前页以外的项目，先补齐客户简称，才能批量加载证件分类和单价。
    for project in projects:
        project.client_short_name=(project.client.client_short_name or project.client.client_name) if project.client else '-'
        project.client_name=project.client.client_name if project.client else '-'
    attach_customer_price_defaults(db,projects)
    groups={}
    for project in projects:
        key=str(project.client_id) if project.client_id else 'unassigned'
        group=groups.setdefault(key,{'client_id':key,'client_name':project.client_short_name,'project_count':0,'totals':{},'adjusted_totals':{},'totals_excl_tax':{},'totals_incl_tax':{},'incomplete':False})
        month=(filters.get('field_filters') or {}).get('finance_billing_month',{}).get('value')
        node=tree(project,month,summary_only=True,include_billing_tax_mode=False,include_version=False,amounts_only=True)['item'];group['project_count']+=1;group['incomplete']|=node['incomplete']
        for field in ('totals','adjusted_totals','totals_excl_tax','totals_incl_tax'):
            for currency,amount in node[field].items():group[field][currency]=group[field].get(currency,Decimal(0))+Decimal(amount)
    for group in groups.values():
        for field in ('totals','adjusted_totals','totals_excl_tax','totals_incl_tax'):group[field]={key:str(value) for key,value in group[field].items()}
    return sorted(groups.values(),key=lambda row:row['client_name'])


def record_order_rates(db,user,project,owner,order_no,previous,current,*,initial=False):
    from customer_finance_sync import signature as finance_signature, number, tax_signature
    client_id=statement_client_id(project)
    if not client_id:
        return

    def snapshot(items):
        return [{**{field:item[field] for field in ('language_pair','currency','metric')},
                 'amount':number(item['amount']), 'unit_size':number(item['unit_size']),
                 'tax_prices':dict(zip(('unit_price_excl_tax','unit_price_incl_tax'),tax_signature(item)))}
                for item in items if item['amount'] is not None]

    before=[] if initial else snapshot(previous)
    after=snapshot(current)
    if finance_signature('translation',before)==finance_signature('translation',after):
        return
    library=rates.library(db,client_id,project.sub_client_id)['items'] if after else []
    matches_customer=bool(after) and all(
        (reference:=rate_matching.automatic_reference(library,item,owner.word_count_matrix)) is not None
        and number(reference['amount'])==item['amount'] and tax_signature(reference)==tax_signature(item)
        for item in after
    )
    rates.record_order_finance(db,user,client_id,owner.id,order_no,'order_rates',before,after,
                              matches_customer=matches_customer,initial=initial)


def sync_edited_prices(db,user,project,owner,previous,current):
    """仅回写本次编辑的参考价，不向其他项目扩散。"""
    from customer_finance_sync import number,tax_signature,translation_basis_matches
    import translation_certificate_rates as certificates
    client_id=statement_client_id(project)
    def value(row):
        return number(row.get('amount')),tax_signature(row)
    before={rates.rate_key(r):r for r in previous if r.get('amount') is not None}
    after={rates.rate_key(r):r for r in current if r.get('amount') is not None}
    changes=[r for k,r in after.items() if k not in before or value(before[k])!=value(r)]
    kept={str(r['id']) for r in after.values()}
    from translation_direction_service import stored_directions
    directions = stored_directions(owner.language_pair or project.language_pair)
    removed=[r for k,r in before.items() if k not in after and str(r['id']) not in kept
             and (not directions or r['language_pair'] in directions)]
    if not changes and not removed:return
    warnings=[]
    if client_id:
        library=rates.library(db,client_id,project.sub_client_id)
        updates=[]
        clear_ids=set()
        for row in [*removed,*changes]:
            if row.get('reference_id') and row in changes:
                # 采用已有报价时不把母客户报价复制成子客户专属报价。
                continue
            if certificates.scoped(row) and _pricing_client_name(project)==certificates.CLIENT:
                continue
            matches=[r for r in library['items'] if translation_basis_matches(r,row,owner.word_count_matrix)
                     or (r['metric']!='customer_auto' and rates.rate_key(r)==rates.rate_key(row))]
            linked=row.get('reference_id') or before.get(rates.rate_key(row),{}).get('reference_id')
            ref=next((r for r in matches if r['id']==str(linked)),None)
            if not ref and len(matches)>1:
                warnings.append(row['language_pair']+'有多条匹配参考价，未改动客户管理，请人工选择')
                continue
            ref=ref or next(iter(matches),None)
            if row in removed:
                if ref and not any(translation_basis_matches(ref,existing,owner.word_count_matrix)
                                   for existing in after.values()):
                    clear_ids.add(ref['id'])
                continue
            if ref and value(ref)==value(row):continue
            metric=row['metric']
            if metric=='customer_auto':
                _,dimension,unit,_=quantity_basis.resolve(owner.word_count_matrix,metric)
                if not unit:
                    warnings.append(row['language_pair']+'未确定计量单位，未回写客户参考价')
                    continue
                metric=('company_' if dimension=='company' else 'customer_auto:')+unit
            updates.append(rates.RateInput(**{**row,'id':None,'reference_id':None,'reference_revision':None,
                                              'metric':ref['metric'] if ref else metric}))
        if updates or clear_ids:
            rates.write_library(db,user,client_id,updates,library['version'],origin='automatic_project',merge=True,
                                sub_client_id=project.sub_client_id,project_id=project.id,order_id=owner.id,
                                order_no=project.order_no if owner is project else owner.sub_order_no,clear_ids=clear_ids)
    return {'order_id':str(owner.id),'price_ids':[str(r['id']) for r in changes],
            'cleared':bool(removed),'warnings':warnings}


def save_prices(db,user,project,owners,parents,key,payload):
    if not rates.ready(db):raise HTTPException(503,'客户语种单价存储尚未初始化')
    values=[rates.normalize(db,item) for item in payload.prices]
    if payload.adjusted_total is not None and len({item['currency'] for item in values})>1:raise HTTPException(422,'存在多个币种时请分别在下级订单调整金额')
    target=owners[key]
    from translation_direction_service import stored_directions
    directions = stored_directions(target.language_pair or project.language_pair)
    # 仅显式确认联动的行可提交新方向，后续仍校验原单价版本及订单层级。
    if directions and any(item['language_pair'] not in directions and item.get('sync_direction_from') is None for item in values):
        raise HTTPException(422, '单价语种与订单翻译方向不一致，请按当前方向重新填写：' + '；'.join(directions))
    from translation_service_content import project_subtypes
    allowed=project_subtypes(getattr(target,"service_content",None) or project.service_content)
    import translation_certificate_rates as certificates
    client_id = statement_client_id(project)
    client = db.get(Client, client_id) if client_id else None
    certificate_client = client is not None and (client.client_short_name or '').strip() == certificates.CLIENT
    previous=rates.order_rates(db,target,target.language_pair or project.language_pair)
    from translation_price_review import mark
    old_by_id={row['id']:row for row in previous}
    direction_changes=[]
    for data in values:
        source=data.pop('sync_direction_from',None)
        if source is not None:
            previous_rate=old_by_id.get(str(data.get('id')))
            if previous_rate and source!=previous_rate['language_pair']:
                raise HTTPException(409,'原单价方向已变化，请刷新后重新确认')
            direction_changes.append((source,data['language_pair']))
    for data in values:
        confirmed=data.pop('review_confirmed',False)
        old=old_by_id.get(str(data.get('id')))
        if old and old.get('needs_price_review') and not confirmed and not data.get('reference_id') and data['amount'] is not None:
            raise HTTPException(422,'计价条件已变化，请核实原价或重新填写单价')
    cleared_ids={id(data) for data in values if data['amount'] is None and (data.get('id') or data.get('reference_id'))}
    for data in values:
        if id(data) in cleared_ids:
            if not data.get('id') and data.get('reference_id') and client_id:
                from customer_finance_sync import translation_basis_matches
                original=rates.scoped_rates(db,client_id,project.sub_client_id).filter(
                    rates.CustomerTranslationRate.id==data['reference_id'],rates.CustomerTranslationRate.active.is_(True)).first()
                if original:
                    ref=rates.serialize(original)
                    if original.revision!=data.get('reference_revision') or not translation_basis_matches(ref,data,target.word_count_matrix):
                        raise HTTPException(409,'参考价已变化，请刷新后再清空')
                    previous.append(dict(ref,reference_id=ref['id']))
            data.update(reference_id=None,reference_revision=None)
    if certificate_client and any(data['amount'] is None for data in values):
        prepare_certificate_prices(db, [project])
        catalog, categories = getattr(project, '_certificate_price_context', (None, {}))
        source = dict(client_short_name=_pricing_client_name(project), project_subtypes=allowed,
                      certificate_applicable=categories.get(key, {}).get('certificate_applicable', True),
                      certificate_category=categories.get(key, {}).get('certificate_category'),
                      certificate=categories.get(key, {}).get('certificate'),
                      language_pair=target.language_pair or project.language_pair,
                      word_count_matrix=target.word_count_matrix)
        for data in values:
            if id(data) not in cleared_ids and fill_certificate_price(catalog, source, data):
                data['unit_size'] = Decimal(data['unit_size'])
                if data['amount'] is not None:
                    data['amount'] = Decimal(data['amount'])
                    data['tax_prices'] = {'unit_price_incl_tax': data['amount']}
    keys=[rates.rate_key(item) for item in values]
    if len(set(keys))!=len(keys):raise HTTPException(422,'同语种、货币、计价口径的单价不能重复')
    if allowed and any(item.get("project_subtype") and item["project_subtype"] not in allowed for item in values):raise HTTPException(422,"单价的项目子类型不属于当前订单登记范围")
    own_ids={row.id for row in target.customer_charge_items if row.pricing_mode=='metric'}
    submitted_ids=[item.id for item in payload.prices if item.id]
    if len(set(submitted_ids))!=len(submitted_ids):raise HTTPException(422,'同一收费项不能重复提交，请删除重复单价')
    if any(item.id and item.id not in own_ids for item in payload.prices):raise HTTPException(422,'单价不属于当前订单，请重新打开后编辑')
    active_rate = rates.CustomerTranslationRate.active.is_(True)
    # 即便旧版入口提交了旧单价，计价条件变化时也按当前价目再核对一次。
    unverified=[data for data,item in zip(values,payload.prices)
        if not getattr(item,'review_confirmed',False) and not data.get('reference_id')
        and data['amount'] is not None and (old:=old_by_id.get(str(data.get('id'))))
        and rates.rate_key(data)!=rates.rate_key(old)]
    need_refs=payload.update_library or bool(unverified) or any(data.get('reference_id') or (data['amount'] is None and not data.get('id')) for data in values)
    parent_refs = rates.scoped_rates(db, client_id).filter(active_rate).all() if need_refs and client_id else []
    child_refs = rates.scoped_rates(db, client_id, project.sub_client_id).filter(active_rate).all() if need_refs and client_id and project.sub_client_id else []
    references = {row.id: row for row in [*parent_refs, *child_refs]}
    if unverified:
        quotes=rates.project_rate_defaults(list(map(rates.serialize,parent_refs)),list(map(rates.serialize,child_refs)))
        for data in unverified:
            from translation_month_price_sync import scoped_price
            scoped=scoped_price(data,project,target)
            ref=rate_matching.automatic_reference(quotes,scoped,target.word_count_matrix) if scoped else None
            if not ref:
                raise HTTPException(422,'计价条件已变化，没有唯一参考价，请核实或修改原价后再保存')
            tax=ref.get('tax_prices') or {'unit_price_excl_tax':ref['amount']}
            data.update(project_subtype=scoped['project_subtype'],amount=Decimal(ref['amount']),
                        reference_id=UUID(ref['id']),reference_revision=ref['revision'],
                        tax_prices={k:Decimal(str(v)) if v is not None else None for k,v in tax.items()})
    if references and any(data['amount'] is None for data in values):
        quotes = rates.project_rate_defaults(list(map(rates.serialize, parent_refs)), list(map(rates.serialize, child_refs)))
        for data in values:
            if id(data) in cleared_ids or data['amount'] is not None or data.get('reference_id') or data.get('certificate_auto'):
                continue
            reference=rate_matching.automatic_reference(quotes,data,target.word_count_matrix)
            if reference:
                tax=reference.get('tax_prices') or {'unit_price_excl_tax':reference['amount']}
                data.update(amount=Decimal(reference['amount']),
                            tax_prices={key:Decimal(value) if value is not None else None for key,value in tax.items()},
                            reference_id=UUID(reference['id']),reference_revision=reference['revision'])
    for data in values:
        ref_id=data.get('reference_id')
        if ref_id:
            old_meta=db.get(rates.TranslationChargeDirection,data['id']) if data.get('id') in own_ids else None
            old_price=next((row for row in rates.order_rates(db,target,target.language_pair or project.language_pair) if row.get('id')==str(data.get('id'))),None)
            if old_meta and old_meta.reference_id==ref_id and old_meta.reference_revision==data.get('reference_revision') and old_price and rates.rate_key(old_price)==rates.rate_key(data):continue
            ref=references.get(ref_id)
            if not ref or ref.revision!=data.get('reference_revision') or not rate_matching.matches(rates.serialize(ref),data,right_matrix=target.word_count_matrix,left_reference=True):raise HTTPException(409,'所采用的客户参考价已变化或不匹配，请重新选择')
    if payload.update_library:
        if any(data['amount'] is None for data in values):raise HTTPException(422,'请填写同步到客户管理的单价')
        if certificate_client and any(map(certificates.scoped, values)):
            raise HTTPException(422, '证件单价请在客户管理的证件翻译单价中维护')
        if not user_has_permission(db,user.id,'clients:write'):raise HTTPException(403,'同步客户参考价需要客户管理编辑权限')
        if not payload.sync_confirmed:raise HTTPException(422,'请点击并确认同步客户参考价')
        if not client_id:raise HTTPException(422,'请先为项目选择客户')
        from translation_rate_matching import unit
        library_items=[]
        for data in values:
            metric=unit(data['metric'],target.word_count_matrix)
            if not metric:raise HTTPException(422,'同步客户报价前，请先明确项目计量单位')
            from customer_finance_sync import translation_basis_matches
            candidates=[ref for ref in (child_refs if project.sub_client_id else parent_refs) if translation_basis_matches(rates.serialize(ref),data,target.word_count_matrix)]
            if len(candidates)>1:raise HTTPException(422,'客户报价存在多条完整匹配项，请先编辑客户报价消除重复')
            dimension=quantity_basis.resolve(target.word_count_matrix,data['metric'])[1]
            library_items.append(rates.RateInput(**{**data,'id':None,'reference_id':None,'reference_revision':None,'metric':candidates[0].metric if candidates else ('company_' if dimension=='company' else 'customer_auto:')+metric}))
        order_no = project.order_no if target is project else target.sub_order_no
        rates.write_library(db,user,client_id,library_items,payload.library_version,origin='project',merge=True,
                            sub_client_id=project.sub_client_id,project_id=project.id,order_id=target.id,order_no=order_no)
        by_key={rates.rate_key(rates.serialize(row)):row for row in rates.scoped_rates(db,client_id,project.sub_client_id).filter(active_rate)}
        for data,library_item in zip(values,library_items):data.update(reference_id=by_key[rates.rate_key(library_item.model_dump())].id,reference_revision=by_key[rates.rate_key(library_item.model_dump())].revision)
    # 其他订单仅在用户确认预览后由同步接口修改。
    moment=business_now().replace(tzinfo=None)
    def write(owner,items,explicit):
        for fixed in list(owner.customer_charge_items):
            if fixed.pricing_mode=='fixed':owner.customer_charge_items.remove(fixed);db.delete(fixed)
        existing=[row for row in owner.customer_charge_items if row.pricing_mode=='metric'];by_id={row.id:row for row in existing}
        # 旧收费行的附表数据一次性载入。原实现会在每条明细的保存和删除分支中
        # 分别 db.get 语言方向、计价口径，价格明细较多时会形成明显的 N+1 查询。
        existing_ids=[row.id for row in existing]
        import pricing_scope_metadata as scope
        directions, bases, scopes = charge_write_metadata(db, existing_ids)
        by_key={rates.rate_key(item):by_id[UUID(item['id'])] for item in rates.order_rates(db,owner,owner.language_pair or project.language_pair)}
        kept=set()
        charge_details=[]
        for index,data in enumerate(items):
            row=by_id.get(data.get('id')) if explicit else None
            row=row or by_key.get(rates.rate_key(data))
            if row is None:
                row=TranslationSubOrderChargeItem(id=uuid4(),translation_project_id=project.id if owner is project else None,sub_order_id=None if owner is project else owner.id,created_at=moment)
                owner.customer_charge_items.append(row)
            kept.add(row.id)
            data['id']=row.id
            row.item_name='翻译费';row.pricing_mode='metric';row.sequence_no=index+1
            tax=data.get('tax_prices')
            row.unit_price_excl_tax=tax.get('unit_price_excl_tax') if tax is not None else data['amount']
            if tax is not None:row.unit_price_incl_tax=tax.get('unit_price_incl_tax')
            row.unit_price=row.unit_price_excl_tax
            if row.unit_price_excl_tax is None and row.unit_price_incl_tax is None:
                row.unit_price=data['amount']
            row.currency=data['currency'];row.metric_type=quantity_basis.storage_metric(quantity_basis.resolve(owner.word_count_matrix,data['metric'])[2]);row.unit_size=data['unit_size']
            row.billing_month=payload.billing_month
            if explicit:row.total_excl_tax=row.amount_override=payload.adjusted_total if index==0 else None
            if explicit:row.total_incl_tax=payload.adjusted_total_incl_tax if index==0 else None
            if explicit:row.remarks=payload.explanation
            row.updated_at=moment
            charge_details.append((row,data,row in db.new))
        # 附表仅通过 charge_id 关联，ORM 不保证插入顺序。每个订单先批量写入
        # 新收费行，再写语言方向和计价口径，仍由外层事务统一提交或回滚。
        if any(is_new for _,_,is_new in charge_details):
            db.flush()
        for row,data,_ in charge_details:
            quantity_basis.store(db,row,data['metric'],owner.word_count_matrix,rows=bases)
            meta = directions.get(row.id)
            if meta is None:
                meta = directions[row.id] = rates.TranslationChargeDirection(charge_id=row.id)
                db.add(meta)
            meta.language_pair=data['language_pair'];meta.reference_id=data.get('reference_id');meta.reference_revision=data.get('reference_revision')
            scope.write(db,'translation_charge',row.id,{'project_subtype':data.get('project_subtype')},rows=scopes)
        for row in existing:
            if row.id not in kept:
                basis = bases.get(row.id)
                if basis:db.delete(basis)
                meta = directions.get(row.id)
                if meta:db.delete(meta)
                owner.customer_charge_items.remove(row);db.delete(row)
        owner.updated_at=moment
    if direction_changes:
        from translation_price_review import sync_order_direction
        sync_order_direction(db,project,target,direction_changes,values,user)
    write(target,values,True)
    from customer_finance_sync import tax_signature, number
    def signature(rows):
        return [(rates.rate_key(r),number(r.get('amount')),tax_signature(r),bool(r.get('needs_price_review'))) for r in rows]
    if previous and signature(previous)!=signature(values):
        mark(db,project.id)
    project.updated_at=moment
    rates.invalidate_metadata(db)
    quantity_basis.invalidate(db)
    if not payload.update_library:
        record_order_rates(db,user,project,target,hierarchy(project)[1][key],previous,values,
                           initial=payload.record_initial_finance)
        if cleared_ids:
            from translation_document_requirements import set_price_default_disabled
            set_price_default_disabled(db,project,key,True,user.id)
        return sync_edited_prices(db,user,project,target,previous,values)



def save_payment_changes(db,project,payload,actor_id):
    if payload.payment_draft is not None:
        if not payload.payment_version:raise HTTPException(422,'请先加载付款明细，再保存修改')
        from translation_payment_service import save as save_payments
        save_payments(db,project,payload.payment_draft,payload.payment_version,actor_id,payload.payment_confirmation)
    elif payload.payment_confirmation is not None:
        confirmations.save(db,project.id,payload.payment_confirmation,actor_id)
    else:
        confirmations.recheck_after_fee_change(db,project.id,actor_id)


def inherits_fixed_pricing(project, parents, order_key):
    modes = order_pricing_modes(object_session(project), project)
    parent = parents.get(order_key)
    while parent:
        if modes.get(parent) == 'fixed':
            return True
        parent = parents.get(parent)
    return False


def write_total_adjustment(db, user, project, order_key, adjustment, currency=None, pricing_mode=None):
    from translation_special_settlement import order_nodes
    node=next(node for node in order_nodes(tree(project,include_version=False)['item']) if node['id']==order_key)
    if (adjustment.model_fields_set & {'excl_tax','incl_tax'} and
        not (node['pricing_mode'] in ('aggregate','fixed') or pricing_mode in ('aggregate','fixed'))):
        raise HTTPException(422,'工作量计价请使用订单调整后金额字段')
    currency=currency or (node.get('total_adjustment') or {}).get('currency',node['currency'])
    save_order_total_adjustment(db,project,order_key,adjustment.model_dump(exclude_unset=True),currency,user.id)
    db.flush()


def _write_finance(db, user, project_id, payload, *, allow_incomplete=False):
    previous=crud.get_translation_project(db,project_id) if payload.payment_method=='special' else None
    if previous is not None:
        from translation_document_requirements import attach
        attach(db,[previous])
    entering_special=previous is not None and payment_method(previous)!='special'
    change=_apply_finance(db,user,project_id,payload,allow_incomplete=allow_incomplete)
    if not entering_special:
        return change
    db.flush()
    rates.invalidate_metadata(db)
    project=crud.get_translation_project(db,project_id,refresh=True)
    node=tree(project,include_billing_tax_mode=False,include_version=False)['item']

    def validate_price(item):
        if item.get('price_aggregate') or split_role(item) == 'source':
            for child in item['children']:
                validate_price(child)
            if item.get('price_aggregate'):return
        if item['pricing_mode']!='fixed' and (not item['prices'] or any(
            price['amount'] is None and not any((price.get('tax_prices') or {}).get('unit_price_'+mode) is not None
                                                for mode in ('excl_tax','incl_tax'))
            for price in item['prices']
        )):
            raise HTTPException(422,f"{item['order_no']} 请先填写单价，再改为特殊结算")
        if not item['totals_excl_tax'] and not item['totals_incl_tax']:
            raise HTTPException(422,f"{item['order_no']} 请先填写或算出至少一个不含税或含税总价，再改为特殊结算")

    validate_price(node)
    return change


def _apply_finance(db, user, project_id, payload, *, allow_incomplete=False):
    audit.require_ready(db)
    # 切换计价方式也可能带入空口径，且后续汇总分支会把 documents_only 改成 True。
    clear_tax_override = (payload.documents_only and 'billing_tax_mode' in payload.model_fields_set
                          and payload.billing_tax_mode is None and payload.order_pricing_mode is None)
    db.info.pop('translation_monthly_tax_projects',None)
    db.info.pop('translation_monthly_tax_modes',None)
    if payload.metric not in METRICS: raise HTTPException(422,'请选择有效的计价单位')
    payment_fields={'version','order_id','documents_only','payment_confirmation','payment_draft','payment_version'}
    payment_only=payload.documents_only and payload.model_fields_set <= payment_fields and (
        payload.payment_confirmation is not None or payload.payment_draft is not None
    )
    client_id=None if payment_only else project_statement_client_id(db,project_id)
    if client_id:db.query(Client).filter_by(id=client_id).with_for_update().populate_existing().first()
    project=db.query(TranslationProject).filter_by(id=project_id).filter(TranslationProject.annotation_migrated_at.is_(None)).with_for_update().populate_existing().first()
    if not project: raise HTTPException(404,'笔译项目不存在')
    db.query(TranslationSubOrder).filter_by(parent_project_id=project_id).order_by(TranslationSubOrder.id).with_for_update().populate_existing().all()
    project=crud.get_translation_project(db,project_id)
    if payload.payment_method == 'sub_client' and not project.sub_client_id:
        raise HTTPException(422,'请先在项目登记子客户')
    if version(project)!=payload.version: raise HTTPException(409,'订单价格、字数或下级订单已变化，请重新打开后编辑')
    if not payload.documents_only or payload.order_pricing_mode is not None:
        from translation_entry_deadlines import project_status
        project_status(db, project_id)
    owners,numbers,parents=hierarchy(project);by_id={str(row.id):row for row in owners};key=str(payload.order_id)
    if key not in by_id: raise HTTPException(422,'订单不属于该笔译项目')
    reset_parent_amounts(db,user,project,parents,key,payload.reset_parent_amounts)
    mode=payload.order_pricing_mode or order_pricing_modes(db,project).get(key)
    split = split_role(by_id[key])
    if split == 'summary' and (mode == 'fixed' or not payload.documents_only and payload.pricing_mode == 'fixed'):
        raise HTTPException(422,'下级含拆页文件，请保留子订单汇总，分别调整文件和拆页收费。')
    if split == 'source' and payload.order_pricing_mode is not None:
        raise HTTPException(422,'拆页后的原文件按剩余工作量单独计价，不能切换为下级汇总。')
    if key in parents.values() and split != 'source' and (payload.adjusted_total is not None or payload.adjusted_total_incl_tax is not None):
        if mode!='fixed':
            raise HTTPException(422,'请使用订单总价调整字段保存汇总金额')
    if inherits_fixed_pricing(project, parents, key) and (
        not payload.documents_only or payload.order_pricing_mode is not None or 'billing_tax_mode' in payload.model_fields_set
    ):
        raise HTTPException(422,'该订单继承上级固定收费，请在上级订单调整计价方式及金额')
    if payment_only:
        save_payment_changes(db,project,payload,user.id)
        return
    month=effective_billing_month(project)
    if month:payload=payload.model_copy(update={'billing_month':month})
    attach_monthly_payment_peers(db,[project])
    if payload.documents_only and payload.document_consistency_review is not None and payload.model_fields_set <= {
        'version', 'order_id', 'documents_only', 'document_consistency_review'
    }:
        return
    before=audit.capture(project)
    if payload.additional_fees is not None or payload.clear_finance:
        from additional_service_fees import save_translation
        save_translation(db,project,key,payload.additional_fees or ServiceFees(),user.id)
    if payload.clear_finance and key in getattr(project,'order_total_adjustments',{}):
        save_order_total_adjustment(db,project,key,dict.fromkeys(OrderTotalAdjustment.model_fields),payload.currency,user.id)
    elif payload.total_adjustment is not None and payload.total_adjustment.model_fields_set:
        currency=payload.currency if not payload.documents_only and payload.pricing_mode=='fixed' else None
        write_total_adjustment(db,user,project,key,payload.total_adjustment,currency,mode or payload.pricing_mode)
    elif not payload.documents_only and payload.pricing_mode=='fixed':
        stored=getattr(project,'order_total_adjustments',{}).get(key)
        if stored and stored['currency']!=payload.currency:
            save_order_total_adjustment(db,project,key,{},payload.currency,user.id)
    if payload.order_pricing_mode is not None:
        if key not in parents.values():
            raise HTTPException(422,'仅有下级的订单可切换汇总计价方式')
        if payload.order_pricing_mode == 'metric':
            raise HTTPException(422,'有子订单的订单只能选择子订单汇总或固定收费')
        if payload.order_pricing_mode != 'aggregate' and payload.order_pricing_mode != payload.pricing_mode:
            raise HTTPException(422,'订单计价方式与收费明细不一致')
        owner = by_id[key]
        if payload.order_pricing_mode == 'aggregate' and order_pricing_modes(db, project).get(key) == 'fixed':
            for charge in owner.customer_charge_items:
                if charge.pricing_mode == 'fixed':
                    charge.total_excl_tax = charge.total_incl_tax = charge.amount_override = None
                    charge.updated_at = business_now().replace(tzinfo=None)
        save_order_pricing_mode(db,project,owner.id,payload.order_pricing_mode,user.id)
        if payload.order_pricing_mode == 'aggregate':
            payload=payload.model_copy(update={'documents_only':True})
    from translation_document_requirements import save as save_documents
    from customer_statements import record_order_documents
    target_method = payload.payment_method or payment_method(project)
    use_sub_client = bool(project.sub_client_id and project.settlement_party == 'sub_client')
    child_document = key != str(project.id) and target_method=='special'
    # 特殊结算子订单的发票和对账单需求只写入该子订单，不能反写客户或子客户的共用设置。
    policies = {field:getattr(payload,field) for field in ('statement_required','quotation_required','invoice_required')
                if getattr(payload,field) is not None and (not child_document or field=='quotation_required')}
    if policies:
        if use_sub_client:
            sub_client_finance.write_preferences(db,project.sub_client_id,policies.copy(),user,revision=None)
            payload = payload.model_copy(update=dict.fromkeys(policies))
    record_order_documents(db,user,project,client_id,statement_default=None if child_document else payload.statement_required,
                           quotation_required=payload.quotation_required,invoice_required=None if child_document else payload.invoice_required,
                           payment_method=payload.payment_method, initial=payload.record_initial_finance)
    save_documents(db,project,statement_required=payload.statement_required,quotation_required=payload.quotation_required,
                   invoice_required=payload.invoice_required,quotation_draft=payload.quotation_draft,
                   document_notes=payload.document_notes,payment_method=payload.payment_method,
                   document_order_id=payload.order_id if child_document else None,actor_id=user.id)
    if not use_sub_client:
        selected = policies.copy()
        if payload.payment_method:
            selected['payment_method'] = payload.payment_method
        if selected:
            record_project_choices(db, {project.id: selected}, user.id)
    affected_tax_peers = []
    if 'billing_tax_mode' in payload.model_fields_set:
        affected_tax_peers = save_settlement_tax(db, user, project, by_id[key], payload.billing_tax_mode,
                                                 clear_override=clear_tax_override)

    def finish_payment():
        save_payment_changes(db,project,payload,user.id)
        finish_settlement_tax(db,user,affected_tax_peers)
    if payload.statement_required is not None and not child_document:
        project.statement_required=payload.statement_required
        project.statement_required_explicit=True
    if payload.statement_sync is not None:
        if payload.statement_required is None and payload.payment_method is None:
            raise HTTPException(422, '请先选择结算模式或是否需对账单')
        if payload.statement_sync.client_id != client_id:
            raise HTTPException(409, '项目客户已变化，请重新确认同步范围')
        sync_statement_month(db, project, payload.statement_sync, payload.statement_required, user.id, payload.payment_method)
    if payload.statement_customer_sync is not None:
        finance_values = {}
        fields = payload.statement_customer_sync.document_fields
        if fields is None:
            fields = ('quotation_required','invoice_required') if payload.statement_customer_sync.sync_document_requirements else ()
        finance_values = {field:getattr(payload,field) for field in fields if getattr(payload,field) is not None}
        if payload.statement_required is None and payload.payment_method is None and not finance_values:
            raise HTTPException(422, '请选择要同步的财务设置')
        sync_statement_customer(db, project, payload.statement_customer_sync, payload.statement_required, user,
                                client_id, None if payload.payment_method=='special' else payload.payment_method, finance_values)
    if policies and not use_sub_client:
        # 同步默认值会批量重新查询项目单据，须让当前事务新建的行可见。
        db.flush()
        from customer_statements import auto_sync_document_defaults
        auto_sync_document_defaults(db,user,client_id,
            statement_default=('required' if policies['statement_required'] else 'not_required') if 'statement_required' in policies else None,
            quotation_required=policies.get('quotation_required'),invoice_required=policies.get('invoice_required'))
    if payload.quotation_draft is not None:project.quotation_draft=payload.quotation_draft.model_dump(mode='json')
    if payload.documents_only:
        finance_notes.apply(db,user,project,by_id[key],internal=payload.explanation if 'explanation' in payload.model_fields_set else None,customer=payload.customer_explanation)
        finish_payment()
        project.updated_at=business_now().replace(tzinfo=None)
        audit.append(db,user,project,before)
        return
    finance_notes.apply(db,user,project,by_id[key],internal=payload.explanation if 'explanation' in payload.model_fields_set else None,customer=payload.customer_explanation)
    if payload.clear_finance:
        if payload.update_library or payload.prices or payload.adjusted_total is not None or payload.adjusted_total_incl_tax is not None:
            raise HTTPException(422,'清空价格时不能同时提交单价或金额')
        owner=by_id[key]
        previous=rates.order_rates(db,owner,owner.language_pair or project.language_pair)
        record_order_rates(db,user,project,owner,numbers[key],previous,[])
        change=sync_edited_prices(db,user,project,owner,previous,[])
        from translation_document_requirements import set_price_default_disabled
        set_price_default_disabled(db,project,key,True,user.id)
        for charge in list(owner.customer_charge_items):owner.customer_charge_items.remove(charge);db.delete(charge)
        owner.updated_at=project.updated_at=business_now().replace(tzinfo=None)
        db.flush();rates.invalidate_metadata(db);quantity_basis.invalidate(db)
        finish_payment()
        audit.append(db,user,project,before)
        return change
    if payload.pricing_mode=='fixed':
        if payload.update_library:raise HTTPException(422,'固定收费不能同步为客户参考单价')
        adjustment=getattr(project,'order_total_adjustments',{}).get(key,{})
        if not allow_incomplete and payload.adjusted_total is None and payload.adjusted_total_incl_tax is None and not ({'excl_tax','incl_tax'} & adjustment.keys()):
            raise HTTPException(422,'请填写固定收费的不含税金额或含税金额')
        owner=by_id[key]
        record_order_rates(db,user,project,owner,numbers[key],
                           rates.order_rates(db,owner,owner.language_pair or project.language_pair),[])
        for charge in list(owner.customer_charge_items):owner.customer_charge_items.remove(charge);db.delete(charge)
        moment=business_now().replace(tzinfo=None)
        owner.customer_charge_items.append(TranslationSubOrderChargeItem(id=uuid4(),translation_project_id=project.id if owner is project else None,sub_order_id=None if owner is project else owner.id,sequence_no=1,item_name='翻译费',pricing_mode='fixed',currency=payload.currency,total_excl_tax=payload.adjusted_total,total_incl_tax=payload.adjusted_total_incl_tax,amount_override=payload.adjusted_total,remarks=payload.explanation,billing_month=payload.billing_month,created_at=moment,updated_at=moment))
        owner.updated_at=project.updated_at=moment
        db.flush();
        finish_payment()
        audit.append(db,user,project,before)
        return
    if payload.prices is not None:
        from translation_document_requirements import set_price_default_disabled
        set_price_default_disabled(db,project,key,False,user.id)
        change=save_prices(db,user,project,by_id,parents,key,payload)
        db.flush();
        finish_payment()
        audit.append(db,user,project,before)
        return change
    if payload.amount is None:raise HTTPException(422,'请填写单价')
    old={uid:signature(primary(owner)) for uid,owner in by_id.items()}
    moment=business_now().replace(tzinfo=None)

    def write(owner, explicit=False):
        row=primary(owner)
        if row is None:
            row=TranslationSubOrderChargeItem(id=uuid4(),translation_project_id=project.id if owner is project else None,sub_order_id=None if owner is project else owner.id,
                sequence_no=len(owner.customer_charge_items or [])+1,item_name='翻译费',pricing_mode='metric',created_at=moment)
            owner.customer_charge_items.append(row)
        row.unit_price=row.unit_price_excl_tax=payload.amount
        row.currency=payload.currency;row.metric_type=payload.metric;row.unit_size=payload.unit_size;row.billing_month=payload.billing_month
        row.amount_override=row.total_excl_tax=payload.adjusted_total if explicit else None
        if explicit: row.remarks=payload.explanation.strip()
        row.updated_at=moment;owner.updated_at=moment
        return row
    write(by_id[key],True)
    changed={key}
    for owner in owners:
        uid=str(owner.id);parent=parents.get(uid)
        if parent in changed and split_role(owner) != 'child' and (old[uid] is None or old[uid][0] is None or old[uid]==old[parent]):
            write(owner);changed.add(uid)
    project.updated_at=moment
    db.flush()
    finish_payment()
    audit.append(db,user,project,before)


def save(db, user, project_id, payload, *, allow_incomplete=False):
    try:
        change=_write_finance(db,user,project_id,payload,allow_incomplete=allow_incomplete)
        if payload.document_consistency_review is not None:
            save_document_consistency_review(db, user, project_id, payload.document_consistency_review)
        db.commit()
    except Exception:
        db.rollback()
        _clear_finance_session_cache(db)
        raise
    result = _read_saved_finance(db, project_id)
    if change:result['price_change']=change
    return result


def inherit_new_order(db, child):
    """新增下级订单时，继承最近上级的单价；显式收费明细优先。"""
    if child.customer_charge_items: return
    number=child.sub_order_no.rsplit('.',1)[0]
    ancestor=db.query(TranslationSubOrder).filter_by(parent_project_id=child.parent_project_id,sub_order_no=number).first()
    source=primary(ancestor) if ancestor else None
    if source is None:
        root=db.get(TranslationProject,child.parent_project_id)
        source=primary(root) if root else None
    if source is None: return
    moment=business_now().replace(tzinfo=None)
    _,currency,metric,size=signature(source)
    owner=ancestor if ancestor and primary(ancestor) else db.get(TranslationProject,child.parent_project_id)
    entries=rates.order_rates(db,owner,owner.language_pair or '') if rates.ready(db) else []
    choices=set(str(child.language_pair or '').split('；'))
    entries=[entry for entry in entries if not child.language_pair or entry['language_pair'] in choices]
    if entries:
        for index,entry in enumerate(entries):
            tax=entry['tax_prices']
            excl=tax['unit_price_excl_tax']
            incl=tax['unit_price_incl_tax']
            if excl is None and incl is None:
                excl=entry['amount']
            excl=Decimal(excl) if excl is not None else None
            incl=Decimal(incl) if incl is not None else None
            row=TranslationSubOrderChargeItem(
                id=uuid4(),sub_order_id=child.id,sequence_no=index+1,item_name='翻译费',pricing_mode='metric',
                metric_type=quantity_basis.storage_metric(quantity_basis.resolve(getattr(child,'word_count_matrix',{}),entry['metric'])[2]),
                unit_size=Decimal(entry['unit_size']),unit_price=excl,unit_price_excl_tax=excl,unit_price_incl_tax=incl,
                currency=entry['currency'],billing_month=source.billing_month,created_at=moment,updated_at=moment,
            )
            child.customer_charge_items.append(row);db.flush();quantity_basis.store(db,row,entry['metric'],getattr(child,'word_count_matrix',{}));db.add(rates.TranslationChargeDirection(charge_id=row.id,language_pair=entry['language_pair'],reference_id=UUID(entry['reference_id']) if entry['reference_id'] else None,reference_revision=entry['reference_revision']))
        rates.invalidate_metadata(db)
    elif not rates.ready(db):
        excl=source.unit_price_excl_tax
        incl=source.unit_price_incl_tax
        if excl is None and incl is None:
            excl=source.unit_price
        child.customer_charge_items.append(TranslationSubOrderChargeItem(
            id=uuid4(),sub_order_id=child.id,sequence_no=1,item_name='翻译费',pricing_mode='metric',
            metric_type=metric,unit_size=size,unit_price=excl,unit_price_excl_tax=excl,unit_price_incl_tax=incl,
            currency=currency,billing_month=source.billing_month,created_at=moment,updated_at=moment,
        ))


router=APIRouter(prefix='/translation-customer-finance',tags=['translation-customer-finance'])


@router.get('/sub-clients/{sub_client_id}/preferences', dependencies=[Depends(require_any_permission(
    'clients:read','clients:write','projects:read','projects:write','finance:read','finance:write'
))])
def read_sub_client_preferences(sub_client_id:UUID,db:Session=Depends(get_db)):
    return sub_client_finance.read(db,sub_client_id)


@router.put('/sub-clients/{sub_client_id}/preferences', dependencies=[Depends(require_any_permission(
    'clients:write','projects:write','finance:write'
))])
def write_sub_client_preferences(sub_client_id:UUID,payload:sub_client_finance.PreferenceWrite,
                                 db:Session=Depends(get_db),user=Depends(get_current_user)):
    changes=payload.model_dump(exclude={'revision'},exclude_unset=True)
    sub_client_finance.write_preferences(db,sub_client_id,changes,user,payload.revision)
    db.commit()
    return sub_client_finance.read(db,sub_client_id)


@router.get('/sub-clients/{sub_client_id}/settlement-party', dependencies=[Depends(require_any_permission(
    'clients:read','clients:write','projects:read','projects:write','finance:read','finance:write'
))])
def read_sub_client_settlement_party(sub_client_id: UUID,
                                     month: str = Query(pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),
                                     period: int | None = Query(None, ge=1), db: Session = Depends(get_db)):
    child = db.get(SubClient, sub_client_id)
    if child is None:
        raise HTTPException(404, '子客户不存在')
    return {'party': sub_client_finance.read_period_party(db, child, month, period)}


@router.put('/sub-clients/{sub_client_id}/settlement-party', dependencies=[Depends(require_any_permission(
    'clients:write','projects:write','finance:write'
))])
def write_sub_client_settlement_party(sub_client_id: UUID, data: sub_client_finance.PeriodPartyWrite,
                                      db: Session = Depends(get_db), user=Depends(get_current_user)):
    return sub_client_finance.write_period_party(db, sub_client_id, data, user)


@router.put('/project/{project_id}/special-settlement')
def save_special_settlement(project_id:UUID,data:special_settlement.SettingsWrite,db:Session=Depends(get_db),
                            user=Depends(require_permission('projects:write'))):
    client_id=project_statement_client_id(db,project_id)
    if client_id:
        db.query(Client).filter_by(id=client_id).with_for_update().first()
    project=db.query(TranslationProject).filter_by(id=project_id,annotation_migrated_at=None).with_for_update().populate_existing().first()
    if not project:
        raise HTTPException(404,'笔译项目不存在')
    from translation_document_requirements import attach
    attach(db,[project])
    attach_monthly_payment_peers(db, [project])
    if payment_method(project)!='special':
        raise HTTPException(422,'此订单当前未采用特殊结算')
    if project.sub_client_id and project.settlement_party == 'client' and (
        'tax_mode' in data.model_fields_set or data.statement_required is not None
    ):
        raise HTTPException(422,'当前账期采用客户结算设置，请在客户管理修改')
    owners,_,_=hierarchy(project)
    order_ids=[str(owner.id) for owner in owners]
    if str(data.order_id) not in order_ids:
        raise HTTPException(422,'子订单不属于当前订单')
    sync_sub_client_statement = bool(project.sub_client_id and project.settlement_party == 'sub_client'
                                     and data.statement_required is not None)
    if sync_sub_client_statement:
        sub_client_finance.write(db,project.sub_client_id,{'statement_required':data.statement_required},user.id)
        data = data.model_copy(update={'statement_required': None})
    if not sync_sub_client_statement or data.changes():
        special_settlement.save(db,project,order_ids,data,user.id)
    db.commit()
    return {'saved':True}


class StatementProjectPreview(BaseModel):
    model_config=ConfigDict(extra='forbid')
    client_id:UUID
    month:str=Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
    order_ids:list[UUID]=Field(max_length=2000)
    months:list[str]|None=Field(default=None,min_length=1,max_length=36)
    mode:Literal['parents','all','children']='children'
    settlement_scope:StatementScope|None=None
    period_number:int|None=Field(default=None,ge=1)
    sub_client_id:UUID|None=None

@router.post('/statement-preview',dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def statement_project_preview(data:StatementProjectPreview,db:Session=Depends(get_db)):
    from customer_statements import direction_statement_rows
    from customer_statement_workspace import preview_statement_number, scoped_root_ids
    from statement_project_preview import build
    months=sorted(set(data.months or [data.month]))
    if any(not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',month) for month in months):raise HTTPException(422,'账单月份格式应为YYYY-MM')
    parts=[build(db,data.client_id,month,data.order_ids,data.mode,special=data.settlement_scope=='special',
                 group_directions=False) for month in months]
    result=parts[0];lines={line['line_id']:line for part in parts for line in part['rows']}
    result['rows']=list(lines.values());result['month']='、'.join(months)
    if data.sub_client_id:
        child=db.get(SubClient,data.sub_client_id)
        if child is None or child.parent_client_id!=data.client_id:
            raise HTTPException(422,'子客户不属于当前客户')
        roots={str(uid) for uid, in db.query(TranslationProject.id).filter_by(sub_client_id=data.sub_client_id)}
        result['rows']=[line for line in result['rows'] if line['root_id'] in roots]
        result.update(sub_client_name=child.client_name,sub_client_code=child.sub_client_code)
    if data.settlement_scope:
        allowed=scoped_root_ids(db,{line['root_id'] for line in result['rows']},data.settlement_scope)
        result['rows']=[line for line in result['rows'] if line['root_id'] in allowed]
    if data.period_number:
        result['rows']=[line for line in result['rows'] if (line.get('first_billing_period') or {}).get('number',line.get('settlement_period_number'))==data.period_number]
    if not result['rows']:raise HTTPException(422,'当前筛选没有项目，也没有目标月份的待入账任务')
    result['pending']=list(dict.fromkeys(issue for part in parts for issue in part['pending']))
    def format_preview(preview, rows, preview_months, period):
        sums={}
        for line in rows:
            if line.get('counted_in_total',True) and line['subtotal'] is not None:
                sums[line['currency']]=sums.get(line['currency'],Decimal(0))+Decimal(line['subtotal'])
        return {**preview,'totals':{key:str(value.quantize(Decimal('.01'))) for key,value in sums.items()},
                'statement_number':preview_statement_number(db,data.client_id,preview_months,rows,
                    period_number=period,settlement_scope=data.settlement_scope),
                'rows':direction_statement_rows(rows)}

    formatted = format_preview(result,result['rows'],months,data.period_number)
    if any(line.get('sub_client_id') for line in result['rows']):
        from customer_statement_workspace import billing_period_name
        groups={}
        for line in result['rows']:
            sub_id=line.get('sub_client_id')
            key=(sub_id,line['billing_month'],line.get('settlement_period_number')) if sub_id else (None,None,None)
            groups.setdefault(key,[]).append(line)
        previews=[]
        for (sub_id,month,period),rows in groups.items():
            header=result
            if sub_id:
                header={**result,'month':billing_period_name(month,period) if period else month,
                        'sub_client_code':rows[0]['sub_client_code'],'sub_client_name':rows[0]['sub_client_name'],
                        'tax_included':all(line['unit_label']=='含税' for line in rows)}
            previews.append(format_preview(header,rows,[month] if sub_id else months,period if sub_id else data.period_number))
        formatted['settlement_previews']=previews
    return formatted


def matches_missing_fields(node, word_count=False, unit_price=False, total=None):
    """以列表实际展示的母订单汇总值判断，0 是已填值。"""
    if word_count:
        matrix=node.get('word_count_matrix') or {}
        if any(value is not None and value!='' for dimension in ('company','customer') for value in (matrix.get(dimension) or {}).values()):
            return False
    if unit_price:
        if node.get('pricing_mode')=='fixed':
            return False
        if node.get('page_split_without_charge') and not any(
                matches_missing_fields(child, unit_price=True) for child in node.get('children', [])):
            return False
        prices=[price for price in (node.get('prices') or [{'amount':node.get('amount')}]) if price.get('pricing_mode')!='fixed']
        if not any(price.get('amount') is None and all((price.get('tax_prices') or {}).get(key) is None for key in ('unit_price_excl_tax','unit_price_incl_tax')) for price in prices):
            return False
    if total:
        excl=not node.get('totals_excl_tax')
        incl=not node.get('totals_incl_tax')
        if not {'excl':excl,'incl':incl,'both':excl and incl,'either':excl or incl,'fixed':node.get('pricing_mode')=='fixed' and excl and incl}[total]:
            return False
    return True


def subtotal_nodes(nodes):
    groups={}
    amount_fields=('totals','adjusted_totals','totals_excl_tax','totals_incl_tax','billing_totals')
    for node in nodes:
        key=node.get('client_id') or 'unassigned'
        group=groups.setdefault(key,dict(client_id=key,client_name=node.get('client_short_name') or '-',project_count=0,incomplete=False,**{field:{} for field in amount_fields}))
        group['project_count']+=1
        group['incomplete']|=node['incomplete']
        for field in amount_fields:
            for currency,amount in node.get(field,{}).items():
                group[field][currency]=group[field].get(currency,Decimal(0))+Decimal(amount)
    for group in groups.values():
        for field in amount_fields:group[field]={currency:str(amount) for currency,amount in group[field].items()}
    return sorted(groups.values(),key=lambda group:group['client_name'])


def paginate_child_orders(roots,skip,limit,*,count_parent_orders=False,expand_all_orders=True,order_expansion_ids=()):
    position=0
    display_offset=0

    overrides = {str(order_id) for order_id in order_expansion_ids}

    def select(node,counted):
        nonlocal position,display_offset
        first=position+1
        index=None
        if counted:
            position+=1
            if skip<position<=skip+limit:index=position
        expanded = split_role(node) in ('source', 'summary') or expand_all_orders != (node['id'] in overrides)
        children=[selected for child in node['children'] if (selected:=select(child,True)) is not None] if expanded else []
        last=min(position,skip)
        if not count_parent_orders and first<=last:
            # Each previous page overlapping this subtree displayed its ancestor row once.
            display_offset+=(last-1)//limit-(first-1)//limit+1
        if index is None and not children:return None
        return dict(id=node['id'],page_index=index,children=children)

    rows=[selected for root in roots if (selected:=select(root,count_parent_orders or not root['children'])) is not None]
    return rows,position,skip if count_parent_orders else display_offset


def order_page_structure(db, filters, sort, skip, limit, **options):
    """只用订单号和主键定位当前页，拆页来源及汇总节点仍强制展开。"""
    from types import SimpleNamespace
    from translation_page_split import attach_page_splits

    rows = crud.get_translation_projects(db, sort=sort, finance_only=True, finance_structure=True, **filters)
    roots = {row.id: SimpleNamespace(id=row.id, order_no=row.order_no, sub_orders=[]) for row in rows}
    ids = list(roots)
    children = []
    for offset in range(0, len(ids), 1000):
        sub = TranslationSubOrder
        for row in db.query(sub.id, sub.parent_project_id, sub.sub_order_no).filter(
                sub.parent_project_id.in_(ids[offset:offset + 1000])):
            child = SimpleNamespace(**row._mapping)
            roots[row.parent_project_id].sub_orders.append(child)
            children.append(child)
    if not options['expand_all_orders'] or options['order_expansion_ids']:
        attach_page_splits(db, roots.values(), children)

    def structure(root):
        owners, _, parents = hierarchy(root)
        nodes = {str(owner.id): dict(id=str(owner.id), children=[], page_split=getattr(owner, 'page_split', None))
                 for owner in owners}
        for key, parent in parents.items():
            nodes[parent]['children'].append(nodes[key])
        return nodes[str(root.id)]

    return paginate_child_orders((structure(root) for root in roots.values()), skip, limit, **options)


def apply_order_page(node,selection):
    children={child['id']:child for child in node['children']}
    # 定位页码与加载明细之间可能发生并发删除，仅返回仍属于该父单的子单。
    return {**node,'has_children':bool(children),'page_index':selection['page_index'],
        'children':[apply_order_page(children[child['id']],child) for child in selection['children']
                    if child['id'] in children]}


@router.get('/page',dependencies=[Depends(require_module_access('projects:read','projects:write'))])
@translation_page_payments
def page(excluded_customers:str='',manager_basis:str=Query('customer',pattern='^(customer|project|either)$'),skip:int=Query(0,ge=0),limit:int=Query(10,ge=1,le=100),keyword:str|None=None,project_status:str|None=None,billing_month:str|None=Query(None,pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),client:str|None=None,client_manager:str|None=None,client_id:UUID|None=None,db:Session=Depends(get_db),only_mine:bool=False,user=Depends(get_current_user),manager_ids:list[UUID]|None=Query(None,max_length=2000),statement_required:bool|None=None,sort:Literal['client_short_name_asc','client_short_name_desc','client_manager_asc','client_manager_desc']|None=None,missing_word_count:bool=False,missing_unit_price:bool=False,missing_total:Literal['excl','incl','both','either','fixed']|None=None,project_statuses:list[str]|None=Query(None,max_length=100),client_order_count:Literal['single','multiple']|None=None,group_clients:bool=True,selected_client_ids:list[UUID]|None=Query(None,alias='client_ids',max_length=100),payment_status:Literal['unpaid','deposit','mid','partial','full','paid','full_mismatch','full_deposit_refund']|None=None,include_payment_status:bool=False,exclude_full:bool=False,payment_project_id:UUID|None=None,include_invoice_status:bool=False,invoice_status:InvoiceStatus|Literal['not_required']|None=None,invoice_required:Literal['yes','no','unknown']|None=None,statement_customers:Literal['include','exclude']|None=None,payment_amount_mismatch:bool=False,pricing_mode:Literal['metric','fixed','aggregate']|None=None,billing_months:list[Annotated[str,Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')]]|None=Query(None,max_length=1200),paginate_children:bool=False,count_parent_orders:bool=False,expand_all_orders:bool=True,order_expansion_ids:list[UUID]|None=Query(None), settlement_project_id:UUID|None=None, settlement_scope:StatementScope|None=None,period_number:int|None=Query(None,ge=1),special_invoice_tracking:bool=False,special_invoice_project_id:UUID|None=None, unassigned_period:bool=False, quotation_required:bool|None=None, settlement_mode:SettlementMode|None=None, language_direction:str|None=Query(None,max_length=200), fixed_manager_name:str|None=Query(None,max_length=255),sub_client_id:UUID|None=None,sub_client:str|None=None,statement_presence:Literal['present','absent']|None=None,statement_period_state:Literal['assigned','unassigned']|None=None,statement_board_ids:list[UUID]|None=Query(None,max_length=100),first_billing_months:bool=False,ledger_view:bool=False,ledger_audit:bool=False,word_count_state:Literal['filled','missing']|None=None,unit_price_state:Literal['filled','missing']|None=None,document_type:Literal['quotation','statement','invoice']|None=None,document_requirement:Literal['yes','no','unknown']|None=None,document_presence:Literal['present','absent']|None=None,
         load_stage:Literal['overview','details','subtotals','process']|None=None,
         blank_fields:list[Literal['client_short_name','language_pair','payment_status','statement_required','payment_method','project_status','pricing_mode']]|None=Query(None,max_length=7),customer_options:bool=False,filter_client_ids:list[UUID]|None=Query(None,max_length=100),sub_client_ids:list[UUID]|None=Query(None,max_length=100),
         payment_statuses:list[Literal['unpaid','deposit','mid','partial','full','paid','full_mismatch','full_deposit_refund']]|None=Query(None,max_length=8),audit_customer_groups:bool=False,audit_filters:str=Query('{}',max_length=20000),audit_sort:str=Query('',max_length=100),combined_ledger:bool=False,statement_root_filter:list[UUID]|None=Query(None,max_length=2000)):
    from time import perf_counter
    from performance_monitoring import current_metrics
    metrics = current_metrics()
    checkpoint = perf_counter()
    if metrics:
        metrics.finance_stage = load_stage or 'full'

    def phase(name):
        nonlocal checkpoint
        if metrics:
            now = perf_counter()
            metrics.finance_timings[name] = (now - checkpoint) * 1000
            checkpoint = now

    special_invoice_tracking=special_invoice_tracking and settlement_scope=='special'
    blanks = set(blank_fields) if isinstance(blank_fields, list) else set()
    selected_payment_statuses = set(payment_statuses) if isinstance(payment_statuses, list) else set()
    from payment_deposit_refund import FILTER as refund_filter
    filter_refund = refund_filter in (selected_payment_statuses or {payment_status})
    if filter_refund:
        include_payment_status=True
    filter_amount_mismatch = payment_amount_mismatch or payment_status == 'full_mismatch' or selected_payment_statuses == {'full_mismatch'}
    filter_invoice = invoice_status is not None or invoice_required is not None

    from translation_payment_filters import attach_payment_status, settlement_payment_states
    payment_states={}
    invoice_scope_ids=None
    ledger_summary=None
    def page_subtotals(nodes):
        return [] if load_stage=='details' else subtotal_nodes(nodes)

    def finish(result):
        # 复用本页已批量加载的参考价，同一客户范围只传一次。
        scopes={str(item.get('sub_client_id') or item.get('client_id')) for item in result.get('items',[])}
        catalogs_by_scope={}
        for project in projects:
            if not hasattr(project,'customer_price_defaults'):
                continue
            scope=str(project.sub_client_id or statement_client_id(project))
            if scope not in scopes or scope in catalogs_by_scope:
                continue
            child_ids=getattr(project,'sub_client_reference_ids',())
            catalogs_by_scope[scope]=[dict(
                {key:rate.get(key) for key in ('id','revision','project_subtype','language_pair','metric','currency','unit_size','amount','tax_prices')},
                reference_scope='sub_client' if rate['id'] in child_ids else 'client'
            ) for rate in project.customer_price_defaults]
        if catalogs_by_scope:
            result['price_references_by_scope']=catalogs_by_scope
        phase("calculate")
        # 每个客户仅发送一份价目，供主表修改条件和人工选择流水版本。
        catalogs = {str(statement_client_id(p)): p._certificate_price_context[0] for p in projects
                    if hasattr(p, '_certificate_price_context')}
        if catalogs:
            result['certificate_rates_by_client'] = {item['client_id']:catalogs[item['client_id']]
                for item in result.get('items', []) if item.get('client_id') in catalogs}
        from client_primary_managers import attach_finance_manager_roles
        attach_finance_manager_roles(db,result.get('items',[]))
        if ledger_summary is not None:result['ledger_summary']=ledger_summary
        if settlement_scope=='special':
            result['client_subtotals']=original_subtotals
        if include_invoice_status and not special_invoice_tracking:
            from translation_project_invoices import attach
            if settlement_scope=='special':
                def original_invoice(node):
                    node['invoice_required']=node.get('original_invoice_required')
                    for child in node['children']:original_invoice(child)
                for node in result['items']:original_invoice(node)
            attach(db,result)
        if include_invoice_status:
            result['invoice_filter_applied']=True
            if invoice_scope_ids is not None:
                result['merged_invoice_scope']=len(invoice_scope_ids)>1
        if filter_amount_mismatch:result['payment_amount_mismatch_filter_applied']=True
        if not special_invoice_tracking and not include_invoice_status:
            attach_dispatch_orders(db, result.get('items', []), keyword=keyword)
        if include_payment_status:
            result=attach_payment_status(db,result,settlement_states=payment_states)
        if load_stage=='details' and not paginate_children and client_order_count!='multiple':
            # 计费和付款复核仍使用完整树。折叠的子单不传输，拆页的原单和拆出部分须同时展示。
            for item in result['items']:
                if item.get('children') and split_role(item) not in ('source','summary'):
                    item['has_children']=True
                    item['children']=[]
        phase('enrich')
        return result
    if payment_amount_mismatch:
        # 独立核对入口，不叠加左侧月份、客户名称与付款状态。
        billing_month=None;billing_months=None;client=None
    if filter_amount_mismatch:payment_status='full'
    fields={}
    if blanks & {'payment_status', 'payment_method', 'pricing_mode'}:
        # 这三列展示系统计算状态，即使没有配置或付款记录也有业务默认值。
        fields['finance_populated_field_is_blank'] = {'op':'is_empty'}
        blanks -= {'payment_status', 'payment_method', 'pricing_mode'}
    if invoice_status and invoice_status != 'not_required' and settlement_scope!='special':
        fields['finance_invoice_status']={'value':invoice_status}
    if isinstance(statement_root_filter,list) and statement_root_filter:
        fields['finance_invoice_project_ids']={'value':statement_root_filter}
    if payment_project_id:fields['finance_payment_project_id']={'value':str(payment_project_id)}
    filter_payment=bool(payment_status or selected_payment_statuses or exclude_full)
    if client_id: fields['finance_client_id']={'value':str(client_id)}
    if isinstance(selected_client_ids,list):fields['finance_client_ids']={'value':[str(uid) for uid in selected_client_ids]}
    if isinstance(sub_client_id,UUID):fields['finance_sub_client_id']={'value':str(sub_client_id)}
    if isinstance(filter_client_ids,list) and filter_client_ids:fields['finance_selected_client_ids']={'value':[str(uid) for uid in filter_client_ids]}
    if isinstance(sub_client_ids,list) and sub_client_ids:fields['finance_sub_client_ids']={'value':[str(uid) for uid in sub_client_ids]}
    months=list(dict.fromkeys(billing_months)) if isinstance(billing_months,list) else []
    if months:
        fields['finance_billing_month']={'value':months}
        billing_month=months[0] if len(months)==1 else None
    elif billing_month: fields['finance_billing_month']={'value':billing_month}
    if (ledger_audit or audit_customer_groups) and 'finance_billing_month' in fields:
        fields['finance_effective_billing_month']=fields.pop('finance_billing_month')
    elif first_billing_months is True and 'finance_billing_month' in fields:
        fields['finance_first_billing_month']=fields.pop('finance_billing_month')
    from finance_manager_scope import manager_fields
    fields.update(manager_fields(db,user,manager_ids,only_mine,client_manager,manager_basis,excluded_customers=excluded_customers))
    if isinstance(fixed_manager_name,str):
        fields['finance_manager_exact']={'value':fixed_manager_name.strip().lower()}
    if client and client.strip(): fields['finance_client']={'value':client.strip()}
    if sub_client and sub_client.strip(): fields['finance_sub_client']={'value':sub_client.strip()}
    invoice_scope=include_invoice_status and settlement_project_id is not None
    if statement_customers is not None and invoice_scope:
        if statement_required is None:
            statement_required=statement_customers=='include'
        statement_client_filter=None
    elif statement_customers is not None:
        if special_invoice_tracking:
            statement_client_filter=None
        else:
            candidates=db.query(TranslationProject).filter(TranslationProject.annotation_migrated_at.is_(None)).all()
            required=effective_statement_requirements(db,candidates)
            statement_client_filter={statement_client_id(project) for project in candidates if required[project.id]} - {None}
    else:
        statement_client_filter=None
    status_values=project_statuses if isinstance(project_statuses,list) else []
    statuses=list(dict.fromkeys(status.strip() for status in status_values if status.strip()))
    if statuses and settlement_scope!='special':fields['project_status']={'value':statuses}
    if invoice_scope:
        source=crud.get_translation_project(db,settlement_project_id)
        if not source:
            raise HTTPException(404,'笔译项目不存在')
        from translation_document_requirements import attach as attach_documents
        attach_documents(db,[source])
        attach_monthly_payment_peers(db,[source])
        invoice_scope_ids={source.id,*(peer.id for peer in monthly_tax_projects(db,source))}
        fields['finance_invoice_project_ids']={'value':invoice_scope_ids}
    filters=dict(keyword=keyword,project_status=None if statuses else project_status,field_filters=fields)
    missing_filters=missing_word_count or missing_unit_price or missing_total is not None
    statement_board_filter={str(uid) for uid in statement_board_ids} if isinstance(statement_board_ids,list) else set()
    derived_filters=customer_options or bool(blanks) or ledger_view or ledger_audit or bool(word_count_state or unit_price_state or document_type) or bool(statement_board_filter) or statement_presence is not None or statement_period_state is not None or missing_filters or client_order_count is not None or filter_payment or pricing_mode is not None or filter_invoice or statement_required is not None or statement_client_filter is not None or settlement_project_id is not None or settlement_scope is not None or isinstance(period_number,int) or unassigned_period or quotation_required is not None or settlement_mode is not None or isinstance(language_direction,str)
    all_matches = paginate_children or derived_filters
    phase('filters')
    if load_stage=='overview':
        # 依赖计价、付款等派生结果的条件必须先算后筛，不预览尚未核实的项目。
        if all_matches:
            return {'items': [], 'overview_supported': False}
        basic=crud.get_translation_projects(db,skip=skip,limit=limit,sort=sort,finance_only=True,
                                            finance_overview=True,**filters)
        return {'items':[dict(id=str(row.id),root_id=str(row.id),order_no=row.order_no,
            project_name=row.source_file_name or row.project_name,project_status=row.project_status,
            client_short_name=row.client_short_name or row.client_name or '-',language_pair=row.language_pair)
            for row in basic], 'overview_supported': True}
    if load_stage=='subtotals' and not all_matches:
        totals = client_subtotals(db, filters)
        phase('subtotals')
        return {'client_subtotals': totals}
    # 月份可能裁剪子树，派生筛选依赖全量计价，均保留原顺序。普通详情避免跨页重算。
    selection = None
    projects = []
    simple_orders = paginate_children and not (derived_filters or billing_month or audit_customer_groups or include_invoice_status)
    if simple_orders and load_stage == 'details':
        selection, order_total, offset = order_page_structure(
            db, filters, sort, skip, limit, count_parent_orders=count_parent_orders,
            expand_all_orders=expand_all_orders,
            order_expansion_ids=order_expansion_ids if isinstance(order_expansion_ids, list) else ())
        phase('structure')
        if not selection:
            return finish(dict(items=[], total=order_total, pagination_unit='child_orders',
                               display_offset=offset, client_subtotals=[]))
    projects=crud.get_translation_projects(db,skip=0 if all_matches else skip,limit=None if all_matches else limit,sort=sort,finance_only=True,
                                          finance_page_ids=[UUID(row['id']) for row in selection] if selection else None,
                                          **({**filters,'keyword':None} if special_invoice_tracking or ledger_view else filters))
    phase('projects')
    if ledger_view and not (ledger_audit or audit_customer_groups):
        from finance_settlement_ledger import statement_root_ids
        extra_roots=statement_root_ids(db,fields,months or ([billing_month] if billing_month else None))-{str(project.id) for project in projects}
        if extra_roots:
            extra_fields={key:value for key,value in fields.items() if key not in ('finance_billing_month','finance_client','finance_client_id','finance_client_ids')}
            extra_fields['finance_invoice_project_ids']={'value':list(extra_roots)}
            projects.extend(crud.get_translation_projects(db,limit=None,finance_only=True,field_filters=extra_fields))
    if isinstance(language_direction,str):
        from translation_direction_service import stored_directions
        wanted=language_direction.casefold()
        projects=[project for project in projects if any(
            wanted==direction.casefold() for owner in (project,*project.sub_orders)
            for direction in stored_directions(owner.language_pair)
        )]
    if special_invoice_tracking and isinstance(special_invoice_project_id,UUID):
        projects=[project for project in projects if project.id==special_invoice_project_id]
    if statement_client_filter is not None:
        projects=[project for project in projects if (statement_client_id(project) in statement_client_filter)==(statement_customers=='include')]
    attach_monthly_payment_peers(db,projects)
    if settlement_scope is not None:
        projects=[project for project in projects if matches_statement_scope(project,settlement_scope)]
    if isinstance(period_number,int):
        projects=[project for project in projects if project.settlement_period_number==period_number]
    if unassigned_period:
        projects=[project for project in projects if project.settlement_period_number is None]
    if settlement_mode is not None:
        projects=[project for project in projects if payment_method(project)==settlement_mode]
    if invoice_scope:
        from translation_statement_status import attach as attach_statement_status
        for offset in range(0,len(projects),100):
            attach_statement_status(db,projects[offset:offset+100])
    elif settlement_project_id is not None:
        source = crud.get_translation_project(db, settlement_project_id)
        if not source:
            raise HTTPException(404, '笔译项目不存在')
        attach_monthly_payment_peers(db, [source])
        scope = (statement_client_id(source), effective_billing_month(source), source.settlement_period_number)
        projects = [project for project in projects if (
            statement_client_id(project), effective_billing_month(project), project.settlement_period_number
        ) == scope and project.sub_client_id==source.sub_client_id
                    and (not source.sub_client_id or payment_method(project)==payment_method(source))]
    summary_needs_billing_tax = not paginate_children or filter_amount_mismatch or filter_invoice or statement_required is not None
    defer_page_details = not summary_needs_billing_tax and not (filter_payment or ledger_view or ledger_audit or special_invoice_tracking)
    if not defer_page_details:
        preload_monthly_tax_projects(db, projects)
    ledger_scope_projects=list(projects) if ledger_view else projects
    if filter_payment or (include_payment_status and not defer_page_details and load_stage!='subtotals'):
        payment_states=settlement_payment_states(db,projects)
    if filter_payment:
        wanted={'unpaid','deposit','mid','full'}
        if payment_status=='paid':
            wanted.discard('unpaid')
        elif payment_status=='partial':
            wanted={'deposit','mid'}
        elif payment_status:
            wanted={payment_status}
        if selected_payment_statuses:
            wanted=set(selected_payment_statuses)-{'paid','full_mismatch','partial'}
            if 'partial' in selected_payment_statuses:wanted.update({'deposit','mid'})
            if 'paid' in selected_payment_statuses:wanted.update({'deposit','mid','full'})
            if 'full_mismatch' in selected_payment_statuses:wanted.add('full')
        if filter_refund:
            wanted.add('full')
        if exclude_full:
            wanted.discard('full')
        projects=[project for project in projects if payment_states[str(project.id)][1] in wanted]
    load_charge_metadata(db,ledger_scope_projects if ledger_view else projects)
    import project_billing_periods
    project_billing_periods.prime_translation_periods(db, ledger_scope_projects if ledger_view else projects)
    from translation_statement_status import customer_boards
    client_ids={project.id:(project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)) for project in (ledger_scope_projects if ledger_view else projects)}
    def attach_boards(visible):
        monthly=customer_boards(db,{client_ids[project.id] for project in visible if client_ids[project.id]})
        for project in visible:project.customer_statements=monthly.get(str(client_ids[project.id]),[])

    if load_stage=='process' and not all_matches:
        # 财务流程只显示完成情况。保留完整子订单和有效单据关联，跳过发票、派稿、备注和全量小计。
        from finance_ledger_audit import filter_rows,process_row,attach_process_payments
        load_finance_details(db,projects,tax_only=True)
        items=filter_rows([tree(p,summary_only=True,include_version=False)['item'] for p in projects])
        attach_process_payments(db,'translation',items,projects=projects)
        total=projects[0]._page_total if projects else (crud.count_translation_projects(db,**filters) if skip else 0)
        return {'items':[process_row(item) for item in items],'total':total}
    invoice_list = ledger_view and db.info.get('invoice_list_read', False)
    if invoice_list:
        prime_invoice_tax_modes(db)
    phase('prepare')
    if selection is not None:
        preload_monthly_tax_projects(db, projects)
        if include_payment_status:
            payment_states = settlement_payment_states(db, projects)
        attach_boards(projects)
        load_finance_details(db, projects)
        phase('settlement')
        by_id = {str(project.id): project for project in projects}
        items = [apply_order_page(tree(by_id[row['id']], include_version=False)['item'], row)
                 for row in selection if row['id'] in by_id]
        return finish(dict(items=items, total=order_total, pagination_unit='child_orders',
                           display_offset=offset, client_subtotals=[]))
    if not paginate_children:
        attach_boards(ledger_scope_projects if ledger_view else projects)
        load_finance_details(db,ledger_scope_projects if ledger_view else projects,tax_only=invoice_list)
    else:
        load_finance_details(db, projects, tax_only=True, include_billing_tax=summary_needs_billing_tax)
    if simple_orders and load_stage == 'subtotals':
        # 按项目流式累计，不保留全部客户的明细树，也不计算展示字段。
        totals = subtotal_nodes(
            tree(project, summary_only=True, include_version=False, amounts_only=True,
                 include_billing_tax_mode=False)['item'] for project in projects)
        phase('subtotals')
        return {'client_subtotals': totals}
    original_subtotals=[]
    if all_matches:
        matched=[tree(project,None if ledger_audit or audit_customer_groups else billing_month,summary_only=paginate_children or invoice_list,include_version=False,
            include_billing_tax_mode=summary_needs_billing_tax)['item'] for project in projects]
        settlement_nodes=list(matched)
        if ledger_view:
            initial={node['id']:node for node in matched}
            settlement_nodes=[initial.get(str(project.id)) or tree(project,billing_month,include_version=False)['item'] for project in ledger_scope_projects]
        if settlement_scope=='special':
            original_subtotals=subtotal_nodes(matched)
            if statuses:
                matched=[node for node in matched if node['project_status'] in statuses]
            settings=special_settlement.settings_by_project(db,[project.id for project in projects])
            if special_invoice_tracking:
                from translation_project_invoices import attach
                from search_matching import matches_keywords
                attach(db,{'items':matched})
            for node in matched:
                special_settlement.apply_settings(node,settings.get(UUID(node['id']),{}))
            if special_invoice_tracking:
                client_names={str(project.id):project.client_name for project in projects}
                if statement_customers is not None:
                    statement_clients={root['client_id'] for root in matched if root['client_id'] and
                                       (root['statement_required'] or root['has_statement_required_orders'])}
                    matched=[root for root in matched if
                             (root['client_id'] in statement_clients)==(statement_customers=='include')]
                invoice_rows=[]
                for root in matched:
                    root_settings=settings.get(UUID(root['id']),{})
                    for node in special_settlement.order_nodes(root):
                        if not matches_keywords(' '.join(filter(None,(node['order_no'],node['project_name'],
                                                node['client_short_name'],client_names.get(root['id'])))),keyword):
                            continue
                        state=special_settlement.invoice_state(root_settings.get(node['id'],{})) if include_invoice_status else {}
                        state.pop('proofs',None)
                        invoice_rows.append({**node,**state,'children':[], 'has_children':bool(node['children']),
                            'special_invoice_totals':special_settlement.billing_totals(node,tax_mode='incl_tax'),
                            'special_excl_totals':special_settlement.billing_totals(node,tax_mode='excl_tax')})
                matched=invoice_rows
        if blanks:
            from translation_direction_service import stored_directions
            from translation_project_invoices import invoice_required as order_requires_invoice

            def matches_blanks(node):
                conditions = {
                    'client_short_name': lambda: not node.get('client_id') and not node.get('sub_client_id'),
                    'language_pair': lambda: not any(stored_directions(order.get('language_pair')) for order in special_settlement.order_nodes(node)),
                    'statement_required': lambda: (node.get('invoice_required') if settlement_scope == 'special' else order_requires_invoice(node)) is None,
                    'project_status': lambda: not str(node.get('project_status') or '').strip(),
                }
                return all(conditions[field]() for field in blanks)

            matched = [node for node in matched if matches_blanks(node)]
        if statement_board_filter:
            matched=[node for node in matched if any(item['board_id'] in statement_board_filter for item in node.get('statement_status',[]))]
        if statement_presence is not None:
            matched=[node for node in matched if bool(node.get('statement_status'))==(statement_presence=='present')]
        if statement_period_state is not None:
            matched=[node for node in matched if bool(node.get('settlement_period_number') or any(item.get('period_number') for item in node.get('statement_status',[])))==(statement_period_state=='assigned')]
        if statement_required is not None:
            matched=[node for node in matched if (node['statement_required'] or node.get('has_statement_required_orders',False)) is statement_required]
        if quotation_required is not None:
            matched=[node for node in matched if node['quotation_required'] is quotation_required]
        matched=[node for node in matched if matches_missing_fields(node,missing_word_count,missing_unit_price,missing_total)]
        if pricing_mode is not None:matched=[node for node in matched if node.get('pricing_mode')==pricing_mode]
        if filter_invoice:
            from translation_project_invoices import invoice_required as order_requires_invoice
            expected = {'yes': True, 'no': False, 'unknown': None}
            filtered = []
            for node in matched:
                required = node['invoice_required'] if settlement_scope=='special' else order_requires_invoice(node)
                if invoice_required is not None and required is not expected[invoice_required]:
                    continue
                if invoice_status is not None and (required is False) != (invoice_status == 'not_required'):
                    continue
                if settlement_scope=='special' and invoice_status not in (None,'not_required',node['special_invoice_status']):
                    continue
                filtered.append(node)
            matched = filtered
        if ledger_audit or word_count_state or unit_price_state or document_type:
            from finance_ledger_audit import filter_rows,summary
            from translation_project_invoices import attach as attach_invoices
            attach_invoices(db,{'items':matched})
            matched=filter_rows(matched,word_count_state=word_count_state,unit_price_state=unit_price_state,document_type=document_type,document_requirement=document_requirement,document_presence=document_presence)
            if ledger_audit:ledger_summary=summary(matched)
        if filter_amount_mismatch or 'full_mismatch' in selected_payment_statuses or filter_refund:
            attach_payment_status(db,{'items':matched},settlement_states=payment_states)
            regular=selected_payment_statuses-{'full_mismatch','paid','partial',refund_filter}
            if 'partial' in selected_payment_statuses:regular.update({'deposit','mid'})
            if 'paid' in selected_payment_statuses:regular.update({'deposit','mid','full'})
            mismatch=filter_amount_mismatch or 'full_mismatch' in selected_payment_statuses
            matched=[node for node in matched
                     if (not filter_amount_mismatch and node['payment_status'] in regular)
                     or node['payment_status']=='full' and (
                         mismatch and node.get('payment_amount_mismatch')
                         or filter_refund and node.get('possible_deposit_refund'))]
            if ledger_audit:ledger_summary=summary(matched)
        if ledger_view:
            from finance_settlement_ledger import build as build_ledger
            if include_payment_status:
                attach_payment_status(db,{'items':settlement_nodes},settlement_states=payment_states,
                                      check_amount=not db.info.get('incoming_ledger_read'))
            from translation_project_invoices import attach as attach_ledger_invoices
            if invoice_list:
                attach_ledger_invoices(db,{'items':settlement_nodes},details={
                    str(p.id):getattr(p,'invoice_data',{}) or {} for p in ledger_scope_projects})
            else:
                attach_ledger_invoices(db,{'items':settlement_nodes})
            for node in settlement_nodes:
                if node['id'] in payment_states:node.setdefault('ledger_payment_source_id',str(payment_states[node['id']][0]))
            units,settlement_summary=build_ledger(db,settlement_nodes,matched,months=billing_months or ([billing_month] if billing_month else None),project_period_months=bool(ledger_audit or audit_customer_groups))
            if keyword:
                from search_matching import matches_keywords
                units=[unit for unit in units if matches_keywords(' '.join([unit['ledger_label'],unit.get('client_short_name') or '',*[str(row.get('order_no',''))+' '+str(row.get('project_name','')) for row in unit['ledger_orders']]]),keyword)]
                from finance_settlement_ledger import settlement_summary as summarize_units
                settlement_summary=summarize_units(units)
                if ledger_audit:
                    selected_roots={root for unit in units for root in unit['ledger_root_ids']}
                    ledger_summary=summary([node for node in matched if node['id'] in selected_roots])
            if sort:
                field='client_manager' if sort.startswith('client_manager') else 'client_short_name'
                units.sort(key=lambda unit:((unit.get(field) or '').casefold(),unit['ledger_label']),reverse=sort.endswith('_desc'))
            from finance_audit_presentation import attach
            attach(units,settlement_nodes,db)
            page_units,total_units=units[skip:skip+limit],len(units)
            if audit_customer_groups:
                from finance_audit_presentation import attach,customer_page,filter_units,payment_counts
                units=filter_units(units,audit_filters,audit_sort)
                from finance_settlement_ledger import settlement_summary as summarize_audit_units
                settlement_summary=summarize_audit_units(units)
                selected_roots={uid for unit in units for uid in unit['ledger_root_ids']}
                if ledger_audit:
                    ledger_summary=summary([node for node in matched if node['id'] in selected_roots])
                    ledger_summary['collection_counts']=payment_counts(units)
                # 合并查账在前端按客户统一分页，避免每 100 个客户重复计算整份账本。
                page_units,total_units=customer_page(units,skip,1000 if combined_ledger else limit)
                # 查账按客户整组返回，明细已经在各单元的 ledger_orders 中。
                # 避免同一客户的全部订单随每个结算单元重复序列化。
                for unit in page_units:
                    unit.pop('ledger_client_orders',None)
            return {'items':page_units,'total':total_units,'audit_customer_groups_applied':audit_customer_groups,'settlement_units':True,
                    'ledger_summary':ledger_summary,'settlement_summary':settlement_summary,
                    'invoice_filter_applied':include_invoice_status,'payment_amount_mismatch_filter_applied':filter_amount_mismatch}
        if client_order_count:
            owners={str(project.id):project for project in projects}
            groups={}
            for node in matched:
                owner=owners[node['id']]
                identity=node.get('client_id') or ('name:'+owner.client_name.strip().casefold() if owner.client_name and owner.client_name.strip() else 'unlinked:'+node['id'])
                node['client_group_key']=identity
                groups.setdefault(identity,[]).append(node)
            groups={key:values for key,values in groups.items() if (len(values)==1 if client_order_count=='single' else len(values)>1)}
            filtered=[node for values in groups.values() for node in values]
            if customer_options:
                from finance_customer_options import customer_options as build_options
                return build_options(projects,filtered)
            if load_stage=='subtotals':
                return {'client_subtotals':subtotal_nodes(filtered)}
            if client_order_count=='multiple' and group_clients and not paginate_children:
                ordered=list(groups.items()) if sort else sorted(groups.items(),key=lambda pair:((pair[1][0].get('client_short_name') or '').casefold(),pair[0]))
                selected=ordered[skip:skip+limit]
                return finish({'items':[node for _,values in selected for node in values],'total':len(ordered),'order_total':len(filtered),'pagination_unit':'clients','client_subtotals':page_subtotals(filtered),'client_groups':[{'key':key,'name':values[0].get('client_short_name') or '未关联客户','count':len(values)} for key,values in selected]})
            matched=filtered
        if customer_options:
            from finance_customer_options import customer_options as build_options
            return build_options(projects,matched)
        if load_stage=='subtotals':
            return {'client_subtotals':subtotal_nodes(matched)}
        if paginate_children:
            selected,total,display_offset=paginate_child_orders(matched,skip,limit,count_parent_orders=count_parent_orders,
                expand_all_orders=expand_all_orders,order_expansion_ids=order_expansion_ids if isinstance(order_expansion_ids,list) else ())
            by_id={str(project.id):project for project in projects}
            visible = [by_id[row['id']] for row in selected]
            # 全量精简树保留跨页小计和订单顺序，付款与计费税口径只给当前页计算。
            if defer_page_details and visible:
                preload_monthly_tax_projects(db, visible)
                if include_payment_status:
                    payment_states = settlement_payment_states(db, visible)
            attach_boards(visible)
            load_finance_details(db, visible, include_price_defaults=False)
            items=[apply_order_page(tree(by_id[row['id']],billing_month,include_version=False)['item'],row) for row in selected]
            return finish({'items':items,'total':total,'pagination_unit':'child_orders','display_offset':display_offset,'client_subtotals':page_subtotals(matched)})
        if special_invoice_tracking:
            return finish({'items':matched[skip:skip+limit],'total':len(matched)})
        return finish({'items':matched[skip:skip+limit],'total':len(matched),'client_subtotals':page_subtotals(matched)})
    total=projects[0]._page_total if projects else (crud.count_translation_projects(db,**filters) if skip else 0)
    return finish({'items':[tree(project,billing_month,include_version=False)['item'] for project in projects],
                   'total':total,'client_subtotals':[] if load_stage=='details' else client_subtotals(db,filters)})



@router.get('/exclusion-options', dependencies=[Depends(require_any_permission(
    'projects:read','projects:write','finance:read','finance:write'
))])
def exclusion_options(keyword:str=Query('',max_length=300),selected:str=Query('',max_length=4000),db:Session=Depends(get_db)):
    from finance_customer_exclusion import customer_options
    return customer_options(db,keyword,selected)


@router.get('/manager-options',dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def manager_options(db:Session=Depends(get_db),department_scope:Literal['both','customer','sales']='both'):
    from organization_service import department_condition
    departments={'both':['客户部','销售部','销售'],'customer':['客户部'],'sales':['销售部','销售']}[department_scope]
    people=db.query(AppUser.id,AppUser.full_name,AppUser.username,AppUser.is_active).filter(AppUser.is_deleted.is_(False),department_condition(db,departments)).order_by(AppUser.full_name,AppUser.username,AppUser.id).all()
    return {'items':[{'id':str(person.id),'name':person.full_name or person.username,'username':person.username,'active':bool(person.is_active)} for person in people]}


@router.get('/row-filter-options',dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def row_filter_options(excluded_customers:str='',manager_basis:str=Query('customer',pattern='^(customer|project|either)$'),billing_month:str|None=Query(None,pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),
                       manager_ids:list[UUID]|None=Query(None,max_length=2000),only_mine:bool=False,
                       client_id:UUID|None=None,client_ids:list[UUID]|None=Query(None,max_length=100),
                       db:Session=Depends(get_db),user=Depends(get_current_user)):
    from finance_manager_scope import manager_fields
    from statement_customer_groups import project_query
    from translation_direction_service import stored_directions

    customer=func.coalesce(TranslationProject.client_id,SubClient.parent_client_id)
    query=project_query(db,billing_month,manager_fields(db,user,manager_ids,only_mine,None,manager_basis,excluded_customers=excluded_customers))
    if client_id:
        query=query.filter(customer==client_id)
    if client_ids:
        query=query.filter(customer.in_(client_ids))
    orders=query.with_entities(TranslationProject.id.label('order_id'),customer.label('customer_id'),
                               TranslationProject.language_pair.label('direction')).subquery()
    clients=db.query(Client).filter(Client.id.in_(db.query(orders.c.customer_id))).order_by(
        Client.client_short_name,Client.client_name,Client.id,
    ).all()
    root_directions=db.query(orders.c.direction).distinct()
    child_directions=db.query(TranslationSubOrder.language_pair).filter(
        TranslationSubOrder.parent_project_id.in_(db.query(orders.c.order_id)),
    ).distinct()
    directions=sorted({pair for values in (root_directions,child_directions) for (value,) in values
                       for pair in stored_directions(value)})
    return {'clients':[{'id':str(client.id),'name':client.client_short_name or client.client_name,'code':client.client_code}
                       for client in clients],'directions':directions}


class StatementRequiredWrite(BaseModel):
    model_config=ConfigDict(extra='forbid')
    statement_required:bool
    expected_statement_required:bool
    expected_updated_at:datetime|None=None
    copy_to_same_month:bool=False
    statement_sync: StatementSyncScope | None = None
    statement_customer_sync: StatementCustomerSync | None = None
    billing_month:str|None=Field(default=None,pattern=r'^\d{4}-(0[1-9]|1[0-2])$')


@router.get('/statement-requirement-context', dependencies=[Depends(require_permission('projects:read'))])
def statement_requirement_context(
    project_id: UUID | None = None,
    client_id: UUID | None = None,
    billing_month: str | None = Query(None, pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    from customer_statements import client_preference

    if project_id:
        project = db.query(TranslationProject).filter_by(id=project_id, annotation_migrated_at=None).first()
        if project is None:
            raise HTTPException(404, '笔译项目不存在')
        client_id, billing_month = statement_client_id(project), effective_billing_month(project)
    preference = client_preference(db, client_id) if client_id else {'statement_default': 'unknown', 'revision': 0}
    other_count = 0
    if client_id and billing_month:
        projects = statement_month_projects(db, client_id, billing_month)
        if project_id:
            projects = projects.filter(TranslationProject.id != project_id)
        other_count = projects.count()
    return dict(statement_default=preference['statement_default'], payment_method=preference.get('payment_method'), client_id=client_id,
                billing_month=billing_month, other_count=other_count, preference_revision=preference['revision'],
                can_update_customer=bool(client_id and user_has_permission(db, user.id, 'clients:write')))


@router.put('/project/{project_id}/statement-required',dependencies=[Depends(require_permission('projects:write'))])
def update_statement_required(project_id:UUID,payload:StatementRequiredWrite,db:Session=Depends(get_db),user=Depends(get_current_user)):
    import translation_document_requirements as documents
    locked_client=project_statement_client_id(db,project_id)
    if locked_client:db.query(Client).filter_by(id=locked_client).with_for_update().first()
    project=db.query(TranslationProject).filter(TranslationProject.id==project_id,TranslationProject.annotation_migrated_at.is_(None)).with_for_update().populate_existing().first()
    if project is None:raise HTTPException(404,'笔译项目不存在')
    from concurrency import assert_fresh, StaleUpdateError
    try:assert_fresh(project,payload.expected_updated_at)
    except StaleUpdateError:raise HTTPException(409,'项目已被其他人修改，请刷新后重试')
    crud._attach_project_client_fields(project)
    from translation_customer_type import attach as attach_customer_types
    attach_customer_types(db,[project])
    documents.attach(db,[project])
    attach_monthly_payment_peers(db,[project])
    before=bool(project.statement_required)
    # 保存前值必须与价格与付款窗口的 GET 响应一致。单独 attach 只处理
    # 客户类型/单据默认值，尚未应用客户结算主体和已有账单归属。
    # 两套推导结果不能作为彼此的乐观锁基线，否则未发生修改也会误报 409。
    current=read(db,project.id)['item']
    if project.sub_client_id and project.settlement_party != 'client':
        if current['statement_required'] != payload.expected_statement_required:
            raise HTTPException(409,'子客户对账单设置已更新，请刷新后重试')
        sub_client_finance.write(db,project.sub_client_id,{'statement_required':payload.statement_required},user.id)
        db.commit()
        return {'id':str(project.id),'statement_required':payload.statement_required,'payment_method':payment_method(project),
                'updated_at':business_datetime(project.updated_at).isoformat() if project.updated_at else None,
                'affected_count':1}
    effective_before=bool(current['statement_required'])
    previous_updated_at=business_datetime(project.updated_at).isoformat() if project.updated_at else None
    if effective_before!=payload.expected_statement_required:raise HTTPException(409,'是否需对账单的当前设置已变化，请重新打开价格与付款后重试')
    try:
        scope = payload.statement_sync
        if payload.copy_to_same_month:
            if not payload.billing_month or effective_billing_month(project) != payload.billing_month:
                raise HTTPException(422, '同步对账单设置时必须指定当前订单所属账单月份')
            client_id = statement_client_id(project)
            if not client_id:
                raise HTTPException(422, '请先为当前项目关联客户')
            scope = StatementSyncScope(client_id=client_id, billing_month=payload.billing_month)
        changed = 0
        if scope:
            if scope.client_id != locked_client:
                raise HTTPException(409, '项目客户已变化，请重新确认同步范围')
            changed = sync_statement_month(db, project, scope, payload.statement_required, user.id)
        if before != payload.statement_required or not project.statement_required_explicit:
            from customer_statements import record_order_documents
            record_order_documents(db,user,project,locked_client,statement_default=payload.statement_required)
            documents.save(db, project, statement_required=payload.statement_required, actor_id=user.id)
            record_project_choices(db, {project.id: {'statement_required': payload.statement_required}}, user.id)
            project.updated_at = business_now().replace(tzinfo=None)
            changed += 1
        from customer_statements import auto_sync_document_defaults
        if payload.statement_customer_sync:
            sync_statement_customer(db, project, payload.statement_customer_sync, payload.statement_required, user, locked_client)
        auto_sync_document_defaults(db,user,locked_client,statement_default='required' if payload.statement_required else 'not_required')
        if changed or payload.statement_customer_sync:
            db.commit()
        project.statement_required = payload.statement_required
        attach_monthly_payment_peers(db, [project])
        return {'id':str(project.id),'statement_required':payload.statement_required,'payment_method':payment_method(project),'updated_at':business_datetime(project.updated_at).isoformat() if project.updated_at else None,'previous_updated_at':previous_updated_at,'affected_count':changed}
    except Exception:
        db.rollback();raise


@router.get('/statement-customer-groups',dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def statement_customer_groups(excluded_customers:str='',manager_basis:str=Query('customer',pattern='^(customer|project|either)$'),billing_month:str=Query(pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),statement_required:bool=True,keyword:str|None=None,skip:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100),manager_ids:list[UUID]|None=Query(None,max_length=2000),only_mine:bool=False,client_manager:str|None=None,db:Session=Depends(get_db),user=Depends(get_current_user),progress:Progress|None=None,settlement_scope:StatementScope|None=None,period_number:int|None=Query(None,ge=1),special_invoice_tracking:bool=False,special_invoice_project_id:UUID|None=None):
    from statement_customer_groups import customers
    from finance_manager_scope import manager_fields
    return customers(db,billing_month,statement_required,keyword,skip,limit,manager_fields(db,user,manager_ids,only_mine,client_manager,manager_basis,excluded_customers=excluded_customers),progress,settlement_scope,period_number if isinstance(period_number,int) else None)


@router.put('/statement-customer-groups/{client_id}',dependencies=[Depends(require_permission('projects:write'))])
def move_statement_customer(client_id:UUID,payload:CustomerGroupMove,db:Session=Depends(get_db),user=Depends(get_current_user)):
    from statement_customer_groups import move
    return move(db,user,client_id,payload)


@router.get('/statement-customers',dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def statement_customers(keyword:str|None=None,required_only:bool=True,skip:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=100),db:Session=Depends(get_db),
                        include_sub_clients:bool=False):
    from sqlalchemy import or_, select
    from search_matching import keyword_any
    import translation_document_requirements as documents
    from customer_statement_workspace import StatementWorkspace
    if required_only and not documents.ready(db):
        raise HTTPException(503,'项目单据存储尚未初始化')
    candidates = documents.statement_customer_ids(db, required_only=False)
    if required_only:
        projects=db.query(TranslationProject).filter(TranslationProject.annotation_migrated_at.is_(None)).all()
        requirements=effective_statement_requirements(db,projects)
        candidates={statement_client_id(project) for project in projects if requirements[project.id]} - {None}
    query=db.query(Client).filter(Client.id.in_(candidates))
    if not required_only:
        from sqlalchemy import inspect
        from chat_metadata_cache import cached_has_table
        if cached_has_table(db, StatementWorkspace.__tablename__):
            query=db.query(Client).filter(or_(Client.id.in_(candidates),Client.id.in_(select(StatementWorkspace.client_id))))
    if include_sub_clients:
        from sqlalchemy import literal
        parents=query.with_entities(Client.id.label('id'),Client.client_name.label('name'),
            Client.client_short_name.label('short_name'),Client.client_code.label('code'),
            literal(None).label('parent_name'))
        children=db.query(SubClient.id.label('id'),SubClient.client_name.label('name'),
            SubClient.client_short_name.label('short_name'),SubClient.sub_client_code.label('code'),
            Client.client_short_name.label('parent_name')).join(Client,Client.id==SubClient.parent_client_id).filter(
                SubClient.parent_client_id.in_(query.with_entities(Client.id).statement))
        if keyword and keyword.strip():
            parents=parents.filter(keyword_any([Client.client_name,Client.client_short_name,Client.client_code],keyword))
            children=children.filter(keyword_any([Client.client_name,Client.client_short_name,Client.client_code,
                SubClient.client_name,SubClient.client_short_name,SubClient.sub_client_code],keyword))
        options=parents.union_all(children).subquery()
        matches=db.query(options)
        return {'items':[dict(row._mapping) for row in matches.order_by(
            func.coalesce(options.c.parent_name,options.c.short_name),options.c.parent_name.is_not(None),
            options.c.short_name,options.c.id).offset(skip).limit(limit)],'total':matches.count()}
    if keyword and keyword.strip():query=query.filter(keyword_any([Client.client_name,Client.client_short_name,Client.client_code],keyword.strip()))
    total=query.count()
    return {'items':[{'id':str(client.id),'name':client.client_name or client.client_short_name,'short_name':client.client_short_name or client.client_name,'code':client.client_code or ''} for client in query.order_by(Client.client_short_name,Client.client_name,Client.id).offset(skip).limit(limit).all()],'total':total}


@router.get('/project/{project_id}',dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def detail(project_id:UUID,db:Session=Depends(get_db),special_invoice:bool=False):
    result=read(db,project_id)
    if special_invoice:
        from translation_project_invoices import special_order
        settings=special_settlement.settings_by_project(db,[project_id]).get(project_id,{})
        special_order(result['item'],settings,project_id)
    return result if special_invoice else finance_order_response(db, result)


@router.get('/project/{project_id}/payment-summary', dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def read_payment_summary(project_id: UUID, method: PaymentMethod, db: Session = Depends(get_db)):
    project = crud.get_translation_project(db, project_id)
    if not project:
        raise HTTPException(404, '笔译项目不存在')
    return payment_summary(db, project, method, include_orders=True)


@router.get('/project/{project_id}/sub-client-period-projects', dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def read_sub_client_period_projects(project_id: UUID, db: Session = Depends(get_db)):
    project = crud.get_translation_project(db, project_id)
    if project is None:
        raise HTTPException(404, '笔译项目不存在')
    client_id, month = statement_client_id(project), effective_billing_month(project)
    if not (client_id and project.sub_client_id and month):
        return {'month': month, 'period': None, 'items': []}
    candidates = settlement_candidates(db, {(client_id, month)})
    source = next((row for row in candidates if row[0] == project_id), None)
    period = source[3] if source else None
    ids = {project_id}
    if source:
        ids.update(row[0] for row in candidates if row[3] == period and row[-1] == project.sub_client_id)
    orders = db.query(TranslationProject.id, TranslationProject.order_no, TranslationProject.project_name,
                      TranslationProject.source_file_name).filter(TranslationProject.id.in_(ids)).order_by(
        TranslationProject.order_no, TranslationProject.id,
    )
    return {'month': month, 'period': period if isinstance(period, int) else None,
            'items': [{'id': str(order.id), 'order_no': order.order_no,
                       'project_name': order.source_file_name or order.project_name} for order in orders]}


@router.get('/project/{project_id}/history',dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def price_history(project_id:UUID,order_id:UUID|None=None,page:int=Query(1,ge=1),db:Session=Depends(get_db), page_size: Annotated[int, Query(ge=1, le=100)] = 10):
    if not db.get(TranslationProject,project_id):raise HTTPException(404,'笔译项目不存在')
    return audit.history(db,project_id,order_id,page,page_size)


_FINANCE_SESSION_CACHE_KEYS = (
    'translation_monthly_tax_projects',
    'translation_monthly_tax_preloaded',
    'translation_monthly_tax_modes',
    'translation_billing_tax_modes',
    'translation_finance_notes_cache',
    'customer_statement_tax_preferences',
    # 账期候选命中缓存时不再加载结算对象，两者须一起失效，避免重试时绕过客户结算只读限制。
    '_settlement_candidates_cache',
    'settlement_workspace_payloads',
    'sub_client_finance_preferences',
)


def _clear_finance_session_cache(db):
    for key in _FINANCE_SESSION_CACHE_KEYS:
        db.info.pop(key, None)
    rates.invalidate_metadata(db)
    quantity_basis.invalidate(db)


def _read_saved_finance(db, project_id):
    # commit 后 ORM 实例已过期，沿用旧同月项目列表会按项目逐条重查母单、子单和收费行。
    # 与事务重试共用失效边界，保留版本校验并按新事务批量重读。
    _clear_finance_session_cache(db)
    return read(db, project_id)


def _run_with_lock_retry(db, action, *, attempts=3):
    """仅重试数据库已中止的锁超时/死锁事务，避免短暂并发占用直接打断保存。"""
    from time import sleep
    for attempt in range(attempts):
        try:
            return action()
        except OperationalError as error:
            db.rollback()
            _clear_finance_session_cache(db)
            code = getattr(error.orig, 'pgcode', None) or getattr(error.orig, 'sqlstate', None)
            if code not in {'55P03', '40P01'}:
                raise
            if attempt + 1 == attempts:
                raise HTTPException(409, '数据库正在处理其他修改，当前填写已保留，请稍后重新保存') from error
            sleep(0.15 * (attempt + 1))
        except Exception:
            db.rollback()
            _clear_finance_session_cache(db)
            raise


@router.put('/project/{project_id}',dependencies=[Depends(require_permission('projects:write'))])
def update(project_id:UUID,payload:PriceWrite,db:Session=Depends(get_db),user=Depends(get_current_user)):
    project=crud.get_translation_project(db,project_id)
    order_key=str(payload.order_id)
    if project and aggregates_children(project, order_key) and not (
        payload.documents_only or payload.order_pricing_mode in ('aggregate','fixed')
        or (payload.pricing_mode=='fixed' and order_pricing_modes(db,project).get(order_key)=='fixed')
    ):
        raise HTTPException(422,'有子订单的订单只能选择子订单汇总或固定收费')
    mode_notice={}
    price_notice={}
    def commit_once():
        price_notice.clear()
        mode_notice.clear()
        if payload.payment_method is not None:
            current=crud.get_translation_project(db,project_id,refresh=True)
            if current and payment_method(current)!=payload.payment_method:
                from translation_statement_mode_notice import active_boards
                boards=active_boards(db,current)
                if boards:mode_notice.update(boards=boards,message='已生成的有效对账单未相应调整，需要重新生成对账单。')
        change=_write_finance(db,user,project_id,payload)
        if change:price_notice.update(change)
        if payload.document_consistency_review is not None:
            save_document_consistency_review(db, user, project_id, payload.document_consistency_review)
        db.commit()
    _run_with_lock_retry(db, commit_once)
    try:
        _clear_finance_session_cache(db)
        result=read(db,project_id,saved_order_id=payload.order_id)
        if mode_notice:result['settlement_mode_notice']=mode_notice
        if price_notice:result['price_change']=price_notice
        return finance_order_response(db, result)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).exception('价格已提交，回读失败 project_id=%s', project_id)
        raise HTTPException(500, detail={'code':'finance_saved_refresh_failed',
            'message':'价格与付款已保存，最新数据读取失败，请重新打开核实，勿重复提交。'}) from exc


class TablePriceWrite(PriceWrite):
    prices: list[TableRateDraft] | None = Field(default=None,min_length=1,max_length=100)


class TablePatch(BaseModel):
    reset_parent_amounts:list[UUID]=Field(default_factory=list,max_length=50)
    model_config=ConfigDict(extra='forbid')
    record_initial_finance:bool=False
    version:str
    document_consistency_review:DocumentConsistencyReview|None=None
    billing_tax_mode:Literal['excl_tax','incl_tax']|None=None
    order_id:UUID
    pricing_mode:Literal['metric','fixed','aggregate']|None=None
    currency:str|None=Field(default=None,pattern=r'^[A-Z]{3}$')
    additional_fees:ServiceFees|None=None
    prices:list[TableRateDraft]|None=Field(default=None,max_length=100)
    adjusted_total:Decimal|None=Field(default=None,ge=0,max_digits=14,decimal_places=2)
    adjusted_total_incl_tax:Decimal|None=Field(default=None,ge=0,max_digits=14,decimal_places=2)
    total_adjustment:OrderTotalAdjustment|None=None
    billing_month:str|None=Field(default=None,pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
    explanation:str=Field(default='',max_length=5000)
    customer_explanation:str=Field(default='',max_length=5000)


def save_table_cell(db,user,project_id,payload):
    changes=payload.model_dump(exclude_unset=True,exclude={'version','order_id','document_consistency_review','record_initial_finance','reset_parent_amounts'})
    review = {'document_consistency_review': payload.document_consistency_review} if payload.document_consistency_review is not None else {}
    if payload.reset_parent_amounts:review['reset_parent_amounts']=payload.reset_parent_amounts
    if not changes:raise HTTPException(422,'没有需要保存的字段')
    editing_prices=bool(changes.get('prices')) and 'pricing_mode' not in changes
    guard=crud.get_translation_project(db,project_id,refresh=editing_prices)
    order_key=str(payload.order_id)
    has_children=bool(guard and aggregates_children(guard, order_key))
    direct=bool(guard and order_pricing_modes(db,guard).get(order_key)=='fixed')
    requested_mode=changes.get('pricing_mode')
    if 'total_adjustment' in changes:
        if payload.total_adjustment is None or not payload.total_adjustment.model_fields_set:
            raise HTTPException(422,'请选择要调整的折扣或金额')
        if set(changes) <= {'total_adjustment','explanation','customer_explanation'}:
            return save(db,user,project_id,TablePriceWrite(version=payload.version,order_id=payload.order_id,
                        documents_only=True,**changes,**review),allow_incomplete=True)
    if 'additional_fees' in changes and set(changes)<={'additional_fees','explanation','customer_explanation'}:
        return save(db,user,project_id,TablePriceWrite(version=payload.version,order_id=payload.order_id,documents_only=True,**changes,**review),allow_incomplete=True)
    if 'billing_tax_mode' in changes and set(changes) <= {'billing_tax_mode','explanation','customer_explanation'}:
        return save(db,user,project_id,TablePriceWrite(
            version=payload.version,order_id=payload.order_id,documents_only=True,**changes,**review,
        ),allow_incomplete=True)
    if has_children and requested_mode=='metric':
        raise HTTPException(422,'有子订单的订单只能选择子订单汇总或固定收费')
    if requested_mode=='aggregate':
        if not has_children or set(changes)!={'pricing_mode'}:
            raise HTTPException(422,'子订单汇总须单独选择，且订单必须有下级')
        return save(db,user,project_id,TablePriceWrite(version=payload.version,order_id=payload.order_id,
                    order_pricing_mode='aggregate',documents_only=True,**review),allow_incomplete=True)
    if has_children and not direct and not requested_mode and any(field not in {'explanation','customer_explanation'} for field in changes):
        raise HTTPException(422,'子订单汇总模式下，请在子订单编辑收费')
    if any(key in changes and changes[key] is None for key in ('pricing_mode','currency','prices')):
        raise HTTPException(422,'计价模式、货币和单价明细不能为 null')
    # 单独清空已存单价时直接沿用当前收费项的非单价字段，无需再构造整棵财务展示树。
    if set(changes)=={'prices'} and payload.prices and all(p.id and p.amount is None for p in payload.prices):
        target=next((o for o in hierarchy(guard)[0] if o.id==payload.order_id),None) if guard else None
        charge=primary(target) if target else None
        if charge and charge.pricing_mode=='metric':
            return save(db,user,project_id,TablePriceWrite(version=payload.version,order_id=payload.order_id,
                        prices=payload.prices,currency=charge.currency or 'CNY',billing_month=charge.billing_month,
                        adjusted_total=charge.total_excl_tax,adjusted_total_incl_tax=charge.total_incl_tax,
                        explanation=charge.remarks or '',**review),allow_incomplete=True)
    if changes.get('prices') or 'pricing_mode' in changes:
        if editing_prices:
            # 单价明细由请求提供，只需补齐本单计价字段。保存时仍校验版本并计算同月税价。
            if not guard:raise HTTPException(404,'笔译项目不存在')
            attach_monthly_payment_peers(db,[guard])
            attach_customer_price_defaults(db,[guard])
            current=tree(guard,include_version=False,include_billing_tax_mode=False,
                         include_payment_details=False,amounts_only=True)
        else:
            current=read(db,project_id)
        def find(node):
            if node['id']==str(payload.order_id):return node
            return next((found for child in node['children'] if (found:=find(child))),None)
        node=find(current['item'])
        if not node:raise HTTPException(422,'订单不属于该笔译项目')
        values={key:node.get(key) for key in ('pricing_mode','currency','adjusted_total','adjusted_total_incl_tax','billing_month','explanation')}
        # 状态切换不把原有的一口价误当成另一计价模式的调整额。
        if 'pricing_mode' in changes and changes['pricing_mode']!=node['pricing_mode']:
            values.update(adjusted_total=None,adjusted_total_incl_tax=None,billing_tax_mode=None)
        values.update(changes)
        if has_children and requested_mode:
            values['order_pricing_mode']=requested_mode
        if values['pricing_mode']=='metric':
            if 'prices' not in changes:
                keys=set(TableRateDraft.model_fields)
                existing_prices=[] if node.get('price_aggregate') else node['prices']
                values['prices']=[{key:value for key,value in price.items() if key in keys} for price in existing_prices] or [
                    dict(language_pair=direction,metric='customer_auto',amount=None,
                         project_subtype=node['project_subtypes'][0] if len(node.get('project_subtypes') or [])==1 else None)
                    for direction in str(node['language_pair'] or '').split('；')[:1] if direction]
            if not values['prices']:
                if not requested_mode:raise HTTPException(422,'请先填写订单的翻译方向')
                values.update(prices=None,clear_finance=True)
        else:values['prices']=None
        return save(db,user,project_id,TablePriceWrite(version=payload.version,order_id=payload.order_id,
                    record_initial_finance=payload.record_initial_finance,**values,**review),allow_incomplete=True)

    audit.require_ready(db)
    client_id=project_statement_client_id(db,project_id)
    if client_id:db.query(Client).filter_by(id=client_id).with_for_update().populate_existing().first()
    project=db.query(TranslationProject).filter_by(id=project_id).filter(TranslationProject.annotation_migrated_at.is_(None)).with_for_update().populate_existing().first()
    if not project:raise HTTPException(404,'笔译项目不存在')
    db.query(TranslationSubOrder).filter_by(parent_project_id=project_id).order_by(TranslationSubOrder.id).with_for_update().populate_existing().all()
    project=crud.get_translation_project(db,project_id)
    if version(project)!=payload.version:raise HTTPException(409,'订单财务已变化，请刷新后重试')
    if 'billing_month' in changes and effective_billing_month(project):changes['billing_month']=effective_billing_month(project)
    owners,_,parents=hierarchy(project)
    owner=next((item for item in owners if item.id==payload.order_id),None)
    if owner is None:raise HTTPException(422,'订单不属于该笔译项目')
    if inherits_fixed_pricing(project, parents, str(owner.id)) and set(changes)-{'explanation','customer_explanation'}:
        raise HTTPException(422,'该订单继承上级固定收费，请在上级订单调整计价方式及金额')
    before=audit.capture(project)
    reset_parent_amounts(db,user,project,parents,order_key,payload.reset_parent_amounts)
    affected_tax_peers = []
    if 'billing_tax_mode' in changes:
        attach_monthly_payment_peers(db,[project])
        affected_tax_peers = save_settlement_tax(db,user,project,owner,changes.pop('billing_tax_mode'))
    if changes.pop('total_adjustment', None) is not None:
        write_total_adjustment(db,user,project,order_key,payload.total_adjustment,changes.get('currency'))
    elif 'currency' in changes and order_key in getattr(project,'order_total_adjustments',{}):
        save_order_total_adjustment(db,project,order_key,{},changes['currency'],user.id)
    if not changes:
        db.flush()
        audit.append(db, user, project, before)
        db.commit()
        return _read_saved_finance(db, project_id)
    if set(changes)<={'explanation','customer_explanation'}:
        finance_notes.apply(db,user,project,owner,internal=changes.get('explanation'),customer=changes.get('customer_explanation'))
        db.flush()
        audit.append(db, user, project, before)
        db.commit()
        return _read_saved_finance(db, project_id)
    if 'customer_explanation' in changes:finance_notes.apply(db,user,project,owner,customer=changes.pop('customer_explanation'))
    row=primary(owner)
    moment=business_now().replace(tzinfo=None)
    if 'prices' in changes:
        changes.pop('prices')
        if row and row.pricing_mode=='fixed':raise HTTPException(422,'固定收费不涉及单价')
        previous=rates.order_rates(db,owner,owner.language_pair or project.language_pair)
        record_order_rates(db,user,project,owner,hierarchy(project)[1][str(owner.id)],previous,[])
        change=sync_edited_prices(db,user,project,owner,previous,[])
        from translation_document_requirements import set_price_default_disabled
        set_price_default_disabled(db,project,str(owner.id),True,user.id)
        retained={key:getattr(row,key) if row is not None else None for key in ('currency','billing_month','remarks','total_excl_tax','total_incl_tax','amount_override')}
        charges = list(owner.customer_charge_items)
        ids = [charge.id for charge in charges]
        if ids and quantity_basis.ready(db):
            model = quantity_basis.TranslationChargeQuantityBasis
            for basis in db.query(model).filter(model.charge_id.in_(ids)):
                db.delete(basis)
        for meta in rates.metadata(db, ids).values():
            db.delete(meta)
        for old in charges:
            owner.customer_charge_items.remove(old)
            db.delete(old)
        row=TranslationSubOrderChargeItem(id=uuid4(),translation_project_id=project.id if owner is project else None,sub_order_id=None if owner is project else owner.id,sequence_no=1,item_name='财务信息',pricing_mode='metric',metric_type='words',unit_size=1,created_at=moment,**{**retained,'currency':retained['currency'] or 'CNY'})
        owner.customer_charge_items.append(row)
        rates.invalidate_metadata(db);quantity_basis.invalidate(db)
    if row is None:
        pending=[tree(project)['item']]
        effective=None
        while pending:
            candidate=pending.pop()
            if candidate['id']==str(owner.id):effective=candidate;break
            pending.extend(candidate['children'])
        if effective and effective['prices']:
            # 子订单备注等修改不能用空收费行遮蔽已经继承的单价。
            rate_keys=set(TableRateDraft.model_fields)
            values={key:effective.get(key) for key in ('currency','adjusted_total','adjusted_total_incl_tax','billing_month','explanation')}
            values.update(changes)
            values['prices']=[{key:value for key,value in price.items() if key in rate_keys} for price in effective['prices']]
            merged=TablePriceWrite(version=payload.version,order_id=payload.order_id,**values)
            save_prices(db,user,project,{str(item.id):item for item in owners},parents,str(owner.id),merged)
            db.flush();confirmations.recheck_after_fee_change(db,project.id,user.id);finish_settlement_tax(db,user,affected_tax_peers);audit.append(db,user,project,before);db.commit()
            return _read_saved_finance(db, project_id)
        row=TranslationSubOrderChargeItem(id=uuid4(),translation_project_id=project.id if owner is project else None,sub_order_id=None if owner is project else owner.id,sequence_no=1,item_name='财务信息',pricing_mode='metric',currency='CNY',metric_type='words',unit_size=1,created_at=moment)
        owner.customer_charge_items.append(row)
    if 'adjusted_total' in changes and changes['adjusted_total'] is not None and len({item.currency for item in owner.customer_charge_items})>1:
        raise HTTPException(422,'存在多个币种时请分别在下级订单调整金额')
    mapping={'adjusted_total':'total_excl_tax','adjusted_total_incl_tax':'total_incl_tax','explanation':'remarks','billing_month':'billing_month','currency':'currency'}
    for key,value in changes.items():
        targets=owner.customer_charge_items if key in {'billing_month','explanation'} else [row]
        for target in targets:setattr(target,mapping[key],value);target.updated_at=moment
        if key=='adjusted_total':row.amount_override=value
    row.updated_at=owner.updated_at=project.updated_at=moment
    db.flush();confirmations.recheck_after_fee_change(db,project.id,user.id);finish_settlement_tax(db,user,affected_tax_peers);audit.append(db,user,project,before);db.commit()
    result = _read_saved_finance(db, project_id)
    if 'prices' in payload.model_fields_set and change:result['price_change']=change
    return result


@router.patch('/project/{project_id}/table',dependencies=[Depends(require_permission('projects:write'))])
def update_table(project_id:UUID,payload:TablePatch,db:Session=Depends(get_db),user=Depends(get_current_user)):
    result = _run_with_lock_retry(db, lambda: save_table_cell(db, user, project_id, payload))
    return finance_order_response(db, result)

@router.get('/statement-customer-groups/{client_id}/progress',dependencies=[Depends(require_module_access('projects:read','projects:write'))])
def get_statement_progress(client_id:UUID,billing_month:str=Query(pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),
                           manager_ids:list[UUID]|None=Query(None,max_length=2000),only_mine:bool=False,client_manager:str|None=None,excluded_customers:str='',manager_basis:Literal['customer','project','either']='customer',
                           db:Session=Depends(get_db),user=Depends(get_current_user)):
    from customer_statement_progress import read
    return read(db,user,client_id,billing_month,manager_ids,only_mine,client_manager,manager_basis,excluded_customers=excluded_customers)


@router.put('/statement-customer-groups/{client_id}/progress',dependencies=[Depends(require_permission('projects:write'))])
def set_statement_progress(client_id:UUID,payload:ProgressWrite,db:Session=Depends(get_db),user=Depends(get_current_user)):
    from customer_statement_progress import write
    return write(db,user,client_id,payload)


@router.get('/project/{project_id}/invoice',dependencies=[Depends(require_any_permission('projects:read','finance:read','clients:read','clients:write'))])
def read_invoice(project_id:UUID,order_id:UUID|None=None,db:Session=Depends(get_db),user=Depends(get_current_user),special:bool=False):
    from translation_project_invoices import read
    from invoice_workflow import pending_invoice_requests
    return {**read(db,project_id,order_id,special=special),
            'can_notify_requester':bool(pending_invoice_requests(db,order_id if special and order_id else project_id,user,special=special))}


@router.get('/project/{project_id}/invoice-scope', dependencies=[Depends(require_any_permission(
    'projects:read','projects:write','finance:read','finance:write','clients:read','clients:write'
))])
def invoice_scope(project_id: UUID, db: Session = Depends(get_db)):
    from invoice_workflow import selected_incl_totals
    from translation_document_requirements import attach as attach_documents
    from translation_project_invoices import attach as attach_invoices
    from translation_price_rollup import price_details

    source = crud.get_translation_project(db, project_id)
    if source is None:
        raise HTTPException(404, '笔译项目不存在')
    attach_documents(db, [source])
    attach_monthly_payment_peers(db, [source])
    if payment_method(source) == 'special':
        return {'merged': False, 'items': []}
    peers = monthly_tax_projects(db, source) or [source]
    # Monthly membership is queried separately from the data required to build the finance tree.
    projects = crud.get_translation_projects(db, limit=None, field_filters={
        'finance_invoice_project_ids': {'value': {peer.id for peer in peers}},
    })
    attach_monthly_payment_peers(db, projects)
    load_finance_details(db, projects, tax_only=True)
    roots = [tree(project, summary_only=True, include_version=False)['item'] for project in projects]
    attach_invoices(db, {'items': roots})
    totals = {}
    items = []
    for node in sorted(roots, key=lambda item: item['order_no']):
        invoice_totals = selected_incl_totals(node) if node['invoice_required'] is True else {}
        for currency, amount in invoice_totals.items():
            totals[currency] = totals.get(currency, Decimal(0)) + amount
        items.append({
            'id': node['id'], 'order_no': node['order_no'], 'project_name': node['project_name'],
            'invoice_required': node['invoice_required'], 'invoice_status': node['invoice_status'],
            'billing_totals': node['billing_totals'], 'invoice_totals': invoice_totals,
            'price_details': price_details(node),
            'page_split': node.get('page_split'),
            'has_invoice_amount': bool(invoice_totals), 'has_children': bool(node['children']),
        })
    return {
        'merged': len(roots) > 1,
        'settlement_mode': payment_method(source),
        'client_short_name': source.client_short_name,
        'sub_client_short_name': getattr(source, 'sub_client_short_name', None),
        'items': items,
        'invoice_totals': totals,
    }


@router.put('/project/{project_id}/invoice',dependencies=[Depends(require_any_permission('projects:write','finance:write'))])
def save_invoice(project_id:UUID,payload:InvoiceWrite,order_id:UUID|None=None,db:Session=Depends(get_db),user=Depends(get_current_user),special:bool=False):
    from translation_project_invoices import save
    try:return save(db,project_id,payload,user.id,order_id,special=special)
    except Exception:
        db.rollback();raise


@router.put('/project/{project_id}/invoice/customer-sent', dependencies=[Depends(require_any_permission('projects:write','finance:write'))])
def update_invoice_customer_sent(project_id: UUID, payload: InvoiceCustomerSentWrite, db=Depends(get_db), user=Depends(get_current_user),
                                 order_id:UUID|None=None,special:bool=False):
    from translation_project_invoices import set_customer_sent
    return set_customer_sent(db, project_id, user, payload.sent,order_id=order_id,special=special)
