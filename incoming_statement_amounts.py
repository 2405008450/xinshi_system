"""进账核对的两套金额来源：有效单据终值和各计费根项目的现价。"""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP


_FIELDS = (
    'order_no', 'project_name', 'sub_client_id', 'currency', 'billing_totals',
    'totals_excl_tax', 'totals_incl_tax', 'calculated_totals_excl_tax',
    'calculated_totals_incl_tax', 'adjusted_totals', 'discounted_totals',
    'adjusted_total', 'adjusted_total_incl_tax',
)
_BASIS = (('excl_tax', 'excl', 'adjusted_total'), ('incl_tax', 'incl', 'adjusted_total_incl_tax'))


def _aggregate_base(item):
    """标注汇总母单的折前基数是同一计费主体的子单结算价及本级附加费用。"""
    from additional_service_fees import fee_rates
    from business_finance import totals

    root = item.get('billing_root_id') or item['id']
    members = [child for child in item['children'] if child.get('billing_root_id') == root]
    fees = fee_rates(item['payload'])
    if fees:
        members.append(dict(totals({'rates': fees}), amount_currencies={fee['currency'] for fee in fees}))
    result = {}
    for field in ('adjusted_totals', 'totals_incl_tax', 'totals_excl_tax'):
        result[field] = {}
        for code in item['amount_currencies']:
            values = [child[field].get(code) for child in members
                      if code in child[field] or code in child['amount_currencies']]
            if values and None not in values:
                result[field][code] = format(sum(Decimal(str(value)) for value in values), '.2f')
    return result


def _original_rate(row):
    """仅在能按数量和单价重算时才舍弃手工小计，固定金额仍然有效。"""
    prices = dict(row.get('tax_prices') or {})
    for kind, _, _ in _BASIS:
        if row.get('quantity') is not None and prices.get('unit_price_' + kind) is not None:
            prices.pop('total_' + kind, None)
    return dict(row, tax_prices=prices, group_adjustments=[], combined_adjustments=[])


def _business_prices(project, item, module):
    payload = item.get('payload') or {}
    adjustments = payload.get('settlement_adjustments') or []
    # 招聘的实际计费行已带入候选人薪资和人数，原始 rates 可能仅有倍数。
    rates = item.get('price_lines', payload.get('rates', []))
    setting = payload.get('settlement') or {}
    fixed = setting.get('pricing_mode') == 'fixed'
    line_adjusted = not fixed and (payload.get('adjusted_totals') or any(
        row.get('group_adjustments') or row.get('combined_adjustments') or
        any((row.get('tax_prices') or {}).get('total_' + kind) is not None for kind, _, _ in _BASIS)
        for row in rates))
    if not adjustments and not line_adjusted:
        return
    if module == 'annotation' and item.get('price_aggregate'):
        base = original = _aggregate_base(item)
    else:
        if module == 'interpretation':
            from interpretation_customer_finance import calculate
        else:
            from business_finance import totals as calculate
        raw = dict(payload, rates=rates, settlement_adjustments=[])
        base = original = calculate(raw)
        if line_adjusted:
            # 口译先按方向和组合调整，再对项目总额打折。两次折扣的计算基数不同。
            original = calculate(dict(raw, rates=[_original_rate(row) for row in rates], adjusted_totals=[]))
    for kind, _, _ in _BASIS:
        project['calculated_totals_' + kind] = original.get('totals_' + kind, {})
    if setting.get('tax_basis') == 'legacy':
        project['calculated_totals'] = original.get('adjusted_totals', {})
    if len(project['billing_totals']) != 1:
        return
    code, = project['billing_totals']
    project['currency'] = code
    for adjustment in adjustments:
        if adjustment['currency'] != code:
            continue
        for kind, prefix, manual in _BASIS:
            project[manual] = adjustment.get(prefix + '_amount')
            rate = adjustment.get(prefix + '_discount')
            value = base.get('totals_' + kind, {}).get(code)
            if value is not None and rate is not None:
                amount = Decimal(str(value)) * Decimal(str(rate)) / 100
                project.setdefault('discounted_totals', {})[kind] = str(
                    amount.quantize(Decimal('.01'), rounding=ROUND_HALF_UP))


def prepare_amounts(db, module, units):
    """复用本批台账已载入的单据及价格，不逐单查询，也不更改台账原值。"""
    boards = defaultdict(set)
    for unit in units:
        # 台账只返回有效单据。ledger_amounts 已应用单内修改，不重新累加展示行。
        board = unit.get('ledger_board_id') if unit.get('ledger_kind') == 'statement' else None
        unit['statement_totals'] = dict(unit['ledger_amounts']) if board and not unit.get('ledger_pending') else {}
        if board:
            for root in unit['ledger_root_ids']:
                boards[str(root)].add(board)

    for unit in units:
        members = {str(p['id']): p for p in unit.get('audit_projects') or []}
        items = {str(p['id']): p for p in unit.get('items') or []}
        unit['project_amounts'] = []
        for root in dict.fromkeys(map(str, unit['ledger_root_ids'])):
            member = members.get(root, {})
            item = items.get(root, member)
            # 同一母单拆入多张单时，只能用各单自己的终值。不能在任何一张上收整笔母单。
            if len(boards[root]) > 1 or item.get('billed_by_parent'):
                project = dict(id=root, order_no=item.get('order_no'), billing_totals={})
            else:
                project = {key: item.get(key, member.get(key)) for key in _FIELDS
                           if item.get(key, member.get(key)) is not None}
                project.update(id=root, billing_totals=dict(project.get('billing_totals') or {}))
                if module != 'translation':
                    _business_prices(project, item, module)
            unit['project_amounts'].append(project)
