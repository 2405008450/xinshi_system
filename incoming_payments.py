"""进账核对。区分新增收款和关联已登记的实收，改配时不复制、删除人工付款。"""
import re
import unicodedata
from collections import Counter, defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from incoming_candidate_pages import paginate
from incoming_layers import date_priority, eligible_at, pricing, ranked_matches, restrict_payer
from incoming_installments import (numbered_plans, open_installments, payment_schedule,
                                   manual_schedule, selected_installment)
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import inspect, text
from chat_time import api_time, now
from icbc_matching import (BOC_ACCOUNTS, COMPANY, check_registration, compare_candidates, PERSONAL, SINGLE_RECEIPT, WALLETS, WECHAT, mobile_parser,
                           confirm_registration, registration_options, resolve_personal, currency_unit)
from icbc_receipt import _time as mobile_time
from boc_receipt import boc_fingerprint, SUPPORTED_CURRENCIES, _income as mobile_amount
from payment_screenshot_table import bank_fields, unclear_income_label
from payment_receipt_remarks import attach_remarks
from payment_receipt_accounts import attach_accounts
from receipt_amount import CURRENCY, amount as receipt_amount
from receipt_payer import clean, client_key, payer_prefix

ACCOUNT = '（广州总公司）广发网银'
KEY = '_incoming'
ZONE = timezone(timedelta(hours=8))
MODULES = dict(translation='笔译', interpretation='口译', annotation='标注', recruitment='招聘', development='开发/AI')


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


def _bank_time(stamp, day, web):
    """日期单独验证，收支列不明时也能按交易日查找原行。"""
    digits = re.sub(r'[-./年月日: T]', '', stamp)
    if not re.fullmatch(r'20\d{6}(?:\d{4}(?:\d\d)?)?',digits) or (web and len(digits)<12):
        return {}
    if day and re.sub(r'[-./年月日]', '', day) != digits[:8]:
        return {}
    try:
        when = datetime.strptime(digits.ljust(14,'0'),'%Y%m%d%H%M%S').replace(tzinfo=ZONE)
    except ValueError:
        return {}
    return dict(at=when.isoformat(),date_only=len(digits)==8) if when <= now() else {}


def _bank_key(name, at, amount):
    return sha256(f'{name}|{at}|{amount}'.encode()).hexdigest()


_INCOME_COLUMNS = ('贷方发生额', '收入金额', '贷方金额', '收入', '入账金额', '存入金额', '贷方', '收入金额(+)')
_EXPENSE_COLUMNS = ('借方发生额', '支出金额', '借方金额', '支出')
_RMB_VALUES = ('CNY', '人民币', '人民币元', 'RMB')


def _bank_column_issue(header, row, headers):
    """异常行展示收入前，确认表头与明细能一一对应。"""
    if len(header) != len(row):
        return '明细列数与表头不一致，请核实收入和支出的位置'
    if any(c.get('colspan', 1) != 1 or c.get('rowspan', 1) != 1 for cells in (header, row) for c in cells):
        return '表头或明细有合并单元格，请核实收支列'
    labels = [clean(c.get('text')) for c in header]
    fields = [bank_fields(label) for label in labels]
    if any('收入' in group and '支出' in group for group in fields):
        return '收入和支出被识别成同一列，请核实收支方向'
    if any(unclear_income_label(label) for label in labels):
        return '收入表头含合计、余额或外币标记，请核实收入列'
    for label, aliases in [('收入', _INCOME_COLUMNS), ('支出', _EXPENSE_COLUMNS), ('币种', ('币种', '交易币种'))]:
        if sum(len(headers.get(key, ())) for key in aliases) > 1 or sum(g.count(label) for g in fields) > 1:
            return f'{label}列表头重复，请核实原表'
    if not any(key in headers for key in _INCOME_COLUMNS):
        return '未识别到独立的收入列，请核实收支方向'
    return ''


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
            header = row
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
        timing = _bank_time(stamp, day, web)
        pending = dict(line=n,payer=name,counterparty=number,**timing)
        raw = get(*_INCOME_COLUMNS, money=True)
        expense = get(*_EXPENSE_COLUMNS, money=True)
        spent = expense and not re.fullmatch(r'[-—–]+',expense) and receipt_amount(expense,allow_zero=True)!='0.00'

        def explain(reason):
            # ocr_income 仅供展示和金额统计，不能用于查重、生成交易指纹或登记付款。
            issue = _bank_column_issue(header, row, headers)
            currency = get('币种', '交易币种')
            income = receipt_amount(get(*_INCOME_COLUMNS, money=True))
            if not timing:
                # 原文仅供展示，不能用缺字时间补齐 at 或生成指纹。
                clock = get('交易时间', money=True)
                pending['ocr_time_text'] = ' '.join(dict.fromkeys(filter(None, (day, clock))))
            if not issue and raw:
                pending['ocr_amount_text'] = raw
            if (not issue and income and n not in table.get('uncertain', []) and
                    (currency in _RMB_VALUES or (not currency and not spent and (not timing or not name)))):
                pending['ocr_income'] = income
            if not issue:
                if table.get('layout') == 'pingan_mobile' and n in table.get('uncertain', []):
                    issue = reason
                elif currency and currency not in _RMB_VALUES:
                    issue = '币种列未识别为人民币，请核实币种'
                elif not income:
                    issue = '收入列为空或金额格式无效，请核实收入金额'
                elif spent:
                    outgoing = receipt_amount(expense)
                    unit = ' 元' if currency in _RMB_VALUES else ''
                    issue = (f'收入 {income}{unit}、支出 {outgoing}{unit}同时有值，请核实收支列'
                             if outgoing else '收入列有值，支出列金额格式异常，请核实收支列')
                elif not timing:
                    issue = '交易时间缺失或无效，请核实日期和时间'
                elif not name:
                    issue = '未识别到对方户名，请核实户名列'
                else:
                    issue = '金额位置或收支方向不明确，请核实收支列'
            return dict(pending, reason=reason, recognition_issue=issue)

        if merged or n in table.get('uncertain',[]) or (raw and spent and not re.fullmatch(r'[-—–]+|0+(?:\.0+)?',raw)):
            # 歧义行只保留辅助查重的原文金额，不能据此生成可入账的指纹。
            if (not merged and not spent and name and timing and not timing['date_only']
                    and table.get('layout')=='bank_columns' and get('币种','交易币种') in _RMB_VALUES
                    and (possible:=receipt_amount(raw))):
                pending['possible_income'] = possible
            reason='请核实平安手机流水的账号、币种和收入金额' if table.get('layout')=='pingan_mobile' else '请核实收支列及金额'
            yield explain(reason)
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
                    or get('币种','交易币种') not in ('', *_RMB_VALUES)
                    or amount is None):
                raise ValueError
            if amount == '0.00':
                continue
            if not timing:
                raise ValueError
        except (ValueError, ArithmeticError):
            yield explain('请核对表头、交易时间、币种及收入金额')
            continue
        if web:
            reason = ''
            if get('冲正标志') not in ('', '-', '—', '–', '否', '无', '正常', '未冲正', '0'):
                reason = '存在冲正标志，请核实原交易'
            elif len(name)<2 or re.search(r'[*•]', name) or (re.search(r'\.{2,}|…', name) and not payer_prefix(name)):
                reason = '对方户名不完整，请核对原图'
            if reason:
                yield dict(pending,reason=reason,amount=amount)
                continue
        serial = get('交易流水号','流水号','银行流水号','交易序号')
        entry = dict(pending,amount=amount,serial=serial,fingerprint=_bank_key(name,timing['at'],amount))
        if table.get('layout')=='bank_columns' and name:
            payer_cell = row[headers['对方户名'][0]]
            original = clean(payer_cell.get('ocr_original'))
            if original and original != name:
                # 补字前已入账的流水仍须命中原始指纹，防止再次导入时重复登记。
                entry['ocr_fingerprint'] = _bank_key(original,timing['at'],amount)
            if payer_cell.get('ocr_candidates'):
                entry.setdefault('ocr_fingerprint',entry.pop('fingerprint'))
                entry.update(payer_review=True, reason='对方户名复读结果不一致，请对照原图人工核实')
        yield entry


def _translation_entries(db, ids, keys):
    """只返回关联母单或前序收款的流水。用截图 + 数组位置保留同额、同时间的多笔收款。"""
    import json
    params = {'roots': list(ids), 'keys': list(keys)}
    if db.get_bind().dialect.name == 'postgresql':
        query = text("""
            SELECT s.id, s.account, e.pos, e.entry
            FROM finance_payment_screenshot s
            CROSS JOIN LATERAL jsonb_array_elements(NULLIF(CAST(s.results -> '_incoming' AS jsonb), 'null'::jsonb))
                WITH ORDINALITY AS e(entry, pos)
            WHERE (e.entry -> 'target' -> 'roots') ?| CAST(:roots AS text[])
               OR e.entry -> 'target' ->> 'key' = ANY(CAST(:keys AS text[]))
               OR split_part(e.entry -> 'registered_link' ->> 'payment_id', ':', 3)
                    = ANY(CAST(:roots AS text[]))
        """)
    else:
        query = text("""
            WITH roots AS (SELECT value FROM json_each(:roots))
            SELECT s.id, s.account, e.key, e.value
            FROM finance_payment_screenshot s, json_each(s.results, '$._incoming') e
            WHERE EXISTS (SELECT 1 FROM json_each(e.value, '$.target.roots') r
                          WHERE r.value IN (SELECT value FROM roots))
               OR json_extract(e.value, '$.target.key') IN (SELECT value FROM json_each(:keys))
               OR substr(json_extract(e.value, '$.registered_link.payment_id'),
                         length('translation:project:') + 1, 36) IN (SELECT value FROM roots)
        """)
        params = {name:json.dumps(value) for name, value in params.items()}
    for uid, account_key, pos, entry in db.execute(query, params):
        value = json.loads(entry) if isinstance(entry, str) else entry
        yield (uid, pos), dict(value, receipt=str(UUID(str(uid))), account=account_key)


def prime_translation_payments(db, ids):
    """同一页先查当前项目，再按需补查同组母单及尾款、退定金依赖的原收款。"""
    from finance_payment_screenshots import Receipt
    page = db.info['translation_page_payments']
    missing = set(map(str, ids)).difference(page.incoming_ids)
    if not missing:
        return
    page.incoming_ids.update(missing)
    if page.receipts_ready is None:
        page.receipts_ready = inspect(db.connection()).has_table(Receipt.__tablename__)
    from payment_center import entries as online_entries
    entries = dict(_translation_entries(db, missing, ())) if page.receipts_ready else {}
    entries.update({(r['receipt'], 0): r for r in online_entries(db, missing)})
    if not entries:
        return
    dependencies = set()
    for row in entries.values():
        target = row.get('target') or {}
        if target.get('key') and (target.get('prior_incoming') or target.get('incoming_deposit_amount')):
            dependencies.add(target['key'])
            dependencies.update(target.get('prior_unbilled', []))
    dependencies.difference_update(page.incoming_keys)
    if dependencies and page.receipts_ready:
        entries.update(_translation_entries(db, (), dependencies))
        page.incoming_keys.update(dependencies)
    page.incoming_entries.update(entries)
    # 复核逻辑会改写当前视图。每次补读从原始快照重建，避免重复扣减。
    rows = [dict(row) for row in page.incoming_entries.values()]
    _refresh_deposit_amounts(rows)
    _refresh_automatic_tails(rows)
    page.incoming_rows = rows


def numbered_entries(entries, replaced=None):
    # 每张图独立编号。老数据把已被其他截图接管的交易也计入，避免后续交易前移。
    rows = [dict(entry) for entry in entries or ()]
    groups = defaultdict(set)
    for image, removed in (replaced or {}).items():
        if isinstance(removed, dict):
            groups[image, None].update(int(n) for n in removed if str(n).isdigit() and int(n)>0)
    def position(row):
        group = (row.get('image'),row.get('source_event'))
        # 只保留待核提示的空行和未解析的辅助文字不占交易笔次。
        if row.get('reason') in ('招行未识别到人民币进账明细，需人工核实','待人工录入流水') or row.get('recognition_issue'):
            if not any(row.get(k) for k in ('at','ocr_time_text','amount','ocr_income','possible_income','counterparty','fingerprint')):
                return group, 0
        return group, row.get('source_line') or row.get('line') or 0
    for row in rows:
        group, line = position(row)
        if line > 0:
            groups[group].add(line)
    numbers = {key:{n:i for i,n in enumerate(sorted(lines),1)} for key,lines in groups.items()}
    for row in rows:
        group, line = position(row)
        if line > 0 and not row.get('transaction_no'):
            row['transaction_no'] = numbers[group][line]
    return rows


def records(db):
    from finance_payment_screenshots import Receipt
    page = db.info.get('translation_page_payments')
    if page:
        return page.incoming_rows
    if db.info.get('incoming_tx') is not None and db.info['incoming_tx'] is db.get_transaction():
        return db.info['incoming_rows']
    rows = []
    if inspect(db.connection()).has_table(Receipt.__tablename__):
        for uid, key, entries, replaced in db.query(Receipt.id, Receipt.account, Receipt.results[KEY], Receipt.results['_replaced']):
            rows.extend(dict(entry, receipt=str(uid), account=key) for entry in numbered_entries(entries,replaced))
    from payment_center import entries as online_entries
    rows.extend(online_entries(db))
    _refresh_deposit_amounts(rows)
    _refresh_automatic_tails(rows)
    db.info.update(incoming_tx=db.get_transaction(),incoming_rows=rows)
    return rows


def _refresh_automatic_tails(rows):
    """删除前一笔进账时保留尾款的实收与历史，缺款期间按部分收款展示。"""
    if not any((r.get('target') or {}).get('prior_incoming') for r in rows):
        return
    totals = defaultdict(Decimal)
    for row in rows:
        target = row.get('target')
        if target and row.get('amount') and not row.get('registered_link'):
            totals[target.get('key'),row.get('currency') or 'CNY'] += Decimal(row['amount'])
    for row in rows:
        target = row.get('target') or {}
        if row.get('stage') != 'final' or not target.get('prior_incoming'):
            continue
        amount = sum(totals[key,row.get('currency') or 'CNY']
                     for key in (target['key'], *target.get('prior_unbilled', [])))
        if amount < Decimal(target['prior_incoming']) + Decimal(row['amount']):
            row.update(stage='mid', reason='前序收款已撤销，当前仅部分收款，请重新核对')
            if row.get('match_details'):
                row['match_details'] = [*row['match_details'][:2], '前序收款已撤销，本笔按部分收款展示']
            row['target'] = dict(target, matched_stage='mid',
                                 remaining_after=format(Decimal(target['prior_incoming'])+Decimal(row['amount'])-amount,'.2f'))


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
    if str(row.get('account')).startswith('pay_'):
        return '线上收款 · ' + row['account'][4:]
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
    if row.get('stage') == 'mid' and row['target'].get('mid_no'):
        stage += str(row['target']['mid_no'])
    reason = ' · 差额原因 '+row['difference_reason'] if row.get('difference_reason') else ''
    if row['target'].get('match_basis'):
        check += ' · ' + row['target']['match_basis']
        if row['target'].get('matched_order'):
            check += ' ' + row['target']['matched_order']
    if row.get('amount_only'):
        check += ' · 仅金额匹配 · 原对方户名 '+row['payer']
    if row.get('match_note'):
        check += ' · 匹配说明 '+row['match_note']
    if possible_deposit_refund(row):
        check += ' · 可能需退定金 '+(row.get('currency') or 'CNY')+' '+row['target']['deposit_amount']
    return f"{account(row)} · 交易时间 {at} · {row['target']['period']}账期款项 · {stage} {row.get('currency') or 'CNY'} {row['amount']} · {check}" + reason + (' · 需人工核对' if row.get('reason') else '')


def timing(row):
    return dict(date=row['at'][:10],time=None if row.get('date_only') else row['at'][11:19])


def payment_review_status(payment):
    if payment.get('reason'):
        return '已系统自动匹配但存疑'
    if payment.get('reviewer') or '人工核对' in (payment.get('resolution') or ''):
        return '人工已核对'
    return '系统已成功核对'


def confirmation(row):
    full = next((r for r in reversed(parts(row)) if r.get('stage','full')=='full'), None)
    payment = full or row
    return dict(incoming_matched=True,incoming_status=payment_review_status(payment),
                is_paid=True,payment_option='full' if full else 'deposit',
                full_payment_amount=full['amount'] if full else None,
                full_payment_currency=payment.get('currency') or 'CNY',payment_account=payment_method(payment),mismatch_reason=payment.get('difference_reason',''),
                receipt_proofs='\n'.join(map(memo,parts(row))),payment_timing=timing(payment),**refund_fields(payment))


def registration(row, base=None):
    from uuid import uuid5, NAMESPACE_URL
    base = base or {}
    original = base.get('confirmation') or {}
    original_currency = (original.get('full_payment_currency') if original.get('full_payment_source')=='details' else None) or 'CNY'
    payments = [dict(p, currency=p.get('currency') or original_currency) for p in base.get('payments',[])]
    # 期次按原付款计划定位；按交易时间回放时，新流水不能抢占另一笔已选的计划行。
    mid_slots = {n: p for n, p in numbered_plans(payments) if n}
    reserved = {t['mid_payment_id'] for payment in parts(row)
                if (t := payment.get('target') or {}).get('mid_payment_id')}
    for r in parts(row):
        kind = r.get('stage','full')
        if kind=='full':
            continue
        currency = r.get('currency') or 'CNY'
        target = r.get('target') or {}
        matched_root = target.get('matched_root')
        mid_no = target.get('mid_no') if kind == 'mid' else None
        payment_id = target.get('mid_payment_id')
        if mid_no:
            eligible = ([p for p in payments if str(p.get('id')) == payment_id] if payment_id
                        else [mid_slots[mid_no]] if mid_no in mid_slots else [])
        else:
            eligible = [p for p in payments if str(p.get('id')) not in reserved]
        slot = next((p for p in eligible if p.get('stage_type')==kind and p.get('actual_amount') is None
                     and (not matched_root or not p.get('matched_order_ids')
                          or list(map(str,p['matched_order_ids'])) == [matched_root])
                     and p['currency']==currency and (p.get('planned_amount') is None
                     or Decimal(str(p['planned_amount']))==Decimal(r['amount']))), None)
        if slot is None:
            slot = dict(id=str(uuid5(NAMESPACE_URL,r.get('account','gz_gf')+':'+r['fingerprint'])),stage_no=len(payments)+1,
                        stage_type=kind,planned_amount=None,currency=currency,proofs='')
            payments.append(slot)
        if mid_no:
            slot['mid_no'] = mid_no
        if target.get('plan_stage') == 'final' and kind == 'mid':
            # 前期款被撤销的尾款临时算作部分收款，不能抢占被撤销的中期款序号。
            slot['plan_stage'] = 'final'
        if matched_root:
            slot['matched_order_ids'] = [matched_root]
        slot.update(incoming_matched=True,incoming_fingerprint=r.get('account','gz_gf')+':'+r['fingerprint'],
                    actual_amount=r['amount'],payment_time=r['at'],payment_timing=timing(r),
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
NO_AMOUNT_MATCH = '截至交易后首个工作日，未找到同金额结算单元'


def project_models():
    from models import TranslationProject
    from project_customer_finance import MODELS
    from interpretation_models import InterpretationProject
    return {**MODELS,'translation':TranslationProject,'interpretation':InterpretationProject}


def clients_with_projects(db, ids, directory=None):
    """核实项目本身，不受交易日期、是否已付款、币种或计价完整度影响。"""
    from sqlalchemy import select, union_all
    from models import SubClient
    if not ids:
        return set()
    # 项目只保存实际选择的末级档案。一级档案查询包含它下面的二级，不能借用兄弟项目。
    children = getattr(directory, 'children', {})
    sub_ids = {uid for uid in ids if client_level(directory, uid)}
    roots = set(ids) - sub_ids
    descendants = {k:uid for uid in sub_ids for k in children.get(str(uid), ())}
    queries = []
    for model in project_models().values():
        if roots:
            queries.append(select(model.client_id).where(model.client_id.in_(roots)))
            queries.append(select(SubClient.parent_client_id).select_from(model)
                           .join(SubClient, model.sub_client_id == SubClient.id)
                           .where(SubClient.parent_client_id.in_(roots)))
        if sub_ids:
            queries.append(select(model.sub_client_id).where(model.sub_client_id.in_(sub_ids | descendants.keys())))
    found = set(db.scalars(union_all(*queries)))
    return (found & set(ids)) | {descendants[k] for k in found if k in descendants}


SIMILAR_NAME = '客户名称近似，需人工核实后登记'
UNKNOWN_NAME = '系统中无法查到该客户的全称'
LEGACY_UNKNOWN_NAME = '系统中无法查到该客户'
DUPLICATE_NAME = '系统中有同名客户，无法唯一确定，请人工核实'
SECOND_LEVEL_REVIEW = '已匹配二级子客户，需人工确认后入账'


def payer_ids(directory, payer):
    """精确全称优先。前缀同名保留所有不同客户，后续沿用重名及子客户限制。"""
    name = client_key(payer)
    if name in directory and not name.endswith('...'):
        return directory[name]
    prefix = payer_prefix(name)
    if not prefix:
        return []
    index = getattr(directory, 'prefixes', None)
    if index is None:
        index = defaultdict(dict)
        # 全称完全一致的母子档案沿用原规则。仅靠前缀匹配时仍要保留每个候选。
        families = getattr(directory, 'family_names', {})
        for key, ids in directory.items():
            if start := payer_prefix(key):
                index[start].update(dict.fromkeys(families.get(key, ids)))
        if isinstance(directory, ClientDirectory):
            directory.prefixes = index
    return list(index.get(prefix, ()))


def short_name_ids(directory, payer):
    """简称仅用于人工核对，不能进入全称、前缀或绑定账户的自动入账索引。"""
    key = client_key(payer)
    if not key or key in directory or key.endswith(('...', '…')) or any(c in key for c in '*•●□█�×?'):
        return []
    return list(getattr(directory, 'short_names', {}).get(key, ()))


class ClientDirectory(dict):
    """按全称与英文全称索引，同一客户的两个名称只算一份。"""
    def __init__(self, rows):
        super().__init__()
        self.primary_names = {}
        self.short_names = defaultdict(dict)
        self.full_names = {}
        self.english_names = {}
        self.family_names = {}
        self.roots = {}
        self.parents = {}
        self.children = defaultdict(set)
        for uid, full, english, *aliases in rows:
            self.add(uid, full, english, aliases=aliases)

    def add(self, uid, full, english, root=None, parent=None, *, aliases=()):
        for alias in aliases:
            if alias and (key := client_key(alias)):
                self.short_names[key][uid] = alias
        self.prefixes = None
        self.primary_names[str(uid)] = full
        self.full_names[str(uid)] = full or english
        if english:
            self.english_names[str(uid)] = english
        if root:
            self.roots[str(uid)] = root
        if parent:
            self.parents[str(uid)] = str(parent)
            self.children[str(parent)].add(uid)
        for key in {client_key(full), client_key(english)} - {''}:
            self.setdefault(key, []).append(uid)

    def group_parent_names(self):
        """母客户的台账已包含子客户。同一全称只查询一次，保留各档案的其他名称。"""
        self.prefixes = None
        for name, ids in self.items():
            if len(ids) < 2:
                continue
            roots = [uid for uid in ids if not client_level(self, uid)]
            if len(roots) != 1 or any(client_level(self, uid) == 2 or
                                      client_root(self, uid) != roots[0] for uid in ids):
                continue
            # 中文全称和另一档案的英文全称交叉命中时，仍须人工核实。
            if not any(all(client_key(field.get(str(uid))) == name for uid in ids)
                       for field in (self.full_names, self.english_names)):
                continue
            self[name] = roots
            self.family_names[name] = ids


def family_payer(directory, payer):
    return client_key(payer) in getattr(directory, 'family_names', ())


def client_full_name(directory, uid, default):
    return getattr(directory, 'full_names', {}).get(str(uid)) or default


def client_directory(db):
    # 同一提取事务内的核对、候选明细和通知共用一份客户目录。
    cached=db.info.get('receipt_client_directory')
    if cached and cached[0] is db.get_transaction():
        return cached[1]
    from models import Client, SubClient
    from sub_client_hierarchy import SubClientHierarchy, ready
    directory = ClientDirectory(db.query(Client.id, Client.client_name, Client.english_name,
                                         Client.client_short_name, Client.english_short_name))
    if ready(db):
        for row in db.query(SubClient.id, SubClient.client_name, SubClient.english_name,
                            SubClient.parent_client_id, SubClientHierarchy.parent_sub_client_id,
                            SubClient.client_short_name, SubClient.english_short_name
                            ).outerjoin(SubClientHierarchy, SubClientHierarchy.sub_client_id == SubClient.id):
            directory.add(*row[:5], aliases=row[5:])
        directory.group_parent_names()
    if db.info.get('receipt_directory_tx') is not None and db.info['receipt_directory_tx'] is db.get_transaction():
        db.info['receipt_client_directory']=(db.get_transaction(),directory)
    return directory


def client_level(directory, uid):
    if str(uid) in getattr(directory, 'parents', {}):
        return 2
    return int(str(uid) in getattr(directory, 'roots', {}))


def payer_match_details(directory, payer):
    """核对原始户名，不用人工选择的结算客户或付款登记反推户名命中。"""
    key = client_key(payer)
    if not key:
        return ['客户名：未提供', '流水未提供可核对的对方户名']
    if '*' in key:
        return ['客户名：需人工核实', '户名含星号，不能按完整名称自动核对']
    if aliases := short_name_ids(directory, key):
        names = '、'.join(client_full_name(directory, uid, payer) for uid in aliases)
        return ['客户名：简称匹配，需人工核实', f'付款户名与 {len(aliases)} 个客户的简称一致：{names}。请核实客户及结算单元，未自动入账。']
    ids = payer_ids(directory, key)
    if not ids:
        return ['客户名：未匹配', '中英文全称及户名前缀均未命中']
    exact = key in directory and not key.endswith('...')
    prefix = payer_prefix(key)
    basis = '全称' if exact else ('前 12 个英文字母' if prefix.isascii() else '前 8 个汉字')
    if len(ids) > 1:
        return ['客户名：需人工核实', f'{basis}命中 {len(ids)} 个客户档案，无法唯一确定']
    uid = ids[0]
    if exact and key == client_key(getattr(directory, 'english_names', {}).get(str(uid))):
        basis = '英文全称'
    level = client_level(directory, uid)
    owner = ('母客户', '一级子客户', '二级子客户')[level]
    if family_payer(directory, key):
        owner = '同名母客户和一级子客户'
    name = client_full_name(directory, uid, payer)
    suffix = '，需人工确认' if level == 2 else ''
    return ['客户名：已匹配', f'{basis}匹配{owner}「{name}」{suffix}']


def client_root(directory, uid):
    return getattr(directory, 'roots', {}).get(str(uid), uid)


def unit_matches_client(directory, uid, unit):
    if str(unit.get('client')) != str(client_root(directory, uid)):
        return False
    if not client_level(directory, uid):
        return True
    key = str(uid)
    members = unit.get('subClientIds') or [unit.get('subClientId')]
    return any(str(member) == key or directory.parents.get(str(member)) == key
               for member in members if member)


def similar_names(payer, directory):
    """保留原核对状态和通知分派门槛。人工展示另用 incoming_project_names。"""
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
    ids = payer_ids(directory, name)
    hits = [] if ids else similar_names(name, directory)
    prefix = name.rstrip('.…')
    suggestions = []
    if not hits and len(prefix) >= 4:
        suggestions = list(dict.fromkeys(client_full_name(directory, uid, full)
                          for full, ids in directory.items() if full.startswith(prefix) for uid in ids))[:10]
    reason = SIMILAR_NAME if hits else UNKNOWN_NAME
    if len(ids) > 1:
        reason = DUPLICATE_NAME
        if name not in directory:
            suggestions = [client_full_name(directory, uid, name) for uid in ids][:10]
    elif family_payer(directory, name):
        return dict(reason='已找到同名母客户和一级子客户，请点击“再次核对”', matched_client=True,
                    similar=[], suggestions=[], options=[])
    elif ids:
        if client_level(directory,ids[0])==2:
            return second_level_review()
        reason = '客户已找到，请重新核对'
    details = payer_match_details(directory, name)
    if hits:
        details.append(f'近似户名：找到 {len(hits)} 个候选，需人工确认')
    details.append('结算单元：未确定唯一客户，未按户名核对应收金额' if not ids or len(ids)>1
                   else '结算单元：请再次核对')
    return dict(reason=reason, similar=hits, match_details=details,
                matched_client=False, options=[], suggestions=suggestions)


def _display_details(rows, directory=None, *, db):
    """存量记录缺少当时的步骤，只读比对当前档案，不重跑核对或修改收款。"""
    names = {}
    for i, row in enumerate(rows):
        if row.get('match_details') or row.get('archived_override'):
            continue
        payer = row.get('payer')
        if row.get('excluded') or row.get('resolution') == '已取消核对':
            details = ['客户名：未重新核对', '原核对结果请查看核对历史']
        elif row.get('legacy_project'):
            details = ['客户名：已人工核实', '已登记为新系统以前的项目']
        elif row.get('recheck_conflict') or row.get('payer_review'):
            details = ['客户名：需人工核实', '识别结果有冲突，未按本次识别结果入账']
        elif row.get('manual_input') and not row.get('target'):
            details = ['客户名：待人工核实', '补录或订正后尚未完成核对']
        elif not row.get('fingerprint') and not row.get('target'):
            details = ['客户名：未核对', '流水信息不完整，未继续核对应收及付款登记']
        elif row.get('reason') == '重复流水，未重复登记':
            details = ['客户名：未重复核对', '查重命中已登记的流水，未再次匹配结算单元']
        elif not client_key(payer):
            details = ['客户名：未提供', '原流水没有可核对的对方户名']
        else:
            key = client_key(payer)
            if key not in names:
                if directory is None:
                    directory = client_directory(db)
                status, basis = payer_match_details(directory, payer)
                names[key] = [status + '（当前档案）', '按当前档案比对：' + basis,
                              '仅查询客户档案，未重新执行自动核对']
            details = list(names[key])
        if row.get('amount_only'):
            details.append('人工仅按金额选定结算单元')
        elif row.get('registered_link'):
            details.append('已关联原付款登记，未重复入账')
        elif '没有同金额的付款登记' in (row.get('reason') or ''):
            details.append('付款登记：已查到该收款方式和币种，金额未匹配')
        rows[i] = dict(row, match_details=details)
    return rows


def incoming_display_rows(db, *, selected=None, directory=None):
    # 老流水按当前项目重新判断提示，不写回凭证、不触发入账。
    # 线上收款参与余额及查重，但没有可供截图工作台操作的原图。
    rows = [r for r in (records(db) if selected is None else selected) if not r.get('online')]
    pending = {i:client_key(r.get('payer')) for i,r in enumerate(rows)
               if r.get('matched_client') and not r.get('target') and not r.get('excluded')
               and r.get('reason') in (NO_AMOUNT_MATCH, NO_PROJECTS)}
    unresolved = {i:client_key(r.get('payer')) for i,r in enumerate(rows)
                  if not r.get('target') and not r.get('excluded') and r.get('reason') in (UNKNOWN_NAME,LEGACY_UNKNOWN_NAME,SIMILAR_NAME,DUPLICATE_NAME,'客户全称未匹配或重名')}
    if not pending and not unresolved:
        return _display_details(rows, directory, db=db)
    if directory is None:
        directory = client_directory(db)
    hints = {name:unmatched_name(name,directory) for name in set(unresolved.values())}
    for i,name in unresolved.items():
        before = rows[i]
        rows[i] = {**before, **hints[name]}
        if before.get('match_details') and before.get('reason') == rows[i].get('reason'):
            rows[i]['match_details'] = before['match_details']
        else:
            rows[i].pop('match_details', None)
    matches = {name:ids[0] for name in set(pending.values()) if len(ids := payer_ids(directory, name)) == 1}
    found = clients_with_projects(db, {uid for uid in matches.values() if uid}, directory)
    for i,name in pending.items():
        uid = matches.get(name)
        if uid and client_level(directory,uid)==2:
            rows[i] = {**rows[i], **second_level_review()}
            rows[i].pop('match_details', None)
            continue
        missing = bool(uid and uid not in found)
        reason = NO_PROJECTS if missing else NO_AMOUNT_MATCH
        if reason != rows[i].get('reason'):
            rows[i] = {k:v for k,v in rows[i].items() if k != 'match_details'}
        rows[i] = dict(rows[i], no_projects=missing, reason=reason)
    return _display_details(rows, directory, db=db)


def paid_notice(unit):
    notice = {k:unit[k] for k in ('key','label','period','date','balances')}
    return dict(notice, clientId=unit.get('clientId') or unit.get('client'), module=unit.get('module'))


def _amount_lookup_allowed(row, directory):
    name = client_key(row.get('payer'))
    return bool(row.get('account') not in PERSONAL and name and len(payer_ids(directory, name)) != 1
                and client_key(row.get('match_name') or name) == name)


def _amount_index(units, previous):
    """只索引单币种人民币、金额完整、尚无任何收款登记的结算单元。"""
    occupied = {key for r in previous if r.get('target') for key in r['target']['roots']}
    result = defaultdict(list)
    for unit in units:
        if unit.get('missing_projects') or unit['paid'] or unit['full'] or occupied.intersection(unit['roots']):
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
    at = datetime.fromisoformat(row['at'])
    for unit in by_amount.get(Decimal(row['amount']), ()):
        if eligible_at(row,unit,at):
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
        ids = payer_ids(directory, name)
        if len(ids)==1:
            owners[name] = ids[0]
        if (include_amount and not row.get('target') and _amount_lookup_allowed(row,directory)
                and booked_keys.isdisjoint(_transaction_keys(row))):
            unresolved.append(row)
    if not owners and not unresolved:
        return empty
    ids = set(owners.values())
    grouped = {str(uid):[] for uid in ids}
    by_root = defaultdict(list)
    for uid in ids:
        by_root[str(client_root(directory,uid))].append(uid)
    root = client_root(directory,next(iter(ids))) if len(by_root)==1 and not unresolved else None
    units = candidates(db,user,root,summary=True)
    for unit in units:
        if unit['full']:
            for uid in by_root.get(unit['client'], ()):
                if unit_matches_client(directory, uid, unit):
                    grouped[str(uid)].append(paid_notice(unit))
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
    # 付款计划只保存在确认资料中，未收款时也要读取。整批一次查完。
    with_details = list(projects.values())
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


def _board_plans(db, module, units, check_units, *, include_schedules=False):
    """口译、标注、招聘共用客户工作区。按有效单号或未出单时完整的母订单集合读取。"""
    from interpretation_board_payments import initial
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance
    from payment_plan_storage import unbilled_plan

    wanted = {(str(u['client_id']), u['ledger_board_id']): set(map(str,u['ledger_root_ids'])) for u in units
              if u.get('client_id') and u.get('ledger_board_id')}
    needed_details = {(str(u['client_id']), u['ledger_board_id']) for u in check_units
                      if u.get('client_id') and u.get('ledger_board_id')}
    plans, schedules, unbilled = {}, defaultdict(list), {}
    clients = {UUID(client) for client, _ in wanted}
    if include_schedules:
        clients.update(UUID(str(u['client_id'])) for u in units if u.get('client_id') and u.get('ledger_kind') == 'merged')
    if not clients:
        return plans, schedules, unbilled
    fallback = defaultdict(set)
    workspace = Finance.payload['_oral_workspace']
    for client, boards, pending in db.query(Finance.client_id, workspace['boards'],
            workspace['unbilled_payment_plans']).filter(Finance.client_id.in_(clients)):
        unbilled[str(client)] = pending or {}
        active = [b for b in boards or [] if b['status'] == 'active' and b['group'].startswith(module + ':')]
        uses = Counter(uid for b in active for uid in {line['root_id'] for line in b['statement']['rows']})
        for board in active:
            key = (str(client), board['id'])
            if key not in wanted:
                continue
            registered = board.get('payment_registration')
            if registered is not None or not include_schedules or key in needed_details:
                plans[key] = initial(db, board, {'boards': boards})['payments']
            if include_schedules:
                if registered is not None:
                    schedules[key].append((registered.get('confirmation') or {}).get('payment_plan'))
                elif (board.get('mode') in ('monthly', 'sub_client') and all(uses[root] == 1 for root in wanted[key])
                      and (plan := unbilled_plan(pending or {}, module, wanted[key]))):
                    schedules[key].append(plan)
                else:
                    # 只带入未被多张单据共用的实际计费母订单。
                    for line in board['statement']['rows']:
                        root = line['root_id']
                        if line.get('counted_in_total', True) and uses[root] == 1 and root in wanted[key]:
                            fallback[UUID(root)].add(key)
    if fallback:
        from icbc_payment_plans import project_registrations
        for root, value in project_registrations(db, module, set(fallback)).items():
            for key in fallback[root]:
                schedules[key].append(((value or {}).get('confirmation') or {}).get('payment_plan'))
    return plans, schedules, unbilled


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
        key = p.get('incoming_fingerprint') or p.get('id')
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
    if (unit.get('missing_projects') or unit.get('full') or unit.get('deposit_currency') != (row.get('currency') or 'CNY')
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


def merged_pricing(unit, roots, projects):
    """只在未出单的合并组内按计费根订单汇总，零元是已填金额。"""
    from finance_settlement_ledger import money_sum
    rows = {str(p['id']): p for p in unit.get('audit_projects') or []}
    for item in unit.get('items') or []:
        uid = str(item['id'])
        rows[uid] = {**rows.get(uid, {}), **item}
    known, missing = [], []
    for uid in roots:
        member = rows.get(uid, {})
        totals = member.get('billing_totals')
        if totals and None not in totals.values():
            known.append(totals)
        else:
            missing.append(dict(id=uid, order_no=projects[uid].order_no,
                                project_name=member.get('project_name') or getattr(projects[uid], 'project_name', '')))
    return money_sum(known), missing


def incoming_search_date(project, fallback=None):
    from annotation_progress_time import business_datetime
    stamp = (getattr(project,'customer_reception_time',None) or
             getattr(project,'customer_confirmation_time',None) or getattr(project,'customer_consultation_time',None))
    if stamp:
        return business_datetime(stamp).date().isoformat()
    return fallback.isoformat() if fallback else None


def _special_payment_states(db, client_ids):
    """只读特殊结算付款字段，避免逐个客户加载整份对账工作区。"""
    if not client_ids:
        return {}
    from customer_statement_workspace import Client, StatementWorkspace, require_ready
    from fastapi import HTTPException
    require_ready(db)
    rows=db.query(Client.id, StatementWorkspace.payload['special_payments']).outerjoin(
        StatementWorkspace, StatementWorkspace.client_id==Client.id).filter(Client.id.in_(client_ids))
    result={str(uid):states or {} for uid,states in rows}
    if len(result)!=len(client_ids):
        raise HTTPException(404,'客户不存在')
    return result


def candidates(db,user,client_id=None,details=False,*,summary=False,on_unit=None,layered=False):
    from incoming_statement_amounts import prepare_amounts
    from incoming_special_units import linked_payment
    from invoice_settlement_units import ledger
    from annotation_progress_time import business_datetime
    from translation_revenue import order_date
    models = project_models()
    result = []
    for module, label in MODULES.items():
        from payment_screenshot_progress import phase
        phase('ledger')
        try:
            units = ledger(db,user,module,client_id=client_id,incoming=True)
        finally:
            phase('checking')
        if details or layered:
            prepare_amounts(db, module, units)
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
        schedule_units = units if details or layered else check_units
        check_roots = {str(k) for u in schedule_units for k in u['ledger_root_ids']}
        root_uses = Counter(str(k) for u in units for k in set(u['ledger_root_ids']))
        translation_plans = (_translation_plans(db, {k:projects[k] for k in check_roots if k in projects})
                             if check_roots and module == 'translation' else {})
        if module != 'translation':
            board_plans, board_schedules, unbilled = _board_plans(
                db, module, schedule_units, check_units, include_schedules=details or layered)
        if module=='translation':
            special_payments = _special_payment_states(db,{
                UUID(str(u.get('client_id') or client_id)) for u in units
                if u.get('invoice_scope')=='special' and (u.get('client_id') or client_id)})
        special_boards = {}
        if module != 'translation':
            members = [p for u in units if u.get('invoice_scope') == 'special' for p in u.get('audit_projects') or []]
            if members:
                from interpretation_board_payments import ledger_units
                boards, _ = ledger_units(db, members, module, include_individual=True)
                special_boards = {(b['client_id'], b['id']): b for b in boards}
        for unit in units:
            roots = sorted(set(map(str,unit['ledger_root_ids'])))
            if not roots or any(k not in projects for k in roots):
                continue
            members = unit.get('audit_projects') or []
            amounts = unit['ledger_amounts']
            special = unit.get('invoice_scope')=='special'
            missing = []
            if unit.get('ledger_kind') == 'merged' and not unit.get('ledger_board_id'):
                subtotal, missing = merged_pricing(unit, roots, projects)
                if missing:
                    amounts = subtotal
            if unit.get('ledger_pending') and not missing:
                amounts = {}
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
            schedules = []
            shared = False
            if special and module=='translation':
                # 特殊结算的收款按工作区和本单进账计算，不能再叠加台账投影。
                receipts = {}
                states = special_payments[str(client)]
                for key,data in states.items():
                    month,_,part=key.partition(':')
                    if month not in unit['ledger_months'] or (numbers and part!='0' and part not in numbers):
                        continue
                    conf = data.get('confirmation') or {}
                    # 特殊结算只允许在已出单时设计划。未出单的同月项目不能套用别单计划。
                    if unit.get('ledger_board_id') and (part == '0' or part in numbers):
                        schedules.append(conf.get('payment_plan'))
                        shared |= bool(conf.get('payment_plan') and unit.get('split_special_roots'))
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
                linked = linked_payment(db,module,unit.get('ledger_board_id'),[] if unit.get('split_special_roots') else roots)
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
                schedules = board_schedules.get(key, [])
            elif module=='translation':
                for root in roots:
                    plans.extend(translation_plans.get(root, []))
                    plan = (getattr(projects[root], 'payment_confirmation', None) or {}).get('payment_plan')
                    schedules.append(plan)
                    shared |= bool(plan and root_uses[root] > 1)
            elif details or layered or paid:
                from business_finance_payment import registration as original_registration
                from payment_plan_storage import unbilled_plan
                for item in unit.get('items') or [unit]:
                    registration_data = original_registration(item.get('payload') or {})
                    plans.extend(registration_data.get('payments',[]))
                    schedules.append((registration_data.get('confirmation') or {}).get('payment_plan'))
                if not special and unit.get('ledger_kind') == 'merged' and (plan := unbilled_plan(
                        unbilled.get(str(client), {}), module, roots)):
                    schedules = [plan]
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
            if cycle:=unit.get('dispatch_cycle'):
                target['dispatch_cycle']=cycle
                target['label']=label+' · '+str(cycle['months'])+'个月付款 · '+'、'.join(i['order_no'] for i in cycle['units'][0]['items'])
            if missing:
                target['missing_projects'] = missing
            # 合并单元的第一行可能是其他子客户，必须检查每个实际计费根订单。
            target['subClientIds'] = sorted({str(sid) for k in roots if (sid:=getattr(projects[k],'sub_client_id',None))})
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
            if (details or layered) and len(amounts) == 1 and None not in amounts.values():
                code = next(iter(amounts))
                payable = target if eligible else currency_unit(target, code)
                if payable:
                    sources = unit['project_amounts']
                    bases = []
                    refs = references(payable, sources, plans, code=code, bases=bases)
                    schedule = payment_schedule(schedules, plans, payable, code, shared=shared)
                    if details:
                        if schedule:
                            target['plan_items'] = schedule['items']
                            if schedule['warning']:
                                target['plan_warning'] = schedule['warning']
                            for item in schedule['items']:
                                refs.append(dict(label=item['label']+('（已收）' if item['paid'] else ''),
                                                 amount=item['amount']))
                        target['references'] = refs
                    if layered:
                        target['_pricing'] = pricing(unit, sources, code, bases, projects)
                        target['_pricing']['orders']=[projects[k].order_no for k in roots]
                        target['_pricing']['order_info']={projects[k].order_no:dict(id=str(k),name=projects[k].project_name,date=incoming_search_date(projects[k],d))
                                                          for k,d in zip(roots,dates) if projects[k].order_no}
                        if schedule:
                            target['_pricing']['schedule'] = schedule
            if on_unit:
                on_unit(target, unit, plans, projects)
            result.append(target)
    return result


def references(target,members,plans,*,code='CNY',bases=None):
    values=[]
    received=Decimal(target['received'])
    deposits=sum(Decimal(str(p.get('actual_amount') or 0)) for p in plans
                 if p.get('stage_type')=='deposit' and (p.get('currency') or 'CNY')==code)
    def add(label,value,net=False):
        if value is None:return
        amount=Decimal(str(value))
        if amount<=0:return
        if net and bases is not None:
            bases.append((label,amount))
        values.append(dict(label=label,amount=format(amount,'.2f')))
        if net and deposits!=received and 0<deposits<amount:
            add(label+'－已付定金',amount-deposits)
        if net and 0<received<amount:
            add(label+'－实收金额',amount-received)
    label = '费用汇总' if target['special'] and 'board' in target and not target['board'] else '实际结算金额'
    add('已填项目小计' if target.get('missing_projects') else label if target['special'] else '应收金额',target['amount'],True)
    for key,label in [('billing_totals','项目计费金额' if len(members)==1 else '费用汇总'),
                      ('totals_excl_tax','不含税总价'),('totals_incl_tax','含税总价'),
                      ('calculated_totals','原价'),('calculated_totals_excl_tax','不含税原价'),('calculated_totals_incl_tax','含税原价'),
                      ('adjusted_totals','调整后金额')]:
        amounts=[(p.get(key) or {}).get(code) for p in members]
        if amounts and all(a is not None for a in amounts):
            add(label,sum(Decimal(str(a)) for a in amounts),True)
    for p in members:
        prefix=(p.get('order_no') or '')+' ' if len(members)>1 else ''
        if len(members)>1:add(prefix+'项目计费金额',(p.get('billing_totals') or {}).get(code))
        if p.get('currency') not in (None,code):continue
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
                    if value is not None and p.get('currency') in (None,code):
                        changed=True
                    else:
                        value=(p.get('totals_'+kind) or {}).get(code)
                    if value is None:break
                    subtotals.append(Decimal(str(value)))
                if changed and len(subtotals)==len(members):add(label+title+'合计',sum(subtotals),True)
    for mid, p in numbered_plans(plans):
        if (p.get('currency') or 'CNY')!=code:continue
        stage=p.get('stage_type')
        label='尾款（前期款已撤销）' if p.get('plan_stage') == 'final' else (
            f'第{mid}次进度款' if stage=='mid' else STAGES.get(stage,'付款'))
        add(label+' · 预定付款金额',p.get('planned_amount'))
        add(label+' · 实际付款金额',p.get('actual_amount'))
    add('实收金额',target['received'])
    return values


def _transaction_keys(row):
    account_id = row.get('account','gz_gf')
    keys = {(account_id,field,row[field]) for field in ('fingerprint','serial') if row.get(field)}
    if row.get('online') and row.get('serial'):
        from icbc_matching import ALIPAY
        wallet = {'pay_wechat': WECHAT, 'pay_alipay': ALIPAY}.get(account_id)
        if wallet:
            keys.add((wallet, 'serial', row['serial']))
    if row.get('ocr_fingerprint'):
        keys.add((account_id,'fingerprint',row['ocr_fingerprint']))
    return keys


def booked_payment(row, previous):
    keys = _transaction_keys(row)
    return next((p for p in previous if p.get('target') and not keys.isdisjoint(_transaction_keys(p))),None)


def already_booked(row, previous):
    return booked_payment(row,previous) is not None


def show_duplicate_payments(rows, previous):
    """展示时以当前有效付款为准，包括跨截图列数和行号已变化的同一流水。"""
    booked = {}
    for paid in previous:
        if paid.get('target') and not paid.get('excluded'):
            for key in _transaction_keys(paid):
                booked[key] = paid
    for row in rows:
        if (row.get('target') or row.get('archived_override') or row.get('excluded')
                or row.get('resolution')=='已取消核对'):
            continue
        keys = _transaction_keys(row)
        if row.get('possible_income') and row.get('payer') and row.get('at') and not row.get('fingerprint'):
            # 旧版误判跨列时只允许查重，不在查询过程中为这笔生成付款或可自动匹配的指纹。
            keys.add((row['account'],'fingerprint',_bank_key(row['payer'],row['at'],row['possible_income'])))
        hit = next((booked[k] for k in keys if k in booked), None)
        if not hit:
            if row.get('reason')=='重复流水，未重复登记':
                row['reason']='原匹配已撤销，可再次核对'
                row['match_details'] = ['客户名：待重新核对', '原付款匹配已撤销，本笔尚未重新核对']
            continue
        if any(row.get(k) and hit.get(k) and row[k]!=hit[k] for k in ('serial','counterparty')):
            continue
        target = hit['target']
        row['duplicate_of'] = {k:hit[k] for k in ('receipt','image','line') if k in hit}
        row['duplicate_payment'] = dict(period=target.get('period'),label=target.get('label') or target.get('orderNo'),
                                        stage=hit.get('stage') or 'full',amount=hit.get('amount'))
        if target.get('mid_no'):
            row['duplicate_payment']['mid_no'] = target['mid_no']
        row['reason'] = '重复流水，原付款已保留，本次未重复入账'
        row['match_details'] = ['客户名：未重复核对', '查重：已找到有效的原付款登记']


def payment_notice(row,target):
    return dict(line=row.get('line'),transaction_no=row.get('transaction_no'),payer=row.get('payer'),amount=row.get('amount'),at=row.get('at'),
                currency=row.get('currency') or 'CNY',
                date_only=row.get('date_only',False),period=target.get('period'),
                label=target.get('label') or target.get('orderNo'))


def match(row, options, previous, choice=None, *, require_unique=False):
    if already_booked(row,previous):
        return dict(reason='重复流水，未重复登记',options=[])
    available, possible, review = ranked_matches(row, options, previous, require_unique=require_unique and not choice)
    if review:
        return dict(reason=review, progress_review=review==PROGRESS_REVIEW, amount_review=True, options=[])
    # 同层同额仍优先无付款记录的结算单元，然后按来单时间由近到远排列。
    fresh = [o for o in available if not o.get('possible_deposit_refund')]
    available = sorted(fresh or available,key=lambda o:(o['date'],o['created'],o['key']),reverse=True)
    transaction_day = api_time(datetime.fromisoformat(row['at'])).date()
    available.sort(key=lambda o:date_priority(transaction_day,date.fromisoformat(o['date'])))
    if not available:
        result = dict(reason='已有付款登记，保留原记录' if possible else NO_AMOUNT_MATCH, options=[])
        if possible:
            result['possible_duplicates']=[payment_notice(row,o) for o in possible]
        return result
    target = next((o for o in available if o['key']==choice),None) if choice else available[0]
    if not target:
        raise HTTPException(409,'结算单元已变化，请刷新后重新核对')
    return dict(target=target,stage=target.get('matched_stage','full'),options=available,reason='同金额有多个结算单元' if len(possible)>1 else '')


def lock(db):
    if db.get_bind().dialect.name=='postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(261217001)'))
    refresh(db)


def second_level_review():
    return dict(reason=SECOND_LEVEL_REVIEW, sub_client_review=True, matched_client=True,
                similar=[], suggestions=[], options=[])


def _company_checks(row, units, result):
    """说明本次公司账户核对实际使用的时间、应收、付款计划及既有收款条件。"""
    if units is None:
        return ['项目：该客户及其下属客户没有可查项目', '应收金额：无结算单元可核对']
    if not units:
        return ['结算单元：有项目，未找到可核对的人民币应收金额']
    eligible = [unit for unit in units if eligible_at(row, unit)]
    details = [f'交易时间：{len(units)} 个人民币结算单元中，{len(eligible)} 个符合时间条件']
    if not eligible:
        details.append('应收金额：没有符合时间条件的结算单元，未继续比对')
        return details
    amount = f"{row.get('currency') or 'CNY'} {row['amount']}"
    target = result.get('target')
    reason = result.get('reason')
    if target:
        basis = target.get('match_basis') or '结算单元应收'
        details.append(f'金额：{amount} 匹配{basis}')
        if len(result.get('options') or []) > 1:
            details.append('同额多单：优先选择无付款登记的结算单元，再按来单时间从近到远选择')
        if target.get('possible_deposit_refund'):
            details.append('付款登记：已有定金，本次收到全额，请核实是否退定金')
        elif target.get('paid'):
            details.append(f"付款登记：此前已收 {row.get('currency') or 'CNY'} {target.get('received') or '0.00'}")
        else:
            details.append('付款登记：所选结算单元此前没有付款记录')
    elif reason == NO_AMOUNT_MATCH:
        details.append(f'金额：{amount} 未匹配应收金额、项目金额或待收差额')
        if all(unit.get('full') for unit in eligible):
            details.append('付款登记：符合时间条件的结算单元均已付全款')
    elif result.get('possible_duplicates'):
        details.append(f'金额：{amount} 命中已有付款的结算单元，未重复入账')
    elif result.get('amount_review'):
        details.append(f'金额：{amount} 有候选，未自动入账')
    plans = [u['_pricing']['schedule'] for u in eligible if (u.get('_pricing') or {}).get('schedule')]
    if plans and not (target or {}).get('plan_stage'):
        warnings = list(dict.fromkeys(plan['warning'] for plan in plans if plan.get('warning')))
        details.append('付款计划：' + ('、'.join(warnings) if warnings else '未按计划期次自动入账'))
    return details


def save_amount_check(db, user, row, cache, receipt=None):
    from incoming_receivable_hints import compare_amount
    row.pop('amount_comparison', None)
    row.pop('customer_hint', None)
    details = {} if receipt is not None else None
    report = compare_amount(db, user, row, cache, details=details)
    if report:
        row['customer_hint'] = report.pop('customer_hint', None)
        row['amount_comparison'] = report
        if receipt is not None:
            from incoming_comparisons import save_snapshot
            save_snapshot(receipt,row,details)


def resolve(db,user,row,previous,cache,choice=None):
    from incoming_batch_ledger import invalidate
    result = _resolve_current(db,user,row,previous,cache,choice)
    if result.get('target') and cache.get('_reused_ledger'):
        # 重查整套规则（含候选唯一性），不能只复查旧快照选出的那一个项目。
        invalidate()
        cache.clear()
        result = _resolve_current(db,user,row,previous,cache,choice)
    if result.get('target'):
        invalidate()
    return result


def _resolve_current(db,user,row,previous,cache,choice=None):
    from incoming_bindings import index, lookup
    if 'payer_bindings' not in cache:
        cache['payer_bindings'] = index(previous)
    if not choice:
        from incoming_proof_match import proof_match
        proof_result = proof_match(db,user,row,previous,cache)
        if proof_result is not None:
            return proof_result
    if not row.get('payer') and row.get('ocr_payer_text'):
        return dict(name_review=True,reason='户名待核实，请人工确认客户及结算单元',options=[],
                    match_details=['客户名：户名待核实，仅用于人工候选'])
    bound, warning = lookup(row,cache['payer_bindings'])
    if bound:
        directory = cache.get('clients') or cache.get(None)
        if directory is None:
            directory = client_directory(db)
        name = directory.full_names.get(bound['client'])
        ids = payer_ids(directory,name) if name else []
        if (len(ids)!=1 or str(ids[0])!=bound['client'] or str(client_root(directory,ids[0]))!=bound['root']
                or any(str(i)!=bound['client'] for i in directory.get(client_key(row.get('payer')),[]))):
            warning = '绑定客户已变化或存在同名客户，请人工核实'
    if warning:
        return dict(reason=warning,options=[],match_details=['客户名：'+warning])
    if not bound:
        from incoming_comparison_dates import lacks_payer_name
        if row.get('payer') and not lacks_payer_name(row):
            directory = cache.get('clients',cache.get(None))
            if directory is None:
                directory = client_directory(db)
            cache['clients'] = cache[None] = directory
            from icbc_matching import contact_clients, masked_aliases, wallet_mask
            key = client_key(row['payer'])
            ids = payer_ids(directory,key)
            primary = getattr(directory,'primary_names',None)
            exact = (len(ids)==1 and key in directory and
                     (primary is None or client_key(primary.get(str(ids[0])))==key))
            aliases = short_name_ids(directory,row['payer'])
            if not exact and not aliases and len(ids)<=1:
                reason = ''
                if ids and client_level(directory,ids[0])!=2:
                    reason = '英文全称匹配' if key in directory else '客户名称前缀匹配'
                elif not ids and contact_clients(db,row,cache):
                    reason = '联系人姓名匹配'
                elif not ids and masked_aliases(directory,wallet_mask(row),cache):
                    reason = '星号户名与客户简称匹配'
                if reason:
                    if already_booked(row,previous):
                        return dict(reason='重复流水，未重复登记',options=[])
                    return dict(name_review=True,reason=reason+'，请人工确认客户及结算单元',options=[],
                                match_details=['客户名：'+reason+'，仅供人工核对','未按客户全称自动入账'])
            if aliases:
                if already_booked(row, previous):
                    return dict(reason='重复流水，未重复登记',options=[])
                return dict(reason='客户简称匹配，请人工确认客户及结算单元，未自动入账',
                            short_name_review=True,matched_client=True,options=[],similar=[],suggestions=[],
                            match_details=payer_match_details(directory,row['payer']))
        return _resolve(db,user,row,previous,cache,choice)
    return dict(bound_client=bound['client'], name_review=True, options=[],
                reason='已绑定支付户名，请人工确认客户及结算单元',
                match_details=['客户名：已绑定支付户名 '+bound['alias']+' → '+name+'，仅供人工核对'])


def _resolve(db,user,row,previous,cache,choice=None):
    from models import Client
    if row.get('account') in PERSONAL:
        if already_booked(row, previous):
            return dict(reason='重复流水，未重复登记', options=[],
                        match_details=['客户名：未重复核对', '原付款已登记，未再次核对结算单元和付款登记'])
        result = resolve_personal(db,user,row,previous,cache)
        if (not result.get('target') and not result.get('mask_priority') and
                not result.get('sub_client_review') and not result.get('matched_client') and
                not payer_ids(cache.get('clients',{}),row.get('payer') or '')):
            from icbc_matching import _units
            from incoming_receivable_hints import explain
            return explain(result,row,_units(db,user,cache),cache.get('clients'),cache)
        return result
    name = client_key(row['payer'])
    if name.endswith(('...','…')):
        name=name.rstrip('.…')+'...'
    if name not in cache:
        if None not in cache:
            cache[None] = client_directory(db)
        clients = payer_ids(cache[None], name)
        if len(clients)!=1:
            result = unmatched_name(name,cache[None])
            if not clients:
                from incoming_receivable_hints import explain
                from icbc_matching import _units
                return explain(result,row,_units(db,user,cache),cache[None],cache)
            return result
        directory, uid = cache[None], clients[0]
        if client_level(directory, uid)==2:
            return dict(second_level_review(), match_details=[
                *payer_match_details(directory, row['payer']), '结算单元：二级子客户需人工选择，未自动核对应收'])
        root = client_root(directory, uid)
        db.query(Client.id).filter_by(id=root).with_for_update().one()
        units = candidates(db,user,root,layered=True,summary=True)
        cache[('registered',name)] = dict(clients=directory,units=units)
        options = [restrict_payer({k:v for k,v in o.items() if k!='balances'},directory,uid) for o in units
                   if unit_matches_client(directory,uid,o) and ('balances' not in o or currency_unit(o,'CNY'))]
        for option in options:
            option['clientName'] = client_full_name(directory, uid, option.get('clientName'))
        cache[name] = options if options or clients_with_projects(db,clients,directory) else None
    result = match(row,cache[name] or [],previous,choice,require_unique=family_payer(cache.get(None), name))
    registration_cache = cache.get(('registered',name))
    if registration_cache and not choice and row.get('account') in COMPANY:
        if already_booked(row,previous):
            return dict(reason='重复流水，未重复登记',options=[])
        uid = payer_ids(cache[None],name)[0]
        owners = {str(uid):client_full_name(cache[None],uid,row['payer'])}
        registration = check_registration(db,user,row,previous,registration_cache,owners,
                                          has_receivable=bool(result.get('target')))
        if combined := compare_candidates(registration, result.get('target'), payer_match_details(cache[None],row['payer'])):
            return combined
    if cache[name] is None and result.get('reason') == NO_AMOUNT_MATCH:
        result['reason'] = NO_PROJECTS
    return {**result,'matched_client':True,'similar':[],'suggestions':[],
            'match_details': [*payer_match_details(cache[None], row['payer']),
                              *_company_checks(row, cache[name], result)]}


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
        prior={r['line']:r for r in numbered_entries([x for x in owner.results.get(KEY,[]) if x['image']==key],owner.results.get('_replaced')) if r['line']>0}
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


def conflict_candidates(item, originals, account):
    for old in originals:
        if ((account in SINGLE_RECEIPT and old.get('target'))
                or old.get('source_line', old['line']) == item['line']
                or (item.get('serial') and old.get('serial') == item['serial'])
                or (old.get('at') == item.get('at') and old.get('payer') == item.get('payer'))):
            yield old


def conflict_snapshot(old):
    fields = ('transaction_no','payer','at','amount','currency','date_only','counterparty','serial','extracted_at',
              'reviewer','reviewed_at','resolution','match_note','transaction_remark')
    return dict({k:old.get(k) for k in fields}, line=old.get('source_line',old['line']),
                label=(old.get('target') or {}).get('label'))


def keep_operation(row):
    """定位有付款或人工操作的旧行，供覆盖留痕。是否沿用其状态另行判断。"""
    return bool(row.get('legacy_project') or row.get('target') or row.get('manual_input') or row.get('manual_edit') or manual_exclusion(row)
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
    if before.get('legacy_project'):
        return before.get('fingerprint') == item.get('fingerprint')
    if before.get('target') or before.get('manual_edit'):
        return True
    if before.get('resolution')=='已取消核对' and item.get('fingerprint'):
        return False
    if match_only:
        return keep_operation(before)
    if manual_exclusion(before):
        return False
    return not item.get('fingerprint') and keep_operation(before)


def parse_saved_table(account, table, auto=True):
    parser = mobile_parser(account) or parse
    parsed = parser(table) if auto else (dict(line=i,reason='待人工录入流水') for i,cells in enumerate(table['rows'],1)
              if any(clean(c.get('text')) for c in cells))
    parsed = numbered_entries(parsed)
    attach_remarks(table, parsed, auto=auto, account=account)
    attach_accounts(table, parsed, auto=auto, account=account)
    return parsed


def process(db,user,receipt,image,table,auto=True,*,reextract=False,match_only=False,audit=None,old_table=None):
    lock(db)
    previous = list(records(db))
    db.info['receipt_directory_tx']=db.get_transaction()
    cache = {}
    entries = list(receipt.results.get(KEY,[]))
    if audit is None:
        audit={}
    audit.update(overwrites=[],duplicate_payments=[],possible_duplicates=[])
    prior=numbered_entries([r for r in entries if r['image']==str(image)],receipt.results.get('_replaced')) if reextract else []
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
    parsed = parse_saved_table(receipt.account, table, auto)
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
    # 银行明细常按时间倒序。先核对较早的款，列表和原图行号保持原顺序。
    start = len(entries)
    # 同图重提时按交易身份保留通知、回执和说明，不能按可能移动的行号转给另一笔。
    deliveries = defaultdict(deque)
    for old in prior:
        if old.get('delivery') and old.get('fingerprint'):
            deliveries[old['fingerprint']].append(old['delivery'])
    numbers = {r['line']:r.get('transaction_no') for r in parsed}
    for record in audit['overwrites']:
        record['transaction_no'] = numbers.get(record.get('line'))
    positions = {item['line']:i for i,item in enumerate(parsed)}
    for item in sorted(parsed,key=lambda r:r.get('at') or ''):
        item.update(extracted_at=extracted_at,image=str(image),account=receipt.account,operator=str(user.id),processed_at=now().isoformat())
        if deliveries.get(item.get('fingerprint')):
            item['delivery'] = deliveries[item['fingerprint']].popleft()
        existing = retained.get(item['line'])
        if existing and carry_forward(existing,item,match_only):
            current={**existing,'image':str(image),'line':item['line'],'transaction_no':item.get('transaction_no'),
                     'extracted_at':extracted_at or existing.get('extracted_at')}
            if not existing.get('manual_edit'):
                for field in ('transaction_remark','transaction_accounts','transaction_fields','transaction_remark_items'):
                    current[field] = item[field]
            if not existing.get('manual_input') and not existing.get('manual_edit') and item.get('fingerprint'):
                if client_key(current.get('payer')) != client_key(item.get('payer')):
                    current.pop('match_details', None)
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
                item.update(reason='重复流水，未重复登记',options=[],
                            match_details=['客户名：未重复核对', '查重：保留原付款，未再次核对结算单元和付款登记'])
            else:
                item.update(resolve(db,user,item,previous,cache))
                audit['possible_duplicates'].extend(item.pop('possible_duplicates',[]))
            counts['checked']+=1
            conflicts = [conflict_snapshot(old) for old in conflict_candidates(item, keep, receipt.account)]
            if conflicts:
                item['conflict_originals'] = conflicts
                item.pop('target',None)
                item.pop('registered_link',None)
                item.pop('registration_checked',None)
                item.pop('proof_recommended',None)
                item['match_details'] = ['客户名：需人工核实', '复读结果与原记录冲突，未采用本次匹配结果']
                item.update(reason='再次提取与原核对记录不一致，需人工核实',recheck_conflict=True)
                counts['conflicts']+=1
            elif item.get('registered_link'):
                counts['linked']=counts.get('linked',0)+1
            elif item.get('target'):
                counts['booked']+=1
        save_amount_check(db,user,item,cache,receipt)
        previous.append(dict(item,_batch_credit=True) if item.get('target') else item)
        entries.append(item)
    entries[start:] = sorted(entries[start:], key=lambda entry:positions[entry['line']])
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


def amount_options(db,user,row,previous,client_id=None,*,units=None):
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
    if units is None:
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
        public = {k:v for k,v in o.items() if k not in ('_pricing','balances')}
        choices.append(dict(public,clientName=name,gap='0.00',signature=sha256(str(identity).encode()).hexdigest()))
    transaction_day = api_time(datetime.fromisoformat(row['at'])).date()
    choices.sort(key=lambda o:(o['created'],o['key']),reverse=True)
    return sorted(choices,key=lambda o:date_priority(transaction_day,date.fromisoformat(o['date'])))


def options_for(db,user,row,previous,*,include_paid=False,offer_amount=False,directory=None,all_hints=False):
    if directory is None:
        directory = client_directory(db)
    payer = row.get('match_name') or row['payer']
    name = client_key(payer)
    if '*' in name and row.get('account') in WALLETS:
        from icbc_matching import manual_masked_clients
        hits = manual_masked_clients(db, dict(row,payer=payer), {'clients':directory})
        if hits:
            return dict(masked_names=sorted(set(hits.values())),options=[],paid=[])
    aliases = short_name_ids(directory, name)
    if len(aliases)>1:
        return dict(reason='多个客户使用相同简称，请选择客户全称', options=[], paid=[],
                    similar=[dict(name=client_full_name(directory,uid,payer), percent=100) for uid in aliases])
    ids = aliases or payer_ids(directory, name)
    if len(ids)!=1:
        hints = unmatched_name(name,directory)
        if offer_amount and not ids:
            from incoming_project_names import display_hits, project_names
            matches = project_names(dict(row,payer=payer),directory,{}, {})
            hints['similar'] = display_hits(payer,matches)
            if hints['similar']:
                hints['reason'] = SIMILAR_NAME
        if (include_paid or offer_amount) and _amount_lookup_allowed(row,directory):
            from incoming_receivable_hints import suggestions
            units = candidates(db,user,summary=True,layered=True)
            return dict(hints,amount_only=True,paid=[],options=amount_options(db,user,row,previous,units=units),
                        receivable_hints=suggestions(row,units,directory,{},all_hints=all_hints) if not ids else [])
        if hints['similar']:
            if not ids and _amount_lookup_allowed(row,directory):
                from incoming_receivable_hints import explain
                return explain(hints,row,candidates(db,user,summary=True,layered=True),directory,{})
            return hints
        raise HTTPException(422,hints['reason'])
    if already_booked(row,previous):
        raise HTTPException(409,'该流水已登记，请勿重复入账')
    result=[]
    paid=[]
    unpriced=[]
    personal = row.get('account') in PERSONAL
    plans_by_unit = {}
    def capture_plans(target, unit, plans, projects):
        plans_by_unit[target['key']] = plans
    for o in candidates(db,user,client_root(directory,ids[0]),True,summary=include_paid or personal,on_unit=capture_plans):
        if not unit_matches_client(directory, ids[0], o):
            continue
        o['clientName'] = client_full_name(directory, ids[0], o.get('clientName'))
        if (include_paid and not o['full'] and o.get('missing_projects')
                and len(o['missing_projects']) == len(o['roots']) and eligible_at(row,o)):
            unpriced.append(dict(label=o['label'], missing_projects=o['missing_projects']))
            continue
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
        if o['full'] or not eligible_at(row,o):
            continue
        def diff(ref):
            return abs(Decimal(ref['amount'])-Decimal(row['amount']))
        for ref in o['references']:
            ref['gap']=format(diff(ref),'.2f')
        o['references'].sort(key=diff)
        o['gap']=format(abs(Decimal(o['remaining'])-Decimal(row['amount'])),'.2f')
        o['due_gap']=format(abs(Decimal(o['amount'])-Decimal(row['amount'])),'.2f')
        net = Decimal(o['amount']) - Decimal(o['received'])
        o['net_gap']=format(abs(net-Decimal(row['amount'])),'.2f')
        occupied = [p for p in previous if p.get('target') and set(o['roots']).intersection(p['target']['roots'])]
        if prior_match(row,o,occupied)=='deposit':
            o['possible_deposit_refund']=True
        o['mid_options'] = open_installments(plans_by_unit.get(o['key'], []), occupied, row, o['key'])
        manual_schedule(o, Decimal(row['amount']))
        o['signature']=sha256(str((o['key'],o['roots'],o['client'],o['period'],o['amount'],o['received'],
                                   o.get('possible_deposit_refund'),o.get('has_progress'),o.get('missing_projects'),
                                   o['mid_options'], o.get('plan_items'), o.get('plan_warning'))).encode()).hexdigest()
        result.append(o)
    if not result and not paid and not clients_with_projects(db,ids,directory):
        raise HTTPException(422,NO_PROJECTS)
    result.sort(key=lambda o:(o['paid'],Decimal(o['gap'])))
    if include_paid:
        return dict(options=result,paid=sorted(paid,key=lambda o:o['date'],reverse=True),
                    **({'unpriced':unpriced} if unpriced else {}))
    return result


def clear_amount_selection(row):
    if row.pop('amount_only',None):
        row.pop('match_name',None)
        row['matched_client'] = False


def recover_retry_row(receipt, row):
    """复用存档原表的表头和相邻行，只接受本笔的唯一、完整解析结果。"""
    from finance_payment_screenshots import can_auto_match
    if (row.get('fingerprint') and row.get('payer') or row['line'] <= 0
            or row.get('source_event') is not None or row.get('source_line')
            or any(row.get(k) for k in ('manual_input','manual_edit','edited_at','payer_review','archived_override'))):
        return row
    table = receipt.results.get(row['image'])
    if not isinstance(table, dict) or not table.get('rows') or not can_auto_match(receipt.account, table):
        return row
    if row.get('extracted_at') and table.get('read_at') and row['extracted_at'] != table['read_at']:
        return row
    if receipt.account == WECHAT and not (table.get('wechat_reference_at') or table.get('read_at')):
        if not row.get('extracted_at'):
            return row
        table = {**table, 'read_at':row['extracted_at']}
    matches = [item for item in parse_saved_table(receipt.account, table) if item['line'] == row['line']]
    if len(matches) != 1:
        return row
    item = matches[0]
    if not item.get('fingerprint'):
        # 时间等仍有缺失，只补展示证据，不能把原文金额当成可入账金额。
        if row.get('fingerprint') or any(row.get(k) and item.get(k) and row[k]!=item[k]
                                         for k in ('payer','at','currency','serial','counterparty','shop_payment_amount','shop_actual_amount')):
            return row
        evidence = {k:item[k] for k in ('ocr_income','ocr_time_text','ocr_amount_text','ocr_payer_text')
                    if item.get(k) and not row.get(k)}
        if row.get('amount') or row.get('possible_income'):
            evidence.pop('ocr_income',None)
        return {**row,**evidence} if evidence else row
    if row.get('fingerprint') and not item.get('payer'):
        return row
    for field in ('payer','at','currency','counterparty','serial','shop_payment_amount','shop_actual_amount'):
        if row.get(field) and row[field] != item.get(field):
            return row
    for field in ('amount','ocr_income','possible_income'):
        if row.get(field) and receipt_amount(str(row[field])) != item['amount']:
            return row
    recovered = {**row, **item, 'reason':''}
    if row.get('fingerprint') and row['fingerprint'] != item['fingerprint']:
        recovered['ocr_fingerprint'] = row['fingerprint']
    for field in ('recognition_issue','ocr_time_text','ocr_amount_text','ocr_payer_text','ocr_income',
                  'possible_income','alipay_evidence','wechat_evidence','unverified_amount'):
        if field not in item:
            recovered.pop(field, None)
    return recovered


def retry_comparison(db, user, row, previous, guard, *, details=None):
    """只用当前台账复核，禁止改写已有付款、剔除状态或触发新通知。"""
    from incoming_receivable_hints import compare_amount
    cache = {}
    report = compare_amount(db, user, row, cache, details=details)
    parts = [guard]
    if report:
        parts.append(f"同额结算单元 {report['receivables']} 个，同额付款登记 {report['registrations']} 笔")
        probe = dict(row, payer=row.get('payer') or '', fingerprint=row.get('fingerprint') or '',
                     amount=report['amount'], currency=report['currency'])
        for key in ('target','registered_link','match_name','excluded','legacy_project','duplicate_payment','duplicate_of'):
            probe.pop(key, None)
        if not probe.get('at') or not mobile_time(str(probe['at'])[:19]):
            parts.append('请核实交易时间')
        elif not probe['payer'] and probe['account'] in COMPANY:
            parts.append('请补充对方户名')
        else:
            outcome = resolve(db,user,probe,previous,cache)
            target = outcome.get('target')
            if target:
                parts.append('本次候选 '+str(target.get('label') or target.get('key')))
            if outcome.get('reason'):
                parts.append(outcome['reason'])
    else:
        parts.append('请补充或核实收入金额和币种')
    if details is not None and report:
        parts.append(f"客户名候选项目 {report.get('project_count',0)} 个，近似金额 {report['near']} 个")
        parts.append('已更新比对明细，保留原核对状态，未新增入账')
    else:
        parts.append('仅比对，未改动原记录，未新增入账')
    return dict(retry_only=True, retry_summary='。'.join(parts), amount_comparison=report)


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
    if action=='retry' and data.get('retry_fingerprint') is not None and data['retry_fingerprint']!=(before.get('fingerprint') or ''):
        raise HTTPException(409,'该行流水已变化，请刷新后再核对')
    if before.get('legacy_project') and action!='retry':
        raise HTTPException(409,'已在原财务总表登记，不能重复匹配')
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
    if action=='retry':
        from finance_payment_screenshots import _summary_status
        if receipt.account not in COMPANY and receipt.account not in PERSONAL:
            raise HTTPException(422,'该账户没有自动核对规则')
        if _summary_status(row)=='系统已成功核对':
            raise HTTPException(409,'本笔已由系统成功核对，请刷新')
        guard = next((message for condition,message in (
            (row.get('legacy_project'),'已在原财务总表登记'),
            (row.get('excluded'),'本笔已剔除'),
            (row.get('target') or row.get('registered_link'),'已有匹配，保留原付款'),
            (row.get('duplicate_of') or row.get('duplicate_payment') or booked_payment(row,previous),'重复流水'),
            (row.get('recheck_conflict'),'再次提取与原记录不一致'),
        ) if condition),None)
        if guard:
            return retry_comparison(db,user,row,previous,guard)
        recovered = recover_retry_row(receipt, row)
        if recovered is not row and recovered.get('fingerprint') and booked_payment(recovered, previous):
            return retry_comparison(db,user,recovered,previous,'原表重新解析后发现重复流水')
        row = recovered
        if not row.get('fingerprint'):
            # 识别不完整时仅更新比对快照，不触发匹配、分派或通知。
            from incoming_comparisons import save_snapshot
            details = {}
            comparison = retry_comparison(db,user,row,previous,'流水识别不完整，请核实原图',details=details)
            if comparison['amount_comparison']:
                report = comparison['amount_comparison']
                updated = dict(before,amount_comparison=report,customer_hint=report.pop('customer_hint',None))
                for field in ('ocr_income','ocr_time_text','ocr_amount_text','ocr_payer_text'):
                    if row.get(field):
                        updated[field] = row[field]
                save_snapshot(receipt,updated,details)
                entries[i] = updated
                receipt.results = {**receipt.results,KEY:entries}
                refresh(db)
                comparison['comparison_ref'] = updated['comparison_ref']
            return comparison
    row.pop('match_details', None)
    row.pop('progress_review', None)
    row.pop('amount_review', None)
    row.pop('proof_recommended', None)
    row.pop('sub_client_review', None)
    row.pop('name_review', None)
    row.pop('short_name_review', None)
    result = dict(target=None,reason='',options=[],resolution='已取消核对',stage=stage,difference_reason='')
    comparison_cache = {}
    if action=='cancel' or (action=='review' and not choice):
        if not row.get('target'):
            raise HTTPException(409,'该笔匹配已删除，请刷新')
        result.update(removed_target=row['target'],stage=row.get('stage','full'))
        result['match_details'] = ['客户名：待重新核对', '原匹配已撤销，原核对结果保留在核对历史']
    elif action in ('exclude','restore'):
        if row.get('target'):
            raise HTTPException(409,'请先取消该笔核对')
        result.update(excluded=action=='exclude',reason='人工剔除' if action=='exclude' else '已恢复，待核对',
                      resolution='人工剔除' if action=='exclude' else '恢复行')
        result['match_details'] = ['客户名：未重新核对', '本次仅剔除流水，未执行匹配' if action=='exclude' else '已恢复流水，请重新核对']
    elif row.get('excluded'):
        raise HTTPException(409,'该行已剔除，请先恢复')
    elif (action in ('options','manual') and (
            data.get('registration_only') or row.get('registered_link')
            or receipt.account in PERSONAL and not clean(data.get('match_name')))
          or action=='review' and row.get('registered_link')):
        if action=='review':
            signature = row['registered_link']['signature']
        else:
            row=inputs(row,data)
            signature = data.get('signature')
        probe = row
        if data.get('proof_clock') and data.get('registration_only') and action in ('options','manual'):
            key = (data.get('candidate_page') or {}).get('unit') if action=='options' else choice
            probe = dict(row,_proof_clock_unit=key)
        if action=='options':
            try:
                page = data.get('candidate_page')
                choices = registration_options(db,user,probe,previous,client=data.get('registration_client'),
                                            registration_only=data.get('registration_only',False),all_hints=bool(page))
                return paginate(db,row,choices,page)
            finally:
                refresh(db)
        result.update(confirm_registration(db,user,probe,previous,choice,signature,difference_reason,
                                           quick=action=='review',client=data.get('registration_client'),
                                           registration_only=data.get('registration_only',False)))
    elif action in ('manual','options'):
        row=inputs(row,data)
        if action=='options':
            try:
                page = data.get('candidate_page')
                choices = options_for(db,user,row,previous,include_paid=data.get('include_paid',False),
                                      offer_amount=True,all_hints=bool(page))
                return paginate(db,row,choices,page)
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
            directory = client_directory(db)
            choices=options_for(db,user,row,previous,directory=directory)
        if isinstance(choices,dict):
            raise HTTPException(422,SIMILAR_NAME)
        target=next((o for o in choices if o['key']==choice and o['signature']==data.get('signature')),None)
        if not target:
            raise HTTPException(409,'结算单元或付款金额已变化，请重新匹配')
        amount=Decimal(row['amount'])
        if data.get('candidate_client'):
            # 截图快照之后可能又录入了实收，提交时在锁内读取所选单元的最新付款。
            from icbc_matching import payment_plans
            if any(p.get('currency')==(row.get('currency') or 'CNY') and Decimal(p['amount'])==amount
                   for p in payment_plans(db,[target])):
                raise HTTPException(409,'该单元已有同额付款登记，请刷新明细并关联原付款')
        remaining=Decimal(target['amount'])-Decimal(target['received'])
        if stage not in STAGES or stage in ('deposit','full') and target['paid'] and not (
                stage=='full' and target.get('possible_deposit_refund')):
            raise HTTPException(422,'已有付款记录，请选择进度款或尾款')
        if stage in ('deposit','mid') and amount>=remaining and not target.get('missing_projects'):
            raise HTTPException(422,'达到或超过待收金额，请选择全款或尾款')
        if stage in ('full','final') and (amount!=remaining or target.get('missing_projects')) and not difference_reason.strip():
            raise HTTPException(422,'请填写付款差额原因')
        if stage != 'full':
            target.pop('possible_deposit_refund', None)
        mid_options = target.pop('mid_options', [])
        if stage == 'mid':
            # 旧版仅发送 stage=mid，沿用首个可用期次。新版保存时再次核实所选期次。
            mid_no = data.get('mid_no')
            option = next((item for item in mid_options if mid_no is None or item['mid_no'] == mid_no), None)
            if not option:
                raise HTTPException(409,'进度款期次已收款或与登记不符，请重新查询')
            target['mid_no'] = option['mid_no']
            if option.get('payment_id'):
                target['mid_payment_id'] = option['payment_id']
        selected_installment(target, stage, amount)
        if target.get('plan_stage') == 'final':
            target['prior_incoming'] = format(sum(
                (Decimal(r['amount']) for r in previous if (r.get('target') or {}).get('key') == target['key']
                 and not r.get('registered_link') and (r.get('currency') or 'CNY') == (row.get('currency') or 'CNY')),
                Decimal(0)), '.2f')
        target.pop('references',None)
        result.update(target=target,matched_client=True,resolution='人工核对',difference_reason=difference_reason.strip())
        if amount_only:
            result.update(amount_only=True,match_name=target['clientName'],resolution='仅金额匹配 · 人工核对',
                          similar=[],suggestions=[])
            result['match_details'] = ['客户名：未唯一匹配', '仅金额匹配：人工选择同额结算单元，未按户名自动入账']
        else:
            result['match_details'] = payer_match_details(directory, row.get('payer'))
            if client_key(row.get('match_name')) != client_key(row.get('payer')):
                result['match_details'].append('按人工指定客户查询，原流水户名的比对结果单独保留')
            result['match_details'].append('结算单元：人工选定' + (f"「{target['clientName']}」" if target.get('clientName') else ''))
            if not target.get('missing_projects'):
                result['match_details'].append(f"金额：进账 {row.get('currency') or 'CNY'} {amount:.2f}，核对前待收 {remaining:.2f}")
    elif action=='retry':
        row.pop('match_name',None)
        result.update(resolve(db,user,row,previous,comparison_cache))
        result['processed_at']=now().isoformat()
        if not result.get('registered_link'):
            result.update(resolution='重新核对')
    elif action=='review' and choice:
        original=next((o for o in row.get('options',[]) if o['key']==choice),None)
        if not original:
            raise HTTPException(409,'请从原核对候选中选择结算单元')
        result=resolve(db,user,row,previous,comparison_cache,choice)
        if not result.get('target') or any(original[field]!=result['target'][field] for field in ('roots','period','client','amount')):
            raise HTTPException(409,'结算单元内容已变化，请重新核对')
        if any(original.get(k)!=result['target'].get(k) for k in ('received','matched_root','matched_stage','mid_no','plan_stage')
               if k in original):
            raise HTTPException(409,'实收金额或匹配项目已变化，请重新核对')
        result.update(reason='',resolution='人工核对')
    else:
        raise HTTPException(422,'请选择核对操作及结算单元')
    row.pop('bound_client',None)
    if result.get('bound_client'):
        row['bound_client'] = result['bound_client']
    if manual or action=='retry':
        if result.get('proof_recommended'):
            row['proof_recommended'] = result['proof_recommended']
        save_amount_check(db,user,row,comparison_cache,receipt)
    row.pop('batch_removed',None)
    row.pop('mask_priority',None)
    row.pop('removed_target',None)
    row.pop('wechat_near',None)
    row.pop('registration_clients',None)
    row.pop('registration_checked',None)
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
    row.pop('payer_binding',None)
    row.pop('binding_warning',None)
    entries[i] = {**row,**result,'history':history,'reviewer':None if action=='retry' else user.full_name or user.username,
                  'reviewer_id':str(user.id),'reviewed_at':now().isoformat()}
    if manual and data.get('bind_payer') and result.get('target') and not result.get('reason'):
        from incoming_bindings import attach
        if warning := attach(db,receipt,entries[i],previous):
            entries[i]['binding_warning'] = warning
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
