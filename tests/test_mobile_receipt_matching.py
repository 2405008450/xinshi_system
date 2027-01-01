"""多账户收款从识别、自动核对到价格与付款的回填，使用内存数据库。"""
from datetime import datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException

import finance_payment_screenshots as screenshots
import icbc_matching as bank
import incoming_payments as incoming
from tests.test_boc_receipt import receipt
from tests.test_chat_participant_access import environment
from tests.test_icbc_matching import registered


def table(*lines):
    return {'rows': [[{'text': cell} for cell in line] for line in lines]}


def source(account):
    if account in bank.BOC_ACCOUNTS:
        return receipt(amount='230.00', stamp='2026/11/27 15:33:00')
    if account in bank.CMB_ACCOUNTS:
        return table(['2026.11', '全部', '筛选'], ['11.27'], ['￥', '模拟客户', '+￥230.00'], ['转账', '15:33'])
    if account == bank.WECHAT:
        return table(['2026年11月27日'], ['模拟客户', '￥230.00'], ['15:33:00'])
    return table(['余额变动明细'], ['收入'], ['收钱码收款-来自模拟客户', '+230.00'],
                 ['2026-11-27 15:33:00', '余额 999.99元'])


@pytest.fixture
def ledger(monkeypatch):
    units, plans = [], []
    monkeypatch.setattr(incoming, 'client_directory', lambda db: {'模拟客户': ['a']})
    monkeypatch.setattr(incoming, 'candidates', lambda *args, **kwargs: units)
    monkeypatch.setattr(bank, 'payment_plans', lambda db, items: plans)
    return units, plans


def unit(key, amount='230.00', currency='CNY'):
    return dict(key=key, module='translation', roots=[key], client='a', label=key,
                date='2026-11-01', created='', period='2026-11', paid=False, full=False,
                balances=[dict(currency=currency, amount=amount, received='0', remaining=amount)])


def upload(db, actor, account, data):
    image = uuid4()
    owner = screenshots.Receipt(account=account, created_by=actor.id, content='test', results={str(image):data})
    db.add(owner)
    db.flush()
    assert screenshots.can_auto_match(account, data)
    counts = incoming.process(db, actor, owner, image, data)
    db.commit()
    return counts, owner.results[incoming.KEY]


@pytest.mark.parametrize('account,method', [
    ('zzf_boc', '赵震锋中行'), ('ljq_boc', 'LUU中行'),
    ('zzf_cmb', '赵震锋招行'), ('ljq_cmb', 'LUU招行'),
    ('alipay', '公司（赵震锋）支付宝'), ('lulu', 'LULU微信'),
])
def test_same_amount_different_accounts(environment, ledger, account, method):
    db, (actor, *_) = environment
    units, plans = ledger
    for key, name in bank.PERSONAL.items():
        if key != account:
            plans.append(registered(key, method=name, amount='230.00'))
    row, = bank.mobile_parser(account)(source(account))
    row['account'] = account
    assert not incoming.resolve(db, actor, row, [], {}).get('target')
    plan = registered(account, method=method, amount='230.00')
    if account == 'lulu':
        plan['unit']['client'] = 'a'  # 与模拟客户目录一致，全称和金额均精确命中
    plans.append(plan)
    counts, (linked,) = upload(db, actor, account, source(account))
    assert counts['linked'] == 1 and counts['booked'] == 0
    assert linked['reason'] == ('' if account == 'lulu' else bank.PENDING)
    assert linked['registered_link']['method'] == method
    assert not incoming.index(db)
    units.append(unit('only'))
    direct = incoming.resolve(db, actor, row, [], {})
    if account == 'lulu':
        assert not direct.get('target') and '同时符合' in direct['reason']
        plans.remove(plan)
        direct = incoming.resolve(db, actor, row, [], {})
    assert direct['target']['key'] == 'only' and not direct.get('registered_link')
    confirmation = incoming.confirmation({**row, **direct})
    assert confirmation['payment_account'] == method
    group = '其他账户' if account in ('alipay', 'lulu') else '个人银行'
    assert screenshots.ACCOUNTS[group][account] in confirmation['receipt_proofs']


def test_alipay_multiline_currency_duplicates_and_manual_review(environment, ledger):
    db, (actor, *_) = environment
    units, plans = ledger
    units.extend([unit('usd', currency='USD'), unit('one'), unit('two'), unit('hundred', '300.00')])
    for currency in ('USD', 'EUR'):
        plans.append(registered(currency, method='公司（赵震锋）支付宝', amount='240.00', currency=currency))
    plans.append(registered('cny', method='公司（赵震锋）支付宝', amount='230.00'))
    data = table(['余额变动明细'], ['收入'],
                 ['收钱码收款-来自模拟客户', '+230.00'], ['2026-11-27 15:36:14', '余额 240.00元'],
                 ['收钱码收款-来自模拟客户', '+240.00'], ['2026-11-27 14:23:16', '余额 300.00元'],
                 ['收钱码收款-来自模拟客户', '+300.00'], ['2026-11-27 12:04:45', '余额 123.00元'])
    counts, (first, second, third) = upload(db, actor, 'alipay', data)
    assert counts['checked'] == 3 and counts['booked'] == 1 and not counts.get('linked')
    assert '2 个' in first['reason'] and not first.get('target')
    assert not second.get('target') and 'CNY' in second['reason']
    assert third['target']['key'] == 'hundred' and not third['reason']
    counts, _ = upload(db, actor, 'alipay', data)
    assert counts['booked'] == 0 and counts['retained'] == 1
    assert len(incoming.records(db)) == 3


def test_wechat_masked_names_dates_notes_and_overwrites(environment, ledger, monkeypatch):
    db, (actor, *_) = environment
    units, plans = ledger
    clock = datetime(2027, 1, 3, 12, tzinfo=incoming.ZONE)
    monkeypatch.setattr(incoming, 'now', lambda: clock)
    monkeypatch.setattr(incoming, 'client_directory', lambda db: {'*甲': ['a']})
    units.append(unit('masked', '240.00'))
    method = 'LULU微信'
    for key, name, amount in [('first', method, '240.00'), ('wrong', '店铺公司微信', '140.00'),
                              ('whole', method, '200.00')]:
        plans.append(registered(key, method=name, amount=amount, start_date='2026-12-12', end_date='2026-12-12'))

    def daily(note):
        return table(['12月17日'], ['共收款3笔，累计￥580.00'],
                     ['头像', '*甲', '￥240.00'], ['', '14:37:31'],
                     ['头像', '*乙', '￥140.00'], ['', '13:37:19'],
                     ['', '*丙', '￥200.00'], ['', '10:26:32'], ['付款方备注：' + note],
                     ['12月16日'], ['共收款5笔'], ['*丁', '￥200.00'], ['20:39:12'])

    counts, (first, second, third, fourth) = upload(db, actor, 'lulu', daily('第一版'))
    assert counts['checked'] == 4 and not counts.get('linked') and counts['booked'] == 0
    assert first['at'] == '2026-12-17T14:37:31+08:00' and fourth['at'] == '2026-12-16T20:39:12+08:00'
    assert first['wechat_near'] and not first.get('registered_link')
    assert not second.get('target') and all(item['wechat_near'] for item in (third, fourth))
    assert [r['transaction_remark'] for r in (first, second, third, fourth)] == ['', '', '第一版', '']
    counts, _ = upload(db, actor, 'lulu', daily('第二版'))
    assert not counts.get('retained') and not counts.get('linked')
    rows = screenshots.incoming(db, actor)
    assert len(rows) == 4 and not incoming.index(db)
    assert [(r['line'], r['transaction_remark']) for r in rows if r['transaction_remark']] == [(7, '第二版')]


def test_remarks_do_not_change_a_booked_payment(environment, ledger):
    db, (actor, *_) = environment
    units, _ = ledger
    units.append(unit('first'))
    data = source('lulu')
    data['rows'].append([{'text':'付款备注：原备注'}])
    counts, (row,) = upload(db, actor, 'lulu', data)
    assert counts['booked'] == 1 and row['transaction_remark'] == '原备注'
    new_data = source('lulu')
    new_data['rows'].append([{'text':'备注：更正内容'}])
    counts, (current,) = upload(db, actor, 'lulu', new_data)
    assert counts['booked'] == 0 and counts['retained'] == 1
    assert current['transaction_remark'] == '更正内容' and current['fingerprint'] == row['fingerprint']
    assert len(incoming.parts(incoming.index(db)['first'])) == 1


@pytest.mark.parametrize('account', ['lulu', 'alipay', 'shop'])
def test_wallet_masks_require_the_same_positions_and_case(account):
    names = ['张Ab明', '张甲乙明', '张A明', '张明甲乙', '李Ab明', '张Ab林', '张AB明', '张**明']
    cache = {'clients': {name:[name] for name in names}}
    def hits(payer):
        return set(bank.masked_clients(None, dict(account=account,payer=payer), cache))
    assert hits('张**明') == {'张Ab明','张甲乙明','张AB明'}
    assert hits('＊A＊明') == {'张Ab明','张AB明','李Ab明'}
    assert hits('*Ab明') == {'张Ab明', '李Ab明'}
    assert hits('张*b明') == {'张Ab明'}
    assert hits('张*明') == {'张A明'}
    assert not hits('****') and not hits('张Ab明') and not hits('张***明')
    assert not bank.masked_clients(None, dict(account='zzf_cmb',payer='张**明'), cache)


@pytest.mark.parametrize('account,method', [('lulu','LULU微信'),('alipay','公司（赵震锋）支付宝')])
def test_wallet_mask_precedes_auto_payment_and_confirm_requires_note(environment, ledger, monkeypatch, account, method):
    db, (actor, *_) = environment
    units, plans = ledger
    directory = {'李安':['a'], '李明安':['b'], '安李':['c']}
    monkeypatch.setattr(incoming, 'client_directory', lambda db: directory)
    units.append(unit('a', '1234.50'))
    plans.extend([
        registered('other', method=method, amount='1234.50', unit=dict(unit('b'),client='b')),
        registered('near', method=method, amount='1234.65', unit=unit('a')),
    ])
    if account == 'lulu':
        data = table(['2026年11月27日'], ['*安','＋￥1，234.5000'], ['15:33:00'])
    else:
        data = table(['收钱码收款-来自*安','￥＋1,234.5000'], ['2026-11-27 15:33:00'])
    counts, (row,) = upload(db, actor, account, data)
    assert row['amount'] == '1234.50' and row['mask_priority'] and row['reason'] == bank.MASKED_REVIEW
    assert counts['booked'] == 0 and not counts.get('linked') and not incoming.index(db)
    owner = db.query(screenshots.Receipt).filter_by(account=account).one()
    def review(action, **params):
        return incoming.review(db, actor, owner, row['image'], row['line'],
                               params.pop('choice',None), '', action, **params)
    candidates = review('options')
    assert candidates['masked_names'] == ['李安']
    assert [option['key'] for option in candidates['options']] == ['a','b']
    assert candidates['options'][0]['mask_priority'] and candidates['unpaid'][0]['mask_priority']
    direct, = candidates['direct']
    assert direct['clientName'] == '李安'
    fields = dict(choice=direct['key'],signature=direct['signature'])
    with pytest.raises(HTTPException, match='匹配说明'):
        review('manual', **fields)
    directory.clear()
    with pytest.raises(HTTPException, match='变化'):
        review('manual', **fields, match_note='已核实')
    directory['李安'] = ['a']
    confirmed = review('manual', **fields, match_note='核对原始付款凭证')
    assert confirmed['resolution'] == '人工核对' and not confirmed.get('mask_priority')
    assert incoming.confirmation(confirmed)['payment_account'] == method
    assert incoming.index(db)['a']['amount'] == '1234.50'


def test_same_image_reextraction_after_february_retains_original_year(environment, ledger, monkeypatch):
    db, (actor, *_) = environment
    clock = datetime(2027, 1, 2, 10, tzinfo=incoming.ZONE)
    monkeypatch.setattr(incoming, 'now', lambda: clock)
    def data():
        return table(['12月28日'], ['*赵', '¥+1,230.400'], ['10:30:33'])
    old = data()
    _, (first,) = upload(db, actor, 'lulu', old)
    owner = db.query(screenshots.Receipt).filter_by(account='lulu').one()
    clock = datetime(2027, 4, 20, 19, tzinfo=incoming.ZONE)
    new = data()
    owner.results = {**owner.results,first['image']:new}
    incoming.process(db,actor,owner,first['image'],new,reextract=True,old_table=old)
    current, = owner.results[incoming.KEY]
    assert current['at'] == '2026-12-28T10:30:33+08:00' and current['fingerprint'] == first['fingerprint']
    assert current['extracted_at'] == clock.isoformat()


def shop_table(amount='￥＋1,230.5000', actual='1230.50'):
    return table(['收款详情'], ['支付金额'], [amount], ['交易状态','支付成功'],
                 ['用户实付金额',actual], ['付款人姓名','模拟客户'], ['交易时间','2026-11-2715:33:00'],
                 ['备注：第二笔款'])


def test_shop_matches_registered_payment_only(environment, ledger):
    db, (actor, *_) = environment
    units, plans = ledger
    units.append(unit('same-name', '1230.50'))
    plans.extend([registered('other', method='LULU微信',amount='1230.50'),
                  registered('outside',method='店铺公司微信',amount='1230.50',is_range=True)])
    row, = bank.mobile_parser('shop')(shop_table())
    row['account'] = 'shop'
    assert not incoming.resolve(db,actor,row,[],{}).get('target')
    plans.append(registered('shop', method='店铺公司微信',amount='1230.50'))
    counts, (hit,) = upload(db,actor,'shop',shop_table())
    assert counts['linked'] == 1 and counts['booked'] == 0 and not incoming.index(db)
    assert hit['registered_link']['method'] == '店铺公司微信' and hit['reason'] == bank.PENDING
    assert hit['transaction_remark'] == '第二笔款'
    counts, (again,) = upload(db,actor,'shop',shop_table('+￥1,230.50','￥1230.500'))
    assert counts['retained'] == 1 and again['registered_link'] == hit['registered_link']
    plans.append(registered('twice',method='店铺公司微信',amount='1230.50'))
    assert '2 条付款登记' in incoming.resolve(db,actor,row,[],{})['reason']


@pytest.mark.parametrize('raw,actual,why', [
    ('＋￥3，100.000', '3100.00', '整百'),
    ('3200.00', '3199.88', '整百'),
    ('+￥1,230.50', '￥1229.50', '不一致'),
    ('+￥1,230.50', '￥1231.51', '不一致'),
])
def test_shop_cannot_auto_link_when_ambiguous(environment, ledger, raw, actual, why):
    db, (actor, *_) = environment
    _, plans = ledger
    plans.extend(registered(value,method='店铺公司微信',amount=value) for value in ('3100.00','1230.50'))
    _, (row,) = upload(db,actor,'shop',shop_table(raw,actual))
    assert not row.get('target') and why in row['reason']


@pytest.mark.parametrize('text', ['＋￥1，234.5000','¥+1,234.50','CNY + 1234.5','1234.500','RMB1,234.50元'])
def test_table_income_formats_have_identical_transaction_keys(text):
    def parse(raw):
        return next(incoming.parse(table(['交易时间','对方户名','收入','支出'],
                                         ['2026-12-15 12:34:56','模拟客户',raw,'￥0.0000'])))
    assert parse(text)['fingerprint'] == parse('1234.50')['fingerprint']


@pytest.mark.parametrize('text', ['1,23.00', '12 34.50', '￥1,234.501', '$+1234.50','-￥1234.50'])
def test_invalid_or_negative_income_never_auto_booked(text):
    data = table(['交易时间','对方户名','收入'],['2026-12-15 12:34:56','模拟客户',text])
    assert not any(row.get('fingerprint') for row in incoming.parse(data))


@pytest.mark.parametrize('payer,day,note,amount,matched', [
    ('信实熊旺公司微信', '2026-11-01', '', '300.00', True),
    ('其他人', '2026-11-27', '', '300.00', True),
    ('其他人', '2026-11-01', '代付TP-261101-001尾款', '300.00', True),
    ('信实熊 旺微信', '2026-11-01', '', '300.00', False),
    ('其他人', '2026-11-26', '', '300.00', False),
    ('其他人', '2026-11-01', 'TP-261101-0012', '300.00', False),
    ('信实熊旺公司微信', '2026-11-27', '', '300.01', False),
])
def test_lulu_transfer_evidence(environment, ledger, payer, day, note, amount, matched):
    from incoming_assignments import review_kind
    db, (actor, *_) = environment
    _, plans = ledger
    plans.append(registered(method='LULU微信', transfer_operator='熊旺', transfer_order='TP-261101-001',
                            start_date=day, end_date=day, amount='300.00'))
    data = table(['2026年11月27日'], [payer, '￥'+amount], ['15:33:00'], ['付款方备注：'+note])
    counts, (row,) = upload(db, actor, 'lulu', data)
    assert counts['booked'] == 0
    if matched:
        assert row['registered_link']['payment_id'] == plans[0]['payment_id']
        assert screenshots._summary_status(row) == '系统已成功核对'
    else:
        assert not row.get('target') and not row.get('registered_link')
        assert review_kind(row) == '近似匹配'


@pytest.mark.parametrize('account,method',[('lulu','LULU微信'),('alipay','公司（赵震锋）支付宝')])
def test_missing_manager_screenshot_blocks_regular_link(ledger,account,method):
    from icbc_payment_plans import _entries
    _,plans=ledger
    customer=f'![截图](screenshot://{uuid4()})'
    timing=dict(date='2026-11-27',transfer=dict(date='2026-11-27',method='熊旺工作微信',
        channel='微信支付',operator_name='熊旺',proofs='只有备注',project=dict(module='translation',
        project_id=str(uuid4()),order_no='TP-261101-001',client_name='模拟客户',project_name='测试')))
    plan,=_entries(registered()['unit'],'test',dict(payments=[dict(stage_type='full',payment_method=method,
        actual_amount='1234.50',proofs=customer,payment_timing=timing)]))
    assert plan['transfer_proof_missing'] and not plan.get('proof_images')
    plans.append(plan)
    row=dict(account=account,payer='熊旺',currency='CNY',amount='1234.50',
             transaction_remark='TP-261101-001',at='2026-11-27T12:00:00+08:00',fingerprint='demo')
    result=bank.resolve_personal(None,None,row,[],{})
    assert not result.get('target') and '缺少中转截图' in result['reason']


def test_lulu_requires_unique_unused_registration(ledger):
    _, plans = ledger
    plan = registered(method='LULU微信', transfer_operator='熊旺', transfer_order='TP-261101-001')
    plans.extend([plan, dict(plan, payment_id='other')])
    row = dict(account='lulu', payer='熊旺', currency='CNY', amount=plan['amount'],
               at='2026-11-27T12:00:00+08:00', fingerprint='demo')
    assert not bank.resolve_personal(None, None, row, [], {}).get('target')
    plans.pop()
    previous = [dict(target=plan['unit'], registered_link=plan)]
    assert not bank.resolve_personal(None, None, row, previous, {}).get('target')


@pytest.mark.parametrize('payer,matched', [
    ('公司赵震锋微信', True), ('公司赵 震锋微信', False), ('公司赵震峰微信', False),
    ('赵震锋公司微信', True), ('赵*锋', False),
])
def test_transfer_payer_requires_contiguous_operator(ledger, payer, matched):
    _, plans = ledger
    plans.append(registered(method='LULU微信', transfer_operator='赵震锋', transfer_order='TP-261101-001',
                            start_date='2026-11-01', end_date='2026-11-01'))
    row = dict(account='lulu', payer=payer, currency='CNY', amount='1234.50',
               at='2026-11-27T12:00:00+08:00', fingerprint='demo')
    result = bank.resolve_personal(None, None, row, [], {})
    assert bool(result.get('registered_link')) == matched
    assert bool(result.get('wechat_near')) != matched


@pytest.mark.parametrize('actual,delta',[('1230.05','0.45'),('1231.49','0.99'),('1230.49','0.01')])
def test_shop_small_difference_uses_payment_only(environment,ledger,actual,delta):
    db,(actor,*_)=environment
    _,plans=ledger
    plans.extend(registered(value,method='店铺公司微信',amount=value) for value in ('1230.50',actual))
    counts,(row,)=upload(db,actor,'shop',shop_table(actual=actual))
    assert row['amount']=='1230.50' and row['shop_actual_amount']==actual
    assert row['shop_difference']==delta and counts['linked']==1
    assert row['registered_link']['amount']=='1230.50'
    assert any('相差 '+delta+' 元' in detail for detail in row['match_details'])
