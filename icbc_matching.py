"""手机银行进账核对。已在价格窗口登记的实收只关联，不能再写一笔收款。"""
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256

from fastapi import HTTPException

from boc_receipt import SUPPORTED_CURRENCIES
from icbc_payment_plans import payment_plans
from incoming_layers import ranked_matches, restrict_payer


ACCOUNT = 'zzf_icbc'
BOC = 'zzf_boc'
ABC = 'zzf_abc'
CMB = 'zzf_cmb'
ALIPAY = 'alipay'
WECHAT = 'lulu'
SHOP = 'shop'
WALLETS = {ALIPAY, WECHAT, SHOP}
BOC_ACCOUNTS = {BOC:'赵震锋中行','ljq_boc':'LUU中行'}
CMB_ACCOUNTS = {CMB:'赵震锋招行','ljq_cmb':'LUU招行'}
PERSONAL = {ACCOUNT:'赵震锋工行', ABC:'赵震锋农行', **BOC_ACCOUNTS, **CMB_ACCOUNTS,
            ALIPAY:'公司（赵震锋）支付宝', WECHAT:'LULU微信', SHOP:'店铺公司微信'}
SINGLE_RECEIPT = {ACCOUNT, ABC, SHOP, *BOC_ACCOUNTS}
PENDING = '已系统自动匹配但存疑'
MASKED_REVIEW = '星号户名与客户全称的可见字符和位置一致，需人工确认'


def mobile_parser(account):
    """新提取、重读和历史文件归组须按同一规则识别交易。"""
    if account == ACCOUNT:
        from icbc_receipt import parse_icbc
        return parse_icbc
    if account == ABC:
        from abc_receipt import parse_abc
        return parse_abc
    if account in BOC_ACCOUNTS:
        from boc_receipt import parse_boc
        return parse_boc
    if account in CMB_ACCOUNTS:
        from cmb_receipt import parse_cmb
        return parse_cmb
    if account == ALIPAY:
        from alipay_receipt import parse_alipay
        return parse_alipay
    if account == WECHAT:
        from wechat_receipt import parse_wechat
        return parse_wechat
    if account == SHOP:
        from shop_receipt import parse_shop
        return parse_shop
    return None


def _matches_account(row, payment):
    from incoming_payments import clean
    name = PERSONAL[row['account']]
    return clean(payment['method']) in (clean(name),clean(name)+'(手机版)')


def currency_unit(unit, code):
    """只有单币种、已确定应收的单元可以新增收款，不能拿本币的默认值匹配美元。"""
    balances = unit.get('balances', [])
    if len(balances)!=1 or balances[0]['currency']!=code or balances[0]['amount'] is None:
        return None
    item = balances[0]
    return dict(unit, currency=code, amount=format(Decimal(item['amount']),'.2f'),
                received=item['received'], remaining=item['remaining'])


def _units(db, user, cache):
    from incoming_payments import candidates
    if 'units' not in cache:
        cache['units'] = candidates(db, user, summary=True, layered=True)
    return cache['units']


def wallet_mask(row):
    from incoming_payments import clean
    if row.get('account') not in WALLETS:
        return ''
    payer = clean(row.get('payer'))
    return payer if '*' in payer else ''


def masked_clients(db, row, cache):
    """每颗星只代替一个字符。不能靠总长度推断全星号户名，也不做子串匹配。"""
    from incoming_payments import clean, client_directory, client_full_name
    mask = wallet_mask(row)
    if not mask or not any(c.isalnum() for c in mask):
        return {}
    if 'clients' not in cache:
        cache['clients'] = client_directory(db)
    if 'names_by_length' not in cache:
        groups = {}
        for name, owners in cache['clients'].items():
            if '*' in name:
                continue
            for uid in owners:
                full = client_full_name(cache['clients'], uid, name)
                primary = clean(full)
                # 英文全称忽略大小写。中文户名中夹杂的可见字母仍按原字逐位核验。
                english = name.isascii() or name.casefold() != primary.casefold()
                alias = name if english else primary
                groups.setdefault(len(alias), []).append((alias, uid, full, english))
        cache['names_by_length'] = groups
    visible = [(i, c) for i, c in enumerate(mask) if c != '*']
    return {str(uid):full for name, uid, full, english in cache['names_by_length'].get(len(mask), ())
            if all(name[i].casefold() == c.casefold() if english else name[i] == c for i, c in visible)}


def _owners(db, row, cache):
    from incoming_payments import client_directory, client_key, client_full_name
    if not row.get('payer'):
        return {}
    if 'clients' not in cache:
        cache['clients'] = client_directory(db)
    directory = cache['clients']
    return {str(uid):client_full_name(directory, uid, row['payer'])
            for uid in directory.get(client_key(row['payer']), [])}


def _unit_owner(directory, owners, unit):
    """按结算单元的实际归属找户名，子客户 ID 不替代母客户 ID。"""
    from incoming_payments import unit_matches_client
    return next((uid for uid in owners if unit_matches_client(directory, uid, unit)), None)


def _direct(db, user, row, previous, cache, *, manual=False):
    """核对原币应收，允许实际定金后收到全额，进度款须人工核实。"""
    from incoming_payments import family_payer
    if row['account'] in (ACCOUNT, SHOP) or not row.get('payer') or row['payer'].endswith(('...','…')):
        return [], False
    mask = wallet_mask(row)
    if mask:
        owners = masked_clients(db, row, cache) if manual else {}
    elif row['account']==WECHAT and any(mark in row['payer'] for mark in ('•','…','●')):
        return [], False
    else:
        owners = _owners(db, row, cache)
    if not owners:
        return [], False
    options = []
    for unit in _units(db,user,cache):
        owner = _unit_owner(cache['clients'], owners, unit)
        if owner is None or unit['full']:
            continue
        target = currency_unit(unit, row['currency'])
        if not target:
            continue
        target = restrict_payer(target,cache['clients'],owner)
        options.append(dict(target,clientName=owners[owner]))
    matches, _, warning = ranked_matches(row,options,previous,
        require_unique=not manual and family_payer(cache['clients'], row['payer']))
    for target in matches:
        identity = (row['account'], row['fingerprint'], target['key'], target['client'], sorted(target['roots']),
                    target['period'], target['amount'], row['currency'], target['received'], target['clientName'],
                    target.get('matched_root'),target.get('matched_stage'),target.get('possible_deposit_refund'))
        target['signature'] = sha256(str(identity).encode()).hexdigest()
    return matches, warning


def _book(target,manual=False):
    return dict(target=target, matched_client=True, stage=target.get('matched_stage','full'), reason='', options=[],
                resolution='人工核对' if manual else '系统自动核对')


def _distance(day, plan):
    start = date.fromisoformat(plan['start_date'])
    end = date.fromisoformat(plan['end_date'])
    return max(0, (start-day).days, (day-end).days)


def _plans(db, user, row, previous, cache, *, manual=False):
    from incoming_payments import client_level, family_payer
    # 自动关联及其快速确认都须核实子客户。人工选单保留其他候选，供核实代付。
    owners = _owners(db, row, cache)
    masked = masked_clients(db, row, cache)
    if not manual and (masked or len(owners)>1 or any(client_level(cache['clients'],uid)==2 for uid in owners)):
        return
    preferred = masked or {uid:name for uid,name in owners.items() if client_level(cache['clients'],uid)}
    if not masked and family_payer(cache.get('clients'), row.get('payer')):
        # 付款登记回退也只能自动关联该母客户，不能因合并同名项扩大到其他客户。
        preferred = owners
    if 'plans' not in cache:
        cache['plans'] = payment_plans(db, _units(db,user,cache))
    used = {p['registered_link']['payment_id'] for p in previous if p.get('target') and p.get('registered_link')}
    day = date.fromisoformat(row['at'][:10])
    amount = Decimal(row['amount'])
    unique = set()
    for plan in cache['plans']:
        unit = plan['unit']
        owner = None
        if preferred:
            owner = _unit_owner(cache['clients'], preferred, unit)
            if owner is None and not manual:
                continue
            if owner is not None:
                unit = dict(unit, clientName=preferred[owner])
        key = (unit['key'], plan['payment_id'])
        if key in unique:
            continue
        compared = plan['amount']
        fields = {k:v for k,v in plan.items() if k != 'unit'}
        issues = []
        if plan['currency'] != row.get('currency','CNY'):
            # 只有人工候选查询和人工提交才可折算。自动核对永远不读取外币汇率。
            if not (manual and row['account'] in CMB_ACCOUNTS and row.get('currency')=='CNY'
                    and plan['currency'] in ('USD','EUR') and _matches_account(row,plan)):
                continue
            from cmb_exchange import convert, exchange_rates
            if 'rates' not in cache:
                cache['rates'] = exchange_rates(db, day)
            rate = cache['rates'].get(plan['currency'])
            if not rate:
                cache.setdefault('missing_rates',set()).add(plan['currency'])
                continue
            compared = convert(plan['amount'], rate['rate'])
            fields['conversion'] = dict(rate=rate['rate'], day=rate['day'], converted=compared,
                                        gap=format(abs(Decimal(compared)-amount),'.2f'))
            issues.append('外币折算仅供参考，须人工核实')
        unique.add(key)
        gap = abs(Decimal(compared) - amount)
        days = _distance(day, plan)
        if not _matches_account(row,plan):
            issues.append('付款方式不是'+PERSONAL[row['account']])
        if gap and 'conversion' not in fields:
            issues.append('登记金额不同')
        if plan['is_range'] and days:
            issues.append('交易日期不在付款区间内')
        elif days > 5:
            issues.append('相差超过5个自然日')
        if amount % 100 == 0:
            issues.append('整百金额须人工核实')
        if row.get('manual_input') or row.get('recheck_conflict'):
            issues.append('请人工核实原图')
        identity = (row['fingerprint'], unit['key'], unit['client'], sorted(unit['roots']),
                    unit['period'], sorted(fields.items()))
        yield dict(unit=currency_unit(unit,plan['currency']) or unit, owner=owner,
                   payment=fields, gap=format(gap,'.2f'), days=days,
                   occupied=plan['payment_id'] in used, issues=issues,
                   signature=sha256(str(identity).encode()).hexdigest())


def _link(item, manual=False):
    payment = dict(item['payment'], signature=item['signature'])
    unit = {k:v for k,v in item['unit'].items() if k not in ('balances','_pricing')}
    return dict(target=unit, registered_link=payment, stage=payment['stage'], matched_client=True,
                match_name=unit.get('clientName') or '', options=[],
                reason='' if manual else PENDING, resolution='人工核对' if manual else '系统自动核对')


def resolve_personal(db, user, row, previous, cache):
    from incoming_payments import client_level, SECOND_LEVEL_REVIEW
    owners = _owners(db, row, cache)
    if len(owners) > 1:
        # 即使只有一家有同额应收或付款登记，也不能据此消除中英文全称冲突。
        from incoming_payments import DUPLICATE_NAME
        return dict(reason=DUPLICATE_NAME, options=[])
    if any(client_level(cache['clients'], uid)==2 for uid in owners):
        return dict(reason=SECOND_LEVEL_REVIEW, sub_client_review=True, matched_client=True, options=[])
    if row['account']!=ACCOUNT:
        codes = SUPPORTED_CURRENCIES if row['account'] in BOC_ACCOUNTS else ('CNY',)
        if row.get('currency') not in codes:
            return dict(reason='收入币种未识别，需人工核实',options=[])
        if row['account']==SHOP and (row.get('shop_payment_amount') != row['amount']
                or row.get('shop_actual_amount') not in (None, row['amount'])):
            return dict(reason='微信支付金额缺失或与用户实付金额不一致，需人工核实', options=[])
        masked = masked_clients(db, row, cache)
        if masked:
            # 即便存在唯一的同额登记，也必须由操作人核实星号遮住的字符。
            if any(client_level(cache['clients'], uid)==2 for uid in masked):
                return dict(reason=SECOND_LEVEL_REVIEW, mask_priority=True, sub_client_review=True,
                            matched_client=True, options=[])
            return dict(reason=MASKED_REVIEW, mask_priority=True, options=[])
        matches, warning = _direct(db,user,row,previous,cache)
        if len(matches)>1:
            return dict(reason=f'全称、币种和应收金额一致的结算单元有 {len(matches)} 个，请人工选择',options=[])
        if matches:
            return _book(matches[0])
        if warning:
            from incoming_payments import PROGRESS_REVIEW
            return dict(reason=warning, progress_review=warning==PROGRESS_REVIEW,
                        amount_review=True, matched_client=True, options=[])
    elif (not row.get('icbc_detail_amount') or
            row['icbc_detail_amount'] != row.get('icbc_transaction_amount') or
            row['icbc_detail_amount'] != row['amount']):
        return dict(reason='工行两处金额缺失或不一致，需人工核实', options=[])
    if Decimal(row['amount']) % 100 == 0:
        return dict(reason='整百金额须人工核实', options=[])
    plans = list(_plans(db, user, row, previous, cache))
    exact = [p for p in plans if not p['issues']]
    if len(exact) > 1:
        reason = f'有 {len(exact)} 条付款登记符合条件，请人工选择'
    elif exact:
        if not exact[0]['occupied']:
            return _link(exact[0])
        reason = '该付款登记已关联其他流水，未重复匹配'
    else:
        name = PERSONAL[row['account']]+' '+row.get('currency','CNY')
        same_bank = [p for p in plans if _matches_account(row,p['payment'])]
        same_amount = [p for p in same_bank if not Decimal(p['gap'])]
        if same_amount:
            reason = '、'.join(min(same_amount, key=lambda p:p['days'])['issues'])
        elif same_bank:
            reason = name+' 没有同金额的付款登记'
        else:
            reason = '未找到'+name+' 付款登记'
    return dict(reason=reason, options=[])


def _unpaid_suggestions(db, row, units, directory, owners, masked):
    """没有付款登记时仅提示接近的未结清单元，实际登记仍走按客户核实的流程。"""
    from models import Client
    from uuid import UUID
    at = datetime.fromisoformat(row['at'])
    amount = Decimal(row['amount'])
    possible = []
    for unit in units:
        unit = currency_unit(unit, row.get('currency','CNY'))
        if not unit or unit['full']:
            continue
        if (Decimal(unit['remaining']) <= 0 or unit['date'] > row['at'][:10]
                or unit['created'] and datetime.fromisoformat(unit['created']) > at):
            continue
        owner = _unit_owner(directory, owners, unit)
        possible.append(dict(client=unit['client'], clientId=unit['client'], module=unit.get('module'),
                             clientName=owners.get(owner),
                             mask_priority=owner in masked, label=unit['label'], date=unit['date'],
                             period=unit['period'], remaining=unit['remaining'],
                             gap=format(abs(Decimal(unit['remaining'])-amount),'.2f'),
                             date_gap=(at.date()-date.fromisoformat(unit['date'])).days))
    by_amount = sorted(possible, key=lambda o:(Decimal(o['gap']),o['date_gap']))
    by_day = sorted(possible, key=lambda o:(o['date_gap'],Decimal(o['gap'])))
    hits = [s for i,s in enumerate(by_amount) if i < 10 or not Decimal(s['gap']) or s['clientName']]
    hits.extend(s for s in by_day[:10] if s not in hits)
    if not hits:
        return []
    hits.sort(key=lambda s:not s['clientName'])
    ids = {UUID(s['client']) for s in hits if not s['clientName']}
    names = {}
    if ids:
        names.update((str(uid),name) for uid,name in db.query(Client.id, Client.client_name).filter(Client.id.in_(ids)))
    return [dict(s,clientName=s['clientName'] or names[s['client']])
            for s in hits if s['clientName'] or names.get(s['client'])]


def registration_options(db, user, row, previous):
    """候选以付款明细为单位。同一单元的两期同额进度款不能合并。"""
    from incoming_payments import already_booked, client_level
    if already_booked(row, previous):
        raise HTTPException(409,'该流水已登记，请勿重复匹配')
    cache = {}
    masked = masked_clients(db, row, cache)
    owners = masked or {uid:name for uid,name in _owners(db,row,cache).items()
                        if client_level(cache['clients'],uid)}
    items = _plans(db, user, row, previous, cache, manual=True)
    options = []
    foreign = []
    for item in items:
        unit = {k:v for k,v in item['unit'].items() if k not in ('balances','_pricing')}
        if item['owner'] is not None:
            unit['mask_priority' if masked else 'sub_client_priority'] = True
        dest = foreign if 'conversion' in item['payment'] else options
        dest.append(dict(unit, registration=item['payment'], gap=item['gap'], date_gap=item['days'],
                         occupied=item['occupied'], issues=item['issues'], signature=item['signature']))
    def priority(o):
        return not (o.get('mask_priority') or o.get('sub_client_priority'))
    options.sort(key=lambda o:(priority(o),bool(o['issues']),Decimal(o['gap']),o['date_gap']))
    foreign.sort(key=lambda o:(priority(o),Decimal(o['gap']), o['date_gap']))
    unpaid = [] if row.get('target') else _unpaid_suggestions(db, row, cache['units'],cache.get('clients'),owners,masked)
    direct = [] if row.get('registered_link') else _direct(db,user,row,previous,cache,manual=True)[0]
    priority_names = [o['clientName'] for o in direct + options + unpaid if o.get('clientName') in masked.values()]
    return dict(registration_mode=True, options=options, paid=[], unpaid=unpaid, direct=direct,
                masked_names=list(dict.fromkeys([*priority_names, *sorted(set(masked.values()))])),
                foreign=foreign, missing_rates=sorted(cache.get('missing_rates',[])))


def confirm_registration(db, user, row, previous, choice, signature, difference_reason, *, quick=False):
    from incoming_payments import already_booked
    if already_booked(row, previous):
        raise HTTPException(409, '该流水已登记，请勿重复匹配')
    cache = {}
    if not quick and not row.get('registered_link'):
        for target in _direct(db,user,row,previous,cache,manual=True)[0]:
            if target['key']==choice and target['signature']==signature:
                return _book(target,manual=True)
    plans = list(_plans(db, user, row, previous, cache, manual=not quick))
    item = next((p for p in plans if p['unit']['key'] == choice and p['signature'] == signature), None)
    if not item or (quick and (item['issues'] or sum(not p['issues'] for p in plans) != 1)):
        raise HTTPException(409, '付款登记或候选已变化，请重新查询并选择')
    if item['occupied']:
        raise HTTPException(409, '该付款登记已关联其他流水，请先核实原匹配')
    if ('conversion' not in item['payment'] and Decimal(item['gap'])
            and item['payment']['stage'] in ('full','final') and not difference_reason.strip()):
        raise HTTPException(422, '请填写付款差额原因')
    return dict(_link(item, manual=True), difference_reason=difference_reason.strip())
