"""对账单与项目的多账期关联，保存在现有工作区 JSON 中。"""
from copy import deepcopy


def periods(payload, board):
    stored=board.get('billing_periods')
    if stored:
        return sorted({(item['month'],item.get('period_number')) for item in stored},key=lambda item:(item[0],item[1] or 0))
    months=set(board.get('billing_months') or board.get('months') or [])
    months.update(task['month'] for task in payload.get('tasks',{}).values() if task.get('board_id')==board.get('id') and not task.get('pending'))
    month=board.get('period_month') or board.get('status_period_month')
    if month:months.add(month)
    number=board.get('period_number') or board.get('status_period_number')
    return [(month,number) for month in sorted(months)]


def values(payload, board):
    return [dict(month=month,period_number=number) for month,number in periods(payload,board)]


def label(items):
    return '、'.join(f"{item['month']} · 第 {item['period_number']} 期" if item.get('period_number') else f"{item['month']} · 未分账期" for item in items)


def merge(payload, boards, target):
    combined=sorted({item for board in boards for item in periods(payload,board)},key=lambda item:(item[0],item[1] or 0))
    target['billing_periods']=[dict(month=month,period_number=number) for month,number in combined]
    target['periods_merged']=True
    target['billing_months']=sorted({month for month,_ in combined})
    fields=target.get('fields') or target.get('statement')
    if fields is not None and not fields.get('billing_label_custom'):
        from statement_presentation import month_label
        fields['billing_label']=month_label({'months':target['billing_months']})
    for task in payload.get('tasks',{}).values():
        if task.get('board_id')==target['id']:
            # 项目首／第二账期归属独立于合并单覆盖范围，不以整单并集覆盖。
            task['periods_merged']=True
    return deepcopy(target['billing_periods'])
