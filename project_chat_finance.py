"""项目会话的价格摘要，只取业务金额，不复制付款凭证、备注或账户。"""
from decimal import Decimal

UNITS = {'characters_no_spaces':'字符（不计空格）', 'words':'字', 'foreign_words':'外文单词',
         'cjk_chars_korean_words':'中日字符及韩文单词', 'documents':'份', 'pages':'页'}


def money(values):
    return '；'.join(f'{code} {Decimal(str(value)):.2f}' for code, value in sorted(values.items())
                    if value is not None)


def unit_prices(node):
    payload = node.get('payload') or {}
    rates = list(node.get('prices') or node.get('price_lines') or payload.get('rates') or [])
    fees = node.get('additional_fee_lines')
    if fees is None and payload.get('additional_fees'):
        from additional_service_fees import payload_lines
        fees = payload_lines(payload)
    if payload.get('has_overtime'):
        from interpretation_customer_finance import overtime_lines
        rates.extend(dict(rate, label='加班费') for rate in overtime_lines(payload))
    for rate in [*rates, *(fees or [])]:
        prices = rate.get('tax_prices') or {}
        amounts = [(label, prices[key]) for label,key in [('不含税','unit_price_excl_tax'),('含税','unit_price_incl_tax')]
                   if prices.get(key) is not None]
        if not amounts and rate.get('amount') is not None:
            amounts = [('',rate['amount'])]
        unit = rate.get('unit') or rate.get('metric') or ''
        size = Decimal(str(rate.get('unit_size') or 1))
        suffix = '/' + ('' if size == 1 else format(size,'f')) + UNITS.get(unit,unit) if unit else ''
        title = rate.get('label') or rate.get('direction') or rate.get('language_pair') or ''
        for label, value in amounts:
            yield ' '.join(filter(None, [node.get('order_no'),title,label,rate.get('currency') or 'CNY',
                                         format(Decimal(str(value)).normalize(),'f')+suffix]))
    for child in node.get('children') or []:
        yield from unit_prices(child)


def summary(node, paid, quotation=None):
    prices = list(dict.fromkeys(unit_prices(node)))
    fields = [('计费单价','；'.join(prices))] if prices else []
    for label,key in [('不含税总价','totals_excl_tax'),('含税总价','totals_incl_tax')]:
        if amount := money(node.get(key) or {}):
            fields.append((label,amount))
    billed = money(node.get('billing_totals') or {})
    if billed and node.get('incomplete'):
        billed += '（部分金额待完善）'
    if billed:
        fields.append(('项目金额',billed))
    if paid:
        fields.append(('已付款金额',paid))
    if quotation and quotation.get('items'):
        from business_mail_service import _translation_quotation_lines
        lines = _translation_quotation_lines({'items':quotation['items']})
        fields.append(('报价信息','\n'.join(lines[2:])))
    return fields


def project_amounts(db, module, project):
    if module == 'interpretation':
        from interpretation_customer_finance import context
        node = context(db,'project',project.id)
    else:
        from business_finance import context
        node = context(db,module,project,amounts_only=True)
    received = money(node.get('received_totals') or {})
    quotation = node.get('quotation') or node['payload'].get('quotation')
    return summary(node,received,quotation)


def with_amounts(body, fields, *, prepend=False):
    existing = {line.partition('：')[0].strip() for line in body.splitlines() if '：' in line}
    extra = [f'{label}：{value}' for label,value in fields if label not in existing]
    if not extra:
        return body
    block = '\n'.join(extra)
    return block + '\n\n' + body if prepend else body + '\n\n' + block
