from decimal import Decimal
from uuid import uuid4
import main  # 注册完整 ORM 模型；不启动服务或连接业务库。
import pytest
from pydantic import ValidationError
from additional_service_fees import ServiceFees,ServiceFee,lines,apply_translation

def test_fee_quantity_follows_customer_then_company_and_keeps_zero():
    fees=ServiceFees(sorting=ServiceFee(amount='2.345',unit='pages'),layout=ServiceFee(amount='10',unit='documents',currency='USD'))
    result=lines(fees,matrix={'customer':{'pages':0},'company':{'pages':100,'documents':3}})
    assert [row['total'] for row in result]==['0.00','30.00']
    assert [row['quantity_source'] for row in result]==['customer','company']
    assert result[1]['currency']=='USD'

def test_missing_quantity_is_pending_and_invalid_units_are_rejected():
    assert lines({'sorting':{'amount':'2','unit':'pages','currency':'CNY'}})[0]['total'] is None
    with pytest.raises(ValidationError):ServiceFee(amount='-1')
    with pytest.raises(ValidationError):ServiceFee(unit='words')
    with pytest.raises(ValidationError):ServiceFee(amount=1,quantity=3)


def test_manual_quantity_is_independent_preserves_zero_and_can_restore_auto():
    matrix={'customer':{'pages':3,'documents':2}}
    fees=ServiceFees(sorting=ServiceFee(amount=2,quantity_mode='manual',quantity_override=5),
                     layout=ServiceFee(amount=3,unit='documents'))
    result=lines(fees,matrix=matrix)
    assert [(row['quantity'],row['total']) for row in result]==[('5','10.00'),('2','6.00')]
    assert result[0]['quantity_source']=='manual' and matrix['customer']['pages']==3
    fees.sorting.quantity_override=Decimal(0)
    assert lines(fees,matrix=matrix)[0]['total']=='0.00'
    fees.sorting.quantity_override=None
    assert lines(fees,matrix=matrix)[0]['total'] is None
    fees.sorting.quantity_mode='auto'
    assert lines(fees,matrix=matrix)[0]['total']=='6.00'
    for invalid in ['-1','1.00001','NaN','Infinity']:
        with pytest.raises(ValidationError):ServiceFee(quantity_mode='manual',quantity_override=invalid)

def test_translation_adds_fees_by_currency_and_respects_final_adjustment():
    node=dict(pricing_mode='metric',currency='CNY',word_count_matrix={'company':{'pages':3}},
              additional_fees={'sorting':{'amount':'2','unit':'pages','currency':'CNY','tax_basis':'excl_tax'}},
              totals_excl_tax={'CNY':'100'},adjusted_totals_excl_tax={'CNY':'100'},calculated_totals_excl_tax={'CNY':'100'},
              totals={'CNY':'100'},adjusted_totals={'CNY':'100'},total_adjustment={},incomplete=False)
    apply_translation(node)
    assert node['totals_excl_tax']=={'CNY':'106.00'}
    assert node['calculated_totals_excl_tax']=={'CNY':'106.00'}
    node={**node,'additional_fees':{'sorting':{'amount':'2','unit':'pages','currency':'CNY','tax_basis':'excl_tax'}},'total_adjustment':{'currency':'CNY','excl_tax':'90'}}
    before=node['totals_excl_tax'].copy();apply_translation(node)
    assert node['totals_excl_tax']==before

def test_generic_calculators_include_fee_and_do_not_turn_missing_quantity_into_zero():
    from business_finance import totals
    from interpretation_customer_finance import calculate
    payload=dict(rates=[dict(amount='10',quantity=2,unit='页',currency='CNY',direction='英语→中文',tax_prices={'unit_price_excl_tax':'10'})],
                 additional_fees={'sorting':{'amount':'2','unit':'pages','currency':'CNY','tax_basis':'excl_tax'}},
                 workload_counts={'pages':'3'},settlement={'pricing_mode':'time','tax_basis':'excl_tax'},adjusted_totals=[],fixed_totals=[])
    assert totals(payload)['totals_excl_tax']=={'CNY':'26.00'}
    assert calculate(payload)['totals_excl_tax']=={'CNY':'26.00'}
    payload['workload_counts']={};payload['rates'][0]['unit']='小时'
    assert totals(payload)['totals_excl_tax']=={}


@pytest.mark.parametrize('fixed',[False,True])
@pytest.mark.parametrize('manual',[False,True])
def test_oral_statement_service_lines_equal_finance_total(fixed,manual):
    from interpretation_customer_finance import calculate
    from interpretation_statements import project_rows
    from interpretation_models import InterpretationProject
    owner=InterpretationProject(id=uuid4(),order_no='IP-261205-001',project_name='service fees')
    payload=dict(rates=[dict(direction='中英',unit='天',amount='10',quantity=2,currency='CNY',tax_prices={'unit_price_excl_tax':'10'})],
        settlement={'pricing_mode':'fixed' if fixed else 'time','tax_basis':'excl_tax'},
        fixed_totals=[dict(currency='CNY',amount='20',tax_prices={'total_excl_tax':'20'})],
        additional_fees={'sorting':{'amount':'2','unit':'pages','currency':'CNY','tax_basis':'excl_tax'}},workload_counts={'pages':3})
    if manual:payload['additional_fees']['sorting'].update(quantity_mode='manual',quantity_override='5')
    rows=project_rows(owner,payload,'excl_tax')
    assert any(row['language_pair']=='整理单价' and row['subtotal']==('10.00' if manual else '6.00') for row in rows)
    assert sum(Decimal(row['subtotal']) for row in rows if row.get('counted_in_total',True))==Decimal(calculate(payload)['totals_excl_tax']['CNY'])


from tests.test_finance_settlement_ledger import setup,context,environment,project,query

def test_translation_table_fee_save_preserves_base_price_and_can_clear(setup):
    import translation_customer_finance as finance
    from word_count_models import WordCountMetric
    _,db,_,_,actor,first,_=setup
    db.add(WordCountMetric(id=uuid4(),project_id=first.id,dimension='customer',metric_type='pages',count_value=3));db.commit()
    original=finance.read(db,first.id)
    before=original['item']['totals_excl_tax'].copy()
    saved=finance.save_table_cell(db,actor,first.id,finance.TablePatch(version=original['version'],order_id=first.id,
        additional_fees={'sorting':{'amount':'2','unit':'pages','currency':'CNY','tax_basis':'excl_tax','quantity_mode':'manual','quantity_override':'5'}}))
    assert saved['item']['totals_excl_tax']['CNY']==format(Decimal(before['CNY'])+10,'.2f')
    assert saved['item']['additional_fee_lines'][0]['quantity']=='5'
    assert finance.read(db,first.id)['item']['additional_fees']['sorting']['quantity_override']=='5'
    from customer_statements import build_statement
    statement=build_statement(db,first.id,first.id,'2026-10','project',group_directions=False)
    assert any(row['language_pair']=='整理单价' and row['subtotal']=='10.00' for row in statement['rows'])
    cleared=finance.save_table_cell(db,actor,first.id,finance.TablePatch(version=saved['version'],order_id=first.id,additional_fees={}))
    assert cleared['item']['totals_excl_tax']==before

def test_fee_discount_preview_respects_rounding_and_manual_final():
    node=dict(additional_fees={'layout':dict(amount='0.01',quantity_mode='manual',quantity_override=1)},
              totals_excl_tax={'CNY':'35.00'},calculated_totals_excl_tax={'CNY':'80.01'},
              total_adjustment={'currency':'CNY','excl_discount':50,'excl_tax':'35.00'},
              discounted_totals={'excl_tax':'40.01'},incomplete=False)
    apply_translation(node)
    assert node['discounted_totals']=={'excl_tax':'40.02'}
    assert node['totals_excl_tax']=={'CNY':'35.00'}
    node['additional_fees']['sorting']=dict(amount='1.00',quantity_mode='manual',quantity_override=None)
    apply_translation(node)
    assert 'excl_tax' not in node['discounted_totals']


def test_translation_fee_rollup_and_missing_basis():
    fees=ServiceFees.model_validate(dict(
        sorting=dict(amount=10,quantity_mode='manual',quantity_override=2,discount=50),
        layout=dict(amount=5,quantity_mode='manual',quantity_override=2),
        courier=dict(amount=12,tax_prices=dict(unit_price_incl_tax=14)),
        custom=[dict(name='装订',unit='本',amount=5,quantity_override=2,excl=8),
                dict(name='加急',unit='小时',currency='USD',amount=20,discount=80)],
        groups={'services:CNY':dict(discount=90),'total:CNY':dict(discount=50)}))
    assert fees.courier.unit=='次' and fees.courier.quantity_override==1
    node=dict(additional_fees=fees.model_dump(mode='json'),totals_excl_tax={'CNY':'100.00'})
    apply_translation(node)
    assert node['totals_excl_tax']=={'CNY':'119.00','USD':'16.00'}
    assert node['totals_incl_tax']=={}
    assert node['additional_fee_lines'][3]['adjusted_fees']['excl_tax']=='8.00'
    with pytest.raises(ValidationError):
        ServiceFees(custom=[dict(name=' ',unit='本',amount=2)])
