"""仅使用内存 SQLite：LLM API 接口登记、月度用量（按月替换导入）、充值余额与权限。"""
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from test_chat_participant_access import environment  # noqa: F401
import ai_api_usage as service
import technical_development


@pytest.fixture
def setup(environment, monkeypatch):
    db, users = environment
    it_user, admin, outsider = users
    monkeypatch.setattr(technical_development, 'can_enter', lambda db, user: user.id == it_user.id)
    import annotation_chat_service
    monkeypatch.setattr(annotation_chat_service, 'is_admin', lambda db, user: user.id == admin.id)
    import chat_metadata_cache
    monkeypatch.setattr(chat_metadata_cache, 'cached_has_table', lambda db, name: True)
    return db, users


def endpoint(**extra):
    base = dict(provider='OpenRouter', name='OpenRouter 翻译主 Key', channel='官方', account='tech@example.com',
                key_hint='translate-main / …a1b2', billing_mode='预充值', currency='USD', projects='翻译引擎、标注预处理')
    base.update(extra)
    return service.EndpointWrite(**base)


def usage(month, project, model, cost, i=None, o=None, r=None, **extra):
    return service.UsageWrite(month=month, project=project, model=model, cost=Decimal(str(cost)), input_tokens=i, output_tokens=o, requests=r, **extra)


def test_endpoint_usage_replace_and_balance(setup):
    db, (it_user, admin, outsider) = setup
    e = service.create_endpoint(db, it_user, endpoint())
    assert e['balance'] == [] and e['last_month'] is None
    service.create_topup(db, it_user, e['id'], service.TopupWrite(topup_date='2026-10-01', amount=Decimal('100')))
    service.create_topup(db, it_user, e['id'], service.TopupWrite(topup_date='2026-10-05', kind='赠金', amount=Decimal('10'), expires_on='2026-12-31'))
    first = service.save_usage_batch(db, it_user, e['id'], service.UsageBatch(items=[
        usage('2026-11', '翻译引擎', 'anthropic/claude-sonnet', 12.5, 1_000_000, 200_000, 3000, source='CSV'),
        usage('2026-11', '标注预处理', 'google/gemini-pro', 3.25, 800_000, 50_000, 900, source='CSV'),
    ]))
    assert first['created'] == 2 and first['deleted'] == 0
    # 同月重新导入会替换，不会重复累计
    again = service.save_usage_batch(db, it_user, e['id'], service.UsageBatch(items=[usage('2026-11', '翻译引擎', 'anthropic/claude-sonnet', 20)]))
    assert again['deleted'] == 2
    service.save_usage_batch(db, it_user, e['id'], service.UsageBatch(replace_months=False, items=[usage('2026-12', '翻译引擎', '', 5)]))
    listed = service.list_endpoints(db, admin)['items'][0]
    assert listed['total_cost'] == [{'currency': 'USD', 'amount': 25.0}]
    assert listed['balance'] == [{'currency': 'USD', 'amount': 85.0}] and listed['last_month'] == '2026-12'
    rows = service.list_usage(db, it_user, '2026-11', '2026-12')['items']
    assert [r['cost'] for r in rows] == [20.0, 5.0]
    service.update_usage(db, it_user, rows[1]['id'], usage('2026-12', '标注预处理', 'x', 6))
    service.delete_usage(db, it_user, rows[0]['id'])
    assert len(service.list_usage(db, it_user, '2026-01', '2026-12', e['id'])['items']) == 1
    topups = service.list_topups(db, it_user, e['id'])['items']
    service.delete_topup(db, it_user, topups[0]['id'])
    with pytest.raises(HTTPException) as denied:
        service.list_endpoints(db, outsider)
    assert denied.value.status_code == 403
    service.delete_endpoint(db, it_user, e['id'], 1)
    assert service.list_endpoints(db, it_user)['items'] == []


def test_validation_and_postpaid(setup):
    db, (it_user, *_) = setup
    with pytest.raises(ValidationError):
        endpoint(key_hint='sk-or-v1-0123456789abcdef0123456789abcdef')
    with pytest.raises(ValidationError):
        usage('2026-13', 'x', '', 1)
    e = service.create_endpoint(db, it_user, endpoint(provider='Google Vertex AI', name='Vertex 项目 xinshi-ai', billing_mode='后付费', account='xinshi-ai-prod'))
    assert e['balance'] is None
    updated = service.update_endpoint(db, it_user, e['id'], service.EndpointUpdate(**endpoint(name='Vertex 生产', billing_mode='后付费').model_dump(), revision=1))
    assert updated['name'] == 'Vertex 生产' and updated['revision'] == 2
    with pytest.raises(HTTPException) as stale:
        service.update_endpoint(db, it_user, e['id'], service.EndpointUpdate(**endpoint().model_dump(), revision=1))
    assert stale.value.status_code == 409
