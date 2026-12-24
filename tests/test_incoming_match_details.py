"""核对结果必须按原户名和实际核对分支解释，查看记录不重新入账。"""
from copy import deepcopy

import pytest

import finance_payment_screenshots as screens
import incoming_payments as incoming
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_incoming_english_names import ledger, web
from tests.test_incoming_subclients import clients, receive


def test_display_primaries_uses_latest_managers_of_each_unit(ledger):
    from uuid import UUID, uuid4
    from incoming_comparisons import display_primaries
    from project_client_manager import ProjectClientManagerChange
    from tests.test_customer_statements import project

    db, _, roots, first = ledger
    second = project(db, roots[0], '002')
    people = [dict(id=str(uuid4()), name=n) for n in ['甲', '乙', '丙']]
    for order, revision, person in [(first, 1, 0), (first, 2, 2), (second, 1, 1)]:
        db.add(ProjectClientManagerChange(project_type='translation', project_id=order.id,
            revision=revision, new_manager_id=UUID(people[person]['id']),
            new_manager_name=people[person]['name'], reason='测试'))
    db.flush()
    single = dict(module='translation', client=str(roots[0].id), orderNo=first.order_no)
    merged = dict(single, orders=[first.order_no, second.order_no])
    unrelated = dict(single, client=str(uuid4()))
    display_primaries(db, [single, merged, unrelated], lambda _: people + people)
    assert single['primary_names'] == ['丙', '甲', '乙'] and single['linked_primary_count'] == 1
    assert merged['primary_names'] == ['乙', '丙', '甲'] and merged['linked_primary_count'] == 2
    assert unrelated['primary_names'] == ['甲', '乙', '丙'] and unrelated['linked_primary_count'] == 0


@pytest.mark.parametrize('account', ['gz_gf', 'sh_gf', 'sz_pa_web', 'sz_pa_mobile'])
def test_company_details_cover_time_amount_and_existing_payments(ledger, account):
    db, actor, roots, order = ledger
    row = dict(next(incoming.parse(web(roots[0].client_name))), account=account)
    result = incoming.resolve(db, actor, row, [], {})
    assert result['target']['roots'] == [str(order.id)]
    details = result['match_details']
    assert details[0] == '客户名：已匹配' and '全称匹配母客户' in details[1]
    assert '符合时间条件' in details[2] and '500.00' in details[3] and '此前没有付款记录' in details[4]
    other = incoming.resolve(db, actor, dict(row, amount='42.00'), [], {})
    assert other['reason'] == incoming.NO_AMOUNT_MATCH
    assert '未匹配应收金额' in other['match_details'][-1]
    early = incoming.resolve(db, actor, dict(row, at='2020-01-01T12:00:00+08:00'), [], {})
    assert '未继续比对' in early['match_details'][-1]
    missing = incoming.resolve(db, actor, dict(row, payer='未知测试机构名称'), [], {})
    assert missing['match_details'][0] == '客户名：未匹配'
    assert '未按户名' in missing['match_details'][-1]


def test_payer_basis_distinguishes_alias_prefix_duplicate_and_second_level(clients):
    db, actor, root, child, sibling, second = clients
    child.client_name = '南方演示核对测试甲公司'
    db.commit()
    directory = incoming.client_directory(db)
    detail = incoming.payer_match_details(directory, 'North branch LTD')
    assert '英文全称' in detail[1] and '一级子客户' in detail[1]
    detail = incoming.payer_match_details(directory, '南方演示核对测试…')
    assert detail[0] == '客户名：已匹配' and '前 8 个汉字' in detail[1]
    detail = incoming.payer_match_details(directory, second.client_name)
    assert '二级子客户' in detail[1] and '人工' in detail[1]
    sibling.client_name = '南方演示核对测试乙公司'
    db.commit()
    detail = incoming.payer_match_details(incoming.client_directory(db), '南方演示核对测试…')
    assert detail[0] == '客户名：需人工核实' and '2 个客户档案' in detail[1]


def test_no_project_and_unmatched_are_distinct_and_preserved(clients):
    db, actor, root, *_ = clients
    _, row, receipt, image = receive(db, actor, root.client_name)
    assert row['match_details'][0] == '客户名：已匹配'
    assert row['reason'] == incoming.NO_PROJECTS and '项目' in row['match_details'][2]
    assert row['amount_comparison']['receivables'] == row['amount_comparison']['registrations'] == 0
    removed = incoming.review(db, actor, receipt, image, 2, None, '', action='exclude')
    assert removed['history'][-1]['match_details'] == row['match_details']
    assert removed['match_details'][0] == '客户名：未重新核对'


def test_retry_adds_missing_report(clients):
    db, actor, root, *_ = clients
    _, row, receipt, image = receive(db, actor, root.client_name)
    original = row.pop('amount_comparison')
    result = incoming.review(db, actor, receipt, image, 2, None, '', action='retry')
    assert result['amount_comparison'] == original and not result.get('target')


def test_single_retry_masked_alipay_refreshes_saved_report_only_for_selected_line(ledger, monkeypatch):
    from uuid import UUID
    import incoming_assignments as assignments
    from tests.test_mobile_receipt_matching import table, upload
    db, actor, clients, _ = ledger
    clients[0].client_name = '测试春'
    db.commit()
    monkeypatch.setattr(screens, 'can_manage_hr', lambda *_: True)
    monkeypatch.setattr(assignments, 'can_manage_hr', lambda *_: True)
    monkeypatch.setattr(assignments, 'broadcast_to_users', lambda *_: None)
    monkeypatch.setattr(assignments, 'dispatch_personal_message', lambda *_: None)
    source = table(['收钱码收款-来自**春','+300.00'], ['2026-12-09 12:04:45'],
                   ['收钱码收款-来自其他客户','+120.00'], ['2026-12-09 11:11:11'])
    _, rows = upload(db, actor, 'alipay', source)
    owner = db.query(screens.Receipt).filter_by(account='alipay').one()
    old, other = deepcopy(rows)
    assert old['mask_priority']
    old.pop('amount_comparison')
    owner.results = {**owner.results, incoming.KEY:[old,other]}
    db.commit()
    result = screens.review_payment(owner.id, UUID(old['image']), old['line'],
        screens.Review(action='retry',retry_fingerprint=old['fingerprint']),db,actor,key='alipay')
    db.expire_all()
    shown = next(r for r in screens.incoming(db,actor,saved_only=True) if r['line']==old['line'])
    assert shown['amount_comparison'] == result['amount_comparison']
    assert shown['amount_comparison']['amount'] == '300.00'
    assert shown['amount_comparison']['dates']['cutoff'] == '2026-12-10'
    assert shown['mask_priority'] and not shown.get('target')
    assert 'amount_comparison' not in shown['history'][-1]
    assert owner.results[incoming.KEY][1] == other
    assert shown['amount_comparison']['payer_count']==1
    assert shown['amount_comparison']['combined']==0
    assert '_comparison_details' not in screens.public_results(owner.results)
    from client_primary_managers import ClientPrimaryManagerChange
    db.add(ClientPrimaryManagerChange(owner_type='client',owner_id=clients[0].id,revision=1,
        action='adjust',actor_id=actor.id,actor_name='测试',reason='测试',
        new_managers=[dict(id=str(actor.id),key=str(actor.id),name=actor.full_name or actor.username)]))
    db.commit()
    monkeypatch.setattr(incoming,'candidates',lambda *a,**kw:pytest.fail('查看已存明细不能重跑核对'))
    snapshot = assignments.comparison(owner.id,UUID(old['image']),old['line'],shown['comparison_ref'],db=db,user=actor)
    assert snapshot['saved'] and snapshot['projects'][0]['names']==['测试春']
    project = snapshot['projects'][0]
    assert project['primary_names']==[actor.full_name or actor.username]
    resolved = snapshot['order_details'][project['module']][project['client']][project['orderNo']]
    assert resolved['id'] and resolved['name'] == project['projectName']
    assert snapshot['near'][0]['gap']=='200.00'


@pytest.mark.parametrize('account',['alipay','lulu','zzf_abc','zzf_boc','ljq_boc','zzf_cmb','ljq_cmb',
                                    'gz_gf','sh_gf','sz_pa_web','sz_pa_mobile'])
def test_comparison_distinguishes_basis_owner_and_registration(account):
    from incoming_receivable_hints import compare_amount
    from incoming_comparisons import read_details
    from types import SimpleNamespace
    import json
    row = dict(account=account,amount='300.00',currency='CNY',payer='*春' if account in ('alipay','lulu') else '青春',image='img',line=1,
               at='2026-12-09T12:04:45+08:00')
    base = dict(client='a',clientName='青春',key='one',amount='300',remaining='300',received='0',date='2026-12-08')
    other = dict(base,key='two',client='b',clientName='其他客户',remaining='1200',amount='1200',
                 _pricing=dict(items=[('root','TP-123','',300)]))
    late = dict(base,key='three',date='2026-12-11',created='2026-12-11T10:00:00+08:00',
                _pricing=dict(schedule=dict(items=[dict(label='付款计划',paid=False,amount='300',
                                                         timing=dict(date='2026-12-10'))])))
    paid = dict(base,key='paid',full=True,remaining='0',received='300')
    plan = dict(unit=paid,payment_id='test',currency='CNY',amount='300',start_date='2026-12-09',
                end_date='2026-12-09',is_range=False,signature='private')
    cache = dict(clients={'青春':['a']},units=[base,other,late,paid],plans=[plan,plan])
    details = {}
    report = compare_amount(None,None,row,cache,details=details)
    assert (report['receivables'],report['net_count'],report['combined'],report['combined_date'])==(3,2,2,1)
    assert report['rank_counts']==dict(exact=4,combined_date=2,combined=1,eligible=0)
    assert report['project_count']==3
    assert details['exact'][1]['basis']=='TP-123 项目计费金额'
    assert len(details['projects'])==3 and details['projects'][-1]['full']
    assert len(details['payments'])==1 and details['payments'][0]['date_status']=='same_day'
    assert details['payments'][0]['payment_id']=='test' and details['payments'][0]['key']=='paid'
    assert 'private' not in json.dumps(details)
    row.update(comparison_ref='x',amount_comparison=report,delivery=dict(client='a'))
    receipt = SimpleNamespace(results={'_comparison_details':{'img:1':dict(ref='x',details=details)}})
    from unittest.mock import patch
    with patch('incoming_payments.client_directory',return_value=cache['clients']):
        view = read_details(None,None,receipt,row,assigned=True)
    assert len(view['exact'])==2 and all(i['client']=='a' for i in view['exact'])
    assert [i['rule'] for i in view['ranked']]==[None,'B','A']
    assert view['ranked'][1]['plan_hints'][0].startswith('B · 付款计划')


def test_missing_snapshot_only_queries_on_explicit_read(monkeypatch):
    from types import SimpleNamespace
    import incoming_comparisons as comparisons
    receipt=SimpleNamespace(results={})
    row=dict(image='img',line=8,account='alipay',amount_comparison={'amount':'300'})
    calls=[]
    def lookup(db,user,row,cache,details):
        calls.append(row['line'])
        details.update(exact=[],near=[],payments=[],projects=[],names={},currency='CNY')
        return dict(amount='300')
    monkeypatch.setattr(comparisons,'compare_amount',lookup)
    for mode in ('saved','orders'):
        assert comparisons.read_details(None,None,receipt,row,mode=mode)['missing']
    assert not calls
    assert comparisons.read_details(None,None,receipt,row,mode='current')['ranked']==[]
    assert calls==[8] and not receipt.results
    assert comparisons.read_details(None,None,receipt,row)['missing']
    assert calls==[8]


def test_invalid_date_checks_amount_without_booking(ledger):
    from uuid import uuid4
    from tests.test_mobile_receipt_matching import table
    db, actor, roots, _ = ledger
    image = uuid4()
    source = table(['交易时间','对方户名','收入'], ['日期缺失',roots[0].client_name,'500.00'])
    receipt = screens.Receipt(account='gz_gf',created_by=actor.id,content='test',results={str(image):source})
    db.add(receipt)
    db.flush()
    counts = incoming.process(db,actor,receipt,image,source)
    row, = receipt.results[incoming.KEY]
    assert row['amount_comparison']['receivables'] == 1
    assert 'dates' not in row['amount_comparison']
    assert not counts['booked'] and not {'amount','fingerprint','target','registered_link'} & row.keys()


def test_amount_only_snapshot_all_accounts_without_time_or_customer(monkeypatch):
    import icbc_matching
    units = [dict(key=k, amount=v, remaining=v, received='0') for k,v in
             [('special','300'), ('other','298'), ('plan','720')]]
    units[0]['special'] = True
    units[2]['_pricing'] = dict(schedule=dict(items=[dict(label='定金',amount='300',paid=False)]))
    plans = [dict(payment_id=k,currency='CNY',amount='300') for k in ('full','deposit','mid','final','mid')]
    plans.append(dict(payment_id='foreign',currency='USD',amount='300'))
    calls = []
    monkeypatch.setattr(incoming,'candidates',lambda *a,**kw: calls.append('units') or units)
    monkeypatch.setattr(icbc_matching,'payment_plans',lambda *a: calls.append('plans') or plans)
    cache = {}
    accounts = incoming.COMPANY | incoming.PERSONAL
    assert len(accounts) == 13
    for account in accounts:
        row = dict(account=account, ocr_income='300.00',currency='CNY')
        incoming.save_amount_check(None,None,row,cache)
        assert row['amount_comparison'] == dict(currency='CNY',amount='300.00',receivables=2,
            registrations=4,near=1,closest='298.00',gap='2.00')
        assert not {'amount','target','fingerprint','registered_link'} & row.keys()
    assert calls == ['units','plans']
    for amount in ('0','NaN','-1','1.234',None):
        row = dict(account='alipay',amount=amount)
        incoming.save_amount_check(None,None,row,{})
        assert 'amount_comparison' not in row


def test_masked_payer_dates_use_same_amount_and_hong_kong_day():
    units = [dict(key=str(i), amount='300', received='0', remaining='300', date='2026-12-10', created=created)
             for i,created in enumerate(['2026-12-10T15:59:59Z','2026-12-10T16:00:00Z'])]
    plans = [dict(payment_id=str(i),currency='CNY',amount='300',start_date=start,end_date=end or start,
                  is_range=bool(end)) for i,(start,end) in enumerate([
        ('2026-12-09',None), ('2026-12-04',None), ('2026-12-15',None),
        ('2026-12-08','2026-12-09'), ('2026-12-10','2026-12-12'), (None,None)])]
    cache = dict(units=units,plans=[*plans,plans[0],dict(plans[0],amount='301',payment_id='other')])
    for account in incoming.COMPANY | incoming.PERSONAL:
        row = dict(account=account,payer='**春',currency='CNY',amount='300',at='2026-12-08T16:00:00Z')
        incoming.save_amount_check(None,None,row,cache)
        assert row['amount_comparison']['dates'] == dict(cutoff='2026-12-10',eligible=1,missing_unit=0,
            same_day=1,within_five=1,overdue=1,in_range=1,outside_range=1,missing=1)
        assert 'target' not in row
    row['at'] = '2026-12-11T12:04:45+08:00'
    incoming.save_amount_check(None,None,row,cache)
    assert row['amount_comparison']['dates']['cutoff'] == '2026-12-14'


def test_old_bank_warning_uses_raw_payer_and_current_directory_once(monkeypatch):
    source = dict(account='zzf_boc', reason='赵震锋中行 CNY 没有同金额的付款登记',
                  amount='120.00', currency='CNY', fingerprint='demo', match_name='模拟客户')
    rows = [dict(source, payer=p) for p in ('模拟客户', '陌生户名', '模拟客户')]
    prior = deepcopy(rows)
    directory = incoming.ClientDirectory([('abc', '模拟客户', '')])
    calls = []
    monkeypatch.setattr(incoming, 'client_directory', lambda db: calls.append(1) or directory)
    monkeypatch.setattr(incoming, 'records', lambda db: rows)
    monkeypatch.setattr(incoming, 'resolve', lambda *args: pytest.fail('查询不应触发核对'))
    shown = incoming.incoming_display_rows(None)
    assert len(calls) == 1 and prior == rows
    assert shown[0]['match_details'][0] == '客户名：已匹配（当前档案）'
    assert shown[1]['match_details'][0] == '客户名：未匹配（当前档案）'
    for row in shown:
        assert screens._summary_status(row) == '需人工核对'
        assert '金额未匹配' in row['match_details'][-1] and 'target' not in row


@pytest.mark.parametrize('account', sorted({*incoming.COMPANY, *incoming.PERSONAL}))
def test_retry_recovers_from_each_account_saved_table(account):
    from types import SimpleNamespace
    from tests.test_mobile_receipt_matching import source, table
    from tests.test_abc_receipt import receipt as abc
    from tests.test_icbc_receipt import receipt as icbc
    from tests.test_shop_receipt import receipt as shop
    if account == 'sz_pa_web':
        data = table(['交易时间','对方账号/户名','收入'],['2026-11-27 15:33:00','模拟客户','230.00'])
        data['layout'] = 'pingan_web'
    elif account in incoming.COMPANY:
        data = web('模拟客户')
        if account == 'sz_pa_mobile':
            data['layout'] = 'pingan_mobile'
    else:
        data = {'zzf_abc':abc, 'zzf_icbc':icbc, 'shop':shop}.get(account,lambda:source(account))()
    data['read_at']='2026-12-18T10:00:00+08:00'
    owner = SimpleNamespace(account=account,results={'img':data})
    expected, = incoming.parse_saved_table(account,data)
    old = dict(image='img', line=expected['line'], payer='', recognition_issue='旧识别结果')
    result = incoming.recover_retry_row(owner,old)
    assert result['fingerprint'] == expected['fingerprint']
    assert result['payer'] == expected['payer'] and 'recognition_issue' not in result
    for changes in (dict(amount='999999.00'), dict(manual_edit=True), dict(source_event=0), dict(payer_review=True)):
        protected = {**old, **changes}
        assert incoming.recover_retry_row(owner,protected) is protected


def test_retry_alipay_missing_marker_uses_original_line_only(ledger,monkeypatch):
    from uuid import uuid4
    import incoming_assignments as assignments
    from tests.test_mobile_receipt_matching import table
    db, actor, *_ = ledger
    image = uuid4()
    data = table(['收钱码收款-来自其他客户','+240.00'],['2026-12-09 12:00:00'],
                 ['收钱码收款-来B.STANISLAV','+240.00'],['2026-12-0914:23:16','余额240.00元'])
    old = dict(image=str(image),line=3,payer='',amount='240.00',currency='CNY',
               at='2026-12-09T14:23:16+08:00',alipay_evidence=True,reason='户名未识别',ocr_payer_text='B.STANISLAV')
    other = dict(image=str(image),line=1,payer='',reason='户名未识别')
    owner = screens.Receipt(account='alipay',created_by=actor.id,content='test',
                            results={str(image):data,incoming.KEY:[other,old]})
    db.add(owner)
    db.commit()
    calls = []
    monkeypatch.setattr(screens,'can_manage_hr',lambda *_:True)
    monkeypatch.setattr(assignments,'commit_image',lambda *a,**kw:(calls.append(kw['only_line']),db.commit()))
    result = screens.review_payment(owner.id,image,3,screens.Review(action='retry',retry_fingerprint=''),db,actor,'alipay')
    assert result['payer']=='B.STANISLAV' and result['fingerprint'] and result['comparison_ref']
    assert 'alipay_evidence' not in result and 'ocr_payer_text' not in result
    assert result['history'][-1]==old and calls==[3]
    db.expire_all()
    assert owner.results[incoming.KEY]==[other,result] and owner.results[str(image)]==data


def test_retry_shop_partial_only_refreshes_evidence_and_comparison(ledger):
    from uuid import uuid4
    from tests.test_shop_receipt import receipt
    db,actor,*_ = ledger
    image = uuid4()
    source = receipt(payment='16.24', actual='16.24', stamp='2026-12-15 13:12:O8')
    old = dict(image=str(image),line=3,reason='交易时间待核实',currency='CNY',shop_payment_amount='16.24')
    owner = screens.Receipt(account='shop',created_by=actor.id,content='test',
                            results={str(image):source,incoming.KEY:[old]})
    db.add(owner)
    db.commit()
    result=incoming.review(db,actor,owner,image,3,None,'',action='retry')
    saved,=owner.results[incoming.KEY]
    assert result['retry_only'] and saved['ocr_income']==saved['amount_comparison']['amount']=='16.24'
    assert saved['reason']==old['reason'] and not any(saved.get(k) for k in ('amount','at','target','fingerprint'))


def test_display_snapshot_is_separate_and_expires_after_retry(ledger,monkeypatch):
    from uuid import UUID
    import incoming_assignments as assignments
    from incoming_comparisons import display_update
    from tests.test_mobile_receipt_matching import upload,source
    db,actor,*_ = ledger
    _, (original,) = upload(db,actor,'alipay',source('alipay'))
    owner = db.query(screens.Receipt).filter_by(account='alipay').one()
    key = f"{original['image']}:{original['line']}"
    snapshots = deepcopy(owner.results['_comparison_details'])
    fields = dict(comparison_ref='preview',payer='新识别户名',amount_comparison=original['amount_comparison'])
    index = {key:dict(base=dict(comparison_ref=original['comparison_ref']),fields=fields)}
    snapshots['_display'] = index
    snapshots['display:'+key] = dict(ref='preview',details=snapshots[key]['details'])
    owner.results = {**owner.results,'_comparison_details':snapshots}
    db.commit()
    monkeypatch.setattr(assignments,'can_manage_hr',lambda *_:True)
    shown, = screens.incoming(db,actor,saved_only=True)
    assert shown['display_update']==fields and shown['payer']==original['payer']
    assert owner.results[incoming.KEY]==[original]
    assert not display_update(dict(shown,archived_override=True),index)
    assert not display_update(dict(shown,comparison_ref='new'),index)
    monkeypatch.setattr(incoming,'candidates',lambda *a,**kw:pytest.fail('打开明细不能重新查询'))
    for ref in ('preview',original['comparison_ref']):
        result = assignments.comparison(owner.id,UUID(original['image']),original['line'],ref,db=db,user=actor)
        assert result['saved'] and result['report']==original['amount_comparison']


def test_retry_incomplete_wallet_and_protected_rows(ledger):
    db,actor,roots,order=ledger
    row=dict(next(incoming.parse(web(roots[0].client_name))),account='alipay',
             payer='',fingerprint='',amount='150.00',ocr_payer_text='**曦')
    result=incoming.retry_comparison(db,actor,row,[],'户名待核实')
    assert result['retry_only'] and result['amount_comparison']['amount']=='150.00'
    assert '未新增入账' in result['retry_summary']


def test_incomplete_wallet_retry_saves_candidates_without_booking(ledger,monkeypatch):
    from uuid import uuid4
    import incoming_assignments as assignments
    db, actor, clients, _ = ledger
    clients[0].client_name='测试曦'
    image=uuid4()
    row=dict(image=str(image),line=8,payer='',ocr_payer_text='**曦',amount='150.00',
             currency='CNY',alipay_evidence=True,at='2026-12-16T11:17:13+08:00',reason='户名待核实')
    receipt=screens.Receipt(account='alipay',created_by=actor.id,content='test',results={incoming.KEY:[row]})
    db.add(receipt)
    db.commit()
    monkeypatch.setattr(screens,'can_manage_hr',lambda *_:True)
    monkeypatch.setattr(assignments,'can_manage_hr',lambda *_:True)
    monkeypatch.setattr(assignments,'commit_image',lambda *a,**kw:pytest.fail('不应分派或通知'))
    result=screens.review_payment(receipt.id,image,8,screens.Review(action='retry'),db,actor,'alipay')
    db.expire_all()
    saved=receipt.results[incoming.KEY][0]
    assert result['retry_only'] and saved['comparison_ref']==result['comparison_ref']
    assert saved['customer_hint']==dict(kind='masked',count=1)
    assert {k:v for k,v in saved.items() if k not in ('comparison_ref','amount_comparison','customer_hint')}==row
    assert not saved['amount_comparison']['combined']
    data=assignments.comparison(receipt.id,image,8,result['comparison_ref'],db=db,user=actor)
    assert data['saved'] and data['projects'][0]['name_manual_only']
    assert data['projects'][0]['candidate_name']=='测试曦'
    assert data['ranked'] or data['near']


def test_retry_keeps_protected_records_and_refuses_success(clients):
    db,actor,root,*_=clients
    _,row,receipt,image=receive(db,actor,root.client_name)
    for flags in [dict(excluded=True),dict(duplicate_payment=True),dict(legacy_project=True),
                  dict(recheck_conflict=True),dict(target={'key':'manual'},reason='',reviewer='人工')]:
        protected=dict(row,**flags)
        receipt.results={**receipt.results,incoming.KEY:[protected]}
        original=deepcopy(receipt.results)
        result=incoming.review(db,actor,receipt,image,2,None,'',action='retry')
        assert result['retry_only'] and original==receipt.results
    receipt.results={**receipt.results,incoming.KEY:[dict(row,target={'key':'auto'},reason='',reviewer=None)]}
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        incoming.review(db,actor,receipt,image,2,None,'',action='retry')
    assert error.value.status_code==409


def test_retry_manual_input_uses_current_fields(clients):
    db,actor,root,*_=clients
    _,row,receipt,image=receive(db,actor,root.client_name)
    receipt.results={**receipt.results,incoming.KEY:[dict(row,manual_input=True,manual_edit=True)]}
    result=incoming.review(db,actor,receipt,image,2,None,'',action='retry')
    assert result['processed_at'] and result['manual_edit'] and result['history'][-1]['manual_input']
    assert not result.get('retry_only')
