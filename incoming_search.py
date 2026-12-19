"""人工核对的结算单元检索。只读查账台账，搜索结果本身不登记付款。"""
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re
from unicodedata import normalize
from uuid import UUID

import incoming_payments as incoming
from search_matching import search_terms


_MONEY = re.compile(r'(?:\+?¥?|¥\+)(-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?)')


def _compact(value):
    return ''.join(normalize('NFKC', str(value)).lower().split())


def _money_term(term):
    """输入的千分符和多余的尾零不影响金额包含匹配，订单号仍按原文字面匹配。"""
    match = _MONEY.fullmatch(term)
    if not match:
        return None
    value = match[1].replace(',', '')
    if '.' in value:
        whole, fraction = value.split('.')
        value = whole + '.' + fraction[:2] + fraction[2:].rstrip('0')
    return value


def _names(db, model, ids):
    if not ids:
        return {}
    query = db.query(model.id, model.client_name, model.client_short_name, model.english_name).filter(
        model.id.in_([UUID(uid) for uid in ids]))
    return {str(uid): (full or '', short or '', english or '') for uid, full, short, english in query}


def _special_summaries(db, documents):
    """按客户分批读原始快照。沿用特殊结算窗口计算费用汇总、实际结算和差额。"""
    if not documents:
        return {}
    from customer_statement_workspace import StatementWorkspace
    from interpretation_customer_finance import InterpretationCustomerFinance
    from special_settlement_amounts import summary
    result = {}
    for translation, model in ((True, StatementWorkspace), (False, InterpretationCustomerFinance)):
        ids = {UUID(uid) for is_translation, uid, _ in documents if is_translation == translation}
        if not ids:
            continue
        fields = ([model.payload['boards'], model.payload['tasks']] if translation
                  else [model.payload['_oral_workspace']])
        for uid, *data in db.query(model.client_id, *fields).filter(model.client_id.in_(ids)):
            workspace = dict(boards=data[0], tasks=data[1] or {}) if translation else data[0] or {}
            for board in workspace.get('boards') or []:
                key = (translation, str(uid), board['id'])
                if key in documents:
                    result[key] = summary(workspace, board, documents[key])
    return result


def _amounts(target, unit, plans):
    # 只读明确的金额字段。不能递归检索 payload 中的单价、数量或折扣点数。
    entries = {}

    def add(label, value, code='CNY'):
        if value is None or value == '' or not code:
            return
        value = format(Decimal(str(value)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP), '.2f')
        entries[(label, value, code)] = dict(label=label, value=value, currency=code)

    for balance in target['balances']:
        code = balance['currency']
        due, received = balance['amount'], balance['received']
        add('实际结算金额' if target['special'] and target.get('board') else '应收金额', due, code)
        add('实收金额', received, code)
        add('未收金额', balance['remaining'], code)
        if due is not None:
            add('收款差额', Decimal(received) - Decimal(due), code)
    for ref in target.get('references', []):
        add(ref['label'], ref['amount'], target['balances'][0]['currency'])
    if unit.get('ledger_kind') == 'statement':
        for code, value in (unit.get('ledger_amounts') or {}).items():
            add('对账单金额', value, code)
    for key, label in [('amounts', '返点金额'), ('paid_amounts', '返点已支付金额'),
                       ('remaining_amounts', '返点未支付金额')]:
        for code, value in ((unit.get('ledger_rebate') or {}).get(key) or {}).items():
            add(label, value, code)

    members = unit.get('items') or unit.get('audit_projects') or [unit]
    sums = defaultdict(Decimal)
    for member in members:
        prefix = (member.get('order_no') or '') + ' ' if len(members)>1 else ''
        for key, label in [('billing_totals', '项目计费金额'), ('totals_excl_tax', '不含税总价'),
                           ('totals_incl_tax', '含税总价'), ('calculated_totals_excl_tax', '不含税原价'),
                           ('calculated_totals_incl_tax', '含税原价'), ('adjusted_totals', '调整后金额')]:
            for code, value in (member.get(key) or {}).items():
                add(prefix + label, value, code)
                if value is not None and len(members)>1:
                    sums[label, code] += Decimal(str(value))
        for kind, label, field in [('excl_tax', '不含税', 'adjusted_total'),
                                   ('incl_tax', '含税', 'adjusted_total_incl_tax')]:
            add(prefix+label+'折后金额', (member.get('discounted_totals') or {}).get(kind), member.get('currency'))
            add(prefix+label+'手工调整后金额', member.get(field), member.get('currency'))
        payload = member.get('payload') or {}
        adjustments = payload.get('settlement_adjustments') or []
        if adjustments:
            if target['module'] == 'interpretation':
                from interpretation_customer_finance import calculate
            else:
                from business_finance import totals as calculate
            raw = calculate({**payload, 'rates': member.get('price_lines') or payload.get('rates') or [],
                             'settlement_adjustments': []})
            for adjustment in adjustments:
                code = adjustment['currency']
                for kind, label, key in [('excl','不含税','totals_excl_tax'), ('incl','含税','totals_incl_tax'),
                                         ('legacy','','totals')]:
                    original = raw.get(key, {}).get(code)
                    add(prefix+label+'原价', original, code)
                    add(prefix+label+'手工调整后金额', adjustment.get(kind+'_amount'), code)
                    discount = adjustment.get(kind+'_discount')
                    if original is not None and discount is not None:
                        add(prefix+label+'折后金额', Decimal(original)*Decimal(str(discount))/100, code)
        for fee in member.get('additional_fee_lines') or []:
            add(prefix+fee['label'], fee.get('total'), fee.get('currency','CNY'))
    if not unit.get('ledger_pending'):
        for (label, code), value in sums.items():
            if not unit.get('special_document') or label!='项目计费金额':
                add('费用汇总' if label=='项目计费金额' else label, value, code)
    for order in unit.get('ledger_orders') or []:
        for code, value in (order.get('amounts') or {}).items():
            add((order.get('order_no') or '')+' 项目计费金额', value, code)
    for line in ((unit.get('special_document') or {}).get('statement') or {}).get('rows') or []:
        add((line.get('order_no') or '')+' 小计', line.get('subtotal'), line.get('currency'))
    for fee in unit.get('additional_fee_lines') or []:
        add(fee['label'], fee.get('total'), fee.get('currency','CNY'))
    for mid, plan in incoming.numbered_plans(plans):
        stage, code = plan.get('stage_type'), plan.get('currency') or 'CNY'
        name = '尾款（前期款已撤销）' if plan.get('plan_stage') == 'final' else (
            f'第{mid}次进度款' if stage=='mid' else incoming.STAGES.get(stage, '付款'))
        add(name+' · 预定付款金额', plan.get('planned_amount'), code)
        add(name+' · 实际付款金额', plan.get('actual_amount'), code)
    return list(entries.values())


def search_units(db, user, keyword, *, currency='CNY', at=None, amount=None):
    """多关键词可跨项目、客户和金额命中。按交易付款币种、金额和日期排序，不隐藏已付款项。"""
    from models import Client, SubClient
    # 先合并金额标点旁的空格，其他空白仍作多关键词分隔。
    query = normalize('NFKC', str(keyword or ''))
    query = re.sub(r'(?<=\d)\s*([.,])\s*(?=\d)', r'\1', query)
    terms = search_terms(query)
    if not terms:
        return []
    numbers = {term: _money_term(term) for term in terms}
    metadata, documents = {}, {}
    child_ids = set()

    def capture(target, unit, plans, projects):
        module = target['module']
        fields = [target['label'], target['period'], unit.get('number'), unit.get('statement_number'),
                  unit.get('ledger_label'), unit.get('summary')]
        children, links = set(), []
        for root in target['roots']:
            order = projects[root]
            name = order.project_name or getattr(order, 'position_title', None) or ''
            links.append(dict(id=root, module=module, label=order.order_no, name=name))
            fields.extend([order.order_no, name, order.customer_order_no, getattr(order, 'position_title', None)])
            if order.sub_client_id:
                children.add(str(order.sub_client_id))
        child_ids.update(children)
        for detail in ('ledger_notes', 'ledger_orders', 'audit_projects'):
            for row in unit.get(detail) or []:
                fields.extend([row.get('order_no'), row.get('project_name'), row.get('sub_client_short_name'),
                               row.get('sub_client_name')])
        special = None
        if target['special'] and unit.get('special_document'):
            special = (module == 'translation', target['client'], target['board'])
            doc = unit['special_document']
            documents[special] = doc['statement']
            fields.extend([doc.get('name'), doc['statement'].get('statement_number')])
            for line in doc['statement'].get('rows', []):
                fields.extend([line.get('order_no'), line.get('project_name')])
        metadata[target['key']] = (links, fields, children, special, _amounts(target, unit, plans))

    units = incoming.candidates(db, user, summary=True, details=True, on_unit=capture)
    clients = _names(db, Client, {u['client'] for u in units})
    subs = _names(db, SubClient, child_ids)
    special_sums = _special_summaries(db, documents)
    day = date.fromisoformat(at[:10]) if at else None
    payment = Decimal(str(amount)) if amount else None
    matches = []
    for unit in units:
        links, fields, children, special, values = metadata[unit['key']]
        full, short, english = clients.get(unit['client'], (unit.get('clientName') or '', '', ''))
        fields.extend((full, short, english))
        for child in children:
            fields.extend(subs.get(child, ()))
        for key,label in [('original','费用汇总'), ('difference','结算差额')]:
            for code,value in special_sums.get(special, {}).get(key, {}).items():
                values.append(dict(label=label, value=value, currency=code))
        # 原档内的空白不影响搜索。栏位之间保留分隔，避免客户末字和下一字段首字误拼。
        text = ' '.join(_compact(v) for v in fields if v)
        needed = {term for term in terms if term not in text}
        hits, others = [], []
        for row in values:
            detail = _compact(row['label']) + ' ' + _compact(row['currency'] + row['value'])
            matched = [t for t,n in numbers.items() if (n and n in row['value']) or t in detail]
            needed.difference_update(matched)
            (hits if matched else others).append(row)
        if needed:
            continue
        balance = next((b for b in unit['balances'] if b['currency']==currency), None)
        gap = abs(payment - Decimal(balance['remaining'])) if (
            payment is not None and balance and balance['remaining'] is not None) else None
        days = abs((day-date.fromisoformat(unit['date'])).days) if day else 0
        rank = (not bool(balance), unit['full'], gap is None, gap or 0, days, unit['key'])
        matches.append((rank, dict(unit, clientName=full, clientShortName=short, projects=links,
                                   matchedAmounts=hits+others)))
    return [unit for _, unit in sorted(matches, key=lambda match: match[0])]
