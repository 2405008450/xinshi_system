"""Explicit, repeatable historical numbering; never run during reads or startup."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from types import SimpleNamespace
from uuid import UUID
import re
from sqlalchemy import inspect,cast,String
from annotation_progress_time import business_datetime


def backfill(db,*,apply=False):
    from invoice_workflow import InvoiceRequest,InvoiceSettings
    from interpretation_customer_finance import InterpretationCustomerFinance
    from customer_statement_workspace import StatementWorkspace
    from invoice_request_numbers import reserve
    tables=inspect(db.connection());entries=[];owners=[]
    def query(model):
        result=db.query(model)
        return result.with_for_update().populate_existing() if apply else result
    if tables.has_table(InvoiceRequest.__tablename__):
        for row in query(InvoiceRequest).order_by(InvoiceRequest.id):
            snapshot=deepcopy(row.snapshot or {})
            entries.append(dict(id=str(row.id),module='translation',prefix='IR',at=row.created_at,
                sender=row.created_by,number=snapshot.get('request_number'),target=snapshot,row=row))
    if tables.has_table(InterpretationCustomerFinance.__tablename__):
        for row in query(InterpretationCustomerFinance).filter(cast(InterpretationCustomerFinance.payload,String).contains('_oral_invoice_requests')).order_by(InterpretationCustomerFinance.id):
            payload=deepcopy(row.payload or {});owners.append((row,payload))
            for uid,request in payload.get('_oral_invoice_requests',{}).items():
                snapshot=request.setdefault('snapshot',{})
                entries.append(dict(id=uid,module=request.get('module','interpretation'),prefix='IR',at=request.get('created_at'),
                    sender=request.get('created_by'),number=snapshot.get('request_number'),target=snapshot,row=row))
    if tables.has_table(StatementWorkspace.__tablename__):
        for row in query(StatementWorkspace).filter(cast(StatementWorkspace.payload,String).contains('_invoice_adjustment_requests')).order_by(StatementWorkspace.client_id):
            payload=deepcopy(row.payload or {});owners.append((row,payload))
            for uid,request in payload.get('_invoice_adjustment_requests',{}).items():
                entries.append(dict(id=uid,module=request.get('module') or request.get('snapshot',{}).get('module'),
                    prefix='IV' if request.get('kind')=='void' else 'RI',at=request.get('created_at'),
                    sender=request.get('created_by'),number=request.get('request_number'),target=request,row=row))
    def moment(entry):
        value=entry['at']
        if isinstance(value,str):value=datetime.fromisoformat(value.replace('Z','+00:00'))
        if not value:raise ValueError('历史需求缺少发送时间，不能推定编号日期')
        return business_datetime(value)
    groups={};taken={};maxima={}
    def remember(number,uid):
        if not number:return
        match=re.fullmatch(r'(IR|IV|RI)-(\d{6})-(\d{3,})',number)
        if not match:raise ValueError('存在格式异常的历史需求编号')
        if number in taken and taken[number]!=uid:raise ValueError('历史需求编号重复')
        taken[number]=uid;key=match[1].lower()+'-sequence:'+match[2]
        maxima[key]=max(maxima.get(key,0),int(match[3]))
    for entry in entries:
        entry['moment']=moment(entry)
        groups.setdefault(entry['id'],[]).append(entry)
        remember(entry['number'],entry['id'])
    if tables.has_table(InvoiceSettings.__tablename__):
        for row in db.query(InvoiceSettings).filter(InvoiceSettings.key.op('LIKE')('%-%')):
            if re.fullmatch(r'(ir|iv|ri)-sequence:\d{6}',row.key):
                maxima[row.key]=max(maxima.get(row.key,0),row.revision)
            match=re.fullmatch(r'(IR|IV|RI)-(\d{6})-(\d{3,})',row.key)
            if match:
                key=match[1].lower()+'-sequence:'+match[2]
                maxima[key]=max(maxima.get(key,0),int(match[3]))
    changes=[];changed_rows=set();counts=Counter()
    for uid,copies in sorted(groups.items(),key=lambda pair:(pair[1][0]['moment'],pair[0])):
        if len({(entry['prefix'],entry['moment'],str(entry['sender'])) for entry in copies})!=1:
            raise ValueError('同一历史需求存在不一致的发送资料')
        existing={entry['number'] for entry in copies if entry['number']}
        if len(existing)>1:raise ValueError('同一历史需求存在多个编号')
        missing=[entry for entry in copies if not entry['number']]
        if not missing:continue
        first=copies[0];number=next(iter(existing),None)
        key=first['prefix'].lower()+'-sequence:'+first['moment'].strftime('%y%m%d')
        if not number:
            if apply:
                counter=db.query(InvoiceSettings).filter_by(key=key).with_for_update().populate_existing().first()
                if counter and counter.revision<maxima.get(key,0):counter.revision=maxima[key];db.flush()
                if not counter and maxima.get(key,0):
                    db.add(InvoiceSettings(key=key,user_ids=[],revision=maxima[key]));db.flush()
                sender=UUID(str(first['sender'])) if first['sender'] else None
                number=reserve(db,SimpleNamespace(id=sender),prefix=first['prefix'],at=first['moment'])
                reservation=db.query(InvoiceSettings).filter_by(key=number).one()
                reservation.revision=2;reservation.user_ids=([str(sender)] if sender else [])+[uid]
            else:
                number=first['prefix']+'-'+first['moment'].strftime('%y%m%d')+f'-{maxima.get(key,0)+1:03d}'
            maxima[key]=max(maxima.get(key,0),int(number.rsplit('-',1)[1]))
        counts[first['module'] or 'unknown']+=1
        changes.append(dict(request_id=uid,module=first['module'],request_number=number,created_at=first['moment'].isoformat()))
        if apply:
            for entry in missing:
                entry['target']['request_number']=number;changed_rows.add(entry['row'])
                if isinstance(entry['row'],InvoiceRequest):entry['row'].snapshot=entry['target']
    if apply:
        for row,payload in owners:
            if row in changed_rows:row.payload=payload;row.revision+=1
        db.flush()
    return dict(missing_requests=len(changes),by_module=dict(counts),changes=changes)
