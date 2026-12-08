"""单据展示层母子订单控制；源收费行与计费合计保持独立。"""
from copy import deepcopy
from decimal import Decimal


def display_rows(rows,mode='children'):
    if mode=='all':return deepcopy(rows)
    if mode=='children':return [deepcopy(row) for row in rows if not row.get('ordinary_parent_reference')]
    groups={}
    for row in rows:groups.setdefault(row['root_id'],[]).append(row)
    result=[]
    for root,members in groups.items():
        orders={row.get('order_no') for row in members}
        if len(orders)<=1:
            result.extend(deepcopy(row) for row in members if not row.get('ordinary_parent_reference'))
            continue
        references=[row for row in members if row.get('ordinary_parent_reference')]
        parent=min(references or members,key=lambda row:len(row.get('order_no','')))
        currencies={}
        for row in members:
            if row.get('counted_in_total',True):currencies.setdefault(row['currency'],[]).append(row)
        for currency,details in currencies.items():
            item=deepcopy(parent)
            item.update(line_id=f'{root}:display:{currency}',currency=currency,quantity=None,unit_price=None,basis='订单汇总',counted_in_total=True,ordinary_parent_reference=False,
                        subtotal=None if any(row.get('subtotal') is None for row in details) else format(sum((Decimal(str(row['subtotal'])) for row in details),Decimal(0)),'f'))
            result.append(item)
    return result
