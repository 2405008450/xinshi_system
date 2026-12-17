"""已登记付款与银行流水的只读投影。只用内存 SQLite 和模拟数据。"""
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest

import finance_payment_screenshots as receipts
import incoming_payments as incoming
import icbc_payment_reviews as reviews
import translation_customer_finance as finance
import translation_payment_service as payments
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent, paid


def link(source, target, stage='full', detail='full', amount='500.00'):
    return dict(account='zzf_icbc', at='2026-12-15T09:45:00+08:00', amount=amount,
                payer='流水对方', reason='已系统自动匹配但存疑', resolution='系统自动核对',
                counterparty='不返回原账号', image=str(uuid4()), line=1, target=target,
                registered_link=dict(payment_id=f'{source}:{detail}', stage=stage,
                                     stage_label={'full': '全款', 'mid': '第1次进度款'}[stage],
                                     method='赵震锋工行', amount=amount, currency='CNY',
                                     start_date='2026-12-14', end_date='2026-12-16',
                                     signature='不返回内部签名'))


@pytest.mark.parametrize('currency,gap', [('USD', '3.00'), ('EUR', '0.00')])
def test_manual_cmb_conversion_preserves_original_registration(currency, gap, monkeypatch):
    uid = str(uuid4())
    row = link(f'translation:project:{uid}', dict(module='translation', roots=[uid]), amount='100.00')
    row.update(account='zzf_cmb', currency='CNY', amount='733.00' if gap=='3.00' else '730.00',
               reason='', resolution='人工核对')
    conversion = dict(day='2026-12-15', rate='7.3000', converted='730.00', gap=gap)
    row['registered_link'].update(method='赵震锋招行', currency=currency, conversion=dict(conversion, private='不展示'))
    monkeypatch.setattr(incoming, 'records', lambda _: [row])
    registration = dict(confirmation=dict(full_payment_currency=currency, full_payment_amount='100.00'),payments=[])
    before = deepcopy(registration)
    result = reviews.with_project_reviews(SimpleNamespace(info={}), uid, registration)
    review, = result['confirmation'].pop('incoming_reviews')
    assert (review['amount'], review['currency']) == ('100.00', currency)
    assert (review['transaction_amount'], review['transaction_currency']) == (row['amount'], 'CNY')
    assert review['conversion'] == conversion
    assert registration == result == before


@pytest.mark.parametrize('full', [True, False])
def test_translation_read_only_link_does_not_affect_price_or_payment_version(context, full):
    _, db, clients, _, actor = context
    order = project(db, clients[0], fixed=True)
    independent(db, actor, order)
    if full:
        paid(db, actor, order, [], option='full')
    else:
        paid(db, actor, order, [dict(stage_type='deposit', actual_amount=25),
                               dict(stage_type='mid', actual_amount=87)])
    before = payments.read(db, order)
    target = dict(module='translation', roots=[str(order.id)], period='2026-11')
    stage, detail, amount = ('full','full','500.00') if full else ('mid',before['payments'][1]['id'],'87.00')
    row = link(f'translation:project:{order.id}', target, stage, detail, amount)
    receipt = receipts.Receipt(account='zzf_icbc', content='test', created_by=actor.id,
                               results={incoming.KEY: [row]})
    db.add(receipt)
    db.commit()
    assert not incoming.index(db)
    after = payments.read(db, order)
    review, = after['confirmation'].pop('incoming_reviews')
    assert after == before
    assert review['reason'] == row['reason'] and review['stage'] == stage
    assert review['stage_label'] == row['registered_link']['stage_label']
    assert 'counterparty' not in review and 'signature' not in review
    assert finance.read(db, order.id)['item']['payment_confirmation']['incoming_reviews'] == [review]
    checked = dict(row, reason='', resolution='人工核对', reviewer='审核人',
                   reviewed_at='2026-12-17T10:00:00+08:00', match_note='已核对登记')
    receipt.results = {incoming.KEY: [checked]}
    db.commit()
    review, = payments.read(db, order)['confirmation']['incoming_reviews']
    assert not review['reason'] and review['reviewer']=='审核人'
    assert review['match_note'] == '已核对登记'
    receipt.results = {incoming.KEY: [dict(checked, target=None, history=[checked])]}
    db.commit()
    assert payments.read(db, order) == before


@pytest.mark.parametrize('module', ['interpretation', 'annotation', 'recruitment'])
def test_business_registration_keeps_only_own_links_and_preserves_settlement(module, monkeypatch):
    import interpretation_board_payments as boards

    db = SimpleNamespace(info={})
    uid, other = str(uuid4()), str(uuid4())
    target = dict(module=module, roots=[uid, other], board='bill-1')
    rows = [link(f'{module}:project:{uid}', target),
            link(f'{module}:board:bill-2', dict(target, board='bill-2'))]
    monkeypatch.setattr(incoming, 'records', lambda _: rows)
    original = dict(confirmation={'payment_option':'full', 'full_payment_amount':'500.00',
                                  'proofs':'原客户截图', 'receipt_proofs':'原收款截图'}, payments=[])
    payload = dict(payment_registration=deepcopy(original), settlement={'payments':[{'amount':'500.00'}]})
    before = deepcopy(payload)
    assert incoming.project_payment(db, other, payload) is payload
    result = incoming.project_payment(db, uid, payload)
    assert result['settlement']==before['settlement']
    assert 'incoming_matched' not in result['payment_registration']['confirmation']
    review, = result['payment_registration']['confirmation'].pop('incoming_reviews')
    assert review['payment_id']==rows[0]['registered_link']['payment_id']
    assert result == before == payload
    monkeypatch.setattr(boards.workspace, 'rendered', lambda _: {'statement':{'totals':{}}})
    for i in (1,2):
        board = dict(group=f'{module}:2026-12', id=f'bill-{i}', payment_registration=deepcopy(original))
        state = boards.result(db, {'revision': 1}, board)['registration']
        on_board, = state['confirmation'].pop('incoming_reviews')
        assert on_board['payment_id']==rows[i-1]['registered_link']['payment_id']
        assert board['payment_registration']==state==original


def test_special_periods_and_cached_index_are_isolated(monkeypatch):
    import customer_statement_workspace as workspace

    db = SimpleNamespace(info={})
    client = uuid4()
    target = dict(module='translation',special=True,client=str(client),period='2026-12 第1期')
    row = link(f'translation:special:{client}:2026-12:1', target)
    class Rows(list):
        scans = 0
        def __iter__(self):
            self.scans += 1
            return super().__iter__()
    rows = Rows([row, dict(row, excluded=True), dict(row, target=None)])
    monkeypatch.setattr(incoming, 'records', lambda _: rows)
    payment = dict(confirmation={'is_paid': True}, payments=[])
    stored = SimpleNamespace(payload={'special_payments':{'2026-12:1':payment}, 'boards':[]})
    monkeypatch.setattr(workspace, 'workspace', lambda *_: stored)
    assert reviews.with_project_reviews(db, client, None) is None
    for _ in range(100):
        assert reviews.with_project_reviews(db, uuid4(), payment) is payment
    assert rows.scans == 1
    for n in [None,1,2]:
        result = workspace.read_special_payment(client, '2026-12', n, db, None)
        assert len(result['confirmation'].get('incoming_reviews', [])) == int(n==1)
    assert payment['confirmation']=={'is_paid':True}
    rows = Rows([])
    assert reviews.with_special_reviews(db, client, '2026-12:1', payment) is payment
