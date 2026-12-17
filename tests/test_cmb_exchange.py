"""招行进账外币候选汇率，只使用公司汇率测试夹具中的内存 SQLite。"""
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event

import currency_settings as settings
from cmb_exchange import convert, exchange_rates
from tests.test_currency_settings import db


def _save(db, monkeypatch, stamp, **rates):
    actor = SimpleNamespace(id=uuid4(), full_name='汇率测试', username='finance')
    monkeypatch.setattr(settings, 'now', lambda: datetime.fromisoformat(stamp + '+08:00'))
    settings.save(db, actor, settings.RateWrite(revision=settings.snapshot(db)['revision'],
                                                rates=rates, reason='核对外币候选'))


def test_trade_day_history_utc8_revision_and_batch_read(db, monkeypatch):
    _save(db, monkeypatch, '2026-12-07T09:00:00', USD='7.013', EUR='7.90')
    _save(db, monkeypatch, '2026-12-07T19:00:00', USD='7.015')
    _save(db, monkeypatch, '2026-12-10T09:00:00', EUR='7.99')
    statements = []

    def count(conn, cursor, statement, parameters, context, many):
        if statement.strip().upper().startswith('SELECT'):
            statements.append(statement)

    event.listen(db.get_bind(), 'before_cursor_execute', count)
    try:
        day = exchange_rates(db, '2026-12-06T16:01:00Z')
        assert day == {'USD': {'day': '2026-12-07', 'rate': '7.015'},
                       'EUR': {'day': '2026-12-07', 'rate': '7.90'}}
        assert exchange_rates(db, date(2026, 12, 9)) == day
        assert exchange_rates(db, '2026-12-06T15:59:59Z')['USD'] == {'rate': '6.7050', 'day': '2026-12-04'}
        assert exchange_rates(db, '2026-12-10')['EUR'] == {'rate': '7.99', 'day': '2026-12-10'}
        # 首次登记以前的交易沿用当前汇率，但明确显示参考日期。
        assert exchange_rates(db, '2026-11-17') == exchange_rates(db, '2026-12-10')
        assert sum('FROM currency_rate_audit' in stmt for stmt in statements) == 1
        assert len(statements) <= 2
    finally:
        event.remove(db.get_bind(), 'before_cursor_execute', count)
    _save(db, monkeypatch, '2026-12-11T11:00:00', USD='7.02')
    assert exchange_rates(db, '2026-12-11')['USD'] == {'rate': '7.02', 'day': '2026-12-11'}
    assert exchange_rates(db, '2026-12-10')['USD'] == day['USD']


def test_missing_invalid_or_unrelated_rate_is_not_a_candidate(db, monkeypatch):
    import cmb_exchange
    monkeypatch.setattr(cmb_exchange, 'snapshot', lambda _: dict(revision=0, ready=False, rates={
        'USD': dict(reference_date='2026-12-11', rate='NaN'),
        'JPY': dict(reference_date='2026-12-11', rate='0.0416')}))
    assert exchange_rates(db, '2026-12-12') == {}
    with pytest.raises(ValueError):
        exchange_rates(db, '2026-12-32')


def test_convert_preserves_precision_and_rounds_only_final_cents():
    assert convert(1, '6.7050') == '6.71'
    assert convert('1.00', {'rate': '7.215', 'day': '2026-12-10'}) == '7.22'
    assert convert(Decimal('10000.00'), Decimal('7.12345678')) == '71234.57'
    for invalid in (None, '', 'NaN', 'Infinity', '0', '-1', '0.123456789'):
        with pytest.raises(ValueError):
            convert('10.00', invalid)
    for invalid in (None, '', 'NaN', 'Infinity'):
        with pytest.raises(ValueError):
            convert(invalid, '7')
