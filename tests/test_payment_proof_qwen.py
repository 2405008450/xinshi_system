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
