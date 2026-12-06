from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine,select,func
from sqlalchemy.orm import Session
from currency_settings import CurrencyRateSettings,CurrencyRateAudit,DEFAULT_RATES,RateWrite,save,snapshot,converted_amounts
from tools.apply_currency_rates_migration import apply_migration

@pytest.fixture
def db():
    import main  # 仅注册项目完整模型，不启动服务或访问业务库。
    engine=create_engine('sqlite://')
    with engine.begin() as connection:apply_migration(connection);apply_migration(connection)
    with Session(engine) as session:yield session
    engine.dispose()

def test_seed_units_sources_and_repeatable_migration(db):
    data=snapshot(db)
    assert data['revision']==1 and len(data['rates'])==14
    assert data['rates']['JPY']['rate']=='0.0416'
    assert abs(Decimal(data['rates']['KRW']['rate'])-1/Decimal('197.49'))<Decimal('0.00000001')
    assert data['rates']['BRL']['rate']=='1.1752' and data['rates']['IDR']['rate']=='0.000362'
    assert db.query(CurrencyRateAudit).count()==1

def test_atomic_save_audit_noop_conflict_and_other_currencies(db):
    actor=SimpleNamespace(id=uuid4(),full_name='财务人员',username='finance')
    data=save(db,actor,RateWrite(revision=1,rates={'USD':'7.1','TWD':'0.21'},reason='调整统计参考汇率'))
    assert data['revision']==2 and data['rates']['TWD']['rate']=='0.21'
    event=db.query(CurrencyRateAudit).filter_by(revision=2).one()
    assert event.actor_id==actor.id and event.actor_name=='财务人员'
    assert event.changes[0]['before']['rate']=='6.7050' and event.changes[0]['after']['rate']=='7.1'
    assert data['updated_at'].utcoffset().total_seconds()==28800
    assert save(db,actor,RateWrite(revision=2,rates={'USD':'7.100'},reason='没有变化'))['revision']==2
    with pytest.raises(HTTPException) as error:save(db,actor,RateWrite(revision=1,rates={'USD':'8'},reason='旧版本'))
    assert error.value.status_code==409 and db.query(CurrencyRateAudit).count()==2

@pytest.mark.parametrize('code,value',[('CNY','2'),('USD','NaN'),('USD','Infinity'),('USD','-1'),('USD','0'),('USD','0.123456789'),('usd','1')])
def test_invalid_rates_do_not_write(db,code,value):
    with pytest.raises(HTTPException):save(db,SimpleNamespace(id=uuid4(),full_name='A',username='a'),RateWrite(revision=1,rates={code:value},reason='测试'))
    assert snapshot(db)['revision']==1 and db.query(CurrencyRateAudit).count()==1

def test_converted_totals_deduplicate_mixed_currency_orders_and_exclude_partial_average():
    rates={'CNY':{'rate':'1'},'USD':{'rate':'7'}}
    orders=[{'amounts_excl_tax':{'USD':'10','CNY':'30'},'amount_complete_excl_tax':True},
            {'amounts_excl_tax':{'USD':'20'},'amount_complete_excl_tax':False},
            {'amounts_excl_tax':{'CNY':'0'},'amount_complete_excl_tax':True}]
    result=converted_amounts(orders,'excl_tax',rates)
    assert Decimal(result['total_amount'])==240
    assert Decimal(result['average_amount'])==50 and result['complete_order_count']==2
    orders.append({'amounts_excl_tax':{'ZZZ':'1'},'amount_complete_excl_tax':True})
    result=converted_amounts(orders,'excl_tax',rates)
    assert result['total_amount'] is None and result['missing_currencies']==['ZZZ']
    assert converted_amounts([],'incl_tax',rates)['total_amount'] is None


def test_currency_audit_supports_page_sizes(db):
    from currency_settings import history
    from chat_time import now
    for revision in range(2,27):db.add(CurrencyRateAudit(revision=revision,changes=[],reason='分页验证',actor_name='测试人员',created_at=now()))
    db.commit()
    result=history(page=2,limit=10,db=db)
    assert result['total']==26 and [row['revision'] for row in result['items']]==list(range(16,6,-1))
    assert len(history(page=1,limit=50,db=db)['items'])==26
