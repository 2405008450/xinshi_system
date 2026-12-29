"""进账近似候选的展示范围。只处理查询响应，不参与自动入账。"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from chat_time import api_time
from incoming_layers import date_priority, workday_window
from receipt_payer import client_key, payer_prefix
from search_matching import matches_keywords
from incoming_project_names import compare, normalized, MIN_SIMILARITY

SIZE = 10
MODULES = dict(translation='笔译', interpretation='口译', annotation='标注', recruitment='招聘', development='开发/AI')


class CandidatePage(BaseModel):
    mode: Literal['gap','net','date','name','ref'] = 'gap'
    offset: int = Field(default=0, ge=0, multiple_of=SIZE)
    query: str = Field(default='', max_length=300)
    revision: str = Field(default='', max_length=64)
    unit: str = Field(default='', max_length=500)
    order_no: str = Field(default='', max_length=100)
    payment_id: str = Field(default='', max_length=500)


def similarity(source, target):
    if not source or not target or not source.strip('*'):
        return 0
    if '*' in source:
        return int(len(source)==len(target) and all(a=='*' or a==b for a,b in zip(source,target)))
    if source==target:
        return 1
    prefix = payer_prefix(source)
    if prefix and prefix==payer_prefix(target):
        return .99
    score, _ = compare(source, normalized(source), target, normalized(target))
    return score if score >= MIN_SIMILARITY else 0


def candidate_day(item, day):
    payment = item.get('registration')
    if not payment:
        return date.fromisoformat(item['date']) if item.get('date') else None
    if not payment.get('start_date'):
        return None
    start = date.fromisoformat(payment['start_date'])
    end = date.fromisoformat(payment.get('end_date') or payment['start_date'])
    return min(max(day,start),end)


def paginate(db,row,result,page):
    if not page:
        return result
    if isinstance(result,list):
        result = dict(options=result)
    if 'options' not in result:
        return result
    day = api_time(datetime.fromisoformat(row['at'])).date()
    start,end = day-timedelta(days=60),workday_window(day)[1]
    limit = Decimal(row['amount'])/10
    mode = page['mode']
    source = client_key(row.get('payer') or row.get('ocr_payer_text'))
    directory = None
    if mode=='name':
        from incoming_payments import client_directory
        directory = client_directory(db)
    contact_ids = set()
    if mode=='name':
        from icbc_matching import contact_clients, manual_payer
        contact_ids = set(contact_clients(db,manual_payer(row),{'clients':directory}))
    masked_ids = set()
    if mode=='name' and '*' in source:
        from icbc_matching import masked_aliases, wallet_mask, manual_payer
        masked_ids = set(masked_aliases(directory,wallet_mask(manual_payer(row)),{}))
    score = lru_cache(maxsize=None)(lambda name:similarity(source,client_key(name)))
    current = None
    target = row.get('target') or {}
    link = row.get('registered_link') or {}
    groups = ['direct','options','foreign','unpaid','receivable_hints']
    hits = []
    option_keys = {o['key'] for o in result['options'] if o.get('key')} if result.get('amount_only') else set()
    for group in groups:
        if group=='unpaid' and result.get('receivable_hints'):
            continue
        for item in result.get(group,[]):
            if group=='receivable_hints' and item['key'] in option_keys:
                continue
            payment = item.get('registration') or {}
            targeted = page['unit'] or page.get('order_no')
            if targeted and (group!='options' or
                    (page['unit'] and item.get('key')!=page['unit']) or
                    (page.get('order_no') and item.get('orderNo')!=page['order_no']) or
                    (page.get('payment_id') and payment.get('payment_id')!=page['payment_id'])):
                continue
            if (not targeted and target.get('key') and group in ('options','foreign','direct')
                    and item.get('key') == target['key'] and payment.get('payment_id') == link.get('payment_id')):
                current = item
                continue
            if page['query'] and not matches_keywords(' '.join(str(x or '') for x in (
                    item.get('clientName'), MODULES.get(item.get('module')), item.get('label'),
                    item.get('period'), item.get('date'), item.get('projectName'), item.get('orderNo'),
                    payment.get('method'), payment.get('stage_label'))),page['query']):
                continue
            distance = item.get('gap')
            if group == 'direct':
                distance = 0
                if mode == 'net':
                    remaining = item.get('remaining')
                    distance = abs(Decimal(str(remaining))-Decimal(row['amount'])) if remaining is not None else None
            if mode=='net':
                distance = item.get('net_gap',None if payment else distance)
            elif mode=='gap':
                distance = item.get('due_gap',distance)
            gap = Decimal(str(distance)) if distance is not None else Decimal('Infinity')
            if targeted:
                rank = (0,)
            elif mode in ('gap','net'):
                if gap>limit:
                    continue
                rank = (gap,)
            elif mode=='date':
                when = candidate_day(item,day)
                if not when or not start<=when<=end:
                    continue
                rank = date_priority(day,when)
            elif mode=='name':
                uid = str(item.get('client') or item.get('clientId') or '')
                ids = {uid}
                for child in item.get('subClientIds') or [item.get('subClientId')]:
                    if child:
                        ids.add(str(child))
                        parent = getattr(directory,'parents',{}).get(str(child))
                        if parent:
                            ids.add(str(parent))
                names = [item.get('clientName')]
                for key in ids:
                    names.extend((directory.full_names.get(key),directory.english_names.get(key)))
                value = max(map(score,names))
                if ids & contact_ids or ids & masked_ids or (item.get('mask_priority') and source.strip('*')):
                    value = 1
                if value < MIN_SIMILARITY:
                    continue
                rank = (-value,)
            else:
                refs = item.get('references') or []
                rank = (Decimal(refs[0]['gap']) if refs else gap,)
            hits.append((rank,group,item))
    hits.sort(key=lambda x:x[0])
    revision = sha256(repr([(g,i.get('signature'),i.get('key'),i.get('client'),i.get('label'),
                             i.get('gap'),i.get('net_gap'),i.get('date')) for _,g,i in hits]).encode()).hexdigest()
    offset = page['offset']
    if offset and page['revision']!=revision:
        raise HTTPException(409,'候选记录已变化，请重新查询')
    output = dict(result,**{group:[] for group in groups})
    if current and not offset:
        output['current_choice'] = current
    for _,group,item in hits[offset:offset+SIZE]:
        output[group].append(item)
    output['candidate_page'] = dict(total=len(hits),revision=revision,offset=offset,
                                    options=sum(g=='options' for _,g,_ in hits),
                                    qualified=sum(g=='options' and not i.get('issues') and not i.get('occupied') for _,g,i in hits))
    if output['options'] and db is not None and (page['unit'] or page.get('order_no')):
        from incoming_bindings import preview
        from incoming_payments import client_directory, records
        clients = client_directory(db)
        for item in output['options']:
            item['binding_preview'] = preview(row,item,clients,records(db))
    return output
