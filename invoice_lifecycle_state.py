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
    event={'id':str(uuid4()),'kind':kind,**actor_value(actor,at),**details}
    invoice.setdefault('events',[]).append(event)
    return event


def ensure_cycles(invoice):
    if not invoice.get('cycles'):
        invoice['cycles']=[{'number':1,'proofs':invoice.get('proofs',''),'red_proofs':'',
            'invoice_status':invoice.get('invoice_status','unissued'),
            'issued_at':invoice.get('issued_at') or (invoice.get('issued_by') or {}).get('at'),
            'issued_by':invoice.get('issued_by'),'request_number':invoice.get('request_number')}]
    return invoice['cycles']


def write_invoice(previous,data,actor,at):
    result=deepcopy(previous or {})
    old_status=result.get('invoice_status','unissued');old_proofs=result.get('proofs','')
    cycles=ensure_cycles(result)
    incoming=data.get('invoice_status',old_status)
    refs=lambda value:set(re.findall(r'screenshot://([0-9a-fA-F-]{36})#[0-9a-fA-F]{64}',value or ''))
    files_changed=refs(data.get('proofs',old_proofs))!=refs(old_proofs)
    from fastapi import HTTPException
    if status_base(incoming) in ('voided','red_credited','closed_mixed') and incoming!=old_status:
        raise HTTPException(409,'作废和红冲必须通过需求、回执及执行流程处理')
    if status_base(incoming) in ('reissued_void','reissued_red') and not cycles[-1].get('origin'):
        raise HTTPException(409,'重开状态由发票流程自动生成')
    if status_base(old_status) in ('voided','red_credited'):
        # A new invoice belongs to a new storage box; never erase the original invoice.
        if is_issued(incoming) or data.get('proofs')!=old_proofs:
            if not is_issued(incoming):raise HTTPException(409,'重开发票请上传新票并登记开票状态')
            if not result.get('pending_issue_request'):
                from fastapi import HTTPException
                raise HTTPException(409,'作废或红冲后，请先发送新的开票需求')
            cycles.append({'number':len(cycles)+1,'proofs':'','red_proofs':'',
                'origin':'void' if old_status=='voided' else 'red',
                'request_number':result['pending_issue_request'],'invoice_status':'unissued'})
    current=cycles[-1]
    if is_issued(incoming) and current.get('origin'):
        count=current['number']-1
        incoming=('reissued_void' if current['origin']=='void' else 'reissued_red')+(f':{count}' if count>1 else '')
    result.update(data,invoice_status=incoming)
    current.update(proofs=data.get('proofs',current.get('proofs','')),invoice_status=incoming)
    if data.get('proofs')!=old_proofs:
        add_event(result,'invoice_uploaded' if files_changed else 'invoice_notes_updated',actor,at,cycle=current['number'],proofs=data.get('proofs',''))
        if files_changed and is_issued(incoming):current['issued_by']=actor_value(actor,at)
    if is_issued(incoming) and (incoming!=old_status or files_changed):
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
