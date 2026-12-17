"""广发进账。凭证内的核对分录为唯一来源，改配时不复制、删除人工付款。"""
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import inspect, text
from chat_time import now

ACCOUNT = '（广州总公司）广发网银'
KEY = '_incoming'
ZONE = timezone(timedelta(hours=8))
MODULES = dict(translation='笔译', interpretation='口译', annotation='标注', recruitment='招聘')


def clean(value):
    return ''.join(unicodedata.normalize('NFKC', str(value or '')).split())


def parse(table):
    headers = {}
    for n, row in enumerate(table['rows'], 1):
        cells = [clean(c.get('text')) for c in row]
        if '对方户名' in cells:
            headers = {}
            for i, cell in enumerate(cells):
                key = re.sub(r'\((?:元|人民币|人民币元|CNY)\)$', '', cell)
                headers.setdefault(key, []).append(i)
            continue
        if not headers or not any(cells):
            continue

        def get(*names):
            indexes = [i for name in names for i in headers.get(name, [])]
            return cells[indexes[0]] if len(indexes)==1 and indexes[0]<len(cells) else ''

        name = get('对方户名')
        stamp = get('交易时间')
        day = get('交易日期')
        if day and not stamp:
            stamp = day
        elif day and not re.match(r'^20\d\d[-/.年]?\d\d[-/.月]?\d\d', stamp):
            stamp = day + stamp
        if n in table.get('uncertain',[]):
            yield dict(line=n,payer=name,counterparty=get('对方账号'),reason='请核实平安手机流水的账号、币种和收入金额')
            continue
        raw = get('贷方发生额','收入金额','贷方金额','收入','入账金额','存入金额','贷方','收入金额(+)')
        direction = get('借贷标志','借贷方向','收支类型','交易方向','收支方向','借贷')
        if direction in ('借','借方','支出','转出','付款','付','D'):
            continue
        if not raw:
            raw = get('交易金额','发生额','金额')
            if not raw and get('借方发生额','支出金额','借方金额','支出'):
                continue
            if direction not in ('贷','贷方','收入','转入','收款','收','C') and not raw.startswith('+'):
                raw = ''
        if raw.startswith('-'):
            continue
        try:
            if (not name or len(cells)!=sum(map(len, headers.values())) or
                    any(c.get('colspan',1)!=1 or c.get('rowspan',1)!=1 for c in row)
                    or get('币种','交易币种') not in ('','CNY','人民币','人民币元','RMB')
                    or not re.fullmatch(r'\+?¥?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',raw)):
                raise ValueError
            amount = Decimal(raw.replace(',','').replace('¥',''))
            if amount <= 0:
                continue
            if amount >= 10**12 or amount != amount.quantize(Decimal('.01')):
                raise ValueError
            digits = re.sub(r'[-./年月日: T]', '', stamp)
            if not re.fullmatch(r'20\d{6}(?:\d{4}(?:\d\d)?)?',digits):
                raise ValueError
            if day and re.sub(r'[-./年月日]', '', day) != digits[:8]:
                raise ValueError
            when = datetime.strptime(digits.ljust(14,'0'),'%Y%m%d%H%M%S').replace(tzinfo=ZONE)
            if when > now():
                raise ValueError
        except (ValueError, ArithmeticError):
            yield dict(line=n, payer=name, counterparty=get('对方账号'), reason='请核对表头、交易时间、币种及收入金额')
            continue
        serial = get('交易流水号','流水号','银行流水号','交易序号')
        amount = format(amount,'.2f')
        fingerprint = sha256(f'{name}|{when.isoformat()}|{amount}'.encode()).hexdigest()
        yield dict(line=n,payer=name,counterparty=get('对方账号'),date_only=len(digits)==8,at=when.isoformat(),amount=amount,serial=serial,fingerprint=fingerprint)


def records(db):
    from finance_payment_screenshots import Receipt
    if db.info.get('incoming_tx') is not None and db.info['incoming_tx'] is db.get_transaction():
        return db.info['incoming_rows']
    rows = []
    if inspect(db.connection()).has_table(Receipt.__tablename__):
        for uid, key, entries in db.query(Receipt.id, Receipt.account, Receipt.results[KEY]):
            rows.extend(dict(entry, receipt=str(uid), account=key) for entry in entries or [])
    db.info.update(incoming_tx=db.get_transaction(),incoming_rows=rows)
    return rows


def refresh(db):
    db.info.pop('incoming_tx',None)
    db.info.pop('incoming_index',None)


def index(db):
    rows = records(db)
    cached = db.info.get('incoming_index')
    if cached and cached[0] is rows:
        return cached[1]
    result = {}
    for row in rows:
        target = row.get('target')
        if target:
            for root in target['roots']:
                result.setdefault(str(root),[]).append(row)
    result={k:grouped(v) for k,v in result.items()}
    db.info['incoming_index'] = (rows,result)
    return result


def parts(row):
    return row.get('_parts', [row])


def grouped(rows):
    rows = sorted(rows, key=lambda r: r['at'])
    return {**rows[-1], '_parts': rows} if rows else None


def account(row):
    from finance_payment_screenshots import ACCOUNTS
    return next((g[row['account']] for g in ACCOUNTS.values() if row.get('account') in g), ACCOUNT)


STAGES = {'deposit':'定金','mid':'进度款','final':'尾款','full':'全款'}


def status(row):
    stages = {r.get('stage','full') for r in parts(row)}
    return 'full' if stages & {'full','final'} else 'mid' if 'mid' in stages else 'deposit'


def memo(row):
    at = row['at'][:10] if row.get('date_only') else row['at'][:19].replace('T',' ')
    check = ('人工核对 '+row['reviewer']+' '+row['reviewed_at'][:19].replace('T',' ')
             if row.get('reviewer') else '系统自动核对 '+row.get('processed_at','')[:19].replace('T',' '))
    stage = STAGES[row.get('stage','full')]
    reason = ' · 差额原因 '+row['difference_reason'] if row.get('difference_reason') else ''
    return f"{account(row)} · 交易时间 {at} · {row['target']['period']}账期款项 · {stage} CNY {row['amount']} · {check}" + reason + (' · 需人工核对' if row.get('reason') else '')


def timing(row):
    return dict(date=row['at'][:10],time=None if row.get('date_only') else row['at'][11:19])


def confirmation(row):
    full = any(r.get('stage','full')=='full' for r in parts(row))
    return dict(is_paid=True,payment_option='full' if full else 'deposit',
                full_payment_amount=row['amount'] if full else None,
                full_payment_currency='CNY',payment_account=account(row),mismatch_reason=row.get('difference_reason',''),
                receipt_proofs='\n'.join(map(memo,parts(row))),payment_timing=timing(row))


def registration(row, base=None):
    from uuid import uuid5, NAMESPACE_URL
    base = base or {}
    payments = [dict(p) for p in base.get('payments',[])]
    for r in parts(row):
        kind = r.get('stage','full')
        if kind=='full':
            continue
        slot = next((p for p in payments if p.get('stage_type')==kind and p.get('actual_amount') is None
                     and p.get('currency','CNY')=='CNY' and (p.get('planned_amount') is None
                     or Decimal(str(p['planned_amount']))==Decimal(r['amount']))), None)
        if slot is None:
            slot = dict(id=str(uuid5(NAMESPACE_URL,r.get('account','gz_gf')+':'+r['fingerprint'])),stage_no=len(payments)+1,
                        stage_type=kind,planned_amount=None,currency='CNY',proofs='')
            payments.append(slot)
        slot.update(actual_amount=r['amount'],payment_time=r['at'],payment_timing=timing(r),
                    payment_method=account(r),receipt_proofs=memo(r))
    return {**base,'confirmation':{**(base.get('confirmation') or {}),**confirmation(row)},
            'payments':payments,'full_payment_received_on':row['at'][:10] if status(row)=='full' else None}


def project_payment(db,uid,payload):
    from business_finance_payment import registration as original
    row = index(db).get(str(uid))
    if not row:
        return payload
    payments = list(payload['settlement'].get('payments') or [])
    if str(uid)==row['target']['roots'][0]:
        for r in parts(row):
            kind=r.get('stage','full')
            payments.append(dict(amount=r['amount'],currency='CNY',received_on=r['at'][:10],
                                 stage_type='tail' if kind=='final' else kind,note=memo(r)))
    state = status(row)
    return {**payload,'settlement':{**payload['settlement'],'payments':payments,
            'payment_status':'partial' if state=='mid' else state},
            'payment_registration':registration(row,original(payload))}


def candidates(db,user,client_id=None,details=False,*,summary=False):
    from invoice_settlement_units import ledger
    from models import TranslationProject
    from project_customer_finance import MODELS
    from interpretation_models import InterpretationProject
    from annotation_progress_time import business_datetime
    from translation_revenue import order_date
    models = {**MODELS,'translation':TranslationProject,'interpretation':InterpretationProject}
    result = []
    for module, label in MODULES.items():
        units = ledger(db,user,module,client_id=client_id)
        ids = {UUID(str(k)) for u in units for k in u['ledger_root_ids']}
        if not ids:
            continue
        model = models[module]
        projects = {str(p.id):p for p in db.query(model).filter(model.id.in_(ids))}
        for unit in units:
            roots = sorted(set(map(str,unit['ledger_root_ids'])))
            if not roots or any(k not in projects for k in roots) or unit.get('ledger_pending') and not summary:
                continue
            members = unit.get('audit_projects') or []
            amounts = unit['ledger_amounts']
            special = unit.get('invoice_scope')=='special'
            if not special and len(members)==len(roots):
                from finance_settlement_ledger import money_sum
                amounts = money_sum(p['billing_totals'] for p in members) if all(p.get('billing_totals') for p in members) else {}
            if unit.get('ledger_pending'):amounts={}
            if not summary and (set(amounts)!= {'CNY'} or amounts['CNY'] is None):
                continue
            dates = [order_date(projects[k])[0] for k in roots]
            if not all(dates) or any(d.year==2026 and d.month in (9,10) for d in dates):
                continue
            created = [business_datetime(projects[k].created_at).isoformat() for k in roots if getattr(projects[k],'created_at',None)]
            period = '、'.join(filter(None,unit.get('ledger_months') or []))
            numbers = {str(num) for p in members if (num:=((p.get('second_billing_period') or p.get('first_billing_period') or {}).get('number')))}
            if numbers:
                period += ' 第'+'、'.join(sorted(numbers))+'期'
            paid = (unit.get('payment_status') not in (None,'unpaid','unrecorded') or unit.get('paid_full')
                    or unit.get('ledger_payment_label') not in (None,'未付款')
                    or any(Decimal(str(v or 0)) for v in (unit.get('ledger_received_totals') or {}).values()))
            client = unit.get('client_id') or client_id
            if not client:
                continue
            first = members[0] if members else {}
            receipts=dict(unit.get('ledger_received_totals') or {})
            received=Decimal(str(receipts.get('CNY') or 0))
            full = bool(unit.get('paid_full') or unit.get('ledger_payment_label')=='已付全款'
                        or (not unit.get('ledger_payment_label') and unit.get('payment_status')=='full'))
            plans = []
            if special and module=='translation':
                from customer_statement_workspace import workspace
                owner = workspace(db,UUID(str(client)))
                states = (owner.payload.get('special_payments') or {}) if owner else {}
                for key,data in states.items():
                    month,_,part=key.partition(':')
                    if month not in unit['ledger_months'] or (numbers and part!='0' and part not in numbers):
                        continue
                    plans.extend(data.get('payments',[]))
                    conf = data.get('confirmation') or {}
                    paid |= bool(conf.get('is_paid'))
                    full |= bool(conf.get('is_paid') and conf.get('payment_option')=='full')
                    if conf.get('payment_option')=='full' and conf.get('is_paid'):
                        code=conf.get('full_payment_currency') or 'CNY'
                        receipts[code]=Decimal(str(receipts.get(code) or 0))+Decimal(str(conf.get('full_payment_amount') or 0))
                for p in plans:
                    code=p.get('currency') or 'CNY'
                    receipts[code]=Decimal(str(receipts.get(code) or 0))+Decimal(str(p.get('actual_amount') or 0))
                received=Decimal(str(receipts.get('CNY') or 0))
                linked = board_entry(db,unit['ledger_board_id'])
                if linked:
                    received += sum(Decimal(r['amount']) for r in parts(linked))
                    full |= status(linked)=='full'
            elif module!='translation' and unit.get('ledger_board_id'):
                if special:
                    from interpretation_board_payments import ledger_units
                    boards,_ = ledger_units(db,members,module,include_individual=True)
                    for b in boards:
                        if b['id']==unit['ledger_board_id']:
                            paid |= b['payment_status']!='unpaid'
                            full |= b['paid_full']
                            receipts=dict(b['received_totals'])
                            received=Decimal(receipts.get('CNY','0'))
                if details:
                    from interpretation_board_payments import board_context,initial
                    mode='special' if special else unit.get('mode') or first.get('payment_method','monthly')
                    try:
                        *_,ws,_,board=board_context(db,UUID(roots[0]),unit['ledger_board_id'],mode)
                        plans=initial(db,board,ws)['payments']
                    except HTTPException as exc:
                        if exc.status_code!=404:raise
            elif details and module=='translation':
                from translation_payment_service import read
                for root in roots:
                    plans.extend(read(db,projects[root])['payments'])
            elif details:
                for item in unit.get('items') or [unit]:
                    plans.extend(((item.get('payload') or {}).get('payment_registration') or {}).get('payments',[]))
            full |= any(p.get('stage_type')=='final' and p.get('actual_amount') is not None for p in plans)
            name=first.get('client_name') or unit.get('client_name') or first.get('client_short_name')
            mode='special' if special else unit.get('mode') or first.get('payment_method') or 'individual'
            due=Decimal(str(amounts.get('CNY') or 0))
            target=dict(client=str(client),special=special,key=module+':'+str(unit['id']),roots=roots,module=module,
                board=unit.get('ledger_board_id'),amount=format(due,'.2f'),period=period or max(dates).strftime('%Y-%m'),
                date=max(dates).isoformat(),created=max(created,default=''),paid=bool(paid or received or full),
                full=full,received=format(received,'.2f'),remaining=format(max(0,due-received),'.2f'),
                clientName=name,clientId=str(client),id=roots[0],orderNo=projects[roots[0]].order_no,
                projectName=first.get('project_name'),billingMonth=period[:7] or max(dates).strftime('%Y-%m'),
                settlementPeriodNumber=int(next(iter(numbers))) if len(numbers)==1 else None,
                paymentMethod=mode,auditStatementMode=mode,statementBoardId=unit.get('ledger_board_id'),subClientId=first.get('sub_client_id'),
                label=label+' · '+str(unit.get('ledger_label') or projects[roots[0]].order_no)+' · '+projects[roots[0]].order_no)
            if summary:
                if received:receipts['CNY']=str(received)
                target['balances']=[]
                for code in sorted(set(amounts)|set(receipts)) or ['']:
                    billed=amounts.get(code)
                    actual=Decimal(str(receipts.get(code) or 0))
                    balance=max(Decimal(0),Decimal(str(billed))-actual) if billed is not None else None
                    target['balances'].append(dict(currency=code,amount=str(billed) if billed is not None else None,
                        received=format(actual,'.2f'),remaining=format(balance,'.2f') if balance is not None else None))
            if details:
                sources=members or [unit]
                if module!='translation':
                    sources=[price_references(item,module) for item in (unit.get('items') or sources)]
                target['references']=references(target,sources,plans)
            result.append(target)
    return result


def price_references(item,module):
    payload=item.get('payload') or {}
    adjustments=payload.get('settlement_adjustments') or []
    if not adjustments:
        return item
    if module=='interpretation':
        from interpretation_customer_finance import calculate
    else:
        from business_finance import totals as calculate
    original=calculate({**payload,'settlement_adjustments':[]})
    result={**item,'discounted_totals':{},'currency':'CNY'}
    for kind,prefix,manual in [('excl_tax','excl','adjusted_total'),('incl_tax','incl','adjusted_total_incl_tax')]:
        result['calculated_totals_'+kind]=base=original.get('totals_'+kind,{})
        for a in adjustments:
            if a.get('currency')!='CNY':continue
            result[manual]=a.get(prefix+'_amount')
            discount=a.get(prefix+'_discount')
            if discount is not None and base.get('CNY') is not None:
                result['discounted_totals'][kind]=str((Decimal(str(base['CNY']))*Decimal(str(discount))/100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
    return result


def references(target,members,plans):
    values=[]
    def add(label,value,net=False):
        if value is None:return
        amount=Decimal(str(value))
        if amount<=0:return
        values.append(dict(label=label,amount=format(amount,'.2f')))
        received=Decimal(target['received'])
        deposits=sum(Decimal(str(p.get('actual_amount') or 0)) for p in plans
                     if p.get('stage_type')=='deposit' and p.get('currency','CNY')=='CNY')
        if net and deposits!=received and 0<deposits<amount:
            add(label+'－已付定金',amount-deposits)
        if net and 0<received<amount:
            add(label+'－实收金额',amount-received)
    add('实际结算金额' if target['special'] else '应收金额',target['amount'],True)
    for key,label in [('billing_totals','项目计费金额' if len(members)==1 else '费用汇总'),
                      ('totals_excl_tax','不含税总价'),('totals_incl_tax','含税总价'),
                      ('calculated_totals_excl_tax','不含税原价'),('calculated_totals_incl_tax','含税原价'),
                      ('adjusted_totals','调整后金额')]:
        amounts=[(p.get(key) or {}).get('CNY') for p in members]
        if all(a is not None for a in amounts):
            add(label,sum(Decimal(str(a)) for a in amounts),True)
    for p in members:
        prefix=(p.get('order_no') or '')+' ' if len(members)>1 else ''
        if len(members)>1:add(prefix+'项目计费金额',(p.get('billing_totals') or {}).get('CNY'))
        if p.get('currency') not in (None,'CNY'):continue
        for kind,label in [('excl_tax','不含税'),('incl_tax','含税')]:
            add(prefix+label+'折后金额',(p.get('discounted_totals') or {}).get(kind),len(members)==1)
            add(prefix+label+'手工调整后金额',p.get('adjusted_total' if kind=='excl_tax' else 'adjusted_total_incl_tax'),len(members)==1)
    if len(members)>1:
        for kind,label in [('excl_tax','不含税'),('incl_tax','含税')]:
            for source,title in [('discounted_totals','折后金额'),('manual','手工调整后金额')]:
                values=[]
                changed=False
                for p in members:
                    value=(p.get(source) or {}).get(kind) if source!='manual' else p.get('adjusted_total' if kind=='excl_tax' else 'adjusted_total_incl_tax')
                    if value is not None and p.get('currency') in (None,'CNY'):
                        changed=True
                    else:
                        value=(p.get('totals_'+kind) or {}).get('CNY')
                    if value is None:break
                    values.append(Decimal(str(value)))
                if changed and len(values)==len(members):add(label+title+'合计',sum(values),True)
    mid=0
    for p in plans:
        if p.get('currency','CNY')!='CNY':continue
        stage=p.get('stage_type')
        if stage=='mid':mid+=1
        label=f'第{mid}次进度款' if stage=='mid' else STAGES.get(stage,'付款')
        add(label+' · 预定付款金额',p.get('planned_amount'))
        add(label+' · 实际付款金额',p.get('actual_amount'))
    add('实收金额',target['received'])
    return values


def already_booked(row, previous):
    return any(p.get('target') and p.get('account','gz_gf')==row.get('account','gz_gf')
               and (p.get('fingerprint')==row['fingerprint'] or row.get('serial') and row['serial']==p.get('serial'))
               for p in previous)


def match(row, options, previous, choice=None):
    if already_booked(row,previous):
        return dict(reason='重复流水，未重复登记',options=[])
    possible = [o for o in options if Decimal(o['amount'])==Decimal(row['amount'])
                and (o['date'] < row['at'][:10] if row.get('date_only') else o['date'] <= row['at'][:10]) and (not o['created'] or datetime.fromisoformat(o['created'])<=datetime.fromisoformat(row['at']))]
    occupied = {key for p in previous if p.get('target') for key in p['target']['roots']}
    available = sorted([o for o in possible if not o['paid'] and not occupied.intersection(o['roots'])],
                       key=lambda o:(o['date'],o['created'],o['key']),reverse=True)
    if not available:
        return dict(reason='已有付款登记，保留原记录' if possible else '没有交易时间前的同金额结算单元', options=[])
    target = next((o for o in available if o['key']==choice),None) if choice else available[0]
    if not target:
        raise HTTPException(409,'结算单元已变化，请刷新后重新核对')
    return dict(target=target,options=available,reason='同金额有多个结算单元' if len(possible)>1 else '')


def lock(db):
    if db.get_bind().dialect.name=='postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(261217001)'))
    refresh(db)


def resolve(db,user,row,previous,cache,choice=None):
    from models import Client
    name = row['payer']
    if name.endswith(('...','…')):
        name=name.rstrip('.…')+'...'
    if name not in cache:
        if None not in cache:
            directory = {}
            for uid, full in db.query(Client.id,Client.client_name):
                directory.setdefault(clean(full),[]).append(uid)
            cache[None] = directory
        clients = [] if name.endswith('...') else cache[None].get(name,[])
        if len(clients)!=1:
            prefix=name.rstrip('.…')
            suggestions=[full for full in cache[None] if len(prefix)>=4 and full.startswith(prefix)][:10]
            return dict(reason='客户全称未匹配或重名',options=[],suggestions=suggestions)
        db.query(Client.id).filter_by(id=clients[0]).with_for_update().one()
        cache[name] = candidates(db,user,clients[0])
    return {**match(row,cache[name],previous,choice),'matched_client':True}


def row_signature(cells):
    # 保留顺序、空列、空格和小数位，只剔除整行相同的记录。
    return tuple((c.get('text',''),c.get('colspan',1),c.get('rowspan',1)) for c in cells)


def repeated_lines(db,receipt,image,table):
    from finance_payment_screenshots import Receipt
    previous=[]
    for uid,stamp,results in db.query(Receipt.id,Receipt.created_at,Receipt.results).filter_by(
            account=receipt.account).order_by(Receipt.created_at.desc()).limit(4):
        for key,old in (results or {}).items():
            if not isinstance(old,dict) or not old.get('rows') or (uid==receipt.id and key==str(image)):
                continue
            previous.append((old.get('read_at') or stamp.isoformat(),old))
    known={row_signature(cells) for _,old in sorted(previous,key=lambda p:p[0],reverse=True)[:3]
           for cells in old['rows']}
    return {i for i,cells in enumerate(table['rows'],1) if row_signature(cells) in known}


def process(db,user,receipt,image,table,auto=True):
    lock(db)
    previous = list(records(db))
    cache = {}
    entries = list(receipt.results.get(KEY,[]))
    duplicates=repeated_lines(db,receipt,image,table)
    table['read_at']=now().isoformat()
    parsed = parse(table) if auto else (dict(line=i,reason='待人工录入流水') for i,cells in enumerate(table['rows'],1)
              if any(clean(c.get('text')) for c in cells))
    for item in parsed:
        item.update(image=str(image),account=receipt.account,operator=str(user.id),processed_at=now().isoformat())
        if item['line'] in duplicates:
            item.update(excluded=True,reason='与同账户前三次读取整行重复')
        elif item.get('fingerprint'):
            item.update(resolve(db,user,item,previous,cache))
        previous.append(item)
        entries.append(item)
    if not any(item['image']==str(image) for item in entries):
        entries.append(dict(image=str(image),line=0,reason='未识别有效进账，请检查对方户名、交易时间及收入列'))
    receipt.results = {**receipt.results,KEY:entries}
    refresh(db)


def inputs(row, data):
    if row.get('fingerprint'):
        return {**row,'match_name':clean(data.get('match_name') or row['payer'])}
    cells=[data.get(k) or '' for k in ('payer','at','amount')]
    table={'rows':[[{'text':v} for v in group] for group in (['对方户名','交易时间','收入金额'],cells)]}
    entry=next(parse(table),{})
    if not entry.get('fingerprint'):
        raise HTTPException(422,'请填写客户全称、有效交易日期和正数人民币收入金额')
    return {**row,**entry,'counterparty':row.get('counterparty',''),'line':row['line'],'serial':row.get('serial',''),'manual_input':True}


def options_for(db,user,row,previous):
    from models import Client
    ids=[uid for uid,name in db.query(Client.id,Client.client_name) if clean(name)==clean(row.get('match_name') or row['payer'])]
    if len(ids)!=1:
        raise HTTPException(422,'未唯一匹配客户，请核对客户全称')
    if already_booked(row,previous):
        raise HTTPException(409,'该流水已登记，请勿重复入账')
    result=[]
    for o in candidates(db,user,ids[0],True):
        if o['full'] or o['date']>row['at'][:10] or (o['created'] and
            (o['created'][:10]>row['at'][:10] if row.get('date_only') else datetime.fromisoformat(o['created'])>datetime.fromisoformat(row['at']))):
            continue
        def diff(ref):
            return abs(Decimal(ref['amount'])-Decimal(row['amount']))
        for ref in o['references']:
            ref['gap']=format(diff(ref),'.2f')
        o['references'].sort(key=diff)
        o['gap']=format(abs(Decimal(o['remaining'])-Decimal(row['amount'])),'.2f')
        o['signature']=sha256(str((o['key'],o['roots'],o['client'],o['period'],o['amount'],o['received'])).encode()).hexdigest()
        result.append(o)
    return sorted(result,key=lambda o:(o['paid'],Decimal(o['gap'])))


def review(db,user,receipt,image,line,choice,version,action='review',stage='full',difference_reason='',**data):
    lock(db)
    entries = list(receipt.results.get(KEY,[]))
    i = next((i for i,r in enumerate(entries) if r['image']==str(image) and r['line']==line),None)
    if i is None:
        if str(image) not in receipt.results or action not in ('options','manual'):
            raise HTTPException(422,'请检查截图及行号')
        i=len(entries)
        entries.append(dict(image=str(image),line=line))
    before=entries[i]
    if before.get('reviewed_at','')!=version:
        raise HTTPException(409,'已由其他人处理，请刷新')
    previous = [r for r in records(db) if (r['receipt'],r.get('image'),r.get('line'))!=(str(receipt.id),str(image),line)]
    db.info['incoming_rows']=previous
    db.info.pop('incoming_index',None)
    row = {**before,'account':receipt.account}
    result = dict(target=None,reason='',options=[],resolution='已取消核对',stage=stage,difference_reason='')
    if action in ('exclude','restore'):
        if row.get('target'):
            raise HTTPException(409,'请先取消该笔核对')
        result.update(excluded=action=='exclude',reason='人工剔除' if action=='exclude' else '已恢复，待核对',
                      resolution='人工剔除' if action=='exclude' else '恢复行')
    elif row.get('excluded'):
        raise HTTPException(409,'该行已剔除，请先恢复')
    elif action in ('manual','options'):
        row=inputs(row,data)
        choices=options_for(db,user,row,previous)
        if action=='options':
            refresh(db)
            return choices
        target=next((o for o in choices if o['key']==choice and o['signature']==data.get('signature')),None)
        if not target:
            raise HTTPException(409,'结算单元或付款金额已变化，请重新匹配')
        amount=Decimal(row['amount'])
        remaining=Decimal(target['amount'])-Decimal(target['received'])
        if stage not in STAGES or stage in ('deposit','full') and target['paid']:
            raise HTTPException(422,'已有付款记录，请选择进度款或尾款')
        if stage in ('deposit','mid') and amount>=remaining:
            raise HTTPException(422,'达到或超过待收金额，请选择全款或尾款')
        if stage in ('full','final') and amount!=remaining and not difference_reason.strip():
            raise HTTPException(422,'请填写付款差额原因')
        target.pop('references')
        result.update(target=target,matched_client=True,resolution='人工核对',difference_reason=difference_reason.strip())
    elif action=='retry':
        if receipt.account not in ('gz_gf','sh_gf','sz_pa_mobile') or not row.get('fingerprint') or row.get('manual_input') or row.get('target'):
            raise HTTPException(422,'请先撤销已有登记，人工录入的流水请使用人工匹配')
        result.update(resolve(db,user,row,previous,{}))
        result.update(resolution='重新核对',processed_at=now().isoformat())
    elif action=='review' and choice:
        original=next((o for o in row.get('options',[]) if o['key']==choice),None)
        if not original:
            raise HTTPException(409,'请从原核对候选中选择结算单元')
        result=resolve(db,user,row,previous,{},choice)
        if not result.get('target') or any(original[field]!=result['target'][field] for field in ('roots','period','client','amount')):
            raise HTTPException(409,'结算单元内容已变化，请重新核对')
        result.update(reason='',resolution='人工核对',stage='full')
    history = row.get('history',[])+[{k:v for k,v in before.items() if k not in ('history','options')}]
    entries[i] = {**row,**result,'history':history,'reviewer':None if action=='retry' else user.full_name or user.username,
                  'reviewer_id':str(user.id),'reviewed_at':now().isoformat()}
    receipt.results={**receipt.results,KEY:entries}
    refresh(db)
    return entries[i]


def board_entry(db,board):
    return grouped(r for r in records(db) if board and (r.get('target') or {}).get('board')==str(board))


def special_entry(db,client,month,period):
    rows=[]
    for row in records(db):
        target=row.get('target') or {}
        if (target.get('special') and target['module']=='translation' and target['client']==str(client)
                and month in target['period'] and (not isinstance(period,int) or f'第{period}期' in target['period'])):
            rows.append(row)
    return grouped(rows)


def preserve(db,uid,payload,before):
    if str(uid) not in index(db):
        if ' · 交易时间 ' in ((payload.get('payment_registration') or {}).get('confirmation') or {}).get('receipt_proofs',''):
            raise HTTPException(409,'进账核对已调整，请刷新付款信息')
        return False
    # 保存其他收费字段时，不把系统核对产生的付款复制到手工付款记录。
    payload['payment_registration']=before.get('payment_registration')
    for key in ('payments','payment_status','payment_note'):
        if key in before.get('settlement',{}):
            payload['settlement'][key]=before['settlement'][key]
        else:
            payload['settlement'].pop(key,None)
    return True
