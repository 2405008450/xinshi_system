"""笔译主表一次只读请求内批量复用的付款数据。"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from functools import wraps
from inspect import signature

from fastapi import HTTPException
from sqlalchemy import case, func


@dataclass
class PagePayments:
    projects: dict = field(default_factory=dict)
    tax_groups: dict = field(default_factory=dict)
    document_defaults: dict = field(default_factory=dict)
    confirmations: dict = field(default_factory=dict)
    amounts: dict = field(default_factory=dict)
    stages: dict = field(default_factory=dict)
    nodes: dict = field(default_factory=dict)
    reference_totals: dict = field(default_factory=dict)
    incoming_ids: set = field(default_factory=set)
    incoming_keys: set = field(default_factory=set)
    incoming_entries: dict = field(default_factory=dict)
    incoming_rows: list = field(default_factory=list)
    receipts_ready: bool | None = None

    def load_confirmations(self, db, ids):
        from translation_payment_confirmation import TranslationPaymentConfirmation as Confirmation, ready
        missing = list(set(ids).difference(self.confirmations))
        if not missing:
            return
        self.confirmations.update(dict.fromkeys(missing))
        if ready(db):
            for offset in range(0, len(missing), 1000):
                rows = db.query(Confirmation).filter(Confirmation.project_id.in_(missing[offset:offset+1000]))
                self.confirmations.update((row.project_id, row) for row in rows)

    def load_payments(self, db, ids):
        """按母单一次算出实付合计和付款阶段，尾款、进度款登记的 0 也保留。"""
        from models import FinanceRecord, FinancePayment
        missing = list(set(ids).difference(self.stages))
        if not missing:
            return
        self.load_confirmations(db, missing)
        # 沿用 payment_status_condition 对历史付款选项和已登记实付的判断。
        for uid in missing:
            row = self.confirmations[uid]
            option = ((row.payment_option or '') if row else '').replace(' ', '')
            self.stages[uid] = (
                'unpaid' if not row or not row.is_paid else
                'full' if option == 'full' or '"type":"full"' in option else 'deposit'
            )
        actual = FinancePayment.actual_amount
        stage = FinancePayment.stage_type
        priority = func.max(case(
            ((stage == 'final') & actual.is_not(None), 3),
            ((stage == 'mid') & actual.is_not(None), 2),
            (actual > 0, 1), else_=0))
        for offset in range(0, len(missing), 1000):
            query = db.query(FinanceRecord.project_id, func.sum(actual), priority).join(
                FinancePayment, FinancePayment.finance_id == FinanceRecord.id
            ).filter(FinanceRecord.project_id.in_(missing[offset:offset+1000])).group_by(FinanceRecord.project_id)
            for uid, amount, rank in query:
                self.amounts[str(uid)] = amount
                if rank and self.stages[uid] != 'full':
                    self.stages[uid] = ('unpaid', 'deposit', 'mid', 'full')[rank]

    def reference(self, db, uid, key, confirmation):
        """只复核选定的金额。复用同组母子单，不打开价格窗口或加载无关付款凭证。"""
        from translation_customer_finance import monthly_tax_projects, payment_summary, tree, load_finance_details
        from translation_document_requirements import payment_method, GROUPED_SETTLEMENT_MODES
        from translation_payment_confirmation import matched_order_total
        project = self.projects[uid]
        kind, _, currency = key.partition(':')
        grouped = payment_method(project) in GROUPED_SETTLEMENT_MODES
        if kind == 'statement':
            if not grouped:
                return None
            summary = payment_summary(db, project, 'statement')
            return None if summary['pending'] else summary['billing_totals'].get(currency)
        peers = monthly_tax_projects(db, project) if kind in ('monthly', 'orders') else [project]
        if kind == 'monthly' and len(peers) < 2:
            return None
        pending = [p for p in peers if p.id not in self.nodes]
        if pending:
            load_finance_details(db, pending, tax_only=True, include_price_defaults=False)
            for peer in pending:
                self.nodes[peer.id] = tree(peer, summary_only=True, include_version=False, amounts_only=True)['item']
        nodes = [self.nodes[peer.id] for peer in peers]
        if kind == 'monthly':
            if any(node['incomplete'] or not node['billing_totals'] for node in nodes):
                return None
            totals = [Decimal(node['billing_totals'][currency]) for node in nodes if currency in node['billing_totals']]
            return sum(totals) if totals else None
        if kind == 'orders':
            selected = confirmation.get('matched_order_ids')
            if not selected or confirmation.get('full_payment_currency') != currency:
                return None
            if len(nodes) == 1 and not nodes[0].get('page_split_own'):
                nodes = nodes[0]['children']
            try:
                return matched_order_total(nodes, selected, currency)['amount']
            except HTTPException:
                return None
        fields = {'billing':'billing_totals', 'incl':'totals_incl_tax',
                  'excl':'totals_excl_tax', 'adjusted':'adjusted_totals'}
        return self.nodes[uid].get(fields.get(kind, ''), {}).get(currency)


def translation_page_payments(endpoint):
    parameters = signature(endpoint)

    @wraps(endpoint)
    def wrapped(*args, **kwargs):
        params = parameters.bind(*args, **kwargs).arguments
        db = params.get('db')
        if (db is None or params.get('load_stage') not in ('details', 'subtotals', 'process')
                or any(params.get(name) for name in ('ledger_view', 'ledger_audit', 'include_invoice_status'))
                or 'translation_page_payments' in db.info):
            return endpoint(*args, **kwargs)
        # 页面局部索引不可污染同一会话后续的进账核对、付款登记和台账查询。
        db.info['translation_page_payments'] = PagePayments()
        try:
            return endpoint(*args, **kwargs)
        finally:
            db.info.pop('translation_page_payments', None)
            db.info.pop('incoming_index', None)
            db.info.pop('icbc_review_index', None)
    return wrapped


@contextmanager
def invoice_page_scope(db):
    # 限于本次发票列表；后续开票、查账及付款写入仍重新校验。
    if 'translation_page_payments' in db.info:
        yield
        return
    db.info['translation_page_payments'] = PagePayments()
    db.info['invoice_list_read'] = True
    try:
        yield
    finally:
        db.info.pop('translation_page_payments', None)
        db.info.pop('translation_monthly_tax_preloaded', None)
        db.info.pop('invoice_list_read', None)
