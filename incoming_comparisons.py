"""进账比对只读明细。快照独立于列表字段，不含候选签名或入账参数。"""
from collections import defaultdict
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException

from incoming_receivable_hints import _compare_dates, compare_amount


def collect(db, row, cache, report, details, exact, nearest, payments):
    from icbc_matching import _owners, masked_clients
    from incoming_payments import client_root, unit_matches_client

    if 'clients' not in cache and None in cache:
        cache['clients'] = cache[None]
    owners = masked_clients(db,row,cache) or _owners(db,row,cache)
    directory = cache.get('clients', {})
    value = Decimal(report['amount'])
    code = report['currency']

    def describe(unit):
        names = [name for uid,name in owners.items() if unit_matches_client(directory,uid,unit)]
        item = {k:unit[k] for k in ('client','subClientId','subClientIds','clientName','module',
                'key','label','period','date','created','projectName','orderNo','full') if k in unit}
        item['names'] = names
        item['orders'] = list(dict.fromkeys(order for _,order,_,_ in
                              (unit.get('_pricing') or {}).get('items',[]) if order))
        return item

    def candidate(unit, basis, number):
        dates = _compare_dates(row,[unit],[])
        eligible = None if not dates or dates['missing_unit'] else bool(dates['eligible'])
        return dict(describe(unit),basis=basis,reference=format(number,'.2f'),
                    remaining=unit['remaining'],gap=format(abs(number-value),'.2f'),eligible=eligible,
                    net_exact=Decimal(unit['remaining'])==value)

    matches = [candidate(unit,basis,value) for unit,basis in exact]
    details['exact'] = matches
    details['near'] = [candidate(*entry) for entry in nearest]
    details['payments'] = []
    for payment in payments:
        dates = _compare_dates(row,[],[payment])
        status = next((k for k in ('same_day','in_range','within_five','overdue','outside_range','missing')
                       if dates and dates[k]),'unknown')
        fields = {k:payment.get(k) for k in ('payment_id','start_date','end_date','amount','stage_label','method')}
        details['payments'].append(dict(describe(payment['unit']),date_status=status,**fields))
    if owners and ('comparison_clients',) not in cache:
        index = defaultdict(list)
        for unit in cache['units']:
            index[str(unit.get('client'))].append(unit)
        cache[('comparison_clients',)] = index
    projects = []
    for root in dict.fromkeys(str(client_root(directory,uid)) for uid in owners):
        for unit in cache[('comparison_clients',)].get(root,()):
            item = describe(unit)
            if item['names']:
                item['balances'] = unit.get('balances') or [dict(currency=unit.get('currency',code),
                    amount=unit.get('amount'),remaining=unit.get('remaining'),received=unit.get('received'))]
                projects.append(item)
    details.update(projects=projects, names=owners, currency=code)
    report.update(payer_count=len(owners), net_count=sum(m['net_exact'] for m in matches),
                  combined=sum(bool(m['names']) for m in matches),
                  combined_date=sum(bool(m['names'] and m['eligible']) for m in matches)
                  if report.get('dates') else None)


def save_snapshot(receipt,row,details):
    # 同图同一行仅保存最新一次明细。历史行仍以各自的统计为准。
    ref = str(uuid4())
    row['comparison_ref'] = ref
    snapshots = dict(receipt.results.get('_comparison_details',{}))
    snapshots[f"{row['image']}:{row['line']}"] = dict(ref=ref,details=details)
    receipt.results = {**receipt.results,'_comparison_details':snapshots}


def read_details(db,user,receipt,row,*,assigned=False):
    from incoming_payments import client_directory, unit_matches_client
    snapshot = receipt.results.get('_comparison_details',{}).get(f"{row['image']}:{row['line']}")
    saved = bool(snapshot and snapshot['ref']==row.get('comparison_ref'))
    if saved:
        details = snapshot['details']
        report = row['amount_comparison']
    else:
        details = {}
        report = compare_amount(db,user,row,{},details=details)
        if not report:
            raise HTTPException(422,'该流水缺少可比对的金额或币种')
    if assigned:
        client = (row.get('delivery') or {}).get('client')
        directory = client_directory(db)
        # 保留通知中的统计，逐项明细只展示此次分派的客户。
        details = {**details,'names':{k:v for k,v in details['names'].items() if str(k)==str(client)}}
        for group in ('exact','near','payments','projects'):
            details[group] = [dict(item,names=[n for n in item['names'] if n in details['names'].values()])
                              for item in details[group] if client and unit_matches_client(directory,client,item)]
    return dict(saved=saved,restricted=assigned,report=report,**details)
