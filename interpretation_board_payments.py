"""口译按实际对账单登记合并/特殊结算付款；不覆盖原项目历史付款。"""
from copy import deepcopy
from decimal import Decimal
from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import BaseModel,Field
from uuid import UUID
from database import get_db
from routers.auth import get_current_user
from business_finance_payment import Registration,registration,history_snapshot
from interpretation_payment_registration import prepare,PaymentConfirm,mark_confirmed
import interpretation_customer_finance as finance
import interpretation_statement_workspace as workspace
from business_finance_source import MODULE,select_module
from payment_plan_storage import check_total, only_plan, requested_plan, unbilled_plan

router=APIRouter(prefix='/statement-payments',dependencies=[Depends(select_module)])


def board_context(db,target,board_id,mode,lock=False):
    project,client,storage,payload,ws,group,mode=workspace.context(db,target,mode,lock)
    board=next((row for row in ws['boards'] if row['id']==board_id and row['group']==group),None)
    if not board or board['status']!='active':raise HTTPException(404,'有效对账单不存在')
    return client,storage,payload,ws,group,board


def _linked(db, board, ws):
    from incoming_payments import board_entry
    if board.get('mode') not in ('special','monthly','sub_client'):
        return board_entry(db, board['id'])
    from incoming_special_units import linked_payment
    module=board['group'].split(':',1)[0]
    roots = {line['root_id'] for line in board['statement']['rows']}
    # 同一个根项目已拆分到多份单时，未出单时的付款不能重复带入。
    if any(item['id'] != board['id'] and item['group'].startswith(module+':') and item['status'] == 'active'
           and any(line['root_id'] in roots for line in item['statement']['rows']) for item in ws['boards']):
        return board_entry(db, board['id'])
    if board['mode']=='special':
        return linked_payment(db,module,board['id'],roots)
    from incoming_payments import grouped, records
    entries=[]
    for row in records(db):
        target=row.get('target') or {}
        if row.get('registered_link'):
            continue
        if target.get('board')==board['id'] or (
                not target.get('board') and target.get('module')==module and not target.get('special')
                and roots and set(target.get('roots') or [])==roots):
            entries.append(row)
    return grouped(entries)


def initial(db,board,ws):
    from incoming_payments import registration as auto_registration
    linked=_linked(db,board,ws)
    base=original_registration(db,board,ws)
    return auto_registration(linked,base) if linked else base


def original_registration(db,board,ws):
    if board.get('payment_registration') is not None:return deepcopy(board['payment_registration'])
    ids={line['root_id'] for line in board['statement']['rows'] if line.get('counted_in_total',True)}
    module=board['group'].split(':',1)[0]
    shared={key for key in ids if sum(any(line['root_id']==key for line in other['statement']['rows']) for other in ws['boards'] if other['status']=='active' and other['group'].startswith(module+':'))>1}
    payments=[]
    for key in sorted(ids-shared):
        if module=='interpretation':row=finance.record(db,'project',UUID(key))
        else:
            from business_finance import record
            row=record(db,module,UUID(key))
        for value in finance.settlement(row.payload if row else {}).payments:payments.append(value.model_dump(mode='json'))
    base=registration({'settlement':{'payment_status':'partial' if payments else 'unrecorded','payments':payments}})
    if board.get('mode') in ('monthly','sub_client') and not shared:
        base['confirmation']['payment_plan']=unbilled_plan(ws.get('unbilled_payment_plans'),module,ids)
    return base


def _unbilled(db,user,target,mode,data=None):
    """未出单仅维护计划，实际付款登记仍须使用已生成的有效对账单。"""
    from business_finance import ledger
    if mode not in ('monthly','sub_client'):
        raise HTTPException(422,'请先生成有效的结算对账单')
    module=MODULE.get()
    project,client,storage,payload,ws,group,_=workspace.context(db,target,mode,lock=data is not None)
    if data is not None and data.revision!=ws['revision']:
        raise HTTPException(409,'结算单元或付款计划已变化，请重新打开')
    units=ledger(module,client_id=client.id,only_mine=False,db=db,user=user)['audit_units']
    unit=next((u for u in units if u['ledger_kind']=='merged' and str(project.id) in u['ledger_root_ids']
               and finance.settlement_mode(u['payload'])==mode),None)
    if not unit:
        raise HTTPException(409,'当前合并结算单元已变更或已出单，请重新加载')
    totals=unit['ledger_amounts'] if all(row.get('billing_totals') for row in unit['items']) else {}
    records=ws.setdefault('unbilled_payment_plans',{})
    roots=sorted(unit['ledger_root_ids'])
    plan=unbilled_plan(records,module,roots)
    if data is not None:
        confirmation=data.registration.confirmation
        if not only_plan(confirmation) or data.registration.payments or data.registration.full_payment_received_on:
            raise HTTPException(422,'未出单时仅可保存付款计划')
        before=deepcopy(ws)
        prior={'payment_plan':plan}
        plan=requested_plan(confirmation,prior)
        check_total(plan,prior,totals)
        # 同一客户、模式、账期共用一份计划，调账期后不能重复保存同一组母订单。
        for key,record in list(records.items()):
            if record['module']==module and record['roots']==roots:
                records.pop(key)
        if plan:
            records[unit['id']]=dict(module=module,roots=roots,plan=plan)
        workspace.store(db,user,client,storage,payload,ws,group,'修改未出单付款计划',before)
    return dict(revision=ws['revision'],totals=totals,notice='未出单时仅可保存付款计划，实际付款在生成对账单后登记。',
                registration=dict(confirmation=dict(is_paid=False,payment_plan=plan),payments=[]))


def result(db,ws,board):
    from icbc_payment_reviews import with_board_reviews
    from payment_deposit_refund import refund_fields
    registration=with_board_reviews(db, board, initial(db,board,ws))
    return dict(revision=ws['revision'],totals=workspace.rendered(board)['statement']['totals'],
        registration=registration,**refund_fields(registration['confirmation']),
        notice='项目旧付款只带入核对，保存后按本对账单登记；同一项目分属多份特殊单据时，请分别核对付款，原项目记录仍保留。')


@router.get('/{target}/{board_id}')
def read(target:UUID,board_id:str,mode:workspace.Mode='monthly',db=Depends(get_db),user=Depends(get_current_user)):
    finance.permission(db,user,'project')
    if board_id=='unbilled':return _unbilled(db,user,target,mode)
    *_,ws,group,board=board_context(db,target,board_id,mode)
    return result(db,ws,board)


class Write(BaseModel):
    revision:int=Field(ge=0)
    registration:Registration


@router.put('/{target}/{board_id}')
def save(target:UUID,board_id:str,data:Write,mode:workspace.Mode='monthly',db=Depends(get_db),user=Depends(get_current_user)):
    finance.permission(db,user,'project',True)
    if board_id=='unbilled':return _unbilled(db,user,target,mode,data)
    client,storage,payload,ws,group,board=board_context(db,target,board_id,mode,True)
    if ws['revision']!=data.revision:raise HTTPException(409,'对账单或付款已修改，请重新读取后保存')
    before=deepcopy(ws)
    original=original_registration(db,board,ws)
    confirmation=data.registration.confirmation
    statement=workspace.rendered(board)['statement']
    totals=statement['totals']
    plan_totals={} if statement['pending'] else totals
    linked=_linked(db,board,ws)
    if linked or only_plan(confirmation):
        plan=requested_plan(confirmation,original['confirmation'])
        if linked and not only_plan(confirmation) and plan==original['confirmation'].get('payment_plan'):
            raise HTTPException(409,'请从进账核对调整已核对付款')
        check_total(plan,original['confirmation'],plan_totals)
        original['confirmation']['payment_plan']=plan
        board['payment_registration']=original
    else:
        value={'settlement':{},'payment_registration':data.registration.input_payload()}
        prepare(value,{'payment_registration':original},totals,plan_totals=plan_totals)
        board['payment_registration']=value['payment_registration']
    if board['payment_registration']['confirmation'].get('full_reference_amount') is not None:
        board['payment_registration']['confirmation']['full_reference_label']='对账单总价'
    workspace.store(db,user,client,storage,payload,ws,group,'保存对账单付款',before)
    return result(db,ws,board)


@router.post('/{target}/{board_id}/confirm')
def confirm(target:UUID,board_id:str,data:PaymentConfirm,mode:workspace.Mode='monthly',db=Depends(get_db),user=Depends(get_current_user)):
    finance.permission(db,user,'project',True)
    from hr_access import can_manage_hr
    if not can_manage_hr(db,user):raise HTTPException(403,'仅行政部人员可确认付款')
    client,storage,payload,ws,group,board=board_context(db,target,board_id,mode,True)
    if ws['revision']!=data.revision:raise HTTPException(409,'付款或对账单已修改，请重新读取')
    if _linked(db,board,ws):raise HTTPException(409,'请在进账核对中确认该笔流水')
    before=deepcopy(ws);value=initial(db,board,ws)
    mark_confirmed(value,user,data.payment_id);board['payment_registration']=value
    workspace.store(db,user,client,storage,payload,ws,group,'确认对账单付款',before)
    return result(db,ws,board)


@router.get('/{target}/{board_id}/history')
def history(target:UUID,board_id:str,mode:workspace.Mode='monthly',page:int=Query(1,ge=1),db=Depends(get_db),user=Depends(get_current_user)):
    finance.permission(db,user,'project')
    _,storage,_,_,_,_=board_context(db,target,board_id,mode)
    if not storage:return dict(items=[],total=0)
    events=db.query(finance.InterpretationCustomerFinanceHistory).filter_by(finance_id=storage.id).order_by(finance.InterpretationCustomerFinanceHistory.revision.desc()).all()
    def snapshot(value):
        board=next((row for row in value.get('_oral_workspace',{}).get('boards',[]) if row['id']==board_id),{})
        return history_snapshot({'payment_registration':board.get('payment_registration')})
    from annotation_progress_time import business_datetime
    rows=[]
    for event in events:
        old,new=snapshot(event.before),snapshot(event.after)
        if old!=new:rows.append(dict(id=event.id,actor_name=event.actor_name,created_at=business_datetime(event.created_at).isoformat(),before=old,after=new))
    return dict(items=rows[(page-1)*10:page*10],total=len(rows))


def ledger_units(db,items,module='interpretation',*,include_individual=False):
    """有独立单据的项目按有效单据统计，避免再累加源项目金额及旧付款。"""
    from payment_deposit_refund import incoming_receipt_total,refund_fields
    mapping={row['id']:row for row in items};units=[];covered=set()
    client_ids={UUID(row['client_id']) for row in items if row.get('client_id')}
    model=finance.InterpretationCustomerFinance
    data=model.payload['_oral_workspace']
    storage=db.query(model.client_id,data['boards'],data['unbilled_payment_plans']).filter(
        model.client_id.in_(client_ids)) if client_ids else []
    for client_id, boards, pending in storage:
        ws={'boards':boards or [],'unbilled_payment_plans':pending or {}}
        for board in ws.get('boards',[]):
            if board['status']!='active' or not board['group'].startswith(module+':') or board.get('mode')=='individual' and not include_individual:continue
            roots={row['root_id'] for row in board['statement']['rows']}
            selected=[mapping[key] for key in roots if key in mapping]
            if not selected:continue
            # 对账单是不可拆分的结算单位；混合负责人时仍统计完整单据金额。
            billing=workspace.rendered(board)['statement']['totals'];state=initial(db,board,ws)
            confirmation=state['confirmation'];received={}
            if total:=incoming_receipt_total(confirmation):
                received[total[0]]=total[1]
            elif confirmation.get('is_paid') and confirmation.get('payment_option')=='full':
                if confirmation.get('full_payment_amount') is not None:received[confirmation.get('full_payment_currency','CNY')]=Decimal(str(confirmation['full_payment_amount']))
            else:
                for payment in state['payments']:
                    if payment.get('actual_amount') is not None:
                        code=payment.get('currency','CNY');received[code]=received.get(code,Decimal(0))+Decimal(str(payment['actual_amount']))
            full=confirmation.get('is_paid') and (confirmation.get('payment_option')=='full' or any(
                row.get('stage_type')=='final' and row.get('actual_amount') is not None for row in state['payments']))
            payment_status='full' if full else 'mid' if any(payment.get('stage_type')=='mid' and payment.get('actual_amount') is not None for payment in state['payments']) else 'deposit' if confirmation.get('is_paid') or any(amount>0 for amount in received.values()) else 'unpaid'
            difference={key:format(received.get(key,Decimal(0))-Decimal(str(billing.get(key,0))),'.2f') for key in billing.keys()|received.keys()}
            units.append(dict(id=board['id'],client_id=str(client_id),client_name=selected[0].get('client_name'),name=board['number']+' · '+board['name'],mode=board['mode'],months=board['months'],project_ids=sorted(roots),billing_totals=billing,received_totals={key:format(value,'.2f') for key,value in received.items()},payment_difference=difference,paid_full=bool(full),payment_status=payment_status,partial_scope=len(selected)!=len(roots)))
            units[-1].update(refund_fields(confirmation))
            covered.update(roots)
    return units,sorted(covered)
