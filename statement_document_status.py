"""客户工作区内的有效账单唯一性；仅修改传入快照，不进行数据库操作。"""
from fastapi import HTTPException


def months(payload, board):
    values={task['month'] for task in payload.get('tasks',{}).values() if task.get('board_id')==board['id'] and not task.get('pending')}
    if not values or number(board):values.update(board.get('billing_months',[]))
    if board.get('period_month'):values.add(board['period_month'])
    if board.get('status_period_month'):values.add(board['status_period_month'])
    values.update(item['month'] for item in board.get('billing_periods',[]))
    return sorted(values)


def activate(payload, board):
    board['status']='active'
    board['activation_order']=max((item.get('activation_order',0) for item in payload['boards']),default=0)+1


def number(board):
    return board.get('period_number') or board.get('status_period_number')


def peers(payload, board):
    return [item for item in payload['boards'] if item['id']!=board['id'] and
            item.get('status','active')=='active' and
            item.get('sub_client_id')==board.get('sub_client_id') and
            (item.get('settlement_scope') or 'standard')==(board.get('settlement_scope') or 'standard') and
            set(months(payload,item)) & set(months(payload,board))]


def set_period(payload, board, value):
    if board.get('settlement_scope')=='special':raise HTTPException(422,'特殊结算单不区分账期')
    if isinstance(value,bool) or not isinstance(value,int) or value<1:
        raise HTTPException(422,'账期必须为大于零的整数')
    from statement_periods import periods,values as period_values
    if board.get('status','active')=='active' and any(period==value and month in months(payload,board) for item in peers(payload,board) for month,period in periods(payload,item)):
        raise HTTPException(422,f'同月份第 {value} 期已有有效对账单，请选择其他账期，或先将原对账单废除')
    billing_months=months(payload,board)
    if not billing_months:raise HTTPException(422,'请先确定对账单月份')
    board.update(period_number=value,period_month=billing_months[0] if len(billing_months)==1 else None,billing_months=billing_months)
    if not board.get('fields',{}).get('billing_label_custom'):board.get('fields',{}).pop('billing_label',None)
    board.pop('status_period_number',None)
    board.pop('status_period_month',None)
    if board.get('billing_periods'):
        board['billing_periods']=[dict(month=month,period_number=value) for month in billing_months]
        for task in payload.get('tasks',{}).values():
            if task.get('board_id')==board['id']:task['billing_periods']=period_values(payload,board)


def next_period(payload, template):
    if template.get('status')=='void':raise HTTPException(422,'请从有效对账单新增账期')
    # 未分期的原单保留全部项目，作为第一期；废除版本不占用账期。
    if not number(template):set_period(payload,template,1)
    from statement_periods import periods
    return max([number(template),*[period or 0 for item in [template,*peers(payload,template)] for _,period in periods(payload,item)]])+1


def normalize(payload):
    occupied=set();changes=[]
    ordered=sorted(enumerate(payload['boards']),key=lambda pair:(pair[1].get('activation_order',0),pair[0]),reverse=True)
    for _,board in ordered:
        status=board.get('status','active')
        if status not in ('active','void'):raise HTTPException(422,'请选择有效或废除状态')
        from statement_periods import periods
        keys={(board.get('sub_client_id'),board.get('settlement_scope') or 'standard',month,period) for month,period in periods(payload,board)}
        if board.get('settlement_scope')=='special' or board.get('first_period_selection'):keys=set()
        if status=='active' and keys & occupied:
            status='void'
            changes.append({'board_id':board['id'],'name':board.get('name',board['id']),'before':'active','after':'void','reason':'同月份同账期已有有效对账单'})
        board['status']=status
        if status=='active':occupied.update(keys)
    return changes
