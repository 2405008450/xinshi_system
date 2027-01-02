"""手机银行进账核对。已在价格窗口登记的实收只关联，不能再写一笔收款。"""
import re
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256

from fastapi import HTTPException

from boc_receipt import SUPPORTED_CURRENCIES
from icbc_payment_plans import payment_plans as read_payment_plans
from incoming_layers import date_priority, eligible_at, ranked_matches, restrict_payer
from receipt_payer import payer_prefix
from shop_receipt import payment_difference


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
COMPANY = {'gz_gf':'广州公司公账', 'sh_gf':'上海公司公账',
           'sz_pa_web':'深圳公司公账', 'sz_pa_mobile':'深圳公司公账'}
PENDING = '已系统自动匹配但存疑'
ROUND_REVIEW = '整百金额须人工核实'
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
    if row['account'] in COMPANY:
        from finance_payment_screenshots import ACCOUNTS
        names = {COMPANY[row['account']]}
        for group in ACCOUNTS.values():
            names.update(name for key,name in group.items() if COMPANY.get(key)==COMPANY[row['account']])
        return clean(payment['method']) in {clean(name) for name in names}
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
        from incoming_batch_ledger import read_units
        cache['units'] = read_units(db,cache,lambda:candidates(db, user, summary=True, layered=True))
    return cache['units']


def wallet_mask(row):
    from incoming_payments import clean
    if row.get('account') not in WALLETS:
        return ''
    payer = clean(row.get('payer'))
    return payer if '*' in payer else ''


def masked_clients(db, row, cache):
    return masked_name_clients(db,wallet_mask(row),cache)


def manual_payer(row):
    # 临时查询副本。不能把 OCR 暂存文字写回正式户名、指纹或绑定。
    if row.get('payer') or not row.get('ocr_payer_text') or row['account'] in (ACCOUNT, SHOP):
        return row
    return dict(row, payer=row['ocr_payer_text'])


def masked_aliases(directory, mask, cache):
    from incoming_payments import client_full_name
    from receipt_payer import client_key
    mask = client_key(mask)
    if '*' not in mask or not any(c.isalnum() for c in mask):
        return {}
    if 'short_by_length' not in cache:
        index = {}
        for key, clients in getattr(directory, 'short_names', {}).items():
            if '*' not in key:
                index.setdefault(len(key), []).append((key, clients))
        cache['short_by_length'] = index
    return {str(uid):client_full_name(directory,uid,alias)
            for key,clients in cache['short_by_length'].get(len(mask), ())
            if all(a=='*' or a==b for a,b in zip(mask,key))
            for uid,alias in clients.items()}


def contact_clients(db, row, cache):
    # 联系人只作人工线索。按档案 ID 去重，绝不把姓名写入全称索引或返回联系方式。
    from incoming_payments import client_directory
    from receipt_payer import client_key
    key = client_key(row.get('payer'))
    if (row.get('account') not in PERSONAL or row['account'] in (ACCOUNT, SHOP)
            or not key or not any(c.isalnum() for c in key)):
        return {}
    if 'clients' not in cache:
        cache['clients'] = client_directory(db)
    directory = cache['clients']
    if 'contact_index' not in cache:
        from client_contact_people import ClientContactPerson as Person, ready
        index = {}
        if db is not None and ready(db):
            for root, child, name in db.query(Person.client_id, Person.sub_client_id, Person.contact_name).filter(
                    Person.is_active.is_(True)):
                uid = str(child or root)
                label = getattr(directory,'full_names',{}).get(uid)
                name = client_key(name)
                if label and name and '*' not in name:
                    index.setdefault(len(name),{}).setdefault(name,{})[uid] = label
        cache['contact_index'] = index
    group = cache['contact_index'].get(len(key),{})
    if '*' not in key:
        return group.get(key,{})
    if not wallet_mask(row):
        return {}
    return {uid:label for name,owners in group.items()
            if all(a=='*' or a==b for a,b in zip(key,name)) for uid,label in owners.items()}


def manual_masked_clients(db, row, cache):
    mask = wallet_mask(row)
    full = masked_clients(db,row,cache)
    if not mask:
        return full
    return {**contact_clients(db,row,cache), **masked_aliases(cache.get('clients',{}),mask,cache), **full}


def masked_name_clients(db, mask, cache):
    """每颗星只代替一个字符。不能靠总长度推断全星号户名，也不做子串匹配。"""
    from incoming_payments import clean, client_directory, client_full_name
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
    from incoming_payments import client_directory, payer_ids, client_full_name
    if not row.get('payer'):
        return {}
    if 'clients' not in cache:
        cache['clients'] = client_directory(db)
    directory = cache['clients']
    return {str(uid):client_full_name(directory, uid, row['payer'])
            for uid in payer_ids(directory, row['payer'])}


def _unit_owner(directory, owners, unit):
    """按结算单元的实际归属找户名，子客户 ID 不替代母客户 ID。"""
    from incoming_payments import unit_matches_client
    return next((uid for uid in owners if unit_matches_client(directory, uid, unit)), None)


def _payer_details(row, cache, masked=None):
    """只用本次已核对的户名索引，付款登记的关联结果不能替代户名命中。"""
    from incoming_payments import payer_match_details
    if not row.get('payer'):
        return ['客户名：未提供', '本渠道按付款登记核对' if row['account'] in (ACCOUNT, SHOP)
                else '未取得对方户名，无法按客户核对应收']
    if masked:
        return ['客户名：需人工核实', f'星号户名的可见字符和位置与 {len(masked)} 个客户一致']
    if wallet_mask(row) and masked is not None:
        return ['客户名：未匹配', '未找到长度及可见字符位置一致的客户']
    return payer_match_details(cache['clients'], row['payer'])


def _direct_steps(row, options, settled, outstanding, matches, possible):
    """按原币应收核对的结果。只有当前户名的未结清单元参与金额比对。"""
    code = row['currency']
    if not outstanding:
        yield f'该客户的 {settled} 个结算单元均已付全款' if settled else '该客户没有可核对的结算单元'
        return
    if not options:
        yield f'未找到仅用 {code} 结算且应收金额已确定的未结清单元'
        return
    at = datetime.fromisoformat(row['at'])
    eligible = [o for o in options if eligible_at(row, o, at)]
    yield f'交易时间：{len(options)} 个未结清的 {code} 单元中，{len(eligible)} 个符合时间条件'
    if not eligible:
        yield '应收金额：没有符合时间条件的结算单元，未继续比对'
        return
    amount = f"{code} {row['amount']}"
    target = matches[0] if len(matches) == 1 else None
    if target:
        yield f"金额：{amount} 匹配{target.get('match_basis') or '应收金额'}"
        if target.get('possible_deposit_refund'):
            yield '此前已收定金，本次收到全额，请核实是否退定金'
    elif possible:
        yield f'金额：{amount} 有 {len(possible)} 个同额候选，未按应收自动入账'
    else:
        yield f'金额：{amount} 未匹配到同额应收、项目金额或待收差额'
    schedules = [(o.get('_pricing') or {}).get('schedule') for o in eligible]
    if any(schedules) and not (target or {}).get('plan_stage'):
        warnings = dict.fromkeys(p['warning'] for p in schedules if p and p.get('warning'))
        yield '付款计划：' + ('、'.join(warnings) or '未按计划期次自动入账')


def registration_signature(row, unit, fields):
    """核对付款登记与进账的关联，fields 仅含登记字段，不含旧签名。"""
    identity = (row['fingerprint'], unit['key'], unit['client'], sorted(unit['roots']),
                unit['period'], sorted(fields.items()))
    return sha256(str(identity).encode()).hexdigest()


def _direct(db, user, row, previous, cache, *, manual=False, details=None):
    """核对原币应收，允许实际定金后收到全额，进度款须人工核实。"""
    from incoming_payments import family_payer
    if manual:
        row = manual_payer(row)
    if row['account'] in (ACCOUNT, SHOP) or not row.get('payer'):
        return [], False
    mask = wallet_mask(row)
    if mask:
        owners = manual_masked_clients(db, row, cache) if manual else {}
    elif row['account']==WECHAT and any(mark in row['payer'] for mark in ('•','…','●')) and not payer_prefix(row['payer']):
        if details is not None:
            details.append('微信户名不完整，未按客户核对应收')
        return [], False
    else:
        owners = _owners(db, row, cache)
        if manual:
            owners = {**contact_clients(db,row,cache), **owners}
    if not owners:
        if details is not None:
            details.append('户名未能确定客户，未核对应收金额')
        return [], False
    options = []
    settled = outstanding = 0
    for unit in _units(db,user,cache):
        owner = _unit_owner(cache['clients'], owners, unit)
        if owner is None:
            continue
        if unit['full']:
            settled += 1
            continue
        outstanding += 1
        target = currency_unit(unit, row['currency'])
        if not target:
            continue
        target = restrict_payer(target,cache['clients'],owner)
        options.append(dict(target,clientName=owners[owner]))
    matches, possible, warning = ranked_matches(row,options,previous,
        require_unique=not manual and family_payer(cache['clients'], row['payer']), manual=manual)
    if details is not None:
        details.extend(_direct_steps(row, options, settled, outstanding, matches, possible))
    for target in matches:
        identity = (row['account'], row['fingerprint'], target['key'], target['client'], sorted(target['roots']),
                    target['period'], target['amount'], row['currency'], target['received'], target['clientName'],
                    target.get('matched_root'),target.get('matched_stage'),target.get('possible_deposit_refund'),
                    target.get('plan_stage'),target.get('mid_no'),target.get('mid_payment_id'))
        target['signature'] = sha256(str(identity).encode()).hexdigest()
    return matches, warning


def _book(target,manual=False):
    return dict(target=target, matched_client=True, stage=target.get('matched_stage','full'), reason='', options=[],
                resolution='人工核对' if manual else '系统自动核对')


def payment_plans(db, units):
    return read_payment_plans(db, units, include_incomplete=True)


def _distance(day, plan):
    if not plan.get('start_date'):
        return None
    start = date.fromisoformat(plan['start_date'])
    end = date.fromisoformat(plan['end_date'])
    return max(0, (start-day).days, (day-end).days)


def _date_issue(days, plan):
    if days is None:
        return '原登记付款日期缺失或无效'
    if plan['is_range'] and days:
        return '交易日期不在付款区间内'
    if days > 5:
        return '相差超过5个自然日'
    return ''


def _plans(db, user, row, previous, cache, *, manual=False, other_currencies=None, client=None):
    from incoming_payments import client_level, family_payer
    # 自动关联及其快速确认都须核实子客户。人工选单保留其他候选，供核实代付。
    if manual:
        row = manual_payer(row)
    owners = _owners(db, row, cache)
    masked = manual_masked_clients(db,row,cache) if manual else masked_clients(db,row,cache)
    if not manual and (masked or len(owners)>1 or any(client_level(cache['clients'],uid)==2 for uid in owners)):
        return
    preferred = masked or {uid:name for uid,name in owners.items() if client_level(cache['clients'],uid)}
    if not masked and (row.get('_bound_client') or row['account'] in COMPANY or family_payer(cache.get('clients'), row.get('payer'))):
        # 付款登记回退也只能自动关联该母客户，不能因合并同名项扩大到其他客户。
        preferred = owners
    if manual and not client:
        preferred = {**contact_clients(db,row,cache), **preferred}
    if 'plans' not in cache:
        cache['plans'] = payment_plans(db, _units(db,user,cache))
    clock_ids = None
    if manual and row.get('_proof_clock_unit'):
        from incoming_proof_match import clock_candidates
        clock_ids = {(p['unit']['key'],p['payment_id']) for p,_,_ in clock_candidates(db,row,cache)
                     if p['unit']['key']==row['_proof_clock_unit']}
    from incoming_proof_match import occupied_payments
    used = occupied_payments(previous,cache['plans'])
    day = date.fromisoformat(row['at'][:10])
    amount = Decimal(row['amount'])
    unique = set()
    for plan in cache['plans']:
        unit = plan['unit']
        if not eligible_at(row,unit):
            continue
        if client:
            from incoming_payments import unit_matches_client
            if not unit_matches_client(cache['clients'], client, unit):
                continue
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
        if row['account'] != WECHAT:
            fields.pop('transfer_order', None)
            fields.pop('transfer_operator', None)
        issues = []
        if clock_ids is not None:
            if key not in clock_ids:
                continue
            fields['proof_clock'] = True
            if plan['currency'] != row.get('currency','CNY'):
                issues.append('币种不同，仅比较金额数值，不换汇')
        elif plan['currency'] != row.get('currency','CNY'):
            if other_currencies is not None and _matches_account(row, plan):
                other_currencies.add(plan['currency'])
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
        if not plan['method']:
            issues.append('原登记未填写收款账户')
        elif not _matches_account(row,plan):
            issues.append('付款方式不是'+(COMPANY.get(row['account']) or PERSONAL[row['account']]))
        if gap and 'conversion' not in fields:
            issues.append('登记金额不同')
        if issue := _date_issue(days, plan):
            issues.append(issue)
        if plan.get('transfer_proof_missing'):
            issues.append('已启用中转后支付，缺少中转截图，请补充客户经理支付截图')
        elif plan.get("proof_images"):
            issues.append("客户水单未通过自动核对，请核实原凭证")
        if amount % 100 == 0:
            issues.append(ROUND_REVIEW)
        if row.get('manual_input') or row.get('recheck_conflict'):
            issues.append('请人工核实原图')
        yield dict(unit=currency_unit(unit,plan['currency']) or unit, owner=owner,
                   payment=fields, gap=format(gap,'.2f'), days=days,
                   occupied=plan['payment_id'] in used, issues=issues,
                   signature=registration_signature(row, unit, fields))


def round_registration_clients(db, user, row, previous, cache):
    # 金额为整百时只用候选确定通知对象，不自动关联实收。
    return {str(p['unit']['client']) for p in _plans(db, user, row, previous, cache)
            if p['issues'] == [ROUND_REVIEW] and not p['occupied']}


def _link(item, manual=False):
    payment = dict(item['payment'], signature=item['signature'])
    if payment.get('original_payment_id'):
        payment['proof_hit'] = [payment['proof_images'][0],1]
    unit = {k:v for k,v in item['unit'].items() if k not in ('balances','_pricing')}
    return dict(target=unit, registered_link=payment, stage=payment['stage'], matched_client=True,
                match_name=unit.get('clientName') or '', options=[],
                reason='' if manual else PENDING, resolution='人工核对' if manual else '系统自动核对')


def _date_detail(item):
    days = item['days']
    if days is None:
        return '原登记付款日期缺失或无效，请对照流水核实'
    if item['payment']['is_range']:
        return f'交易日超出付款区间 {days} 天' if days else '交易日在付款区间内'
    return f'交易日与付款登记日相差 {days} 个自然日（允许相差 5 天）'


def _registration_customer(item, owners, cache):
    if owners and not _unit_owner(cache['clients'], owners, item['unit']):
        return ['付款登记所属客户与户名匹配的客户不同，请核实']
    return []


def check_registration(db, user, row, previous, cache, owners, *, has_receivable=False):
    """独立比对实收明细。缺少核对依据的历史记录不干扰有效应收。"""
    from incoming_payments import client_key, family_payer, unit_matches_client
    if len(owners)!=1 or not row.get('payer') or row.get('manual_input') or row.get('recheck_conflict'):
        return None
    uid, name = next(iter(owners.items()))
    matches = [p for p in _plans(db,user,row,previous,cache)
               if unit_matches_client(cache['clients'],uid,p['unit']) and not Decimal(p['gap'])
               and (not p['payment']['method'] or _matches_account(row,p['payment']))]
    if has_receivable:
        # 无日期又无账户、已被其他流水占用或日期明确不符，均不能作为同笔付款的证据。
        matches = [p for p in matches if not p['occupied'] and
                   (bool(p['payment']['method']) if p['days'] is None else
                    not _date_issue(p['days'],p['payment']))]
    if not matches:
        return None
    details = _payer_details(row,cache)
    def review(reason):
        return dict(reason=reason, matched_client=True, amount_review=True, options=[],
                    match_details=[*details,reason,'未新增实收，请核实原付款登记'])
    incomplete = [p for p in matches if p['days'] is None or not p['payment']['method']]
    if incomplete:
        missing = '、'.join(dict.fromkeys(i for p in incomplete for i in p['issues'] if i.startswith('原登记')))
        return review(f'找到同客户同金额的付款登记，{missing}，请在人工匹配中核实已有付款')
    valid = [p for p in matches if not _date_issue(p['days'],p['payment'])]
    if not valid:
        nearest = min(matches,key=lambda p:p['days'])
        return review('已有同账户同金额的付款登记，'+_date_issue(nearest['days'],nearest['payment']))
    if len(valid)!=1:
        return review(f'有 {len(valid)} 条付款登记符合条件，请人工选择')
    hit = valid[0]
    if hit['occupied']:
        return review('该付款登记已关联其他流水，未重复匹配')
    exact = (client_key(row['payer'])==client_key(name) and not row['payer'].endswith(('...','…'))
             and not family_payer(cache['clients'],row['payer']) and hit['days']==0)
    if hit['issues']:
        return review('、'.join(hit['issues']))
    result = _link(hit)
    if exact:
        result['reason']=''
    else:
        details.append('户名不完整、母子客户同名或付款日期有偏差，请人工确认')
    return dict(result,match_details=[*details,_date_detail(hit),'已关联原付款登记，未重复入账'])


def compare_candidates(registration, receivables, details):
    # 两种途径均命中时不能自动选择其中一种，也不能新增第二笔实收。
    if not registration:
        return None
    if receivables:
        reason = '同一笔流水同时符合应收项目和已有付款登记，请人工选择'
        return dict(registration_checked=True, matched_client=True, amount_review=True,
                    options=[], reason=reason, match_details=[*details, reason, '尚未关联或新增实收'])
    return dict(registration, registration_checked=True)


def _wechat_near_name(name, payer):
    if not name or not payer:
        return False
    name = name.casefold()
    text = ''.join(payer.split()).casefold()
    if name in text:
        return True
    # 姓名被遮挡、漏字或错一字仅作提示，不作为自动关联依据。
    if len(name) < 3 or len(name) > len(text)+1:
        return False
    return any(re.search(re.escape(name[:i])+'.?'+re.escape(name[i+1:]), text)
               for i in range(len(name)))


def _wechat_registration(row, plans, directory, owners, receivables, details):
    """只关联 LULU 微信的实付登记。金额必需，第二项证据不能跨付款拼接。"""
    if row.get('manual_input') or row.get('recheck_conflict') or row.get('payer_review'):
        return None
    payer = row.get('wechat_payer_text') or row.get('payer') or ''
    notes = row.get('transaction_remark') or ''
    exact, near, same = [], [], []
    for item in plans:
        payment, unit = item['payment'], item['unit']
        if payment.get('transfer_proof_missing') or payment.get('proof_images') or not _matches_account(row, payment):
            continue
        transfer = 'transfer_order' in payment
        operator = payment.get('transfer_operator')
        number = payment.get('transfer_order') if transfer else unit.get('orderNo')
        evidence = []
        if item['days'] == 0 and payment.get('start_date') == payment.get('end_date'):
            evidence.append('付款日期相同')
        if transfer:
            if operator and operator in payer:
                evidence.append('对方户名连续完整包含操作账号「'+operator+'」')
        elif payer and payer == unit.get('clientName') and (not owners or _unit_owner(directory, owners, unit)):
            evidence.append('对方户名与客户全称相同')
        if number and number in notes and re.search(r'(?<![A-Za-z0-9_-])'+re.escape(number)+r'(?![A-Za-z0-9_-]|[.]\d)', notes):
            evidence.append('备注中订单号完全一致「'+number+'」')
        if Decimal(item['gap']):
            if not item['occupied'] and (any('订单号' in e for e in evidence) or len(evidence) >= 2):
                near.append((item, '金额不一致，'+'、'.join(evidence)))
            continue
        if evidence:
            exact.append((item, '金额一致，'+'、'.join(evidence)))
        elif not item['occupied']:
            same.append(item)
            if (item['days'] is not None and item['days'] <= 5
                    or _wechat_near_name(operator if transfer else unit.get('clientName'), payer)
                    or number and number.casefold() in notes.casefold()):
                near.append((item, '金额一致，但日期、对方户名和备注订单号均未精确匹配'))
    if not exact and (receivables or (not same and not near)):
        return None
    if len(exact) == 1 and not receivables:
        item, evidence = exact[0]
        if not item['occupied']:
            result = _link(item)
            result.update(reason='', registration_checked=True,
                          match_details=[*details, evidence, '已关联原付款登记，未重复入账'])
            return result
        reason = '该付款登记已关联其他流水，未重复匹配'
    elif exact:
        reason = ('同一笔流水同时符合应收项目和已有付款登记，请人工选择' if receivables else
                  f'同金额有多个结算单元或付款登记（{len(exact)} 条），请人工选择')
    elif near:
        reason = '近似匹配：'+near[0][1]+'，请核实原付款登记'
    else:
        reason = '仅金额一致，付款日期、对方户名和备注订单号均未匹配，请人工核实'
    candidates = [item for item, _ in (exact or near)] or same
    return dict(reason=reason, options=[], registration_checked=True,
                wechat_near=bool(near and not exact),
                registration_clients=sorted({str(p['unit']['client']) for p in candidates}),
                match_details=[*details, reason, '未自动关联或新增实收'])


def resolve_personal(db, user, row, previous, cache):
    from incoming_payments import client_level, SECOND_LEVEL_REVIEW
    owners = _owners(db, row, cache)
    details = _payer_details(row, cache)
    plans = None
    other_currencies = set()

    def stop(reason, **fields):
        return dict(reason=reason, options=[], match_details=[*details, '未继续核对应收和付款登记'], **fields)

    if len(owners) > 1:
        # 即使只有一家有同额应收或付款登记，也不能据此消除中英文全称冲突。
        from incoming_payments import DUPLICATE_NAME
        return stop(DUPLICATE_NAME)
    if any(client_level(cache['clients'], uid)==2 for uid in owners):
        return stop(SECOND_LEVEL_REVIEW, sub_client_review=True, matched_client=True)
    if row['account']!=ACCOUNT:
        codes = SUPPORTED_CURRENCIES if row['account'] in BOC_ACCOUNTS else ('CNY',)
        if row.get('currency') not in codes:
            return stop('收入币种未识别，需人工核实')
        if row['account']==SHOP:
            difference = payment_difference(row.get('shop_payment_amount'),row.get('shop_actual_amount'))
            if row.get('shop_payment_amount') != row['amount'] or difference >= 1:
                return stop('微信支付金额缺失、被修改或与用户实付金额相差至少 1 元，需人工核实')
        masked = masked_clients(db, row, cache)
        if wallet_mask(row):
            details = _payer_details(row, cache, masked)
        if masked:
            # 即便存在唯一的同额登记，也必须由操作人核实星号遮住的字符。
            if any(client_level(cache['clients'], uid)==2 for uid in masked):
                return stop(SECOND_LEVEL_REVIEW, mask_priority=True, sub_client_review=True, matched_client=True)
            return stop(MASKED_REVIEW, mask_priority=True)
        if row['account'] == SHOP:
            if difference:
                details.append(f"支付金额 {row['amount']}，用户实付金额 {row['shop_actual_amount']}，相差 {difference:.2f} 元，按支付金额核对")
            else:
                details.append('支付金额与用户实付金额一致' if row.get('shop_actual_amount')
                               else '已读取支付金额，未提供用户实付金额')
        matches, warning = _direct(db,user,row,previous,cache,details=details)
        if row['account'] == WECHAT:
            plans = list(_plans(db, user, row, previous, cache, other_currencies=other_currencies))
            checked = _wechat_registration(row, plans, cache.get('clients'), owners, matches, details)
            if checked:
                return checked
            registration = None
        else:
            registration = check_registration(db,user,row,previous,cache,owners,has_receivable=bool(matches))
        if combined := compare_candidates(registration, matches, details):
            return combined
        if len(matches)>1:
            return dict(reason=f'全称、币种和应收金额一致的结算单元有 {len(matches)} 个，请人工选择',
                        options=[], match_details=[*details, '同额多单，未自动入账'])
        if matches:
            return dict(_book(matches[0]), match_details=[*details, '已按应收登记，未另行关联付款登记'])
        if warning:
            from incoming_payments import PROGRESS_REVIEW
            return dict(reason=warning, progress_review=warning==PROGRESS_REVIEW,
                        amount_review=True, matched_client=True, options=[],
                        match_details=[*details, '应收款项需人工核实，未自动入账'])
    elif (not row.get('icbc_detail_amount') or
            row['icbc_detail_amount'] != row.get('icbc_transaction_amount') or
            row['icbc_detail_amount'] != row['amount']):
        return stop('工行两处金额缺失或不一致，需人工核实')
    else:
        details.append('收支详情与交易金额一致')
        if linked:=check_registration(db,user,row,previous,cache,owners):
            return dict(linked, registration_checked=True)
    if row['account'] in (ACCOUNT, SHOP) and row.get('payer'):
        details.append('本渠道按付款登记核对，不按户名直接登记应收款')
    if Decimal(row['amount']) % 100 == 0:
        return dict(reason=ROUND_REVIEW, options=[], match_details=[*details, '整百金额不自动关联付款登记'])
    if plans is None:
        plans = list(_plans(db, user, row, previous, cache, other_currencies=other_currencies))
    exact = [p for p in plans if not p['issues']]
    method = PERSONAL[row['account']]
    code = row.get('currency', 'CNY')
    name = method+' '+code
    currency = {'USD':'美元（USD）', 'EUR':'欧元（EUR）', 'CNY':'人民币（CNY）'}.get(code, code)
    same_bank = [p for p in plans if _matches_account(row,p['payment'])]
    same_amount = [p for p in same_bank if not Decimal(p['gap'])]
    if same_bank:
        details.append(f'付款登记：{name} 共 {len(same_bank)} 条，其中同额 {len(same_amount)} 条')
    elif other_currencies:
        details.append(f'付款登记：已找到{method}，币种均与进账币种 {row.get("currency", "CNY")} 不一致')
    else:
        details.append(f'未找到付款方式为{method}的可核对登记')
    if row['account'] in CMB_ACCOUNTS and other_currencies & {'USD', 'EUR'}:
        details.append('招行外币折算仅供人工核实，未参与自动核对')
    if len(same_amount)==1:
        details.append(_date_detail(same_amount[0]))
    elif same_amount:
        on_time = sum(not _date_issue(p['days'], p['payment']) for p in same_amount)
        details.append(f'同额登记中 {on_time} 条符合付款日期或区间，{sum(p["occupied"] for p in same_amount)} 条已关联流水')
    if same_amount and all(p['payment'].get('transfer_proof_missing') for p in same_amount):
        reason = '已启用中转后支付，缺少中转截图，请补充客户经理支付截图'
    elif row['account'] == WECHAT and same_amount:
        reason = '未找到可唯一关联的同额付款登记，请人工核实'
    elif len(exact) > 1:
        reason = f'有 {len(exact)} 条付款登记符合条件，请人工选择'
    elif exact:
        if not exact[0]['occupied']:
            details.extend(_registration_customer(exact[0], owners, cache))
            details.append('已关联唯一符合条件的付款登记，未新增实收')
            return dict(_link(exact[0]), match_details=details)
        reason = '该付款登记已关联其他流水，未重复匹配'
        details.append(reason)
    elif same_amount:
        reason = '、'.join(min(same_amount, key=lambda p:date.max.toordinal() if p['days'] is None else p['days'])['issues'])
    elif same_bank:
        reason = name+' 没有同金额的付款登记'
    else:
        if other_currencies:
            found = '、'.join(sorted(other_currencies))
            reason = f'「价格与付款」中，付款方式为「{method}」的可核对实收登记只有 {found}，与本笔进账的{currency}不符。请核对登记币种。'
        else:
            reason = f'本笔为{currency}进账。在「价格与付款」的可核对实收登记中，未找到付款方式为「{method}」的记录。请核实项目是否已登记实收、付款方式是否选对。'
    return dict(reason=reason, options=[], match_details=details)


def _unpaid_suggestions(db, row, units, directory, owners, masked,all_hints=False):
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
        if Decimal(unit['remaining']) <= 0 or not eligible_at(row,unit,at):
            continue
        owner = _unit_owner(directory, owners, unit)
        schedule = unit.get('_pricing', {}).get('schedule') or {}
        matches = [item['label'] for item in schedule.get('items', ())
                   if not item['paid'] and Decimal(item['amount']) == amount]
        label = unit['label']
        if matches:
            label += ' · '+'、'.join(matches)+' 同额'
            if schedule.get('warning'):
                label += ' · '+schedule['warning']
        possible.append(dict(client=unit['client'], clientId=unit['client'], module=unit.get('module'),
                             clientName=owners.get(owner),
                             mask_priority=owner in masked, label=label, date=unit['date'],
                             plan_match=bool(matches),
                             period=unit['period'], remaining=unit['remaining'],
                             gap=format(abs(Decimal(unit['remaining'])-amount),'.2f'),
                             date_gap=abs((at.date()-date.fromisoformat(unit['date'])).days)))
    by_amount = sorted(possible, key=lambda o:(Decimal(o['gap']),o['date_gap'] if o['date_gap'] is not None else date.max.toordinal()))
    by_day = sorted(possible, key=lambda o:(date_priority(at.date(),date.fromisoformat(o['date'])),Decimal(o['gap'])))
    hits = [s for i,s in enumerate(by_amount) if all_hints or i < 10 or not Decimal(s['gap']) or s['clientName'] or s['plan_match']]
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


def registration_options(db, user, row, previous, *, client=None, registration_only=False,all_hints=False):
    """候选以付款明细为单位。同一单元的两期同额进度款不能合并。"""
    from incoming_payments import already_booked, client_level
    if already_booked(row, previous):
        raise HTTPException(409,'该流水已登记，请勿重复匹配')
    cache = {}
    if client:
        from incoming_payments import client_directory
        cache['clients'] = client_directory(db)
    if not client:
        row = manual_payer(row)
    masked = {} if client else manual_masked_clients(db, row, cache)
    owners = masked or {uid:name for uid,name in _owners(db,row,cache).items()
                        if client_level(cache['clients'],uid)}
    contacts = {} if client else contact_clients(db,row,cache)
    owners = {**contacts, **owners}
    items = _plans(db, user, row, previous, cache, manual=True, client=client)
    options = []
    foreign = []
    for item in items:
        unit = {k:v for k,v in item['unit'].items() if k not in ('balances','_pricing')}
        if item['owner'] is not None:
            unit['mask_priority' if masked else 'sub_client_priority'] = True
        if item['owner'] in contacts:
            unit['contact_match'] = True
        payment = item['payment']
        balance = next((b for b in item['unit'].get('balances',[])
                        if b['currency']==payment.get('currency') and b.get('amount') is not None),None)
        if balance:
            remaining = Decimal(balance['amount']) - Decimal(balance['received'])
            if 'conversion' in payment:
                from cmb_exchange import convert
                remaining = Decimal(convert(remaining,payment['conversion']))
            unit['net_due'] = format(remaining,'.2f')
            unit['net_gap'] = format(abs(remaining-Decimal(row['amount'])),'.2f')
        dest = foreign if 'conversion' in item['payment'] else options
        dest.append(dict(unit, registration=item['payment'], gap=item['gap'], date_gap=item['days'],
                         occupied=item['occupied'], issues=item['issues'], signature=item['signature']))
    def priority(o):
        return not (o.get('mask_priority') or o.get('sub_client_priority'))
    options.sort(key=lambda o:(priority(o),bool(o['issues']),Decimal(o['gap']),o['date_gap'] if o['date_gap'] is not None else date.max.toordinal()))
    foreign.sort(key=lambda o:(priority(o),Decimal(o['gap']), o['date_gap']))
    only_links = registration_only or client or row['account'] in COMPANY
    hints = []
    unpaid = [] if only_links or row.get('target') else _unpaid_suggestions(db, row, cache['units'],cache.get('clients'),owners,masked,all_hints)
    if not only_links and not row.get('target'):
        if not masked and not _owners(db,row,cache):
            from incoming_receivable_hints import suggestions
            hints = suggestions(row,cache['units'],cache.get('clients'),cache,all_hints=all_hints)
    direct = [] if only_links or row.get('registered_link') else _direct(db,user,row,previous,cache,manual=True)[0]
    priority_names = [o['clientName'] for o in direct + options + unpaid if o.get('clientName') in masked.values()]
    return dict(registration_mode=True, options=options, paid=[], unpaid=unpaid, direct=direct,receivable_hints=hints,
                masked_names=list(dict.fromkeys([*priority_names, *sorted(set(masked.values()))])),
                contact_names=sorted(set(contacts.values())),
                foreign=foreign, missing_rates=sorted(cache.get('missing_rates',[])))


def confirm_registration(db, user, row, previous, choice, signature, difference_reason, *, quick=False, client=None, registration_only=False):
    from incoming_payments import already_booked
    if already_booked(row, previous):
        raise HTTPException(409, '该流水已登记，请勿重复匹配')
    cache = {}
    if not registration_only and not quick and not client and not row.get('registered_link') and row['account'] not in COMPANY:
        for target in _direct(db,user,row,previous,cache,manual=True)[0]:
            if target['key']==choice and target['signature']==signature:
                details = _payer_details(row, cache, masked_clients(db, row, cache))
                details.append(f'人工选择同额单元，{row["currency"]} {row["amount"]} 命中{target.get("match_basis") or "应收金额"}')
                return dict(_book(target,manual=True), match_details=details)
    if client:
        from incoming_payments import client_directory
        cache['clients'] = client_directory(db)
    plans = list(_plans(db, user, row, previous, cache, manual=not quick, client=client))
    item = next((p for p in plans if p['unit']['key'] == choice and p['signature'] == signature), None)
    if not item or (quick and (item['issues'] or sum(not p['issues'] for p in plans) != 1)):
        raise HTTPException(409, '付款登记或候选已变化，请重新查询并选择')
    if item['occupied']:
        raise HTTPException(409, '该付款登记已关联其他流水，请先核实原匹配')
    if ('conversion' not in item['payment'] and Decimal(item['gap'])
            and item['payment']['stage'] in ('full','final') and not difference_reason.strip()):
        raise HTTPException(422, '请填写付款差额原因')
    # _plans 已缓存本次户名索引。核对说明基于原户名，不将手选的收款客户当成原图户名命中。
    masked = masked_clients(db, row, cache)
    details = _payer_details(row, cache, masked)
    details.extend(_registration_customer(item, masked or _owners(db, row, cache), cache))
    payment = item['payment']
    details.append(f'人工关联{payment["method"]}已登记的{payment["stage_label"]}，原币实收 {payment["currency"]} {payment["amount"]}')
    if payment.get('proof_clock'):
        details.append(f"流水 {row.get('currency') or 'CNY'} {row['amount']}，仅比较数值，相差 {item['gap']}，不换汇")
    elif conversion := payment.get('conversion'):
        details.append(f'折算人民币 {conversion["converted"]} 元，与进账相差 {item["gap"]} 元，保留原币实收')
    else:
        details.append('付款登记与进账同币种、同金额' if not Decimal(item['gap'])
                       else f'付款登记与进账相差 {payment["currency"]} {item["gap"]}')
    details.append(_date_detail(item))
    return dict(_link(item, manual=True), difference_reason=difference_reason.strip(), match_details=details)
