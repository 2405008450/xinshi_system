"""付款户名绑定随有效关联保存，撤销时仅在核对历史留档。"""
from receipt_payer import clean, client_key


def source(row):
    binding = row.get('payer_binding')
    target = row.get('target') or {}
    if (binding and not row.get('archived_override') and not row.get('excluded') and not row.get('reason')
            and target.get('key') == binding['unit'] and str(target.get('client')) == binding['root']
            and binding['account'] == row.get('account') and clean(row.get('payer')) == binding['alias']
            and clean(row.get('counterparty')) == binding['number']):
        return binding


def index(rows):
    result = {}
    for row in rows:
        if binding := source(row):
            result.setdefault((binding['account'],binding['alias']), []).append(binding)
    return result


def lookup(row, bindings):
    alias = clean(row.get('payer'))
    number = clean(row.get('counterparty'))
    group = bindings.get((row.get('account'),alias), [])
    if not group:
        return None, ''
    if len({b['client'] for b in group}) != 1:
        return None, '支付户名绑定多个客户，请人工核实'
    compatible = [b for b in group if not number or not b['number'] or b['number']==number]
    if not compatible or (number and any(b['number'] for b in group) and
                          not any(b['number']==number for b in group)):
        return None, '对方账号与已绑定支付户名不一致，请人工核实'
    return compatible[-1], ''


def customer(unit):
    children = {str(i) for i in unit.get('subClientIds') or [unit.get('subClientId')] if i}
    return next(iter(children)) if len(children)==1 else str(unit.get('client'))


def preview(row, unit, directory, rows):
    alias = clean(row.get('payer'))
    uid = customer(unit)
    name = directory.full_names.get(uid)
    if not name or not any(c.isalnum() for c in alias):
        return {}
    if client_key(alias) in (client_key(name), client_key(directory.english_names.get(uid))):
        return {}
    prior, warning = lookup(row,index(rows))
    if (prior and prior['client']!=uid) or any(str(i)!=uid for i in directory.get(client_key(alias),[])):
        warning = '付款户名已对应其他客户，保留原归属，请人工核实'
    return dict(alias=alias, name=name, client=uid, warning=warning)


def attach(db, receipt, row, previous):
    from incoming_payments import client_directory
    unit = row['target']
    info = preview(row,unit,client_directory(db),previous)
    if not info or info['warning']:
        return info.get('warning','')
    row['payer_binding'] = dict(**info, root=str(unit['client']), account=receipt.account,
        number=clean(row.get('counterparty')), receipt=str(receipt.id), image=row['image'],
        line=row['line'], transaction_no=row.get('transaction_no'), amount=row.get('amount'),
        currency=row.get('currency') or 'CNY', at=row.get('at'), unit=unit['key'],
        project=unit.get('label'), order=unit.get('orderNo'), payment=(row.get('registered_link') or {}).get('payment_id'),
        actor=row['reviewer'], actor_id=row['reviewer_id'], confirmed_at=row['reviewed_at'], note=row['match_note'])
    return ''
