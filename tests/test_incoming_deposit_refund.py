"""在内存 SQLite 核对实收定金后又付原价的流水，覆盖查账、价格窗口与撤销。"""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

import business_finance as business
import finance_payment_screenshots as receipts
import incoming_payments as incoming
import interpretation_customer_finance as oral
import translation_payment_service as translation
from interpretation_models import InterpretationProject
from tests.test_business_finance_workspace import seed
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_mobile_receipt_matching import table
from tests.test_translation_payment_filters import independent, paid


TOTAL = '500.00'
DEPOSIT = '73.50'
ENGLISH = 'Acme East Ltd'


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026, 12, 17, 18, tzinfo=incoming.ZONE))
    monkeypatch.setattr(oral, 'user_has_permission', lambda *_: True)
    monkeypatch.setattr('permission_service.user_has_permission', lambda *_: True)


def installment(stage='deposit', amount=DEPOSIT):
    return dict(stage_type=stage, planned_amount=DEPOSIT, actual_amount=amount,
                payment_timing=dict(date='2026-11-22'), payment_method='广州公司公账')


def create_order(context, module, details):
    _, db, clients, _, actor = context
    client = clients[0]
    created = datetime(2026, 11, 1, 9, tzinfo=incoming.ZONE)
    payment = dict(confirmation=dict(is_paid=True, payment_option='deposit'), payments=details)
    if module == 'translation':
        order = project(db, client, fixed=True)
        independent(db, actor, order)
        if details:
            paid(db, actor, order, details)
    elif module == 'interpretation':
        order = InterpretationProject(id=uuid4(), order_no='IP-261101-003', project_name='口译测试',
                                      client_id=client.id, created_at=created)
        db.add(order)
        db.flush()
        oral.save(db, actor, 'project', order.id, oral.FinanceWrite(
            revision=0, settlement=dict(payment_method='individual', pricing_mode='fixed',
                                        tax_basis='incl_tax', billing_month='2026-11'),
            fixed_totals=[dict(amount=TOTAL, tax_prices=dict(total_incl_tax=TOTAL))],
            payment_registration=payment if details else None))
    else:
        if module == 'development':
            from development_models import DevelopmentProject
            order = DevelopmentProject(order_no='DP-261101-001', client_id=client.id,
                client_manager_id=actor.id, project_manager_id=actor.id, assignee_id=actor.id,
                created_by=actor.id, project_name='开发测试', project_subtype='开发',
                project_status='进行中', customer_consultation_time=created, delivery_time=created)
            db.add(order)
            db.flush()
        else:
            client, annotation, recruitment = seed(db)
            recruitment.order_no = 'HP-261101-001'
            order = {'annotation': annotation, 'recruitment': recruitment}[module]
        order.created_at = created
        payload = business.record(db, module, order.id).payload
        if module == 'recruitment':
            payload['salary_pricing'] = False
        payload['rates'][0].update(quantity='1', amount=TOTAL)
        payload['settlement'].update(payment_method='individual', billing_month='2026-11', tax_basis='incl_tax')
        if details:
            payload['payment_registration'] = payment
        business.put(module, order.id, business.Write.model_validate(payload), db, actor)
    client.english_name = ENGLISH
    db.commit()
    return db, actor, client, order


def registration(db, actor, module, order):
    if module == 'translation':
        return translation.read(db, order)
    if module == 'interpretation':
        data = oral.context(db, 'project', order.id)
    else:
        data = business.read(module, order.id, db, actor)
    return data['payload']['payment_registration']


def unit(db, actor, order):
    return next(o for o in incoming.candidates(db, actor, order.client_id, summary=True)
                if str(order.id) in o['roots'])


def upload(db, actor, payer, amount=TOTAL, day='15'):
    image = uuid4()
    data = table(['交易时间', '对方户名', '收入'], [f'2026-12-{day} 15:29:30', payer, '+' + amount + '00'])
    owner = receipts.Receipt(account='gz_gf', created_by=actor.id, content='test', results={str(image): data})
    db.add(owner)
    db.flush()
    stats = incoming.process(db, actor, owner, image, data)
    db.commit()
    row, = owner.results[incoming.KEY]
    return owner, image, row, stats


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
def test_company_links_real_registration_before_receivable(context,module):
    payment = dict(installment(amount='125.75'), payment_timing=dict(date='2026-12-15'))
    db,actor,client,order = create_order(context,module,[payment])
    owner,image,row,stats = upload(db,actor,client.client_name,'125.75')
    assert row['registered_link']['stage']=='deposit' and not row['reason']
    assert stats['booked']==0 and stats['linked']==1
    assert not incoming.index(db)
    incoming.review(db,actor,owner,image,row['line'],None,'',action='cancel')
    db.commit()
    assert registration(db,actor,module,order)['payments'][0]['actual_amount'] is not None


def test_company_manual_registration_does_not_book_again(context):
    payment = dict(installment(amount='125.75'), payment_method='上海公司公账')
    db,actor,client,order = create_order(context,'translation',[payment])
    owner,image,row,_ = upload(db,actor,client.client_name,'125.75')
    assert not row.get('registered_link')
    choices=incoming.review(db,actor,owner,image,row['line'],None,'',action='options',registration_only=True)
    choice,=choices['options']
    assert choice['issues']
    linked=incoming.review(db,actor,owner,image,row['line'],choice['key'],'',action='manual',
        registration_only=True,signature=choice['signature'],match_note='人工核实原付款')
    assert linked['registered_link']['amount']=='125.75' and not linked['reason']
    assert not incoming.index(db)


@pytest.mark.parametrize('account,method',[
    ('gz_gf','广州公司公账'), ('sh_gf','上海公司公账'),
    ('sz_pa_mobile','深圳公司公账'), ('sz_pa_web','深圳公司公账')])
def test_company_registration_accounts_and_review(context,account,method):
    payment = dict(installment(amount='125.75'),payment_method=method,payment_timing=dict(date='2026-12-14'))
    db,actor,client,_ = create_order(context,'translation',[payment])
    image=uuid4()
    receipt=receipts.Receipt(account=account,created_by=actor.id,content='test',results={})
    db.add(receipt)
    db.flush()
    row=dict(line=2,image=str(image),account=account,payer=client.client_name,amount='125.75',
             at='2026-12-15T10:10:00+08:00',fingerprint='company-test',currency='CNY')
    result=incoming.resolve(db,actor,row,[],{})
    from icbc_matching import PENDING
    assert result['reason']==PENDING and result['registered_link']['method']==method
    receipt.results={incoming.KEY:[dict(row,**result)]}
    db.commit()
    confirmed=incoming.review(db,actor,receipt,image,2,result['target']['key'],'',
                              action='review',match_note='已核对相差一天的原付款')
    assert confirmed['resolution']=='人工核对' and not confirmed['reason']
    assert confirmed['registered_link']['payment_id']==result['registered_link']['payment_id']
    assert not incoming.index(db)


def assert_deposit(state):
    detail, = state['payments']
    assert detail['stage_type'] == 'deposit'
    assert Decimal(detail['actual_amount']) == Decimal(DEPOSIT)
    return detail['id']


def match_deposit(db, actor, client, root):
    first, first_image, _, count = upload(db, actor, client.client_name, DEPOSIT, '05')
    assert not count['booked']
    options = incoming.review(db, actor, first, first_image, 2, None, '', 'options', include_paid=True)
    choice = next(item for item in options['options'] if root in item['roots'])
    saved = incoming.review(db, actor, first, first_image, 2, choice['key'], '', 'manual', stage='deposit',
                            signature=choice['signature'], match_note='已核实收到定金')
    db.commit()
    return first, first_image, saved['reviewed_at']


@pytest.mark.parametrize('module', ['translation', 'interpretation', 'annotation', 'recruitment'])
@pytest.mark.parametrize('source', ['registered', 'incoming'])
def test_full_total_after_actual_deposit_is_reversible(context, module, source):
    db, actor, client, order = create_order(context, module, [installment()] if source == 'registered' else [])
    root = str(order.id)
    if source == 'incoming':
        match_deposit(db, actor, client, root)
    before = unit(db, actor, order)
    assert before['paid'] and not before['full'] and before['amount'] == TOTAL and before['received'] == DEPOSIT
    deposit_id = assert_deposit(registration(db, actor, module, order))
    # 英文别名只提示人工核对，定金后的自动全款用档案主名称验证。
    owner, image, row, counts = upload(db, actor, client.client_name)
    assert counts['booked'] == 1 and row.get('target'), row.get('reason')
    assert row['target']['key'] == before['key'] and row['target']['possible_deposit_refund'] is True
    assert row['target']['deposit_amount'] == row['target']['prior_received'] == DEPOSIT
    assert '可能需退定金 CNY ' + DEPOSIT in incoming.memo(row)
    assert row['amount'] == TOTAL and row.get('stage', 'full') == 'full'

    old = owner.results[str(image)]
    counts = incoming.process(db, actor, owner, image, deepcopy(old), reextract=True, old_table=old)
    db.commit()
    assert counts['retained'] == 1 and not counts['booked']
    linked = incoming.index(db)[root]
    assert linked['possible_deposit_refund'] is True
    assert incoming.confirmation(linked)['possible_deposit_refund'] is True
    assert [p['amount'] for p in incoming.parts(linked)] == ([DEPOSIT, TOTAL] if source == 'incoming' else [TOTAL])
    state = registration(db, actor, module, order)
    assert assert_deposit(state) == deposit_id
    assert state['confirmation']['payment_option'] == 'full'
    assert state['confirmation']['possible_deposit_refund'] is True
    assert state['confirmation']['deposit_amount'] == DEPOSIT
    assert Decimal(state['confirmation']['full_payment_amount']) == Decimal(TOTAL)
    # 全额登记不能把已收定金冲掉。再次提取也不能重复累加任何一笔。
    credited = unit(db, actor, order)
    assert credited['full'] and Decimal(credited['received']) == Decimal(TOTAL) + Decimal(DEPOSIT)

    current, = owner.results[incoming.KEY]
    cancelled = incoming.review(db, actor, owner, image, 2, None, current.get('reviewed_at', ''), 'cancel')
    db.commit()
    assert not cancelled.get('target') and cancelled['history'][-1]['target']['possible_deposit_refund']
    after = unit(db, actor, order)
    assert not after['full'] and after['received'] == DEPOSIT
    state = registration(db, actor, module, order)
    assert assert_deposit(state) == deposit_id
    assert state['confirmation']['payment_option'] == 'deposit'
    assert not state['confirmation'].get('possible_deposit_refund')
    remainder = incoming.index(db).get(root)
    if source == 'incoming':
        assert incoming.status(remainder) == 'deposit' and not remainder.get('possible_deposit_refund')
    else:
        assert remainder is None


@pytest.mark.parametrize('module', ['translation', 'interpretation', 'annotation', 'recruitment'])
def test_cancel_prior_deposit_keeps_full_without_refund_or_extra_income(context, module):
    db, actor, client, order = create_order(context, module, [])
    root = str(order.id)
    first, image, version = match_deposit(db, actor, client, root)
    _, _, full, counts = upload(db, actor, client.client_name)
    assert counts['booked'] == 1 and full['target']['possible_deposit_refund']
    assert Decimal(unit(db, actor, order)['received']) == Decimal(TOTAL) + Decimal(DEPOSIT)
    removed = incoming.review(db, actor, first, image, 2, None, version, 'cancel')
    db.commit()
    assert not removed.get('target') and removed['history'][-1]['stage'] == 'deposit'
    current, = [r for r in incoming.incoming_display_rows(db) if r.get('target')]
    assert current['fingerprint'] == full['fingerprint'] and current['target']['key'] == full['target']['key']
    assert not current['target'].get('possible_deposit_refund') and '退定金' not in incoming.memo(current)
    linked = incoming.index(db)[root]
    assert incoming.status(linked) == 'full' and not linked.get('possible_deposit_refund')
    assert [item['amount'] for item in incoming.parts(linked)] == [TOTAL]
    state = registration(db, actor, module, order)
    assert not state['payments']
    confirmation = state['confirmation']
    assert confirmation['payment_option'] == 'full' and Decimal(confirmation['full_payment_amount']) == Decimal(TOTAL)
    assert not confirmation.get('possible_deposit_refund') and '退定金' not in confirmation['receipt_proofs']
    after = unit(db, actor, order)
    assert after['full'] and after['received'] == TOTAL and after['remaining'] == '0.00'


def test_deposit_one_second_after_full_income_cannot_be_counted_as_prior(context):
    detail = dict(installment(), payment_timing=dict(date='2026-12-15', time='15:29:31'))
    db, actor, client, order = create_order(context, 'translation', [detail])
    _, _, row, counts = upload(db, actor, client.client_name)
    assert row['at'] == '2026-12-15T15:29:30+08:00'
    assert not counts['booked'] and not row.get('target')
    assert not incoming.index(db) and unit(db, actor, order)['received'] == DEPOSIT


@pytest.mark.parametrize('module', ['translation', 'interpretation', 'annotation', 'recruitment'])
def test_paid_progress_blocks_automatic_credit_even_with_actual_deposit(context, module):
    db, actor, client, order = create_order(context, module, [installment(), installment('mid', '51.00')])
    before = unit(db, actor, order)
    assert before['received'] == '124.50'
    _, _, row, counts = upload(db, actor, client.client_name)
    assert not counts['booked'] and not row.get('target')
    assert '进度款' in row['reason'] and '人工' in row['reason']
    assert row['progress_review']
    assert not incoming.index(db) and unit(db, actor, order)['received'] == '124.50'


@pytest.mark.parametrize('kind', ['planned', 'progress', 'full'])
def test_other_payment_states_never_create_a_deposit_refund_warning(context, kind):
    details = {'planned': [installment(amount=None)], 'progress': [installment('mid')], 'full': []}[kind]
    db, actor, client, order = create_order(context, 'translation', details)
    if kind == 'full':
        paid(db, actor, order, [], 'full')
    _, _, row, counts = upload(db, actor, client.client_name)
    assert not (row.get('target') or {}).get('possible_deposit_refund')
    if kind != 'planned':
        assert not counts['booked'] and not row.get('target')


def test_only_original_total_can_trigger_and_a_second_full_payment_is_blocked(context):
    db, actor, client, order = create_order(context, 'translation', [installment()])
    _, _, tail, count = upload(db, actor, client.client_name, '426.49', '10')
    assert not count['booked'] and not tail.get('target')
    _, _, full, count = upload(db, actor, client.client_name, TOTAL, '11')
    assert count['booked'] == 1 and full['target']['possible_deposit_refund']
    _, _, again, count = upload(db, actor, ENGLISH, TOTAL, '12')
    assert not count['booked'] and not again.get('target')
    assert len(incoming.parts(incoming.index(db)[str(order.id)])) == 1


def test_link_to_existing_deposit_is_not_an_extra_installment(context):
    from tests.test_icbc_receipt import receipt as mobile_receipt
    from tests.test_mobile_receipt_matching import upload as mobile_upload

    detail = dict(installment(), payment_method='赵震锋工行')
    db, actor, client, order = create_order(context, 'translation', [detail])
    data = mobile_receipt('+' + DEPOSIT, DEPOSIT, '2026-11-23 09:10:00')
    counts, (linked,) = mobile_upload(db, actor, 'zzf_icbc', data)
    assert counts['linked'] == 1 and linked['registered_link']['stage'] == 'deposit'
    assert not incoming.index(db) and unit(db, actor, order)['received'] == DEPOSIT
    _, _, row, count = upload(db, actor, client.client_name)
    assert count['booked'] == 1 and row['target']['possible_deposit_refund']
    assert_deposit(registration(db, actor, 'translation', order))
    assert len(incoming.parts(incoming.index(db)[str(order.id)])) == 1


@pytest.mark.parametrize('has_progress', [False, True])
def test_mobile_full_income_uses_same_deposit_rule(context, has_progress):
    from tests.test_boc_receipt import receipt as boc_receipt
    from tests.test_mobile_receipt_matching import upload as mobile_upload

    details = [installment()]
    if has_progress:
        details.append(installment('mid', '36.00'))
    db, actor, client, order = create_order(context, 'translation', details)
    source = boc_receipt(amount=TOTAL, payer=client.client_name, stamp='2026/12/15 09:17:08')
    counts, (row,) = mobile_upload(db, actor, 'zzf_boc', source)
    if has_progress:
        assert not counts['booked'] and not row.get('target') and '进度款' in row['reason']
        assert row['progress_review']
    else:
        assert counts['booked'] == 1 and row['target']['possible_deposit_refund']
        assert incoming.index(db)[str(order.id)]['deposit_amount'] == DEPOSIT


def test_existing_full_missing_date_is_reviewable(context):
    db,actor,client,order=create_order(context,'interpretation',[])
    finance=db.query(oral.InterpretationCustomerFinance).filter_by(project_id=order.id).one()
    conf=dict(is_paid=True,payment_option='full',payment_account='广州公司公账',
              full_payment_amount=TOTAL,full_payment_currency='CNY')
    finance.payload={**finance.payload,'payment_registration':dict(confirmation=conf,payments=[]),
                     'settlement':{**finance.payload['settlement'],'payment_status':'full',
                                   'payments':[dict(currency='CNY',amount=TOTAL,stage_type='full')]}}
    db.commit()
    owner,image,row,stats=upload(db,actor,client.client_name)
    assert row['registration_checked'] and '付款日期' in row['reason']
    assert not row.get('target') and not stats['booked']
    options=incoming.review(db,actor,owner,image,row['line'],None,'',action='options',registration_only=True)
    candidate,=options['options']
    assert candidate['date_gap'] is None
    result=incoming.review(db,actor,owner,image,row['line'],candidate['key'],'',action='manual',
        registration_only=True,signature=candidate['signature'],match_note='已核实原付款日期')
    assert result['registered_link']['stage']=='full' and not incoming.index(db)
    assert finance.payload['payment_registration']['confirmation']==conf


def test_registration_and_unpaid_order_require_choice(context):
    payment=dict(installment(amount=TOTAL),payment_timing=dict(date='2026-12-15'))
    db,actor,client,order=create_order(context,'translation',[payment])
    second=project(db,client,'024','2026-11',True)
    independent(db,actor,second)
    db.commit()
    _,_,row,stats=upload(db,actor,client.client_name)
    assert row.get('registration_checked') and '同时符合' in row['reason']
    assert not row.get('target') and not stats['booked']
