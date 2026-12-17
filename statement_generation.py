"""按项目首账期筛选生成一份新单据，原有效单据整体废除并留存快照。"""
from copy import deepcopy
from uuid import UUID
from fastapi import HTTPException
from annotation_progress_time import business_now


def generate(db,user,client,row,before,payload,data,statements,mode,excluded=0):
    import customer_statement_workspace as work
    target=work.board_by_id(payload,data.board_id) if data.board_id else None
    if data.append_to_board and (not target or target.get('status')=='void'):raise HTTPException(422,'请选择有效的目标对账单')
    if data.append_to_board and (target.get('settlement_scope') or 'standard')!=(data.settlement_scope or 'standard'):
        raise HTTPException(422,'目标对账单不属于当前结算范围')
    if data.append_to_board and target.get('payment_registration',{}).get('confirmation',{}).get('is_paid'):
        raise HTTPException(409,'目标对账单已登记付款，请先核对付款记录再添加项目')
    grouped={}
    for month,statement in zip(sorted(set(data.project_months or data.months)),statements):
        for line in statement['rows']:
            first=line.get('first_billing_period') or {'month':month,'number':line.get('settlement_period_number')}
            source_period=data.project_period_number if data.project_months is not None else data.period_number
            if source_period and first.get('number')!=source_period:continue
            entry=grouped.setdefault(line['task_id'],{'month':first['month'],'rows':[]})
            entry['rows'].append(deepcopy(line))
    if not grouped:raise HTTPException(422,'所选首账单月份／账期没有可生成的项目')
    selected_roots={line['root_id'] for item in grouped.values() for line in item['rows']}
    period_changes=[]
    if data.project_months is not None and (data.assign_output_period or data.period_number is not None or data.unassigned_period or set(data.months)!=set(data.project_months)):
        from models import TranslationProject
        from project_billing_periods import translation_view,adjust_from_statement
        from statement_billing_adjustment import prepare
        projects=[db.query(TranslationProject).filter_by(id=UUID(uid)).with_for_update().one() for uid in sorted(selected_roots)]
        plan=prepare([(project.id,project.order_no,translation_view(project)) for project in projects],data.months,data.period_number,data.billing_adjustment_plan,clear_number=data.unassigned_period)
        # Only apply after validation of superseded payment records below.
    else:plan=[]
    superseded={task['board_id'] for task in payload['tasks'].values()
                if task.get('board_id') and any(line['root_id'] in selected_roots for line in task['rows'])}
    if data.append_to_board:superseded.discard(target['id'])
    for old in payload['boards']:
        if old['id'] in superseded and old.get('status')!='void':
            if old.get('payment_registration',{}).get('confirmation',{}).get('is_paid'):
                raise HTTPException(409,'原对账单已登记付款，请先核对付款记录后重新生成')
            old['status']='void'
    if plan:
        by_id={str(project.id):project for project in projects}
        for change in plan:
            target_period=change['after'];project=by_id[change['project_id']]
            period_changes.append(adjust_from_statement(db,'translation',project,user,target_period['month'],target_period['number'],second_only=True))
        # Expire transient projection: use freshly assigned values in generated lines.
        for item in grouped.values():
            for line in item['rows']:
                change=next((entry for entry in plan if entry['project_id']==line['root_id']),None)
                if change:line['second_billing_period']=deepcopy(change['after'])
            if len(data.months)==1:item['month']=data.months[0]
    fields=work.imported_fields(statements[0])
    months=sorted(set(data.months))
    from statement_presentation import month_label
    label=month_label({'months':months})
    fields.update(billing_label=label,client_name_mode=data.client_name_mode,sub_client_display=data.sub_client_display,
        client_short_name=client.client_short_name or '',hidden_columns=data.hidden_columns,
        amount_decimals=data.amount_decimals,unit_price_decimals=data.unit_price_decimals,
        subtotal_decimals=data.subtotal_decimals if data.subtotal_decimals is not None else data.amount_decimals,
        total_decimals=data.total_decimals if data.total_decimals is not None else data.amount_decimals)
    while not data.append_to_board and len(payload['boards'])>=12:
        removable=next((item for item in payload['boards'] if item.get('status')=='void'),None)
        if removable is None:raise HTTPException(422,'有效对账单数量已达上限，请先整理账单')
        payload['boards'].remove(removable)
        payload['tasks']={key:task for key,task in payload['tasks'].items() if task.get('board_id')!=removable['id']}
    board=target if data.append_to_board else work.new_board(payload,fields,'、'.join(months)+' 对账单')
    if data.append_to_board:
        months=sorted(set(months)|set(board.get('billing_months',[])))
        board.pop('active_history_id',None)
    board.update(billing_months=months,first_period_selection=True,generated_at=work.business_now().isoformat(),
                 tax_included=statements[0]['tax_included'],settlement_scope=data.settlement_scope or 'standard')
    if data.period_number:board.update(period_number=data.period_number,period_month=months[0] if len(months)==1 else None)
    if data.sub_client_id:
        board['sub_client_id']=str(data.sub_client_id)
        first=next(iter(grouped.values()))['rows'][0]
        board.update(sub_client_name=first.get('sub_client_name'),sub_client_code=first.get('sub_client_code'))
    generated={};existing=0
    for task_id,item in grouped.items():
        if data.append_to_board and task_id in payload['tasks'] and payload['tasks'][task_id].get('board_id')==board['id']:
            existing+=1;generated[task_id]=payload['tasks'][task_id];continue
        existing+=int(task_id in payload['tasks'])
        for line in item['rows']:
            root_id=line['root_id']
            if root_id not in payload['roots']:
                payload['roots'][root_id]=work.outline(work.source.finance.read(db,UUID(root_id))['item'])
        task=dict(id=task_id,board_id=board['id'],month=item['month'],rows=item['rows'],
                  original=deepcopy(dict(board_id=board['id'],month=item['month'],rows=item['rows'])))
        payload['tasks'][task_id]=task;generated[task_id]=task
    if data.settlement_scope=='special':
        from special_settlement_amounts import reconcile
        reconcile(before,payload,data.difference_reason)
    changes=work.mark_generated_statement_required(db,user,generated)
    saved=work.save(db,user,client.id,row,before,payload,'按首账期生成对账单',
        dict(months=months,superseded_boards=sorted(superseded),statement_requirements=changes,project_billing_period_changes=period_changes),
        generation=(data,mode,generated))
    return {**work.serialize(saved,mode,user=user,db=db,settlement_scope=data.settlement_scope),
        'imported':len(generated)-existing,'existing':existing,'excluded':excluded,
        'accepted_pending_count':0,'generation_saved':True,'generated_board_ids':[board['id']]}
