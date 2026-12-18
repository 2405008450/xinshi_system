"""进账核对。区分新增收款和关联已登记的实收，改配时不复制、删除人工付款。"""
import re
import unicodedata
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import inspect, text
from chat_time import now
from icbc_matching import (BOC_ACCOUNTS, PERSONAL, SINGLE_RECEIPT, WALLETS, WECHAT, mobile_parser, masked_clients,
                           confirm_registration, registration_options, resolve_personal, currency_unit)
from icbc_receipt import _time as mobile_time
from boc_receipt import boc_fingerprint, SUPPORTED_CURRENCIES, _income as mobile_amount
from payment_screenshot_table import bank_fields, unclear_income_label
from payment_receipt_remarks import attach_remarks
from payment_receipt_accounts import attach_accounts
from receipt_amount import CURRENCY, amount as receipt_amount

ACCOUNT = '（广州总公司）广发网银'
KEY = '_incoming'
ZONE = timezone(timedelta(hours=8))
MODULES = dict(translation='笔译', interpretation='口译', annotation='标注', recruitment='招聘')


def clean(value):
    return ''.join(unicodedata.normalize('NFKC', str(value or '')).split())


def _merged_amount_header(fields):
    return (any('交易时间' in cell or '交易日期' in cell for cell in fields)
            and any('收入' in cell and '支出' in cell for cell in fields))


def needs_column_recovery(table):
    """旧版表仅保留文字，收支同列时必须取原图按坐标重读。"""
    return isinstance(table,dict) and any(
        _merged_amount_header([bank_fields(c.get('text','')) for c in row])
        for row in table.get('rows',[])
    )


def _web_party(text):
    """平安的对方账号和户名上下排列。账号缺失时也不能把纯数字当成户名。"""
    parts = [clean(s) for s in text.splitlines() if clean(s)]
    number = ''
    if parts and re.fullmatch(r'[\d*Xx•·….-]+', parts[0]):
        number = parts.pop(0)
    return number, ''.join(parts)


def parse(table):
    headers = {}
    merged = False
    web = table.get('layout') == 'pingan_web'
    for n, row in enumerate(table['rows'], 1):
        cells = [clean(c.get('text')) for c in row]
        fields = [bank_fields(c) for c in cells]
        if (web and n==1) or (not web and (any('对方户名' in cell for cell in fields) or
                any('交易时间' in cell for cell in fields) and any('收入' in cell for cell in fields))):
            headers = {}
            merged = (_merged_amount_header(fields) or any(unclear_income_label(c) for c in cells)
                      or sum('收入' in cell for cell in fields)>1 or sum('币种' in cell for cell in fields)>1)
            for i, cell in enumerate(cells):
                key = fields[i][0] if len(fields[i])==1 else re.sub(
                    r'\((?:元|人民币|人民币元|CNY)\)$', '', cell.strip('↑↓→←▲▼⇅↕:'))
                headers.setdefault(cell if web else key, []).append(i)
            continue
        if not headers or not any(cells):
            continue

        def get(*names, money=False):
            indexes = [i for name in names for i in headers.get(name, [])]
            if len(indexes)!=1 or indexes[0]>=len(cells):
                return ''
            if money:
                return unicodedata.normalize('NFKC',str(row[indexes[0]].get('text') or '')).strip()
            return cells[indexes[0]]

        number, name = get('对方账号','对方账户'), get('对方户名')
        if web:
            number, name = _web_party(get('对方账号/户名',money=True))
        stamp = get('交易时间')
        day = get('交易日期')
        if day and not stamp:
            stamp = day
        elif day and not re.match(r'^20\d\d[-/.年]?\d\d[-/.月]?\d\d', stamp):
            stamp = day + stamp
        if merged or n in table.get('uncertain',[]):
            reason='请核实平安手机流水的账号、币种和收入金额' if table.get('layout')=='pingan_mobile' else '请核实收支列及金额'
            yield dict(line=n,payer=name,counterparty=number,reason=reason)
            continue
        raw = get('贷方发生额','收入金额','贷方金额','收入','入账金额','存入金额','贷方','收入金额(+)',money=True)
        expense = get('借方发生额','支出金额','借方金额','支出',money=True)
        if (raw and expense and not re.fullmatch(r'[-—–]+',expense)
                and receipt_amount(expense, allow_zero=True)!='0.00'
                and not re.fullmatch(r'[-—–]+|0+(?:\.0+)?',raw)):
            yield dict(line=n,payer=name,counterparty=number,reason='请核实收支列及金额')
            continue
        direction = get('借贷标志','借贷方向','收支类型','交易方向','收支方向','借贷')
        if direction in ('借','借方','支出','转出','付款','付','D'):
            continue
        if not raw:
            raw = get('交易金额','发生额','金额',money=True)
            if not raw and get('借方发生额','支出金额','借方金额','支出'):
                continue
            if direction not in ('贷','贷方','收入','转入','收款','收','C') and not re.match(rf'^{CURRENCY}?\s*\+',raw,re.I):
                raw = ''
        if re.match(rf'^{CURRENCY}?\s*[-−–—]',raw,re.I):
            continue
        try:
            amount = receipt_amount(raw,allow_zero=True)
            if ((not name and not web) or len(cells)!=sum(map(len, headers.values())) or
                    any(c.get('colspan',1)!=1 or c.get('rowspan',1)!=1 for c in row)
                    or get('币种','交易币种') not in ('','CNY','人民币','人民币元','RMB')
                    or amount is None):
                raise ValueError
            if amount == '0.00':
                continue
            digits = re.sub(r'[-./年月日: T]', '', stamp)
            if not re.fullmatch(r'20\d{6}(?:\d{4}(?:\d\d)?)?',digits) or (web and len(digits)<12):
                raise ValueError
            if day and re.sub(r'[-./年月日]', '', day) != digits[:8]:
                raise ValueError
            when = datetime.strptime(digits.ljust(14,'0'),'%Y%m%d%H%M%S').replace(tzinfo=ZONE)
            if when > now():
                raise ValueError
        except (ValueError, ArithmeticError):
            yield dict(line=n, payer=name, counterparty=number, reason='请核对表头、交易时间、币种及收入金额')
            continue
        if web:
            reason = ''
            if get('冲正标志') not in ('', '-', '—', '–', '否', '无', '正常', '未冲正', '0'):
                reason = '存在冲正标志，请核实原交易'
            elif len(name)<2 or re.search(r'[*•]|\.{2,}|…', name):
                reason = '对方户名不完整，请核对原图'
            if reason:
                yield dict(line=n,payer=name,counterparty=number,reason=reason,at=when.isoformat(),amount=amount)
                continue
        serial = get('交易流水号','流水号','银行流水号','交易序号')
        fingerprint = sha256(f'{name}|{when.isoformat()}|{amount}'.encode()).hexdigest()
        yield dict(line=n,payer=name,counterparty=number,date_only=len(digits)==8,at=when.isoformat(),amount=amount,serial=serial,fingerprint=fingerprint)


def records(db):
    from finance_payment_screenshots import Receipt
    if db.info.get('incoming_tx') is not None and db.info['incoming_tx'] is db.get_transaction():
        return db.info['incoming_rows']
    rows = []
    if inspect(db.connection()).has_table(Receipt.__tablename__):
        for uid, key, entries in db.query(Receipt.id, Receipt.account, Receipt.results[KEY]):
            rows.extend(dict(entry, receipt=str(uid), account=key) for entry in entries or [])
    _refresh_deposit_amounts(rows)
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
        if target and not row.get('registered_link'):
            for root in target['roots']:
                result.setdefault(str(root),[]).append(row)
    result={k:grouped(v) for k,v in result.items()}
    db.info['incoming_index'] = (rows,result)
    return result


def parts(row):
    return row.get('_parts', [row])


def grouped(rows):
    rows = sorted(rows, key=lambda r: r['at'])
    if not rows:
        return None
    full = next((r for r in rows if possible_deposit_refund(r)), None)
    result = {**(full or rows[-1]), '_parts': rows}
    if full:
        result.update(refund_fields(full))
    return result


def possible_deposit_refund(row):
    return bool(row and (row.get('target') or {}).get('possible_deposit_refund')
                and row.get('stage', 'full') == 'full' and not row.get('registered_link'))


def _refresh_deposit_amounts(rows):
    """撤销或改配定金流水时，重算当前提示和累计实收。保留入账时的原始快照。"""
    affected = [r for r in rows if possible_deposit_refund(r)
                and Decimal(r['target'].get('incoming_deposit_amount') or 0)]
    if not affected:
        return
    deposits = defaultdict(Decimal)
    for r in rows:
        target = r.get('target')
        if target and target.get('key') and r.get('stage') == 'deposit' and not r.get('registered_link'):
            deposits[target['key'], r.get('currency') or 'CNY'] += Decimal(r['amount'])
    for r in affected:
        target = r['target']
        active = deposits[target['key'], r.get('currency') or 'CNY']
        original = Decimal(target['incoming_deposit_amount'])
        if active == original:
            continue
        actual = Decimal(target['deposit_amount']) - original + active
        value = format(actual, '.2f')
        r['target'] = dict(target, deposit_amount=value, prior_received=value,
                           incoming_deposit_amount=format(active, '.2f'), received=value,
                           remaining=format(max(0, Decimal(target['amount']) - actual), '.2f'))
        if actual <= 0:
            r['target'].pop('possible_deposit_refund', None)


def refund_fields(row):
    if not possible_deposit_refund(row):
        return {}
    from payment_deposit_refund import refund_fields as fields
    target = row['target']
    flags = fields(target)
    if target.get('board'):
        flags['deposit_refund_board'] = target['board']
    return flags


def account(row):
    from finance_payment_screenshots import ACCOUNTS
    return next((g[row['account']] for g in ACCOUNTS.values() if row.get('account') in g), ACCOUNT)


def payment_method(row):
    return PERSONAL.get(row.get('account')) or account(row)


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
    if row.get('amount_only'):
        check += ' · 仅金额匹配 · 原对方户名 '+row['payer']
    if row.get('match_note'):
        check += ' · 匹配说明 '+row['match_note']
    if possible_deposit_refund(row):
        check += ' · 可能需退定金 '+(row.get('currency') or 'CNY')+' '+row['target']['deposit_amount']
    return f"{account(row)} · 交易时间 {at} · {row['target']['period']}账期款项 · {stage} {row.get('currency') or 'CNY'} {row['amount']} · {check}" + reason + (' · 需人工核对' if row.get('reason') else '')


def timing(row):
    return dict(date=row['at'][:10],time=None if row.get('date_only') else row['at'][11:19])


def confirmation(row):
    full = next((r for r in reversed(parts(row)) if r.get('stage','full')=='full'), None)
    payment = full or row
    return dict(incoming_matched=True,is_paid=True,payment_option='full' if full else 'deposit',
                full_payment_amount=full['amount'] if full else None,
                full_payment_currency=payment.get('currency') or 'CNY',payment_account=payment_method(payment),mismatch_reason=payment.get('difference_reason',''),
                receipt_proofs='\n'.join(map(memo,parts(row))),payment_timing=timing(payment),**refund_fields(payment))


def registration(row, base=None):
    from uuid import uuid5, NAMESPACE_URL
    base = base or {}
    original = base.get('confirmation') or {}
    original_currency = (original.get('full_payment_currency') if original.get('full_payment_source')=='details' else None) or 'CNY'
    payments = [dict(p, currency=p.get('currency') or original_currency) for p in base.get('payments',[])]
    for r in parts(row):
        kind = r.get('stage','full')
        if kind=='full':
            continue
        currency = r.get('currency') or 'CNY'
        slot = next((p for p in payments if p.get('stage_type')==kind and p.get('actual_amount') is None
                     and p['currency']==currency and (p.get('planned_amount') is None
                     or Decimal(str(p['planned_amount']))==Decimal(r['amount']))), None)
        if slot is None:
            slot = dict(id=str(uuid5(NAMESPACE_URL,r.get('account','gz_gf')+':'+r['fingerprint'])),stage_no=len(payments)+1,
                        stage_type=kind,planned_amount=None,currency=currency,proofs='')
            payments.append(slot)
        slot.update(incoming_matched=True,actual_amount=r['amount'],payment_time=r['at'],payment_timing=timing(r),
                    payment_method=payment_method(r),receipt_proofs=memo(r))
    return {**base,'confirmation':{**(base.get('confirmation') or {}),**confirmation(row)},
            'payments':payments,'full_payment_received_on':row['at'][:10] if status(row)=='full' else None}


def project_payment(db,uid,payload):
    from business_finance_payment import registration as original
    from icbc_payment_reviews import with_project_reviews
    row = index(db).get(str(uid))
    if not row:
        base = payload.get('payment_registration')
        reviewed = with_project_reviews(db, uid, base)
        return payload if reviewed is base else {**payload, 'payment_registration':reviewed}
    payments = list(payload['settlement'].get('payments') or [])
    for r in parts(row):
        if str(uid)==r['target']['roots'][0]:
            kind=r.get('stage','full')
            payments.append(dict(amount=r['amount'],currency=r.get('currency') or 'CNY',received_on=r['at'][:10],
                                 stage_type='tail' if kind=='final' else kind,note=memo(r)))
    state = status(row)
    return {**payload,'settlement':{**payload['settlement'],'payments':payments,
            'payment_status':'partial' if state=='mid' else state},
            'payment_registration':with_project_reviews(db, uid, registration(row,original(payload)))}


NO_PROJECTS = '已匹配客户，但系统中没有该客户的项目'
NO_AMOUNT_MATCH = '没有交易时间前的同金额结算单元'


def project_models():
    from models import TranslationProject
    from project_customer_finance import MODELS
    from interpretation_models import InterpretationProject
    return {**MODELS,'translation':TranslationProject,'interpretation':InterpretationProject}


def clients_with_projects(db, ids):
    """核实项目本身，不受交易日期、是否已付款、币种或计价完整度影响。"""
    from sqlalchemy import select, union_all
    from models import SubClient
    if not ids:
        return set()
    queries = []
    for model in project_models().values():
        queries.append(select(model.client_id).where(model.client_id.in_(ids)))
        queries.append(select(SubClient.parent_client_id).select_from(model)
                       .join(SubClient, model.sub_client_id == SubClient.id)
                       .where(SubClient.parent_client_id.in_(ids)))
    return set(db.scalars(union_all(*queries)))


SIMILAR_NAME = '客户名称近似，需人工核实后登记'
UNKNOWN_NAME = '系统中无法查到该客户的全称'
LEGACY_UNKNOWN_NAME = '系统中无法查到该客户'
DUPLICATE_NAME = '系统中有同名客户，无法唯一确定，请人工核实'


def client_key(name):
    """仅匹配时忽略空白和大小写，保留原始流水、客户档案和交易指纹。"""
    return clean(name).casefold()


class ClientDirectory(dict):
    """按全称与英文全称索引，同一客户的两个名称只算一份。"""
    def __init__(self, rows):
        super().__init__()
        self.full_names = {}
        for uid, full, english in rows:
            self.full_names[str(uid)] = full or english
            for key in {client_key(full), client_key(english)} - {''}:
                self.setdefault(key, []).append(uid)


def client_full_name(directory, uid, default):
    return getattr(directory, 'full_names', {}).get(str(uid)) or default


def client_directory(db):
    from models import Client
    return ClientDirectory(db.query(Client.id, Client.client_name, Client.english_name))


def similar_names(payer, directory):
    """按较长名称计，至少八成字符按原顺序匹配，每个位置只计一次。"""
    name = client_key(payer)
    if not name or directory.get(name):
        return []
    masks = {}
    for i, char in enumerate(name):
        masks[char] = masks.get(char, 0) | (1 << i)
    hits = {}
    for full, ids in directory.items():
        if len(ids) != 1:
            continue
        other = full.casefold()
        length = max(len(name), len(other))
        if abs(len(name)-len(other))*5 > length:
            continue
        # 位集计算最长公共子序列，避免为每个客户构建二维数组。
        bits = 0
        for char in other:
            union = bits | masks.get(char, 0)
            bits = union & ~(union - ((bits << 1) | 1))
        count = bits.bit_count()
        if count*5 >= length*4:
            uid = ids[0]
            previous = hits.get(uid)
            if not previous or count * previous['length'] > previous['matched'] * length:
                hits[uid] = dict(name=client_full_name(directory, uid, full), matched=count,
                                 length=length, percent=count*100//length)
    return sorted(hits.values(), key=lambda hit: (-hit['matched']/hit['length'], hit['name']))


def unmatched_name(name, directory):
    name = client_key(name)
    hits = similar_names(name, directory)
    prefix = name.rstrip('.…')
    suggestions = []
    if not hits and len(prefix) >= 4:
        suggestions = list(dict.fromkeys(client_full_name(directory, uid, full)
                          for full, ids in directory.items() if full.startswith(prefix) for uid in ids))[:10]
    reason = SIMILAR_NAME if hits else UNKNOWN_NAME
    if len(directory.get(name, [])) > 1:
        reason = DUPLICATE_NAME
    elif directory.get(name):
        reason = '客户已找到，请重新核对'
    return dict(reason=reason, similar=hits,
                matched_client=False, options=[], suggestions=suggestions)


def incoming_display_rows(db):
    # 老流水按当前项目重新判断提示，不写回凭证、不触发入账。
    rows = list(records(db))
    pending = {i:client_key(r.get('payer')) for i,r in enumerate(rows)
               if r.get('matched_client') and not r.get('target') and not r.get('excluded')
               and r.get('reason') in (NO_AMOUNT_MATCH, NO_PROJECTS)}
    unresolved = {i:client_key(r.get('payer')) for i,r in enumerate(rows)
                  if not r.get('target') and not r.get('excluded') and r.get('reason') in (UNKNOWN_NAME,LEGACY_UNKNOWN_NAME,SIMILAR_NAME,DUPLICATE_NAME,'客户全称未匹配或重名')}
    if not pending and not unresolved:
        return rows
    directory = client_directory(db)
    hints = {name:unmatched_name(name,directory) for name in set(unresolved.values())}
    for i,name in unresolved.items():
        rows[i] = {**rows[i], **hints[name]}
    matches = {name:directory[name][0] for name in set(pending.values()) if len(directory.get(name,[]))==1}
    found = clients_with_projects(db, {uid for uid in matches.values() if uid})
    for i,name in pending.items():
        uid = matches.get(name)
        missing = bool(uid and uid not in found)
        rows[i] = dict(rows[i], no_projects=missing, reason=NO_PROJECTS if missing else NO_AMOUNT_MATCH)
    return rows


def paid_notice(unit):
    return {k:unit[k] for k in ('key','label','period','date','balances')}


def _amount_lookup_allowed(row, directory):
    name = client_key(row.get('payer'))
    return bool(row.get('account') not in PERSONAL and name and (name.endswith(('...', '…')) or len(directory.get(name, [])) != 1)
                and client_key(row.get('match_name') or name) == name)


def _amount_index(units, previous):
    """只索引单币种人民币、金额完整、尚无任何收款登记的结算单元。"""
    occupied = {key for r in previous if r.get('target') for key in r['target']['roots']}
    result = defaultdict(list)
    for unit in units:
        if unit['paid'] or unit['full'] or occupied.intersection(unit['roots']):
            continue
        if 'balances' in unit:
            balances = unit['balances']
            if len(balances) != 1 or balances[0]['currency'] != 'CNY' or balances[0]['amount'] is None:
                continue
        amount = Decimal(unit['amount'])
        if amount > 0:
            result[amount].append(unit)
    return result


def _amount_hits(row, by_amount):
    # 银行只给日期时，不推断当天的先后次序。
    at = datetime.fromisoformat(row['at'])
    for unit in by_amount.get(Decimal(row['amount']), ()):
        if unit['date'] > row['at'][:10] or (row.get('date_only') and unit['date'] == row['at'][:10]):
            continue
        if unit['created'] and datetime.fromisoformat(unit['created']) >= at:
            continue
        yield unit


def paid_notices(db,user,*,include_amount=False):
    """同一次台账查询统计全款记录和户名未命中的同额候选。查询不改变入账状态。"""
    entries = [r for r in records(db) if r.get('fingerprint') and not r.get('excluded')]
    empty = dict(paid={}, amount_matches={}) if include_amount else {}
    if not entries:
        return empty
    directory = client_directory(db)
    owners = {}
    unresolved = []
    booked = [r for r in entries if r.get('target')]
    booked_keys = {key for r in booked for key in _transaction_keys(r)}
    for row in entries:
        if row.get('account') in PERSONAL:
            continue
        name = row.get('match_name') or row['payer']
        ids = directory.get(client_key(name), [])
        if len(ids)==1:
            owners[name] = ids[0]
        if (include_amount and not row.get('target') and _amount_lookup_allowed(row,directory)
                and booked_keys.isdisjoint(_transaction_keys(row))):
            unresolved.append(row)
    if not owners and not unresolved:
        return empty
    ids = set(owners.values())
    grouped = {str(uid):[] for uid in ids}
    units = candidates(db,user,next(iter(ids)) if len(ids)==1 and not unresolved else None,summary=True)
    for unit in units:
        if unit['full'] and unit['client'] in grouped:
            grouped[unit['client']].append(paid_notice(unit))
    paid = {name:sorted(grouped[str(uid)],key=lambda u:u['date'],reverse=True)
            for name,uid in owners.items() if grouped[str(uid)]}
    if not include_amount:
        return paid
    matches = {}
    if unresolved:
        by_amount = _amount_index(units,booked)
        for row in unresolved:
            count = sum(1 for _ in _amount_hits(row,by_amount))
            if count:
                matches[f"{row['receipt']}/{row['image']}/{row['line']}"] = count
    return dict(paid=paid, amount_matches=matches)


def _translation_plans(db, projects):
    """批量读取核对所需的付款金额，沿用付款窗口的期次顺序和进账记录。"""
    from models import FinancePayment, FinanceRecord
    from translation_payment_confirmation import attach

    plans = defaultdict(list)
    rows = (db.query(FinanceRecord.project_id, FinancePayment.id, FinancePayment.stage_type,
                     FinancePayment.stage_no, FinancePayment.planned_amount, FinancePayment.actual_amount,
                     FinancePayment.payment_time)
            .join(FinancePayment, FinancePayment.finance_id == FinanceRecord.id)
            .filter(FinanceRecord.project_id.in_([p.id for p in projects.values()]))
            .order_by(FinanceRecord.project_id, FinancePayment.stage_no, FinancePayment.id))
    for root, uid, stage, number, planned, actual, payment_time in rows:
        plans[str(root)].append(dict(id=str(uid), stage_type=stage, stage_no=number,
                                     planned_amount=planned, actual_amount=actual, payment_time=payment_time))
    # 多期付款可自定义顺序；旧数据也可能按阶段各自从 1 编号。
    with_details = [projects[root] for root, items in plans.items()
                    if len(items) > 1 or any(p['actual_amount'] and not p['payment_time'] for p in items)]
    if with_details:
        attach(db, with_details)
        stages = {'deposit': 0, 'mid': 1, 'final': 2}
        for project in with_details:
            items = plans[str(project.id)]
            timings = project.payment_confirmation.get('payment_details_timing') or {}
            for item in items:
                if item['id'] in timings:
                    item['payment_timing'] = timings[item['id']]
            if any(p['stage_no'] != i for i, p in enumerate(items, 1)):
                items.sort(key=lambda p: (stages.get(p['stage_type'], 3), p['stage_no'], p['id']))
            order = {uid: i for i, uid in enumerate(project.payment_confirmation.get('payment_detail_order', []))}
            if order:
                items.sort(key=lambda p: order.get(p['id'], len(order)))
    linked = index(db)
    for root in projects:
        if root in linked:
            plans[root] = registration(linked[root], {'payments': plans[root]})['payments']
    return plans


def _board_plans(db, module, units):
    """口译、标注、招聘共用客户工作区。按台账的客户、项目类型和有效单号读取。"""
    from interpretation_board_payments import initial
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance

    wanted = {(str(u['client_id']), u['ledger_board_id']) for u in units
              if u.get('client_id') and u.get('ledger_board_id')}
    if not wanted:
        return {}
    plans = {}
    clients = {UUID(client) for client, _ in wanted}
    for client, boards in db.query(Finance.client_id, Finance.payload['_oral_workspace']['boards']).filter(
            Finance.client_id.in_(clients)):
        for board in boards or []:
            key = (str(client), board['id'])
            if key in wanted and board['status'] == 'active' and board['group'].startswith(module + ':'):
                plans[key] = initial(db, board, {'boards': boards})['payments']
    return plans


def _prior_payments(plans):
    """只采纳原币实付。合并订单的同一笔进账会映射到多个根项目，按明细 ID 只计一次。"""
    from annotation_progress_time import business_datetime
    deposits = Decimal(0)
    incoming_deposits = Decimal(0)
    paid = Decimal(0)
    progress = False
    seen, currencies, times = set(), set(), []
    for p in plans:
        value = Decimal(str(p.get('actual_amount') or 0))
        if not value:
            continue
        key = p.get('id')
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        stage = p.get('stage_type')
        if value < 0 or stage not in ('deposit','mid'):
            return {}
        currencies.add(p.get('currency') or 'CNY')
        paid += value
        if stage == 'mid':
            progress = True
        else:
            deposits += value
            if p.get('incoming_matched'):
                incoming_deposits += value
        timing = p.get('payment_timing') or {}
        stamp = p.get('payment_time')
        if timing.get('date'):
            stamp = timing['date'] + 'T' + (timing.get('time') or '00:00:00')
        elif timing.get('end'):
            stamp = timing['end']
        if stamp:
            try:
                times.append(business_datetime(stamp if isinstance(stamp, datetime) else datetime.fromisoformat(stamp)))
            except (TypeError, ValueError):
                return {}
    if not paid or len(currencies) != 1:
        return {}
    return dict(deposit_currency=currencies.pop(),deposit_amount=format(deposits,'.2f'),
                prior_received=format(paid,'.2f'),has_progress=progress,prior_at=max(times).isoformat() if times else '',
                incoming_deposit_amount=format(incoming_deposits,'.2f'))


PROGRESS_REVIEW = '该结算单元已有进度款，收到整笔应收金额，请人工核实'


def prior_match(row, unit, occupied):
    """同客户、同一个结算单元且实收均为定金时，才允许再按应收全额登记。"""
    if (unit.get('full') or unit.get('deposit_currency') != (row.get('currency') or 'CNY')
            or Decimal(unit['amount']) != Decimal(row['amount'])):
        return None
    if any(p['target']['key']!=unit['key'] or p.get('stage','full') not in ('deposit','mid')
           or (p.get('currency') or 'CNY') != unit['deposit_currency'] for p in occupied):
        return None
    if unit['has_progress'] or any(p.get('stage')=='mid' for p in occupied):
        return 'progress'
    if unit.get('prior_at') and datetime.fromisoformat(unit['prior_at']) > datetime.fromisoformat(row['at']):
        return None
    if (Decimal(unit['deposit_amount']) > 0
            and Decimal(unit['received']) == Decimal(unit['deposit_amount'])
            and Decimal(unit['received']) < Decimal(unit['amount'])):
        return 'deposit'
    return None


def candidates(db,user,client_id=None,details=False,*,summary=False,on_unit=None):
    from invoice_settlement_units import ledger
    from annotation_progress_time import business_datetime
    from translation_revenue import order_date
    models = project_models()
    result = []
    for module, label in MODULES.items():
        units = ledger(db,user,module,client_id=client_id)
        ids = {UUID(str(k)) for u in units for k in u['ledger_root_ids']}
        if not ids:
            continue
        model = models[module]
        projects = {str(p.id):p for p in db.query(model).filter(model.id.in_(ids))}
        # 自动核对也要查到已登记的定金与进度款，付款状态本身可能只代表预定。
        check_units = units if details else [u for u in units if u.get('invoice_scope')=='special'
            or u.get('payment_status') not in (None,'unpaid','unrecorded')
            or u.get('ledger_payment_label') not in (None,'未付款') or any(
                Decimal(str(v or 0)) for v in (u.get('ledger_received_totals') or {}).values())]
        check_roots = {str(k) for u in check_units for k in u['ledger_root_ids']}
        translation_plans = (_translation_plans(db, {k:projects[k] for k in check_roots if k in projects})
                             if check_roots and module == 'translation' else {})
        board_plans = _board_plans(db, module, check_units) if module != 'translation' else {}
        special_payments = {}
        special_boards = {}
        if module != 'translation':
            members = [p for u in units if u.get('invoice_scope') == 'special' for p in u.get('audit_projects') or []]
            if members:
                from interpretation_board_payments import ledger_units
                boards, _ = ledger_units(db, members, module, include_individual=True)
                special_boards = {(b['client_id'], b['id']): b for b in boards}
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
            eligible = set(amounts)=={'CNY'} and amounts['CNY'] is not None
            if not summary and not eligible:
                continue
            dates = [order_date(projects[k])[0] for k in roots]
            if not all(dates):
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
                # 特殊结算的收款按工作区和本单进账计算，不能再叠加台账投影。
                receipts = {}
                if client not in special_payments:
                    owner = workspace(db,UUID(str(client)))
                    special_payments[client] = (owner.payload.get('special_payments') or {}) if owner else {}
                states = special_payments[client]
                for key,data in states.items():
                    month,_,part=key.partition(':')
                    if month not in unit['ledger_months'] or (numbers and part!='0' and part not in numbers):
                        continue
                    conf = data.get('confirmation') or {}
                    group_currency = conf.get('full_payment_currency') if conf.get('full_payment_source')=='details' else None
                    plans.extend(dict(p,currency=p.get('currency') or group_currency or 'CNY')
                                 for p in data.get('payments',[]))
                    paid |= bool(conf.get('is_paid'))
                    full |= bool(conf.get('is_paid') and conf.get('payment_option')=='full')
                    if conf.get('payment_option')=='full' and conf.get('is_paid') and conf.get('full_payment_source')!='details':
                        code=conf.get('full_payment_currency') or 'CNY'
                        receipts[code]=Decimal(str(receipts.get(code) or 0))+Decimal(str(conf.get('full_payment_amount') or 0))
                for p in plans:
                    code=p.get('currency') or 'CNY'
                    receipts[code]=Decimal(str(receipts.get(code) or 0))+Decimal(str(p.get('actual_amount') or 0))
                linked = board_entry(db,unit['ledger_board_id'])
                if linked:
                    plans = registration(linked, {'payments':plans})['payments']
                    for r in parts(linked):
                        code=r.get('currency') or 'CNY'
                        receipts[code]=Decimal(str(receipts.get(code) or 0))+Decimal(r['amount'])
                    full |= status(linked)=='full'
                received=Decimal(str(receipts.get('CNY') or 0))
            elif module!='translation' and unit.get('ledger_board_id'):
                key = (str(client), unit['ledger_board_id'])
                board = special_boards.get(key) if special else None
                if board:
                    paid |= board['payment_status'] != 'unpaid'
                    full |= board['paid_full']
                    receipts = dict(board['received_totals'])
                    received = Decimal(str(receipts.get('CNY') or 0))
                plans = board_plans.get(key, [])
            elif module=='translation':
                for root in roots:
                    plans.extend(translation_plans.get(root, []))
            elif details or paid:
                from business_finance_payment import registration as original_registration
                for item in unit.get('items') or [unit]:
                    plans.extend(original_registration(item.get('payload') or {}).get('payments',[]))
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
            if not full and plans:
                target.update(_prior_payments(plans))
            if summary:
                if received:receipts['CNY']=str(received)
                target['balances']=[]
                for code in sorted(set(amounts)|set(receipts)) or ['']:
                    billed=amounts.get(code)
                    actual=Decimal(str(receipts.get(code) or 0))
                    if code not in amounts and not actual and amounts:
                        continue
                    balance=max(Decimal(0),Decimal(str(billed))-actual) if billed is not None else None
                    target['balances'].append(dict(currency=code,amount=str(billed) if billed is not None else None,
                        received=format(actual,'.2f'),remaining=format(balance,'.2f') if balance is not None else None))
            if details and eligible:
                sources=members or [unit]
                if module!='translation':
                    sources=[price_references(item,module) for item in (unit.get('items') or sources)]
                target['references']=references(target,sources,plans)
            if on_unit:
                on_unit(target, unit, plans, projects)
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
    received=Decimal(target['received'])
    deposits=sum(Decimal(str(p.get('actual_amount') or 0)) for p in plans
                 if p.get('stage_type')=='deposit' and p.get('currency','CNY')=='CNY')
    def add(label,value,net=False):
        if value is None:return
        amount=Decimal(str(value))
        if amount<=0:return
        values.append(dict(label=label,amount=format(amount,'.2f')))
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
                subtotals=[]
                changed=False
                for p in members:
                    value=(p.get(source) or {}).get(kind) if source!='manual' else p.get('adjusted_total' if kind=='excl_tax' else 'adjusted_total_incl_tax')
                    if value is not None and p.get('currency') in (None,'CNY'):
                        changed=True
                    else:
                        value=(p.get('totals_'+kind) or {}).get('CNY')
                    if value is None:break
                    subtotals.append(Decimal(str(value)))
                if changed and len(subtotals)==len(members):add(label+title+'合计',sum(subtotals),True)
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


def _transaction_keys(row):
    account_id = row.get('account','gz_gf')
    keys = {(account_id,field,row[field]) for field in ('fingerprint','serial') if row.get(field)}
    if row.get('ocr_fingerprint'):
        keys.add((account_id,'fingerprint',row['ocr_fingerprint']))
    return keys


def booked_payment(row, previous):
    keys = _transaction_keys(row)
    return next((p for p in previous if p.get('target') and not keys.isdisjoint(_transaction_keys(p))),None)


def already_booked(row, previous):
    return booked_payment(row,previous) is not None


def payment_notice(row,target):
    return dict(line=row.get('line'),payer=row.get('payer'),amount=row.get('amount'),at=row.get('at'),
                currency=row.get('currency') or 'CNY',
                date_only=row.get('date_only',False),period=target.get('period'),
                label=target.get('label') or target.get('orderNo'))


def match(row, options, previous, choice=None):
    if already_booked(row,previous):
        return dict(reason='重复流水，未重复登记',options=[])
    possible = [o for o in options if Decimal(o['amount'])==Decimal(row['amount'])
                and (o['date'] < row['at'][:10] if row.get('date_only') else o['date'] <= row['at'][:10]) and (not o['created'] or datetime.fromisoformat(o['created'])<=datetime.fromisoformat(row['at']))]
    available, deposits = [], []
    progress = False
    for option in possible:
        roots = set(option['roots'])
        occupied = [p for p in previous if p.get('target') and roots.intersection(p['target']['roots'])]
        prior = prior_match(row, option, occupied)
        if prior=='deposit':
            deposits.append(dict(option,possible_deposit_refund=True))
        elif prior=='progress':
            progress = True
        elif not option['paid'] and not occupied:
            available.append(option)
    # 同额多单沿用未付款优先和交易日期最近优先，保留原有多单复核提示。
    available = sorted(available or deposits,key=lambda o:(o['date'],o['created'],o['key']),reverse=True)
    if not available:
        result = dict(reason='已有付款登记，保留原记录' if possible else NO_AMOUNT_MATCH, options=[])
        if progress:
            result.update(reason=PROGRESS_REVIEW, progress_review=True)
        if possible:
            result['possible_duplicates']=[payment_notice(row,o) for o in possible]
        return result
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
    if row.get('account') in PERSONAL:
        if already_booked(row, previous):
            return dict(reason='重复流水，未重复登记', options=[])
        return resolve_personal(db,user,row,previous,cache)
    name = client_key(row['payer'])
    if name.endswith(('...','…')):
        name=name.rstrip('.…')+'...'
    if name not in cache:
        if None not in cache:
            cache[None] = client_directory(db)
        clients = [] if name.endswith('...') else cache[None].get(name,[])
        if len(clients)!=1:
            return unmatched_name(name,cache[None])
        db.query(Client.id).filter_by(id=clients[0]).with_for_update().one()
        options = candidates(db,user,clients[0])
        for option in options:
            option['clientName'] = client_full_name(cache[None], clients[0], option.get('clientName'))
        cache[name] = options if options or clients_with_projects(db,clients) else None
    result = match(row,cache[name] or [],previous,choice)
    if cache[name] is None and result.get('reason') == NO_AMOUNT_MATCH:
        result['reason'] = NO_PROJECTS
    return {**result,'matched_client':True,'similar':[],'suggestions':[]}


def row_signature(cells):
    # 保留顺序、空列、空格和小数位，只覆盖整行相同的记录。
    return tuple((c.get('text',''),c.get('colspan',1),c.get('rowspan',1)) for c in cells)


def replacement_sources(db,receipt,image,table,parsed):
    """同账户最近三份原表和同表副本。按每行出现的次数一一对应，避免相同的两笔互相覆盖。"""
    from finance_payment_screenshots import Receipt
    from payment_receipt_groups import table_key
    from chat_time import api_time
    sources=[]
    signature=table_key(table)
    for owner in db.query(Receipt).filter_by(account=receipt.account):
        for key,old in owner.results.items():
            if (key.startswith('_') or not isinstance(old,dict) or not old.get('rows')
                    or (owner.id==receipt.id and key==str(image))):
                continue
            time=old.get('read_at') or api_time(owner.created_at).isoformat()
            sources.append((time,owner,key,old))
    indexes=defaultdict(list)
    for item in parsed:
        indexes[row_signature(table['rows'][item['line']-1])].append(item)
    hits=defaultdict(list)
    for rank,(_,owner,key,old) in enumerate(sorted(sources,key=lambda x:x[0],reverse=True)):
        identical=signature is not None and signature==table_key(old)
        prior={r['line']:r for r in owner.results.get(KEY,[]) if r['image']==key and r['line']>0}
        if rank>=3 and not identical:
            # 普通查重比对最近三次，已经入账的相同流水始终只保留一笔有效付款。
            prior={line:r for line,r in prior.items() if r.get('target')}
        if not prior:
            continue
        queue={k:deque(v) for k,v in indexes.items()}
        by_line={item['line']:item for item in parsed}
        mobile = defaultdict(deque)
        if receipt.account in PERSONAL:
            for item in parsed:
                if item.get('fingerprint'):
                    mobile[(item['fingerprint'],item.get('serial'),item.get('counterparty'))].append(item)
        for n,cells in enumerate(old['rows'],1):
            choices=queue.get(row_signature(cells))
            candidate=by_line.get(n) if identical else (choices.popleft() if choices else None)
            before=prior.get(n)
            if receipt.account in PERSONAL and before and (before.get('fingerprint') or before.get('ocr_fingerprint') or mobile):
                # 手机明细的交易日期可能在上一行。只比对金额/姓名所在行会误覆盖其他日期。
                matches=mobile.get((before.get('ocr_fingerprint') or before.get('fingerprint'),before.get('serial'),
                                    before.get('ocr_counterparty',before.get('counterparty'))))
                candidate=matches.popleft() if matches else None
            if not candidate or not before:
                continue
            # 同一单元格内容只有在交易身份相同时才可接管原付款。
            if before.get('target') and not before.get('manual_input') and (
                    not candidate.get('fingerprint') or candidate['fingerprint']!=before.get('fingerprint')):
                continue
            hits[candidate['line']].append((owner,before,cells))
    return hits


def keep_operation(row):
    """定位有付款或人工操作的旧行，供覆盖留痕。是否沿用其状态另行判断。"""
    return bool(row.get('target') or row.get('manual_input') or row.get('manual_edit') or manual_exclusion(row)
                or row.get('resolution')=='已取消核对')


def replace_sources(receipt,image,hits,retained,entries,audit):
    """新凭证接管有效分录，旧凭证只保留原表和覆盖指向，付款索引始终只计一次。"""
    moved=defaultdict(set)
    for line,sources in hits.items():
        existing=retained.get(line)
        for owner,before,cells in sources:
            if before.get('target') and existing and existing.get('target'):
                # 若历史数据本身有两次登记，保留两笔付款并提示，不能静默撤销任何一笔。
                audit['duplicate_payments'].append(payment_notice(before,before['target']))
                continue
            audit['overwrites'].append(override_snapshot(owner,line,before,cells))
            moved[owner].add((before['image'],before['line']))
            if not existing or before.get('target') or (keep_operation(before) and not keep_operation(existing)):
                existing=before
        if existing:
            retained[line]=existing
    for owner,removed in moved.items():
        source=entries if owner.id==receipt.id else owner.results.get(KEY,[])
        remaining=[r for r in source if (r['image'],r['line']) not in removed]
        markers=dict(owner.results.get('_replaced',{}))
        for key,n in removed:
            markers[key]={**markers.get(key,{}),str(n):dict(receipt=str(receipt.id),image=str(image))}
        if owner.id==receipt.id:
            entries[:]=remaining
        owner.results={**owner.results,KEY:remaining,'_replaced':markers}


def override_snapshot(owner,line,before,cells):
    return dict(line=line,previous_line=before['line'],previous_receipt=str(owner.id),
                previous_image=before['image'],cells=cells,
                before={k:v for k,v in before.items() if k not in ('history','options')})


def manual_exclusion(row):
    return row.get('excluded') and (row.get('resolution')=='人工剔除' or row.get('reason')=='人工剔除')


def carry_forward(before, item, match_only):
    """剔除只对当次结果生效。已入账的付款在任何一次提取中都保留。"""
    if before.get('target') or before.get('manual_edit'):
        return True
    if before.get('resolution')=='已取消核对' and item.get('fingerprint'):
        return False
    if match_only:
        return keep_operation(before)
    if manual_exclusion(before):
        return False
    return not item.get('fingerprint') and keep_operation(before)


def process(db,user,receipt,image,table,auto=True,*,reextract=False,match_only=False,audit=None,old_table=None):
    lock(db)
    previous = list(records(db))
    cache = {}
    entries = list(receipt.results.get(KEY,[]))
    if audit is None:
        audit={}
    audit.update(overwrites=[],duplicate_payments=[],possible_duplicates=[])
    prior=[r for r in entries if r['image']==str(image)] if reextract else []
    keep=[r for r in prior if keep_operation(r) or r.get('history') or r.get('reviewed_at')]
    entries=[r for r in entries if r['image']!=str(image)]
    markers=dict(receipt.results.get('_replaced',{}))
    markers.pop(str(image),None)
    receipt.results={**receipt.results,'_replaced':markers}
    if not match_only:
        # 同图跨年重提时保留最初的推年依据，提取批次时间照常更新。
        if receipt.account == WECHAT and isinstance(old_table,dict):
            anchor = old_table.get('wechat_reference_at') or old_table.get('read_at')
            if anchor:
                table['wechat_reference_at'] = anchor
        table['read_at']=now().isoformat()
    extracted_at=table.get('read_at')
    parser = mobile_parser(receipt.account) or parse
    parsed = parser(table) if auto else (dict(line=i,reason='待人工录入流水') for i,cells in enumerate(table['rows'],1)
              if any(clean(c.get('text')) for c in cells))
    parsed = list(parsed)
    attach_remarks(table, parsed, auto=auto, account=receipt.account)
    attach_accounts(table, parsed, auto=auto, account=receipt.account)
    sources=replacement_sources(db,receipt,image,table,parsed)
    counts = dict(checked=0,booked=0,retained=0,conflicts=0)
    # 行号可能因识别结果变化而移动。先按交易身份定位已处理的行，再核对余下流水。
    retained = {}
    for item in parsed:
        existing = next((r for r in keep if item.get('fingerprint') and
                         r.get('fingerprint')==item['fingerprint']),None)
        if existing:
            keep.remove(existing)
            retained[item['line']] = existing
    if any(r.get('manual_edit') for r in keep):
        from incoming_edit import restore_edits
        retained.update(restore_edits(keep, [item for item in parsed if item['line'] not in retained],
                                      single=receipt.account in SINGLE_RECEIPT))
    # 旧表收支未分列时没有交易指纹。先配完所有指纹，再按原图行号关联操作历史。
    for item in parsed:
        if item['line'] in retained:
            continue
        existing = next((r for r in keep if r.get('source_line',r['line'])==item['line'] and (
            manual_exclusion(r) or r.get('resolution')=='恢复行' or
            (not item.get('fingerprint') and (r.get('manual_input') or not r.get('fingerprint'))))),None)
        if existing:
            keep.remove(existing)
            retained[item['line']] = existing
    if not match_only:
        old_rows=old_table.get('rows',[]) if isinstance(old_table,dict) else []
        # 按旧批次逐行留痕。新表漏行、换行时也必须保留原提取结果。
        # 留在 keep 的行仍然有效，同图手工新增的负行不属于提取批次。
        replacements={before['line']:n for n,before in retained.items()}
        available={item['line']:item for item in parsed if item['line'] not in retained}
        by_identity=defaultdict(deque)
        for n,item in available.items():
            if item.get('fingerprint'):
                by_identity[item['fingerprint']].append(n)
        old_entries=[r for r in prior if r not in keep and r.get('source_line',r['line'])>0]
        for before in old_entries:
            lines=by_identity.get(before.get('fingerprint'))
            if before['line'] not in replacements and lines:
                n=lines.popleft()
                replacements[before['line']]=n
                available.pop(n)
        for before in old_entries:
            source_line=before.get('source_line',before['line'])
            n=replacements.get(before['line'])
            if n is None and source_line in available:
                n=source_line
            cells=old_rows[source_line-1] if 0<source_line<=len(old_rows) else []
            audit['overwrites'].append(override_snapshot(receipt,n,before,cells))
    replace_sources(receipt,image,sources,retained,entries,audit)
    counts['retained']=len(keep)
    for item in parsed:
        item.update(extracted_at=extracted_at,image=str(image),account=receipt.account,operator=str(user.id),processed_at=now().isoformat())
        existing = retained.get(item['line'])
        if existing and carry_forward(existing,item,match_only):
            current={**existing,'image':str(image),'line':item['line'],
                     'extracted_at':extracted_at or existing.get('extracted_at')}
            if not existing.get('manual_edit'):
                for field in ('transaction_remark','transaction_accounts','transaction_fields','transaction_remark_items'):
                    current[field] = item[field]
            if not existing.get('manual_input') and not existing.get('manual_edit') and item.get('fingerprint'):
                current.update({k:item[k] for k in ('payer','at','amount','date_only','counterparty','serial','fingerprint')})
                current.update({k:v for k,v in item.items() if k.startswith(('icbc_','boc_','abc_','cmb_','alipay_','wechat_','shop_'))})
            current.pop('source_event',None)
            current.pop('source_line',None)
            if current.get('target'):
                audit['duplicate_payments'].append(payment_notice(current,current['target']))
                current['duplicate_detected_at']=item['processed_at']
            counts['retained']+=1
            entries.append(current)
            continue
        if existing and (keep_operation(existing) or existing.get('history') or existing.get('reviewed_at')):
            item['history']=[*existing.get('history',[]),{k:v for k,v in existing.items() if k not in ('history','options')}]
            item.update(resolution='重新核对',reviewed_at=item['processed_at'])
        if item.get('fingerprint'):
            booked=booked_payment(item,previous)
            if booked:
                audit['duplicate_payments'].append(payment_notice(item,booked['target']))
                item.update(reason='重复流水，未重复登记',options=[])
            else:
                item.update(resolve(db,user,item,previous,cache))
                audit['possible_duplicates'].extend(item.pop('possible_duplicates',[]))
            counts['checked']+=1
            if any((receipt.account in SINGLE_RECEIPT and r.get('target')) or r.get('source_line',r['line'])==item['line'] or (item.get('serial') and r.get('serial')==item['serial'])
                   or (r.get('at')==item['at'] and r.get('payer')==item['payer']) for r in keep):
                item.pop('target',None)
                item.pop('registered_link',None)
                item.update(reason='再次提取与原核对记录不一致，需人工核实',recheck_conflict=True)
                counts['conflicts']+=1
            elif item.get('registered_link'):
                counts['linked']=counts.get('linked',0)+1
            elif item.get('target'):
                counts['booked']+=1
        previous.append(item)
        entries.append(item)
    if keep:
        # 原图中的已登记流水不再出现时，保留历史原表和付款，避免与新行号重合。
        events=receipt.results.get('_events',[])
        source=next((i for i in reversed(range(len(events))) if events[i]['image']==str(image)
                     and events[i].get('table') and not events[i].get('protected')),None)
        line=min([0]+[r['line'] for r in keep])
        for r in keep:
            if r['line']>0:
                line-=1
                r=dict(r,line=line,source_line=r['line'],source_event=source)
            entries.append(r)
    if not parsed and not any(r['line']==0 for r in keep):
        entries.append(dict(image=str(image),extracted_at=extracted_at,line=0,reason='未识别有效进账，请检查对方户名、交易时间及收入列'))
    receipt.results = {**receipt.results,KEY:entries}
    db.flush()
    refresh(db)
    return counts


def inputs(row, data):
    if row.get('fingerprint'):
        return {**row,'match_name':clean(data.get('match_name') or row['payer'])}
    cells=[data.get(k) or '' for k in ('payer','at','amount')]
    if row.get('account') in PERSONAL:
        payer = clean(cells[0])
        code = (row.get('currency') or data.get('currency')) if row['account'] in BOC_ACCOUNTS else 'CNY'
        if code not in SUPPORTED_CURRENCIES or data.get('currency') and data['currency']!=code:
            raise HTTPException(422,'请核实原图收入币种')
        amount, at = mobile_amount(cells[2].strip(),code), mobile_time(cells[1].strip())
        if not at or not amount:
            raise HTTPException(422,'请填写有效交易时间和正数收入金额')
        fingerprint = (boc_fingerprint(payer,at,amount,code) if row['account'] in BOC_ACCOUNTS
                       else sha256(f'{payer}|{at}|{amount}'.encode()).hexdigest())
        return dict(row,payer=payer,match_name=clean(data.get('match_name')),amount=amount,at=at,
                    fingerprint=fingerprint,currency=code,date_only=False,manual_input=True)
    table={'rows':[[{'text':v} for v in group] for group in (['对方户名','交易时间','收入金额'],cells)]}
    entry=next(parse(table),{})
    if not entry.get('fingerprint'):
        raise HTTPException(422,'请填写客户全称、有效交易日期和正数人民币收入金额')
    return {**row,**entry,'match_name':clean(data.get('match_name') or entry['payer']),'counterparty':row.get('counterparty',''),'line':row['line'],'serial':row.get('serial',''),'manual_input':True}


def amount_options(db,user,row,previous,client_id=None):
    """只供人工选择。与自动核对的 options 隔离，确认时按所选客户重查台账。"""
    from models import Client
    if already_booked(row,previous):
        raise HTTPException(409,'该流水已登记，请勿重复入账')
    if client_id:
        # 与按户名核对、客户结算设置沿用同一客户锁。列表查询不加写锁。
        if db.query(Client.id).filter_by(id=client_id).with_for_update().first() is None:
            raise HTTPException(409,'候选客户已变化，请重新匹配')
        if not _amount_lookup_allowed(row,client_directory(db)):
            raise HTTPException(409,'客户名称已变化，请重新匹配')
    units = candidates(db,user,client_id)
    hits = list(_amount_hits(row,_amount_index(units,previous)))
    ids = {UUID(o['client']) for o in hits}
    names = {str(uid):name for uid,name in db.query(Client.id,Client.client_name)
             .filter(Client.id.in_(ids))} if ids else {}
    choices = []
    for o in hits:
        name = names.get(o['client'])
        if not name or (client_id and str(client_id) != o['client']):
            continue
        identity = ('amount_only',row['fingerprint'],row['payer'],row['at'],row['amount'],
                    o['key'],o['roots'],o['client'],name,o['period'],o['date'],o['created'],o['amount'])
        choices.append(dict(o,clientName=name,gap='0.00',signature=sha256(str(identity).encode()).hexdigest()))
    return sorted(choices,key=lambda o:(o['date'],o['created'],o['key']),reverse=True)


def options_for(db,user,row,previous,*,include_paid=False,offer_amount=False):
    directory = client_directory(db)
    payer = row.get('match_name') or row['payer']
    name = client_key(payer)
    if '*' in name and row.get('account') in WALLETS:
        hits = masked_clients(db, dict(row,payer=payer), {'clients':directory})
        if hits:
            return dict(masked_names=sorted(set(hits.values())),options=[],paid=[])
    ids = directory.get(name,[])
    if len(ids)!=1 or name.endswith(('...', '…')):
        hints = unmatched_name(name,directory)
        if (include_paid or offer_amount) and _amount_lookup_allowed(row,directory):
            return dict(hints,amount_only=True,paid=[],options=amount_options(db,user,row,previous))
        if hints['similar']:
            return hints
        raise HTTPException(422,hints['reason'])
    if already_booked(row,previous):
        raise HTTPException(409,'该流水已登记，请勿重复入账')
    result=[]
    paid=[]
    personal = row.get('account') in PERSONAL
    for o in candidates(db,user,ids[0],True,summary=include_paid or personal):
        o['clientName'] = client_full_name(directory, ids[0], o.get('clientName'))
        if personal:
            o = currency_unit(o, row.get('currency','CNY'))
            if not o:
                continue
            if not o.get('references'):
                o['references']=[dict(label='应收金额',amount=o['amount']),dict(label='待收金额',amount=o['remaining'])]
        if include_paid:
            if o['full']:
                paid.append(paid_notice(o))
            if 'references' not in o:
                continue
        if o['full'] or o['date']>row['at'][:10] or (o['created'] and
            (o['created'][:10]>row['at'][:10] if row.get('date_only') else datetime.fromisoformat(o['created'])>datetime.fromisoformat(row['at']))):
            continue
        def diff(ref):
            return abs(Decimal(ref['amount'])-Decimal(row['amount']))
        for ref in o['references']:
            ref['gap']=format(diff(ref),'.2f')
        o['references'].sort(key=diff)
        o['gap']=format(abs(Decimal(o['remaining'])-Decimal(row['amount'])),'.2f')
        occupied = [p for p in previous if p.get('target') and set(o['roots']).intersection(p['target']['roots'])]
        if prior_match(row,o,occupied)=='deposit':
            o['possible_deposit_refund']=True
        o['signature']=sha256(str((o['key'],o['roots'],o['client'],o['period'],o['amount'],o['received'],
                                   o.get('possible_deposit_refund'),o.get('has_progress'))).encode()).hexdigest()
        result.append(o)
    if not result and not paid and not clients_with_projects(db,ids):
        raise HTTPException(422,NO_PROJECTS)
    result.sort(key=lambda o:(o['paid'],Decimal(o['gap'])))
    if include_paid:
        return dict(options=result,paid=sorted(paid,key=lambda o:o['date'],reverse=True))
    return result


def clear_amount_selection(row):
    if row.pop('amount_only',None):
        row.pop('match_name',None)
        row['matched_client'] = False


def review(db,user,receipt,image,line,choice,version,action='review',stage='full',difference_reason='',match_note='',**data):
    if action!='options':
        lock(db)
    entries = list(receipt.results.get(KEY,[]))
    i = next((i for i,r in enumerate(entries) if r['image']==str(image) and r['line']==line),None)
    if i is None:
        if receipt.account in SINGLE_RECEIPT:
            raise HTTPException(409,'手机明细每图仅一笔，请刷新或重新提取原图')
        if str(line) in receipt.results.get('_replaced',{}).get(str(image),{}):
            raise HTTPException(409,'该行已被新提取结果覆盖，请刷新后查看最新流水')
        if str(image) not in receipt.results or action not in ('options','manual'):
            raise HTTPException(422,'请检查截图及行号')
        i=len(entries)
        entries.append(dict(image=str(image),line=line,transaction_remark=''))
    before=entries[i]
    if before.get('registered_link') and action in ('options','manual') and clean(data.get('match_name')):
        raise HTTPException(409,'请先删除原关联，再按客户登记新收款')
    if max(before.get('reviewed_at') or '',before.get('edited_at') or '')!=version:
        raise HTTPException(409,'已由其他人处理，请刷新')
    manual = action=='manual' or (action=='review' and bool(choice))
    if manual:
        match_note = match_note.strip()
        if not match_note:
            raise HTTPException(422,'请填写人工匹配说明')
        if len(match_note)>1000:
            raise HTTPException(422,'匹配说明不能超过1000字')
    previous = [r for r in records(db) if (r['receipt'],r.get('image'),r.get('line'))!=(str(receipt.id),str(image),line)]
    db.info['incoming_rows']=previous
    db.info.pop('incoming_index',None)
    row = {**before,'account':receipt.account}
    row.pop('progress_review', None)
    result = dict(target=None,reason='',options=[],resolution='已取消核对',stage=stage,difference_reason='')
    if action=='cancel' or (action=='review' and not choice):
        if not row.get('target'):
            raise HTTPException(409,'该笔匹配已删除，请刷新')
        result.update(removed_target=row['target'],stage=row.get('stage','full'))
    elif action in ('exclude','restore'):
        if row.get('target'):
            raise HTTPException(409,'请先取消该笔核对')
        result.update(excluded=action=='exclude',reason='人工剔除' if action=='exclude' else '已恢复，待核对',
                      resolution='人工剔除' if action=='exclude' else '恢复行')
    elif row.get('excluded'):
        raise HTTPException(409,'该行已剔除，请先恢复')
    elif receipt.account in PERSONAL and (action in ('options','manual') and not clean(data.get('match_name'))
                                      or action=='review' and row.get('registered_link')):
        if action=='review':
            signature = row['registered_link']['signature']
        else:
            row=inputs(row,data)
            signature = data.get('signature')
        if action=='options':
            try:
                return registration_options(db,user,row,previous)
            finally:
                refresh(db)
        result.update(confirm_registration(db,user,row,previous,choice,signature,difference_reason,
                                           quick=action=='review'))
    elif action in ('manual','options'):
        row=inputs(row,data)
        if action=='options':
            try:
                return options_for(db,user,row,previous,include_paid=data.get('include_paid',False),offer_amount=True)
            finally:
                refresh(db)
        amount_only = data.get('confirm_amount_only',False)
        if amount_only:
            if receipt.account in PERSONAL:
                raise HTTPException(422,'请按本账户进账币种和付款登记核对')
            client_id = data.get('amount_client_id')
            if not client_id or stage!='full':
                raise HTTPException(422,'仅金额匹配需重新核实付款户名、客户及全款金额')
            choices=amount_options(db,user,row,previous,client_id)
        else:
            if data.get('amount_client_id'):
                raise HTTPException(422,'金额一致，客户名称不一致，请人工确认后再登记')
            choices=options_for(db,user,row,previous)
        if isinstance(choices,dict):
            raise HTTPException(422,SIMILAR_NAME)
        target=next((o for o in choices if o['key']==choice and o['signature']==data.get('signature')),None)
        if not target:
            raise HTTPException(409,'结算单元或付款金额已变化，请重新匹配')
        amount=Decimal(row['amount'])
        remaining=Decimal(target['amount'])-Decimal(target['received'])
        if stage not in STAGES or stage in ('deposit','full') and target['paid'] and not (
                stage=='full' and target.get('possible_deposit_refund')):
            raise HTTPException(422,'已有付款记录，请选择进度款或尾款')
        if stage in ('deposit','mid') and amount>=remaining:
            raise HTTPException(422,'达到或超过待收金额，请选择全款或尾款')
        if stage in ('full','final') and amount!=remaining and not difference_reason.strip():
            raise HTTPException(422,'请填写付款差额原因')
        if stage != 'full':
            target.pop('possible_deposit_refund', None)
        target.pop('references',None)
        result.update(target=target,matched_client=True,resolution='人工核对',difference_reason=difference_reason.strip())
        if amount_only:
            result.update(amount_only=True,match_name=target['clientName'],resolution='仅金额匹配 · 人工核对',
                          similar=[],suggestions=[])
    elif action=='retry':
        if row.get('recheck_conflict'):
            raise HTTPException(409,'再次提取与原核对记录不一致，请人工匹配')
        if receipt.account not in ('gz_gf','sh_gf','sz_pa_web','sz_pa_mobile',*PERSONAL) or not row.get('fingerprint') or row.get('manual_input') or row.get('target'):
            raise HTTPException(422,'请先撤销已有登记，人工录入的流水请使用人工匹配')
        row.pop('match_name',None)
        result.update(resolve(db,user,row,previous,{}))
        result['processed_at']=now().isoformat()
        if not result.get('registered_link'):
            result.update(resolution='重新核对')
    elif action=='review' and choice:
        original=next((o for o in row.get('options',[]) if o['key']==choice),None)
        if not original:
            raise HTTPException(409,'请从原核对候选中选择结算单元')
        result=resolve(db,user,row,previous,{},choice)
        if not result.get('target') or any(original[field]!=result['target'][field] for field in ('roots','period','client','amount')):
            raise HTTPException(409,'结算单元内容已变化，请重新核对')
        result.update(reason='',resolution='人工核对',stage='full')
    else:
        raise HTTPException(422,'请选择核对操作及结算单元')
    row.pop('batch_removed',None)
    row.pop('mask_priority',None)
    row.pop('removed_target',None)
    if row.pop('registered_link',None):
        row.pop('match_name',None)
        row.pop('matched_client',None)
    # 每次人工核对单独留痕。调整、撤销后，上一笔说明只保留在原历史记录里。
    row.pop('match_note',None)
    if manual:
        result['match_note']=match_note
    if not result.get('target'):
        clear_amount_selection(row)
    else:
        row.pop('amount_only',None)
    history = row.get('history',[])+[{k:v for k,v in before.items() if k not in ('history','options')}]
    if not result.get('target') or result['target'].get('key')!=(before.get('target') or {}).get('key'):
        row.pop('duplicate_detected_at',None)
    entries[i] = {**row,**result,'history':history,'reviewer':None if action=='retry' else user.full_name or user.username,
                  'reviewer_id':str(user.id),'reviewed_at':now().isoformat()}
    receipt.results={**receipt.results,KEY:entries}
    refresh(db)
    return entries[i]


def board_entry(db,board):
    return grouped(r for r in records(db) if board and not r.get('registered_link')
                   and (r.get('target') or {}).get('board')==str(board))


def special_entry(db,client,month,period):
    rows=[]
    for row in records(db):
        target=row.get('target') or {}
        if (not row.get('registered_link') and target.get('special') and target['module']=='translation' and target['client']==str(client)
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
