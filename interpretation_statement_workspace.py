"""口译独立单据快照，复用既有口译客户财务 JSON 存储及审计，不修改项目收费。"""
from copy import deepcopy
from decimal import Decimal
from uuid import UUID,uuid4
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query,Response
from pydantic import BaseModel,Field
from sqlalchemy import func
from database import get_db
from routers.auth import get_current_user
from annotation_progress_time import business_now
from models import Client,SubClient
from interpretation_models import InterpretationProject
import interpretation_customer_finance as finance
import interpretation_statements as statements

from business_finance_source import MODULE,select_module
import business_finance_source as sources
router=APIRouter(prefix='/statement-workspace',tags=['财务对账单工作区'],dependencies=[Depends(select_module)])
Mode=Literal['individual','monthly','sub_client','special']
MONTH=r'^\d{4}-(0[1-9]|1[0-2])$'


import dispatch_settlement as cycles


def dispatch(db, project):
    return cycles.cycle(db, project) if MODULE.get()=='recruitment' else None


def context(db,target,mode=None,lock=False):
    project=sources.owner(db,target)
    if MODULE.get()=='annotation':
        from business_finance_hierarchy import billing_root
        project=billing_root(db,project)
    client=project.client or (project.sub_client.parent_client if project.sub_client else None)
    if not client:raise HTTPException(422,'请先关联客户，再制作对账单')
    row=sources.record(db,project.id)
    mode=mode or sources.context(db,project,row)['settlement_mode']
    if mode=='sub_client' and not project.sub_client_id:raise HTTPException(422,'请先选择已关联子客户的项目')
    if lock:db.query(Client).filter_by(id=client.id).with_for_update().one()
    storage=finance.record(db,'client',client.id)
    payload=deepcopy(storage.payload if storage else {})
    ws=deepcopy(payload.get('_oral_workspace') or {'revision':0,'boards':[],'pending':[],'history':[]})
    group=f'{MODULE.get()}:{mode}:{project.sub_client_id if mode=="sub_client" else project.id if mode=="individual" else client.id}'
    if cycle:=dispatch(db,project):
        if mode!='individual':raise HTTPException(422,'全职外派请按付款周期对账')
        if unit:=cycles.current(cycle):group=unit['key']
    return project,client,storage,payload,ws,group,mode


def rendered(board):
    value=deepcopy(board['statement']);totals={};pending=[];missing=set()
    value['collection_company_choices']=board.get('mode')=='special'
    for row in value['rows']:
        if not row.get('counted_in_total',True):continue
        if row.get('subtotal') is None:pending.append(row['order_no']+'：金额待补');missing.add(row['currency'])
        else:totals[row['currency']]=totals.get(row['currency'],Decimal(0))+Decimal(str(row['subtotal']))
    value.update(totals={key:format(amount,'.2f') for key,amount in totals.items() if key not in missing},pending=pending,months=board['months'],month=value.get('billing_label') or '、'.join(board['months'])+(f' · 第{board["period_number"]}期' if board.get('period_number') else ''),statement_number=board['number'])
    value.update(billing_periods=board.get('billing_periods',[]),periods_merged=board.get('periods_merged',False))
    if board.get('periods_merged'):
        from statement_periods import label
        value['month']=label(board['billing_periods'])+'（合并账期）'
        for row in value['rows']:row['periods_merged']=True
    if value.get('module') in ('annotation','recruitment','development'):value['tax_included']={row.get('unit_label') for row in value['rows'] if row.get('unit_label')}=={'含税'}
    from business_statement_presentation import display_rows
    original=deepcopy(value['rows'])
    value['rows']=display_rows(original,board.get('order_display','all'))
    value['order_display']=board.get('order_display','all')
    return {**deepcopy(board),'document_rows':original,'statement':value}


def result(client,ws,group,mode,candidates=None):
    from customer_statements import private_statement_settings_available
    times={}
    history=sorted([item for item in ws['history'] if item['group']==group],key=lambda item:item['revision'])
    for index,item in enumerate(history):
        before={board['id'] for board in item.get('before',[])}
        after=history[index+1].get('before',[]) if index+1<len(history) else [board for board in ws['boards'] if board['group']==group]
        for board in after:
            if board['id'] not in before:times.setdefault(board['id'],item['created_at'])
    def present(board):
        output=rendered({**board,'generated_at':board.get('generated_at') or times.get(board['id'])})
        if mode=='special':
            from special_settlement_amounts import summary
            output['fee_summary']=summary(ws,board,output['statement'])
        if output['statement'].get('client_name') in (client.client_name,client.client_short_name):output['statement'].setdefault('client_short_name',client.client_short_name)
        return output
    output=dict(client_id=str(client.id),client_name=client.client_short_name or client.client_name,revision=ws['revision'],mode=mode,group=group,private_settings_editable=private_statement_settings_available(),
                documents=[present(board) for board in ws['boards'] if board['group']==group],
                pending=[item for item in ws['pending'] if item['group']==group],
                history=[item for item in ws['history'] if item['group']==group],candidates=candidates or [])
    from statement_materials import redact_business
    return redact_business(output)


def candidates(db,project,client,mode,months):
    from contextlib import nullcontext
    from project_billing_periods import payload_view
    Model=sources.model()
    if MODULE.get()=='interpretation':query=db.query(Model)
    else:
        from project_customer_finance import project_query
        query=project_query(db,MODULE.get())
    query=query.outerjoin(SubClient,Model.sub_client_id==SubClient.id).filter(func.coalesce(Model.client_id,SubClient.parent_client_id)==client.id)
    cycle=dispatch(db,project)
    if cycle:
        ids=[UUID(item['id']) for item in (cycles.current(cycle) or {}).get('items',[])]
        query=query.filter(Model.id.in_(ids))
        months=None
    elif mode=='individual':query=query.filter(Model.id==project.id)
    if mode=='sub_client':query=query.filter(Model.sub_client_id==project.sub_client_id)
    projects=query.order_by(Model.order_no).all()
    if MODULE.get()=='annotation':
        from business_finance_hierarchy import preload
        loaded=preload(db,projects)
    else:
        if MODULE.get()=='interpretation':saved=finance.finance_records(db,projects,True)[0]
        else:
            from business_finance import records
            saved=records(db,MODULE.get(),projects)
        loaded=nullcontext(saved)
    rows=[]
    with loaded as saved:
        for item in projects:
            row=saved.get(item.id)
            # Effective settings are already batched. Skip unrelated periods before recursive finance calculations.
            if row and (finance.settlement_mode(row.payload)!=mode or months and payload_view(item.order_no,row.payload)['first']['month'] not in months):continue
            value=sources.context(db,item,row)
            if value.get('billed_by_parent'):continue
            if finance.settlement_mode(value['payload'])!=mode or months and payload_view(item.order_no,value['payload'])['first']['month'] not in months:continue
            rows.append(value)
    from client_primary_managers import attach_finance_manager_roles
    attach_finance_manager_roles(db,rows)
    if cycle:rows.sort(key=lambda row:row['billing_month'])
    return rows


def store(db,user,client,storage,payload,ws,group,action,before,*,material_board_ids=None,commit=True):
    before_payload=deepcopy(payload)
    for item in ws['boards']:
        if item['group']==group:item['statement']['collection_company_choices']=item.get('mode')=='special'
    if action in ('generate','add_projects','new_board','merge'):
        from statement_materials import business_boards
        prior={item['id']:item for item in before['boards']}
        selected={item['id'] for item in ws['boards'] if item['group']==group and item['status']=='active' and (item['id'] not in prior or item!=prior[item['id']] or item['id'] in (material_board_ids or set()))}
        material_changes=business_boards(db,ws,selected)
    else:material_changes=[]
    ws['revision']+=1
    ws['history'].insert(0,dict(id=str(uuid4()),revision=ws['revision'],group=group,action=action,actor_name=user.full_name or user.username,created_at=business_now().isoformat(),before=[deepcopy(board) for board in before['boards'] if board['group']==group],before_pending=[deepcopy(item) for item in before['pending'] if item['group']==group],company_materials=material_changes))
    ws['history']=ws['history'][:50]
    payload['_oral_workspace']=ws
    if storage:
        storage.payload=payload;storage.revision+=1
    else:
        storage=finance.InterpretationCustomerFinance(client_id=client.id,revision=1,payload=payload);db.add(storage);db.flush()
    db.add(finance.InterpretationCustomerFinanceHistory(finance_id=storage.id,revision=storage.revision,actor_id=user.id,actor_name=user.full_name or user.username,before=before_payload,after=deepcopy(payload)))
    if commit:db.commit()


def validate(ws,group,mode):
    boards=[board for board in ws['boards'] if board['group']==group and board['status']=='active']
    occupied=set();projects=set()
    for board in boards:
        from statement_periods import periods
        slots=set(periods({},board))
        if occupied&slots and not board.get('first_period_selection'):raise HTTPException(409,'同月份、同账期只能有一份有效对账单，请先废除冲突账单')
        occupied|=slots
        roots={uid for line in board['statement']['rows'] for uid in ([line['root_id'],line.get('source_project_id',line['root_id'])] if MODULE.get()=='annotation' else [line['root_id']])}
        if projects&roots:raise HTTPException(409,'项目不能同时在两份有效对账单中，请先废除原对账单')
        projects|=roots
    namespace=group.split(':',1)[0]+':'
    other_projects={uid for board in ws['boards'] if board['group'].startswith(namespace) and board['group']!=group and board['status']=='active' for line in board['statement']['rows'] for uid in ([line['root_id'],line.get('source_project_id',line['root_id'])] if MODULE.get()=='annotation' else [line['root_id']])}
    if projects&other_projects:raise HTTPException(409,'项目已在其他有效对账单中，请先废除原账单')


class Write(BaseModel):
    difference_reason:str=Field(default='',max_length=1000)
    assign_output_period:bool=False
    unassigned_period:bool=False
    project_months:list[str]|None=Field(default=None,min_length=1,max_length=36)
    project_period_number:int|None=Field(default=None,ge=1)
    billing_adjustment_plan:str|None=None
    generation_source:Literal['direct','preview']='direct'
    revision:int=Field(ge=0)
    mode:Mode
    action:Literal['difference_reason','set_order_display','split_board','move_board','edit_document','set_special_invoice','select_collection_account','generate','new_board','set_status','set_period','merge','remove_projects','restore_project','add_projects','move_projects','schedule','cancel_pending','edit_row','edit_header','restore_version','reorder']
    months:list[str]=Field(default_factory=list,max_length=36)
    period_number:int|None=Field(default=None,ge=1,le=999)
    project_ids:list[UUID]=Field(default_factory=list,max_length=500)
    board_id:str|None=None
    data:dict=Field(default_factory=dict)


@router.get('/project/{target}')
def read(target:UUID,mode:Mode|None=None,months:list[str]|None=Query(None),db=Depends(get_db),user=Depends(get_current_user),manager_ids:list[UUID]|None=Query(None),only_mine:bool=False,client_manager:str|None=None,excluded_customers:str='',manager_basis:Literal['customer','project','either']='customer'):
    finance.permission(db,user,'project')
    project,client,_,_,ws,group,mode=context(db,target,mode)
    items=candidates(db,project,client,mode,months)
    if excluded_customers or only_mine or isinstance(manager_ids,list) and manager_ids or isinstance(client_manager,str) and client_manager:
        from client_primary_managers import financial_query
        Model=sources.model()
        allowed={str(uid) for uid, in financial_query(db,db.query(Model.id),Model,user,manager_ids if isinstance(manager_ids,list) else None,only_mine,client_manager,manager_basis=manager_basis,excluded_customers=excluded_customers).all()}
        items=[item for item in items if item['id'] in allowed]
        ws=deepcopy(ws);ws['boards']=[board for board in ws['boards'] if any(row['root_id'] in allowed for row in board['statement']['rows'])]
    return dict(result(client,ws,group,mode,items), dispatch_cycle=dispatch(db,project))


@router.get('/special-invoice-documents')
def special_invoice_documents(client_id:UUID|None=None,months:list[str]|None=Query(None),manager_ids:list[UUID]|None=Query(None),only_mine:bool=False,client_manager:str|None=None,excluded_customers:str='',manager_basis:Literal['customer','project','either']='customer',db=Depends(get_db),user=Depends(get_current_user)):
    finance.permission(db,user,'project')
    from business_special_statements import documents
    items=documents(db,user,client_id=client_id,months=months,manager_ids=manager_ids,only_mine=only_mine,client_manager=client_manager,manager_basis=manager_basis,excluded_customers=excluded_customers)
    return dict(items=items,total=len(items))


@router.get('/project/{target}/special-invoice-originals/{board_id}')
def special_invoice_originals(target:UUID,board_id:str,db=Depends(get_db),user=Depends(get_current_user)):
    finance.permission(db,user,'project')
    *_,ws,group,_=context(db,target,'special')
    board=next((item for item in ws['boards'] if item['id']==board_id and item['group']==group),None)
    if not board:raise HTTPException(404,'特殊结算单不存在')
    items=deepcopy(board.get('original_invoices',[]))
    for uid in dict.fromkeys(row['root_id'] for row in board['statement']['rows']):
        entity=sources.owner(db,UUID(uid));row=sources.record(db,entity.id);invoice=(row.payload if row else {}).get('invoice',{})
        if invoice.get('proofs'):items.append(dict(order_no=entity.order_no,kind='原项目发票',status=invoice.get('invoice_status','unissued'),proofs=invoice['proofs']))
    return dict(items=items)


@router.get('/project/{target}/preview')
def preview(target:UUID,mode:Mode|None=None,months:list[str]=Query(...),project_ids:list[UUID]|None=Query(None),db=Depends(get_db),user=Depends(get_current_user)):
    """生成前只读预览，不创建单据、不修改版本与项目财务。"""
    finance.permission(db,user,'project')
    import re
    if not months or any(not re.fullmatch(MONTH,month) for month in months):raise HTTPException(422,'请选择有效账单月份')
    project,client,_,_,_,_,mode=context(db,target,mode)
    available=candidates(db,project,client,mode,months)
    selected={str(uid) for uid in project_ids} if project_ids else {item['id'] for item in available}
    if not selected or not selected<={item['id'] for item in available}:raise HTTPException(422,'当前范围没有可预览的项目')
    if cycle:=dispatch(db,project):
        selected={item['id'] for item in available}
        months=[item['billing_month'] for item in available]
    statement=sources.template(db,project.id,months[0]);statement['rows']=[]
    for item in available:
        if item['id'] not in selected:continue
        entity=db.get(sources.model(),UUID(item['id']));row=sources.record(db,entity.id)
        statement['rows'].extend(sources.lines(entity,row.payload if row else {},item['payload'].get('settlement',{}).get('tax_basis','legacy')))
    return rendered(dict(statement=statement,months=months,number='',name='对账单预览'))


@router.post('/project/{target}')
def write(target:UUID,data:Write,db=Depends(get_db),user=Depends(get_current_user)):
    finance.permission(db,user,'project',True)
    import re
    if any(not re.fullmatch(MONTH,month) for month in data.months+(data.project_months or [])):raise HTTPException(422,'账单月份无效')
    project,client,storage,payload,ws,group,mode=context(db,target,data.mode,True)
    if data.revision!=ws['revision']:raise HTTPException(409,'对账单已变化，请重新加载')
    before=deepcopy(ws);board=next((item for item in ws['boards'] if item['id']==data.board_id and item['group']==group),None)
    action=data.action;details=data.data
    cycle=dispatch(db,project)
    if cycle and action in ('merge','split_board','new_board','move_projects','remove_projects','schedule','add_projects'):
        raise HTTPException(422,'全职外派按完整结算单元对账，请先作废原单再重新生成')
    if cycle and action=='generate':
        unit=cycles.current(cycle)
        if not unit:raise HTTPException(422,'母订单不参与对账，请先生成子订单')
        if data.project_ids and {str(uid) for uid in data.project_ids}!={i['id'] for i in unit['items']}:
            raise HTTPException(409,'请刷新后选择完整结算单元')
        data.months=[i['month'] for i in unit['items']]
        data.project_months=None
        data.period_number=None
    if action in ('generate','add_projects'):
        months=data.months or ([sources.billing_month(project,sources.record(db,target).payload)] if sources.record(db,target) else [])
        if not months:raise HTTPException(422,'请选择月份')
        available=candidates(db,project,client,mode,data.project_months or months)
        source_period=data.project_period_number if data.project_months is not None else data.period_number
        if source_period:
            available=[item for item in available if (item.get('first_billing_period') or {}).get('number')==source_period]
        selected={str(uid) for uid in data.project_ids} or {item['id'] for item in available}
        waiting=[item for item in ws['pending'] if item['group']==group and item['project_id'] in selected]
        selected.update(item['project_id'] for item in waiting)
        selected_sources={item['id']:item for item in available}
        for item in waiting:
            entity=db.get(sources.model(),UUID(item['project_id']));record=sources.record(db,entity.id)
            if entity:selected_sources[str(entity.id)]=sources.context(db,entity,record)
        if not selected<=selected_sources.keys():raise HTTPException(422,'请选择当前客户、月份和结算模式范围内的项目')
        if not selected:raise HTTPException(422,'当前范围没有项目')
        if action=='add_projects' and (not board or board['status']!='active'):raise HTTPException(422,'请选择有效目标单据')
        plan=[]
        if data.project_months is not None and (data.assign_output_period or data.period_number is not None or data.unassigned_period or set(months)!=set(data.project_months)):
            from statement_billing_adjustment import prepare
            plan=prepare([(uid,selected_sources[uid]['order_no'],{'first':selected_sources[uid]['first_billing_period'],'second':selected_sources[uid].get('second_billing_period')}) for uid in sorted(selected)],months,data.period_number,data.billing_adjustment_plan,clear_number=data.unassigned_period)
        if action in ('generate','add_projects'):
            for old in ws['boards']:
                if old['group'].startswith(MODULE.get()+':') and old['status']=='active' and old is not board and selected & {line.get('source_project_id') or line['root_id'] for line in old['statement']['rows']}:
                    if old.get('payment_registration',{}).get('confirmation',{}).get('is_paid'):raise HTTPException(409,'原对账单已登记付款，请直接编辑原单；如需重新生成，请先核对并清除原单付款，修改历史仍保留')
                    old['status']='void'
        if plan:
            from project_billing_periods import adjust_from_statement
            details['project_billing_period_changes']=deepcopy(plan)
            for change in plan:
                entity=db.query(sources.model()).filter_by(id=UUID(change['project_id'])).with_for_update().one()
                target_period=change['after']
                adjust_from_statement(db,MODULE.get(),entity,user,target_period['month'],target_period['number'],second_only=True)
                selected_sources[change['project_id']]['second_billing_period']=deepcopy(target_period)
        if action=='generate':
            template=sources.template(db,project.id,months[0])
            template['rows']=[]
            board=dict(id=str(uuid4()),generated_at=business_now().isoformat(),number=f'IB-{business_now():%y%m%d}-{ws["revision"]+1:03d}',name='、'.join(months)+' 对账单',first_period_selection=True,generation_source=data.generation_source,months=months,period_number=None if mode=='special' else data.period_number,status='active',group=group,mode=mode,statement=template,removed_projects=[])
            if cycle:board['dispatch_months']=cycle['months']
            ws['boards'].append(board)
        existing={line['root_id'] for line in board['statement']['rows']}
        for uid in (sorted(selected,key=lambda k:selected_sources[k]['billing_month']) if cycle else sorted(selected)):
            if uid in existing:continue
            entity=db.get(sources.model(),UUID(uid));record=sources.record(db,entity.id)
            lines=sources.lines(entity,record.payload if record else {},selected_sources[uid]['payload'].get('settlement',{}).get('tax_basis','legacy'))
            for line in lines:
                if mode=='special':
                    line['source_billing']={k:str(v) for k,v in (selected_sources[uid].get('billing_totals') or {}).items()}
                line.update(first_billing_period=selected_sources[uid].get('first_billing_period'),second_billing_period=selected_sources[uid].get('second_billing_period'))
            board['statement']['rows'].extend(lines)
        board['months']=sorted(set(board['months'])|set(months))
        ws['pending']=[item for item in ws['pending'] if item not in waiting]
    elif action=='merge':
        ids=set(details.get('board_ids',[]));items=[item for item in ws['boards'] if item['id'] in ids and item['group']==group and item['status']=='active']
        if len(items)<2 or len(items)!=len(ids):raise HTTPException(422,'请选择至少两份有效账单')
        if any(item.get('payment_registration',{}).get('confirmation',{}).get('is_paid') for item in items):raise HTTPException(409,'所选对账单已登记付款，请先核对并清除原单付款后再合并；原记录仍保留在历史中')
        board=deepcopy(items[0]);board.update(id=str(uuid4()),generated_at=business_now().isoformat(),number=f'IB-{business_now():%y%m%d}-{ws["revision"]+1:03d}',months=sorted({month for item in items for month in item['months']}),name='合并月份对账单',removed_projects=[])
        board['original_invoices']=[deepcopy(original) for item in items for original in [*item.get('original_invoices',[]),*([dict(order_no=item['number'],kind='合并前对账单发票',status=item['invoice'].get('status','unissued'),proofs=item['invoice'].get('proofs',''))] if item.get('invoice',{}).get('proofs') else [])]]
        board.pop('invoice',None)
        board['statement']['rows']=[deepcopy(line) for item in items for line in item['statement']['rows']]
        from statement_periods import merge as merge_periods
        merge_periods({},items,board)
        for item in items:item['status']='void'
        ws['boards'].append(board)
    elif action=='reorder':
        ids=details.get('board_ids',[]);current=[item for item in ws['boards'] if item['group']==group]
        if set(ids)!={item['id'] for item in current}:raise HTTPException(409,'对账单排序范围已变化')
        mapping={item['id']:item for item in current};ws['boards']=[item for item in ws['boards'] if item['group']!=group]+[mapping[uid] for uid in ids]
    elif action=='restore_version':
        entry=next((item for item in ws['history'] if item['id']==details.get('history_id') and item['group']==group),None)
        if not entry:raise HTTPException(404,'历史版本不存在')
        ws['boards']=[item for item in ws['boards'] if item['group']!=group]+deepcopy(entry['before'])
        if 'before_pending' in entry:ws['pending']=[item for item in ws['pending'] if item['group']!=group]+deepcopy(entry['before_pending'])
    else:
        if not board:raise HTTPException(404,'对账单不存在')
        if board['status']!='active' and action!='set_status':raise HTTPException(409,'请先恢复为有效对账单，再编辑')
        if action=='difference_reason':
            if mode!='special':raise HTTPException(422,'请选择特殊结算单')
        elif action=='set_status':
            if details.get('status') not in ('active','void'):raise HTTPException(422,'状态无效')
            board['status']=details['status']
        elif action=='set_period':
            if mode=='special':raise HTTPException(422,'特殊结算不区分期数')
            board['period_number']=data.period_number
            if board.get('billing_periods'):board['billing_periods']=[dict(month=month,period_number=data.period_number) for month in board['months']]
        elif action=='set_order_display':
            if details.get('value') not in ('parents','all','children'):raise HTTPException(422,'请选择有效的订单显示方式')
            board['order_display']=details['value']
        elif action=='move_board':
            coordinates={}
            for key in ('x','y'):
                value=details.get(key)
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not 0<=value<=20000:raise HTTPException(422,'画布位置无效')
                coordinates[key]=round(value,2)
            board['position']=coordinates
        elif action=='split_board':
            ids={str(uid) for uid in data.project_ids}
            lines=[line for line in board['statement']['rows'] if line['root_id'] in ids]
            if not lines or not details.get('name','').strip() or len(details['name'])>200:raise HTTPException(422,'请选择项目并填写新对账单名称')
            if board.get('payment_registration',{}).get('confirmation',{}).get('is_paid'):raise HTTPException(409,'本单已登记付款，请先核对并清除付款后再分拆；原记录保留在历史中')
            new=deepcopy(board)
            new.update(id=str(uuid4()),name=details['name'].strip(),generated_at=business_now().isoformat(),number=f'IB-{business_now():%y%m%d}-{ws["revision"]+1:03d}',removed_projects=[])
            for key in ('invoice','original_invoices','payment_registration','position'):new.pop(key,None)
            new['statement']['rows']=deepcopy(lines)
            board['statement']['rows']=[line for line in board['statement']['rows'] if line['root_id'] not in ids]
            ws['boards'].append(new)
        elif action=='new_board':
            period=None
            if mode!='special':
                peers=[item for item in ws['boards'] if item['group']==group and item['status']=='active' and set(item['months'])&set(board['months'])]
                for item in peers:
                    if not item.get('period_number'):item['period_number']=1
                period=max([item.get('period_number') or 1 for item in peers],default=1)+1
            new=deepcopy(board);new.update(id=str(uuid4()),generated_at=business_now().isoformat(),number=f'IB-{business_now():%y%m%d}-{ws["revision"]+1:03d}',period_number=period,removed_projects=[]);new.pop('position',None);new.pop('invoice',None);new.pop('original_invoices',None);new.pop('payment_registration',None);new.pop('billing_periods',None);new.pop('periods_merged',None);new['statement']['rows']=[];ws['boards'].append(new)
        elif action in ('remove_projects','schedule','move_projects'):
            ids={str(uid) for uid in data.project_ids};lines=[line for line in board['statement']['rows'] if line['root_id'] in ids]
            if not lines:raise HTTPException(422,'请选择单内项目')
            ids={line['root_id'] for line in lines}
            if action=='remove_projects':board['removed_projects'].append(dict(id=str(uuid4()),rows=deepcopy(lines),actor_name=user.full_name or user.username,created_at=business_now().isoformat()))
            elif action=='move_projects':
                target_board=next((item for item in ws['boards'] if item['id']==details.get('target_board_id') and item['group']==group and item['status']=='active'),None)
                if not target_board:raise HTTPException(422,'目标对账单无效')
                if {line['root_id'] for line in target_board['statement']['rows']}&ids:raise HTTPException(409,'目标单内已存在所选项目')
                target_board['statement']['rows'].extend(deepcopy(lines))
            else:
                if len(data.months)!=1:raise HTTPException(422,'请选择一个待入账月份')
                ws['pending'].extend(dict(id=str(uuid4()),project_id=uid,month=data.months[0],period_number=data.period_number,group=group,source_board_id=board['id'],rows=[deepcopy(line) for line in lines if line['root_id']==uid]) for uid in ids)
                from project_billing_periods import adjust_from_statement
                for uid in ids:
                    entity=db.get(sources.model(),UUID(uid))
                    adjust_from_statement(db,MODULE.get(),entity,user,data.months[0],data.period_number)
            board['statement']['rows']=[line for line in board['statement']['rows'] if line['root_id'] not in ids]
        elif action=='cancel_pending':
            waiting=[item for item in ws['pending'] if item['id']==details.get('pending_id') and item['source_board_id']==board['id']]
            for item in waiting:board['statement']['rows'].extend(item['rows']);ws['pending'].remove(item)
        elif action=='restore_project':
            entry=next((item for item in board['removed_projects'] if item['id']==details.get('removed_id')),None)
            if not entry:raise HTTPException(404,'移除记录不存在')
            if {line['root_id'] for line in entry['rows']}&{line['root_id'] for line in board['statement']['rows']}:raise HTTPException(409,'本单已有该项目，不能重复恢复')
            board['statement']['rows'].extend(deepcopy(entry['rows']));board['removed_projects'].remove(entry)
        elif action=='edit_row':
            line=next((line for line in board['statement']['rows'] if line['line_id']==details.get('row_id')),None)
            if line is None:raise HTTPException(404,'项目行不存在')
            from statement_row_presentation import validate_date_change
            validate_date_change(line,details.get('fields',{}),MODULE.get())
            for key,value in details.get('fields',{}).items():
                if key not in ('received_date','received_date_reason','project_name','remarks','subtotal'):raise HTTPException(422,'不能修改该字段')
                if key=='subtotal':
                    if value is None:line[key]=None;continue
                    try:value=format(Decimal(str(value)).quantize(Decimal('.01')),'.2f')
                    except Exception:raise HTTPException(422,'金额无效')
                    if not Decimal(value).is_finite():raise HTTPException(422,'金额无效')
                elif not isinstance(value,str) or len(value)>5000:raise HTTPException(422,'文字内容无效')
                line[key]=value
            if mode!='special' and 'remarks' in details.get('fields',{}):
                source_id=UUID(line.get('source_project_id') or line['root_id'])
                entity=sources.owner(db,source_id)
                current=sources.record(db,source_id)
                updated=deepcopy(current.payload if current else {})
                updated.setdefault('settlement',{})['customer_explanation']=line['remarks']
                db.info['financial_document_sync']=True
                try:
                    if MODULE.get()=='interpretation':
                        from customer_finance_sync import store_oral
                        store_oral(db,user,'project',source_id,updated,current)
                    else:
                        from business_finance import append
                        append(db,MODULE.get(),entity,updated,user)
                finally:db.info.pop('financial_document_sync',None)
                for peer in ws['boards']:
                    if peer['status']!='active' or peer.get('mode')=='special' or not peer['group'].startswith(MODULE.get()+':'):continue
                    for member in peer['statement']['rows']:
                        if (member.get('source_project_id') or member['root_id'])==str(source_id):member['remarks']=line['remarks']
        elif action=='edit_document':
            if board['status']!='active':raise HTTPException(422,'请选择有效对账单')
            from business_special_statements import edit_document
            edit_document(db,board,details)
        elif action=='set_special_invoice':
            from business_special_statements import save_invoice
            save_invoice(db,board,details,user)
        elif action=='select_collection_account':
            from statement_collection_accounts import snapshot
            if board['status']!='active':raise HTTPException(422,'请选择有效对账单')
            choice=details.get('choice')
            board['statement'].update(collection_account_choice=choice,personal_collection_account=snapshot(db,choice,allow_company=mode=='special'))
        elif action=='edit_header':
            subject_key=details.get('subject_key')
            from statement_subjects import subject_key as resolve_subject
            if subject_key:
                subject_key=resolve_subject(subject_key)
                if not subject_key:raise HTTPException(422,'请选择有效的公司主体')
            elif details.get('company')!=board['statement'].get('company'):
                subject_key=resolve_subject(details.get('company'))
            if subject_key:
                from finance_subject_sync import materials, synchronize
                from customer_statements import require_private_statement_settings
                require_private_statement_settings()
                values=materials(db,subject_key)
                if mode=='special':board['statement'].update(values)
                else:
                    from finance_subject_sync import scope
                    _,sub_id=scope(db,MODULE.get(),project,sources.record(db,target).payload if sources.record(db,target) else {})
                    synchronize(db,user,client.id,subject_key,sub_id,oral_workspace=ws,oral_group=group)
                    board['statement'].update(values)
                    # 主体同步可能更新同一客户 JSON 的默认设置，合并后再保存当前工作区。
                    storage=finance.record(db,'client',client.id)
                    payload=deepcopy(storage.payload if storage else {})
            for key,value in details.items():
                if key=='billing_label' and value!=board['statement'].get(key):board['statement']['billing_label_custom']=bool(value)
                if key=='subject_key':continue
                if key not in ('company','title','issue_date','bank_name','account_name','account_number','workload_display','billing_label'):raise HTTPException(422,'抬头字段无效')
                if key=='workload_display':
                    from statement_row_presentation import WORKLOAD_MODES
                    if not isinstance(value,str) or value not in WORKLOAD_MODES:raise HTTPException(422,'工作量显示方式无效')
                if not isinstance(value,str) or len(value)>500:raise HTTPException(422,'抬头内容过长')
                if subject_key and key in ('company','bank_name','account_name','account_number'):continue
                if mode!='special' and key=='company' and value!=board['statement'].get('company'):
                    raise HTTPException(422,'请通过对账单主体选项调整公司抬头')
                if key in ('bank_name','account_name','account_number'):board['statement'].setdefault('settings',{})[key]=value
                else:board['statement'][key]=value
    if len(ws['boards'])>100:raise HTTPException(422,'当前客户已达100份单据，请先核对历史记录')
    if action=='restore_version' and mode!='special':
        # 恢复项目明细不应撤销其他财务窗口已同步的主体设置。
        from finance_subject_sync import materials
        month=(data.months or [sources.billing_month(project,sources.record(db,target).payload if sources.record(db,target) else {})])[0]
        current_subject=sources.template(db,target,month).get('subject_key')
        if current_subject:
            values=materials(db,current_subject)
            for item in ws['boards']:
                if item['group']==group and item['status']=='active':item['statement'].update(deepcopy(values))
    validate(ws,group,mode)
    if mode=='special':
        from special_settlement_amounts import reconcile
        reconcile(before,ws,data.difference_reason,group,data.board_id if action=='difference_reason' else None)
    store(db,user,client,storage,payload,ws,group,action,before,material_board_ids={board['id']} if action in ('generate','add_projects') and board else None)
    response=dict(result(client,ws,group,mode),dispatch_cycle=dispatch(db,project))
    if action=='generate':response['generated_board_ids']=[board['id']]
    return response


@router.get('/project/{target}/export-batch')
def export_batch(target:UUID,board_ids:list[str]=Query(...,min_length=1,max_length=100),format:Literal['excel','pdf']='pdf',revision:int|None=None,db=Depends(get_db),user=Depends(get_current_user),hidden_columns:str|None=None,client_name_mode:Literal['full','short','hidden']='full',sub_client_display:Literal['hidden','header','column']='header',amount_decimals:int=Query(2,ge=0,le=6),unit_price_decimals:int=Query(4,ge=0,le=6),subtotal_decimals:int=Query(2,ge=0,le=6),total_decimals:int=Query(2,ge=0,le=6),mode:Mode|None=None):
    finance.permission(db,user,'project')
    *_,ws,group,_=context(db,target,mode)
    if revision is not None and revision!=ws['revision']:raise HTTPException(409,'对账单已变化，请重新加载')
    selected=set(board_ids)
    boards=[item for item in ws['boards'] if item['group']==group and item['id'] in selected and item['status']=='active']
    if len(boards)!=len(selected) or not boards:raise HTTPException(422,'请选择当前结算范围内的有效对账单')
    from statement_presentation import display
    from statement_materials import redact_business
    from statement_columns import hidden_columns as parse_columns
    papers=[]
    for board in boards:
        paper=display(redact_business(rendered(board)['statement']),client_name_mode,sub_client_display)
        paper.update(hidden_columns=parse_columns(hidden_columns),amount_decimals=amount_decimals if isinstance(amount_decimals,int) else 2,unit_price_decimals=unit_price_decimals if isinstance(unit_price_decimals,int) else 4,subtotal_decimals=subtotal_decimals if isinstance(subtotal_decimals,int) else 2,total_decimals=total_decimals if isinstance(total_decimals,int) else 2)
        papers.append(paper)
    if format=='pdf':
        from statement_pdf import pdf_bytes
        return Response(pdf_bytes(papers),media_type='application/pdf')
    from io import BytesIO
    from zipfile import ZipFile,ZIP_DEFLATED
    from customer_statements import excel_bytes
    output=BytesIO()
    with ZipFile(output,'w',ZIP_DEFLATED) as archive:
        for index,paper in enumerate(papers):archive.writestr(f'{index+1}-statement.xlsx',excel_bytes(paper))
    return Response(output.getvalue(),media_type='application/zip')


@router.get('/project/{target}/export/{board_id}')
def export(target:UUID,board_id:str,format:Literal['excel','pdf']='excel',db=Depends(get_db),user=Depends(get_current_user),amount_decimals:int=Query(2,ge=0,le=6),expected_stamp:bool=False,unit_price_decimals:int=Query(4,ge=0,le=6),subtotal_decimals:int|None=Query(None,ge=0,le=6),total_decimals:int|None=Query(None,ge=0,le=6),hidden_columns:str|None=Query(None,max_length=400),client_name_mode:Literal['full','short','hidden']|None=None,sub_client_display:Literal['hidden','header','column']|None=None):
    finance.permission(db,user,'project')
    project,client,_,_,ws,group,mode=context(db,target)
    board=next((item for item in ws['boards'] if item['id']==board_id and item['group'].startswith(MODULE.get()+':')),None)
    if not board:raise HTTPException(404,'单据不存在')
    statement=rendered(board)['statement']
    from statement_materials import redact_business
    statement=redact_business(statement)
    if statement.get('client_name') in (client.client_name,client.client_short_name):statement.setdefault('client_short_name',client.client_short_name)
    from statement_presentation import display
    statement=display(statement,client_name_mode,sub_client_display)
    if isinstance(hidden_columns,str):
        from statement_columns import hidden_columns as parse_columns
        statement['hidden_columns']=parse_columns(hidden_columns)
    if isinstance(amount_decimals,int):statement['amount_decimals']=amount_decimals
    from customer_statements import ensure_export_stamp
    for key,value in [('unit_price_decimals',unit_price_decimals),('subtotal_decimals',subtotal_decimals),('total_decimals',total_decimals)]:
        if isinstance(value,int):statement[key]=value
    ensure_export_stamp(statement,expected_stamp)
    if format=='pdf':
        from statement_pdf import pdf_bytes
        return Response(pdf_bytes([statement]),media_type='application/pdf')
    from customer_statements import excel_bytes
    return Response(excel_bytes(statement),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
