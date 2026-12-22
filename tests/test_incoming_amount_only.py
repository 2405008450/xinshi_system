"""户名不唯一时仅按金额查询，使用内存 SQLite 验证人工确认及防重复入账。"""
from datetime import datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException

import finance_payment_screenshots as receipts
import incoming_payments as incoming
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent, paid


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026, 12, 17, 18, tzinfo=incoming.ZONE))
    monkeypatch.setattr(receipts, 'can_manage_hr', lambda *_: True)


def import_income(db, actor, amount, payer='外部代付款人', at='2026-12-15 15:00:00'):
    image = uuid4()
    table = {'rows': [[{'text': value} for value in row] for row in [
        ['对方户名', '交易时间', '收入'], [payer, at, amount]]]}
    receipt = receipts.Receipt(account='gz_gf', content='test', created_by=actor.id, results={str(image): table})
    db.add(receipt)
    db.flush()
    assert incoming.process(db, actor, receipt, image, table)['booked'] == 0
    db.commit()
    assert not receipt.results[incoming.KEY][0].get('target')
    return receipt, image


def query(db, actor, receipt, image):
    return incoming.review(db, actor, receipt, image, 2, None, '', action='options', include_paid=True)


def confirm(option, **overrides):
    data = dict(action='manual', stage='full', confirm_amount_only=True, amount_client_id=option['client'],
                choice=option['key'], signature=option['signature'], match_note='已核对客户提供的代付凭证')
    return receipts.Review(**{**data, **overrides})


@pytest.mark.parametrize('amount_only', [False, True], ids=['manual', 'amount_only'])
def test_manual_match_note_is_required_trimmed_and_preserved_on_reassignment_and_cancel(context, amount_only):
    _, db, clients, _, actor = context
    first, second = [project(db, clients[0], str(i), fixed=True) for i in (1, 2)]
    independent(db, actor, first, second)
    amount = incoming.candidates(db, actor, clients[0].id)[0]['amount']
    receipt, image = import_income(db, actor, amount)
    match_name = '' if amount_only else clients[0].client_name

    def review(**kwargs):
        return receipts.review_payment(receipt.id, image, 2, receipts.Review(**kwargs), db, actor)

    def select(order, version=''):
        lookup = review(action='options', include_paid=True, match_name=match_name, version=version)
        assert bool(lookup.get('amount_only')) is amount_only
        option = next(o for o in lookup['options'] if o['id'] == str(order.id))
        data = dict(action='manual', stage='full', match_name=match_name, version=version,
                    choice=option['key'], signature=option['signature'])
        if amount_only:
            data.update(confirm_amount_only=True, amount_client_id=option['client'])
        return data

    original = select(first)
    for invalid in ({}, {'match_note': '  \t\n　'}):
        with pytest.raises(HTTPException) as err:
            review(**original, **invalid)
        assert err.value.status_code == 422 and '说明' in str(err.value.detail)
        db.rollback()
        assert not incoming.index(db)

    saved = review(**original, match_note='  已核对付款凭证  \n')
    assert saved['match_note'] == '已核对付款凭证'
    db.expire(receipt)
    assert receipt.results[incoming.KEY][0]['match_note'] == saved['match_note']
    revised = select(second, saved['reviewed_at'])
    changed = review(**revised, match_note='　客户确认应转到第二单  ')
    assert changed['match_note'] == '客户确认应转到第二单'
    assert changed['history'][-1]['match_note'] == '已核对付款凭证'
    assert changed['history'][-1]['target']['key'] == original['choice']
    assert changed['target']['key'] == revised['choice']
    cancelled = review(action='cancel', version=changed['reviewed_at'])
    assert not cancelled.get('match_note') and not cancelled.get('target')
    db.expire(receipt)
    current, = receipt.results[incoming.KEY]
    assert not current.get('match_note')
    assert [r['match_note'] for r in current['history'] if r.get('match_note')] == [
        '已核对付款凭证', '客户确认应转到第二单']
    assert not incoming.index(db)


def test_unknown_payer_queries_all_four_modules_without_auto_credit(context, monkeypatch):
    import business_finance as finance
    import interpretation_customer_finance as oral
    from interpretation_models import InterpretationProject
    from tests.test_business_finance_workspace import seed

    _, db, clients, _, actor = context
    monkeypatch.setattr(oral, 'user_has_permission', lambda *_: True)
    translation = project(db, clients[0], fixed=True)
    independent(db, actor, translation)
    amount = incoming.candidates(db, actor, clients[0].id)[0]['amount']
    created = datetime(2026, 11, 1, 9, tzinfo=incoming.ZONE)
    interpretation = InterpretationProject(id=uuid4(), order_no='IP-261101-001', project_name='口译样例',
                                           client_id=clients[1].id, created_at=created)
    db.add(interpretation)
    db.flush()
    oral.save(db, actor, 'project', interpretation.id, oral.FinanceWrite(
        revision=0, settlement={'payment_method': 'individual', 'pricing_mode': 'fixed',
                                'tax_basis': 'incl_tax', 'billing_month': '2026-11'},
        fixed_totals=[{'amount': amount, 'tax_prices': {'total_incl_tax': amount}}]))
    _, annotation, recruitment = seed(db)
    recruitment.order_no = 'HP-261101-001'
    for module, order in [('annotation', annotation), ('recruitment', recruitment)]:
        order.created_at = created
        payload = finance.record(db, module, order.id).payload
        if module == 'recruitment':
            payload['salary_pricing'] = False
        payload['rates'][0].update(quantity='1', amount=amount)
        payload['settlement'].update(payment_method='individual', billing_month='2026-11', tax_basis='incl_tax')
        finance.append(db, module, order, payload, actor)
    db.commit()
    receipt, image = import_income(db, actor, amount + '00')
    import_income(db, actor, '0.01', '没有同额单据的汇款人')
    notices = receipts.paid_notices(db, actor, include_amount=True)
    assert notices['paid'] == receipts.paid_notices(db, actor)
    assert notices['amount_matches'] == {f'{receipt.id}/{image}/2': 4}
    result = query(db, actor, receipt, image)
    assert result['amount_only'] is True
    assert {o['module'] for o in result['options']} == {'translation', 'interpretation', 'annotation', 'recruitment'}
    assert len(result['options']) == 4
    first = incoming.review(db,actor,receipt,image,2,None,'',action='options',include_paid=True,
                            candidate_page=receipts.CandidatePage().model_dump())
    assert first['candidate_page']['options']==4
    assert not {o['key'] for o in first['options']}.intersection(h['key'] for h in first['receivable_hints'])
    assert {o['module'] for o in result['receivable_hints'] if o['exact']} == {o['module'] for o in result['options']}
    assert all('signature' not in o for o in result['receivable_hints'])
    assert all(o['amount'] == amount and o['client'] and o['signature'] for o in result['options'])
    retried = incoming.review(db, actor, receipt, image, 2, None, '', action='retry')
    db.commit()
    assert not retried.get('target') and not incoming.index(db)
    version = retried['reviewed_at']
    for option in result['options']:
        saved = receipts.review_payment(receipt.id, image, 2, confirm(option, version=version), db, actor)
        assert saved['target']['module'] == option['module']
        assert '原对方户名 外部代付款人' in incoming.memo(saved)
        assert incoming.index(db)[option['id']]['amount_only']
        removed = receipts.review_payment(receipt.id, image, 2,
            receipts.Review(action='cancel', version=saved['reviewed_at']), db, actor)
        assert not incoming.index(db)
        assert not removed.get('amount_only') and not removed.get('match_name')
        assert removed['history'][-1]['target']['key'] == option['key']
        assert removed['history'][-1]['amount_only']
        version = removed['reviewed_at']
    assert receipts.paid_notices(db, actor, include_amount=True)['amount_matches'] == {f'{receipt.id}/{image}/2': 4}


def test_exclude_other_currencies_late_paid_and_occupied_units(context):
    _, db, clients, _, actor = context
    client = clients[0]
    valid, full, part, occupied, different, later = [
        project(db, client, str(i), fixed=True) for i in range(6)]
    usd = project(db, client, 'USD', fixed=True, currency='USD')
    future = project(db, client, 'FUTURE', '2027-01', fixed=True)
    different.customer_charge_items[0].total_excl_tax = 450
    different.customer_charge_items[0].total_incl_tax = 477
    later.created_at = datetime(2026, 12, 17, 16, tzinfo=incoming.ZONE)
    independent(db, actor, valid, full, part, occupied, different, later, usd, future)
    paid(db, actor, full, [], option='full')
    paid(db, actor, part, [{'stage_type': 'deposit', 'actual_amount': 5}])
    units = {o['id']: o for o in incoming.candidates(db, actor, client.id)}
    amount = units[str(valid.id)]['amount']
    receipt, _ = import_income(db, actor, amount)
    row = receipt.results[incoming.KEY][0]
    previous = [{'target': units[str(occupied.id)], 'fingerprint': 'other'}]
    result = incoming.options_for(db, actor, row, previous, include_paid=True)
    assert [o['id'] for o in result['options']] == [str(valid.id)]
    previous[0]['fingerprint'] = row['fingerprint']
    with pytest.raises(HTTPException) as duplicate:
        incoming.options_for(db, actor, row, previous, include_paid=True)
    assert duplicate.value.status_code == 409


def test_date_only_includes_same_day_order(context):
    _, db, clients, _, actor = context
    before = project(db, clients[0], 'BEFORE', fixed=True)
    same_day = project(db, clients[0], 'SAME', fixed=True)
    same_day.order_no = 'TP-261215-099'
    independent(db, actor, before, same_day)
    amount = incoming.candidates(db, actor, clients[0].id)[0]['amount']
    receipt, image = import_income(db, actor, amount, at='2026-12-15')
    result = query(db, actor, receipt, image)
    assert {o['id'] for o in result['options']} == {str(before.id),str(same_day.id)}
    assert receipts.paid_notices(db, actor, include_amount=True)['amount_matches'] == {f'{receipt.id}/{image}/2': 2}


@pytest.mark.parametrize('ambiguous', [False, True], ids=['similar', 'duplicate'])
def test_confirm_amount_only_requires_valid_selection_and_does_not_double_book(context, ambiguous):
    _, db, clients, _, actor = context
    payer = '对账客户9'
    if ambiguous:
        clients[1].client_name = clients[0].client_name
        payer = clients[0].client_name
    order = project(db, clients[0], fixed=True)
    independent(db, actor, order)
    amount = incoming.candidates(db, actor, clients[0].id)[0]['amount']
    receipt, image = import_income(db, actor, amount, payer)
    result = query(db, actor, receipt, image)
    assert result['amount_only'] is True
    if not ambiguous:
        assert clients[0].client_name in {hit['name'] for hit in result['similar']}
    option, = result['options']
    assert option['client'] == str(clients[0].id)
    notice_key = f'{receipt.id}/{image}/2'
    assert receipts.paid_notices(db, actor, include_amount=True)['amount_matches'][notice_key] == 1

    def submit(**overrides):
        return receipts.review_payment(receipt.id, image, 2, confirm(option, **overrides), db, actor)

    for invalid in ({'confirm_amount_only': False}, {'amount_client_id': None}, {'signature': '0' * 64},
                    {'amount_client_id': str(clients[1].id)}, {'stage': 'deposit'}):
        with pytest.raises(HTTPException) as refused:
            submit(**invalid)
        assert refused.value.status_code in (409, 422)
        db.rollback()
        assert not incoming.index(db)
    saved = submit()
    assert saved['target']['key'] == option['key'] and saved['stage'] == 'full'
    assert saved['amount_only'] and saved['match_name'] == clients[0].client_name
    assert saved['payer'] == payer and saved['reviewer_id'] == str(actor.id)
    assert notice_key not in receipts.paid_notices(db, actor, include_amount=True)['amount_matches']
    with pytest.raises(HTTPException) as stale:
        submit()
    assert stale.value.status_code == 409
    db.rollback()
    assert len(incoming.parts(incoming.index(db)[str(order.id)])) == 1


def test_selected_unit_paid_after_lookup_cannot_be_booked_again(context):
    _, db, clients, _, actor = context
    order = project(db, clients[0], fixed=True)
    independent(db, actor, order)
    amount = incoming.candidates(db, actor, clients[0].id)[0]['amount']
    receipt, image = import_income(db, actor, amount)
    option, = query(db, actor, receipt, image)['options']
    paid(db, actor, order, [], option='full')
    assert f'{receipt.id}/{image}/2' not in receipts.paid_notices(db, actor, include_amount=True)['amount_matches']
    with pytest.raises(HTTPException) as stale:
        receipts.review_payment(receipt.id, image, 2, confirm(option), db, actor)
    assert stale.value.status_code in (409, 422)
    db.rollback()
    assert not incoming.index(db)


def test_exact_payer_never_receives_other_clients_same_amount_options(context):
    _, db, clients, _, actor = context
    other = project(db, clients[1], 'OTHER', fixed=True)
    own = project(db, clients[0], 'OWN', fixed=False)
    independent(db, actor, own, other)
    amount = incoming.candidates(db, actor, clients[1].id)[0]['amount']
    receipt, image = import_income(db, actor, amount, clients[0].client_name)
    result = query(db, actor, receipt, image)
    assert not result.get('amount_only')
    assert {option['id'] for option in result['options']} == {str(own.id)}
    assert not receipts.paid_notices(db, actor, include_amount=True)['amount_matches']


def test_repeated_screenshot_retains_manual_payment_and_batch_restore_requires_confirmation(context):
    import translation_payment_confirmation as confirmation
    _, db, clients, _, actor = context
    order = project(db, clients[0], fixed=True)
    independent(db, actor, order)
    original = confirmation.read(db,order.id)
    amount = incoming.candidates(db, actor, clients[0].id)[0]['amount']
    first, image = import_income(db, actor, amount)
    option, = query(db, actor, first, image)['options']
    receipts.review_payment(first.id, image, 2, confirm(option), db, actor)
    assert confirmation.read(db,order.id)['is_paid']
    table = first.results[str(image)]
    copy_image = uuid4()
    receipt = receipts.Receipt(account='gz_gf',content='second',created_by=actor.id,results={str(copy_image):table})
    db.add(receipt)
    db.flush()
    audit = {}
    counts = incoming.process(db, actor, receipt, copy_image, table, audit=audit)
    db.commit()
    assert counts['booked']==0 and len(audit['duplicate_payments'])==1
    assert len(incoming.parts(incoming.index(db)[str(order.id)]))==1
    row, = receipt.results[incoming.KEY]
    assert row['amount_only'] and row['reviewer_id']==str(actor.id)
    data = receipts.BatchExclude(extracted_at=row['extracted_at'],lines=[
        dict(line=row['line'],version=row['reviewed_at'],fingerprint=row['fingerprint'])])
    receipts.exclude_batch('gz_gf',receipt.id,copy_image,data,db,actor)
    assert confirmation.read(db,order.id)==original
    deleted, = receipt.results[incoming.KEY]
    assert deleted['history'][-1]['amount_only'] and deleted['history'][-1]['target']['key']==option['key']
    restored = receipts.review_payment(receipt.id,copy_image,2,
        receipts.Review(action='restore',version=deleted['reviewed_at']),db,actor)
    assert not restored['matched_client'] and not restored.get('amount_only') and not restored.get('match_name')
    assert not restored['target'] and confirmation.read(db,order.id)==original
    new_options = receipts.review_payment(receipt.id,copy_image,2,
        receipts.Review(action='options',version=restored['reviewed_at']),db,actor)
    assert new_options['amount_only'] and new_options['options'][0]['key']==option['key']


def test_receivable_hints_respect_currency_time_and_real_balance():
    from incoming_receivable_hints import suggestions
    row = dict(at='2026-12-17T10:00:00+08:00',amount='1990',currency='CNY')
    unit = dict(key='one',date='2026-12-15',period='2026-12',client='a',clientName='测试客户',
                module='translation',label='项目',amount='1800',remaining='1790',received='10',
                _pricing={'bases':[('折前总价','2000')]})
    units = [unit,dict(unit,key='usd',currency='USD'),dict(unit,key='paid',remaining='0'),
             dict(unit,key='later',date='2026-12-17',created='2026-12-19T00:00:00+08:00')]
    cache = {}
    hit, = suggestions(row,units,{},cache)
    assert hit['key']=='one' and hit['exact'] and '折前总价－实收金额' in hit['basis']
    hit, = suggestions(dict(row,amount='1790'),units,{},cache)
    assert hit['exact'] and '待收金额' in hit['basis']
    hit, = suggestions(dict(row,amount='1789.95'),units,{},cache)
    assert not hit['exact'] and hit['gap']=='0.05'
