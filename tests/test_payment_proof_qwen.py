from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4
import json

import httpx
import pytest
from fastapi import HTTPException

import payment_proof_qwen as proof


def test_single_json_fence():
    raw = json.dumps(proof.DOCUMENT)
    fenced = f"```json\n{raw}\n```"
    assert proof.parse_document(fenced) == proof.DOCUMENT
    for invalid in ("prefix" + fenced, fenced + fenced, "```json\n{}\n```"):
        with pytest.raises(ValueError):
            proof.parse_document(invalid)


def test_receiver_correction_new_and_saved():
    doc = deepcopy(proof.DOCUMENT)
    row = doc['transactions'][0]
    row['payer'] = dict(row['payer'],account_name='赵震锋',amount='300.00',currency='CNY')
    corrected = proof.correct_receiver(doc)
    assert corrected == proof.parse_document(json.dumps(doc)) == proof.correct_receiver(corrected)
    assert row['payer']['account_name']=='赵震锋'
    first = corrected['transactions'][0]
    assert first['payer']['account_name'] is None and first['payer']['amount']=='300.00'
    assert first['payee']['account_name']=='赵震锋'
    row['payee'] = dict(row['payee'],account_name='其他人')
    doc['transactions'].append(dict(row,payer=dict(row['payer'],account_name='赵震锋公司')))
    first,second = proof.correct_receiver(doc)['transactions']
    assert first['payer']['account_name']=='其他人' and 'transactions[0].payer.account_name' in first['review_fields']
    assert second == doc['transactions'][1]


@pytest.mark.parametrize('symbol',['¥','￥'])
def test_rmb_symbol_in_amount_or_currency(symbol):
    doc = deepcopy(proof.DOCUMENT)
    row = doc['transactions'][0]
    row['payer'] = dict(row['payer'],amount='-'+symbol+' 200.00')
    row['payee'] = dict(row['payee'],amount='200.00',currency=symbol)
    row.update(transaction_amount=symbol+'200.00',review_fields=[
        'transactions[0].currency','transactions[0].payer.currency','transactions[0].transaction_date'])
    result = proof.parse_document(json.dumps(doc))['transactions'][0]
    assert result['transaction_amount']=='200.00' and result['payer']['amount']=='-200.00'
    assert result['currency']==result['payer']['currency']==result['payee']['currency']=='CNY'
    assert result['review_fields']==['transactions[0].transaction_date']


def test_explicit_yen_and_amount_without_symbol():
    doc = deepcopy(proof.DOCUMENT)
    row = doc['transactions'][0]
    row.update(transaction_amount='¥200',currency='JPY')
    result = proof.parse_document(json.dumps(doc))['transactions'][0]
    assert result['transaction_amount']=='200' and result['currency']=='JPY'
    row.update(transaction_amount='200.00',currency=None)
    assert proof.parse_document(json.dumps(doc))['transactions'][0]['currency'] is None


def test_message_clock_without_date_and_independent_device_clock():
    doc = deepcopy(proof.DOCUMENT)
    doc['screen_time'] = '14:19'
    doc['transactions'][0]['transaction_time'] = '14:15'
    parsed = proof.parse_document(json.dumps(doc))
    assert parsed['screen_time'] == '14:19'
    row = parsed['transactions'][0]
    assert row['transaction_time'] == '14:15' and not row['transaction_date'] and not row['timestamp']
    doc.pop('screen_time')
    assert proof.parse_document(json.dumps(doc))['screen_time'] is None


def test_image_request_and_two_transactions(monkeypatch):
    monkeypatch.setenv('QWEN_BASE_URL', 'http://xinshi-qwen:8080/v1/')
    monkeypatch.setenv('QWEN_API_KEY', 'test-only')
    doc = deepcopy(proof.DOCUMENT)
    first = doc['transactions'][0]
    first['payer'] = {**first['payer'], 'account_name': '**A [UNK]', 'account_number': '001'}
    first.update(transaction_amount='+1,000.00', currency='$', transaction_date='12/03',
                 review_fields=['transactions[0].transaction_time'])
    doc['transactions'].append({**deepcopy(proof.TRANSACTION), 'transaction_amount': '-3.50'})

    def post(client, url, json, headers):
        assert url == 'http://xinshi-qwen:8080/v1/chat/completions'
        assert headers['Authorization'] == 'Bearer test-only'
        assert json['model'] == 'qwen/qwen4-35b-a3b'
        assert json['reasoning_effort'] == 'none'
        system = json['messages'][0]['content']
        assert '翻拍' in system and '手机屏幕左上角' in system
        assert '只有状态栏时间时不得把它填作交易时间' in system
        reminder = json['messages'][1]['content'][-1]['text']
        assert all(term in reminder for term in ('输出前再检查', '状态栏', 'screen_time', 'transaction_time'))
        assert json['messages'][1]['content'][0]['image_url']['url'] == 'data:image/png;base64,YWJj'
        return httpx.Response(200, request=httpx.Request('POST', url),
                              json={'choices': [{'message': {'content': result}}]})
    result = json.dumps(doc)
    monkeypatch.setattr(httpx.Client, 'post', post)
    rows = proof.read_image(b'abc', 'image/png')['transactions']
    assert rows[0]['review_fields'] == ['transactions[0].transaction_time', 'transactions[0].payer.account_name']
    assert rows[0]['payer']['account_number'] == '001'
    assert [r['transaction_amount'] for r in rows] == ['+1,000.00', '-3.50']
    assert rows[1]['payer']['account_name'] is None


@pytest.mark.parametrize('change', [
    {'extra': 'bad'}, {'transaction_amount': 13}, {'transaction_amount': 'CNY 13'},
    {'payer': {}}, {'review_fields': ['transactions[1].remarks']}, {'transaction_time': ''},
])
def test_invalid_model_results(change):
    doc = deepcopy(proof.DOCUMENT)
    doc['transactions'][0].update(change)
    with pytest.raises(ValueError):
        proof.parse_document(json.dumps(doc))


def test_empty_and_missing_config(monkeypatch):
    assert proof.parse_document('{"transactions":[],"document_type":null,"bank_name":null}')['transactions'] == []
    monkeypatch.delenv('QWEN_API_KEY', raising=False)
    with pytest.raises(HTTPException) as exc:
        proof.read_image(b'x', 'image/png')
    assert exc.value.status_code == 503


def test_no_access_no_model(monkeypatch):
    from routers import editor_screenshots as route
    monkeypatch.setattr(route.service, 'permitted_ids', lambda *args: set())
    with pytest.raises(HTTPException) as exc:
        route.payment_vision(uuid4(), SimpleNamespace(headers={}), None, SimpleNamespace(id=uuid4()))
    assert exc.value.status_code == 403


def mock_vision(monkeypatch, replies):
    monkeypatch.setenv('QWEN_BASE_URL', 'http://xinshi-qwen:8080/v1')
    monkeypatch.setenv('QWEN_API_KEY', 'test-only')
    def post(client, url, **kwargs):
        reply = replies.pop(0)
        return httpx.Response(reply if isinstance(reply, int) else 200,
                              request=httpx.Request('POST', url), json={'choices': [reply]})
    monkeypatch.setattr(httpx.Client, 'post', post)


def test_retry_format_and_truncation(monkeypatch):
    doc = deepcopy(proof.DOCUMENT)
    doc['transactions'][0]['transaction_amount'] = '180.00'
    mock_vision(monkeypatch, [{'message': {'content': 'broken'}},
                              {'finish_reason':'length','message':{'content':'{}'}},
                              {'message':{'content':json.dumps(doc)}}])
    attempts = []
    assert proof.read_image(b'x','image/png',attempts=attempts) == doc
    assert len(attempts) == 3 and all(a['at'].endswith('+08:00') for a in attempts)
    assert 'JSON' in attempts[0]['error'] and '截断' in attempts[1]['error']
    assert 'error' not in attempts[2] and 'broken' not in str(attempts)


def test_keep_valid_fields_without_guessing_amount(monkeypatch):
    from incoming_proof_match import proof_rows
    doc = deepcopy(proof.DOCUMENT)
    row = doc['transactions'][0]
    row['payer'] = dict(row['payer'], account_name='测试', amount='CNY 13')
    row.update(transaction_amount='13',currency='CNY',extra='ignore')
    del row['remarks']
    mock_vision(monkeypatch,[{'message':{'content':json.dumps(doc)}}])
    attempts = []
    result = proof.read_image(b'x','image/png',attempts=attempts)
    saved = result['transactions'][0]
    assert saved['payer']['account_name']=='测试' and saved['payer']['amount'] is None
    assert 'extra' not in saved and saved['remarks'] is None
    assert 'transactions[0].remarks' in saved['review_fields']
    assert 'transactions[0].payer.amount' in attempts[0]['issues']
    (_,candidate), = proof_rows(result)
    assert candidate['review_required'] and '交易金额' in candidate['review_labels']
    assert float(candidate['amount']) == 13


@pytest.mark.parametrize('replies,status', [([{'message':{'content':'{}'}}]*3,502),([429],429)])
def test_retry_limit_and_rate_limit(monkeypatch,replies,status):
    attempts = []
    count = len(replies)
    mock_vision(monkeypatch,replies)
    with pytest.raises(HTTPException) as exc:
        proof.read_image(b'x','image/png',attempts=attempts)
    assert exc.value.status_code == status and len(attempts)==count
