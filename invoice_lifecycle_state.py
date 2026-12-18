"""Invoice cycles and append-only business events, stored in the existing invoice JSON."""
from copy import deepcopy
from uuid import uuid4
import re

ISSUED_BASES={'issued','partial','reissued_void','reissued_red'}


def status_base(value):
    return str(value or 'unissued').split(':',1)[0]


def is_issued(value):
    return status_base(value) in ISSUED_BASES


def actor_value(actor,at):
    return {'id':str(actor.id),'name':actor.full_name or actor.username,'at':at.isoformat()}


def add_event(invoice,kind,actor,at,**details):
    event={**actor_value(actor,at),'id':str(uuid4()),'actor_id':str(actor.id),'kind':kind,**details}
    invoice.setdefault('events',[]).append(event)
    return event


def ensure_cycles(invoice):
    if not invoice.get('cycles'):
        invoice['cycles']=[{'number':1,'proofs':invoice.get('proofs',''),'red_proofs':'',
            'invoice_status':invoice.get('invoice_status','unissued'),
            'issued_at':invoice.get('issued_at') or (invoice.get('issued_by') or {}).get('at'),
            'issued_by':invoice.get('issued_by'),'request_number':invoice.get('request_number')}]
    return invoice['cycles']


def delete_cycle_proofs(invoice,cycle,actor,at):
    """Remove the editable contents, retaining the round and the complete evidence in its audit log."""
    from fastapi import HTTPException
    proofs='\n'.join(item for item in (cycle.get('proofs'),cycle.get('red_proofs')) if item)
    if not proofs:
        raise HTTPException(409,'该轮发票存储框已清空，请重新加载')
    add_event(invoice,'invoice_proofs_deleted',actor,at,cycle=cycle['number'],proofs=proofs,status=cycle.get('invoice_status'),
              request_number=cycle.get('request_number'),adjustment_number=cycle.get('adjustment_number'))
    cycle.update(proofs='',red_proofs='',deleted_by=actor_value(actor,at))
    if cycle is invoice['cycles'][-1]:
        invoice['proofs']=''


def write_invoice(previous,data,actor,at):
    result=deepcopy(previous or {})
    old_status=result.get('invoice_status','unissued');old_proofs=result.get('proofs','')
    cycles=ensure_cycles(result)
    incoming=data.get('invoice_status',old_status)
    refs=lambda value:set(re.findall(r'screenshot://([0-9a-fA-F-]{36})#[0-9a-fA-F]{64}',value or ''))
    from fastapi import HTTPException
    if status_base(incoming) in ('voided','red_credited','closed_mixed') and incoming!=old_status:
        raise HTTPException(409,'作废和红冲必须通过需求、回执及执行流程处理')
    if status_base(incoming) in ('reissued_void','reissued_red') and not cycles[-1].get('origin'):
        raise HTTPException(409,'重开状态由发票流程自动生成')
    if status_base(old_status) in ('voided','red_credited'):
        # A new invoice belongs to a new storage box; never erase the original invoice.
        if is_issued(incoming) or data.get('proofs',old_proofs)!=old_proofs:
            if not is_issued(incoming):raise HTTPException(409,'重开发票请上传新票并登记开票状态')
            if not result.get('pending_issue_request'):
                from fastapi import HTTPException
                raise HTTPException(409,'作废或红冲后，请先发送新的开票需求')
            cycles.append({'number':len(cycles)+1,'proofs':'','red_proofs':'',
                'origin':'void' if old_status=='voided' else 'red',
                'request_number':result['pending_issue_request'],'invoice_status':'unissued'})
        elif incoming==old_status:
            result.update(data)
            return result
    current=cycles[-1]
    # Compare against this round only. A reissue starts an empty round.
    original=current.get('proofs') or ''
    proofs=data.get('proofs',original)
    removed=refs(original)-refs(proofs)
    uploaded=refs(proofs)-refs(original)
    if proofs!=original and status_base(incoming) not in ('voided','red_credited'):
        if not proofs.strip() and original:
            delete_cycle_proofs(result,current,actor,at)
            proofs=''
        else:
            if removed:
                add_event(result,'invoice_attachments_deleted',actor,at,cycle=current['number'],proofs=original)
            current.pop('deleted_by',None)
            add_event(result,'invoice_uploaded' if uploaded else 'invoice_notes_updated',actor,at,
                      cycle=current['number'],proofs=proofs)
    if result.get('multi_request_id') and status_base(incoming) not in ('voided','red_credited'):
        current['multi_request_id']=result['multi_request_id']
        current['request_number']=result.get('request_number')
    elif not current.get('request_number') and result.get('request_number'):
        current['request_number']=result['request_number']
    if is_issued(incoming) and current.get('origin'):
        count=current['number']-1
        incoming=('reissued_void' if current['origin']=='void' else 'reissued_red')+(f':{count}' if count>1 else '')
    result.update(data,invoice_status=incoming)
    current.update(proofs=proofs,invoice_status=incoming)
    if is_issued(incoming) and (incoming!=old_status or uploaded):
        current.setdefault('issued_at',None)
        if not current['issued_at']:current['issued_at']=at.isoformat()
        current['issued_by']=actor_value(actor,at)
        if not current.get('issuer_snapshot'):current['issuer_snapshot']=deepcopy(result.get('issuer_snapshot') or {})
        if incoming!=old_status:add_event(result,'invoice_issued',actor,at,cycle=current['number'],status=incoming)
    result['proofs']=current.get('proofs','')
    result['issued_at']=current.get('issued_at')
    result['issued_by']=current.get('issued_by')
    return result


def validate_legacy_transition(previous,incoming):
    from fastapi import HTTPException
    if previous==incoming:return
    if status_base(previous) in ('voided','red_credited','closed_mixed','reissued_void','reissued_red') or status_base(incoming) in ('voided','red_credited','closed_mixed','reissued_void','reissued_red'):
        raise HTTPException(409,'该发票状态请通过结算单元的开票、作废或红冲需求维护')


def finish_adjustment(previous,kind,proofs,actor,at,request_number):
    from fastapi import HTTPException
    result=deepcopy(previous)
    if not is_issued(result.get('invoice_status')):raise HTTPException(409,'仅已开票或部分开票的发票可作废、红冲')
    current=ensure_cycles(result)[-1]
    if kind=='red' and not proofs:raise HTTPException(422,'请上传红冲发票文件')
    state='voided' if kind=='void' else 'red_credited'
    current.update(invoice_status=state,adjustment=kind,adjustment_number=request_number,
        adjustment_by=actor_value(actor,at),red_proofs=proofs if kind=='red' else current.get('red_proofs',''))
    result.update(invoice_status=state,pending_adjustment=None,pending_issue_request=None)
    result['proofs']='\n'.join(value for value in (current.get('proofs',''),current.get('red_proofs','')) if value)
    add_event(result,'invoice_voided' if kind=='void' else 'invoice_red_credited',actor,at,
        cycle=current['number'],request_number=request_number,proofs=proofs)
    return result
