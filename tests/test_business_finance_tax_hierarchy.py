from copy import deepcopy
from uuid import uuid4
from decimal import Decimal
import json
import pytest
from fastapi import HTTPException
import business_finance as finance
import business_finance_source as sources
import interpretation_customer_finance
import interpretation_statement_workspace as workspace
from annotation_models import AnnotationProject
from tests.test_business_finance_workspace import seed
from tests.test_chat_participant_access import environment


def test_independent_tax_totals_and_zero():
    payload={'rates':[{'currency':'CNY','amount':None,'quantity':'3','tax_prices':{'unit_price_excl_tax':'10.005','unit_price_incl_tax':'12','total_incl_tax':'0'}}]}
    assert finance.totals(payload)['totals_excl_tax']=={'CNY':'30.02'}
    assert finance.totals(payload)['totals_incl_tax']=={'CNY':'0.00'}
    assert finance.totals(payload)['totals']=={}
    payload['rates'].append({'currency':'CNY','quantity':1,'tax_prices':{'unit_price_incl_tax':5}})
    assert finance.totals(payload)['totals_excl_tax']=={}
    assert finance.totals(payload)['totals_incl_tax']=={'CNY':'5.00'}


@pytest.mark.parametrize('missing',[False,True])
def test_parent_and_child_service_fees_roll_up_once_and_preserve_pending(environment,missing):
    db,users=environment;client,parent,_=seed(db)
    child=AnnotationProject(id=uuid4(),order_no='AP-SERVICE-CHILD',project_name='fee child',client_id=client.id,parent_project_id=parent.id,child_sequence_no=1,project_types=['text'])
    db.add(child);db.commit()
    for entity,price in [(child,10),(parent,999)]:
        payload=finance.record(db,'annotation',entity.id).payload
        payload['rates']=[{'direction':'base','currency':'CNY','unit':'条','amount':str(price),'quantity':2,'tax_prices':{'unit_price_excl_tax':None if missing and entity==child else str(price)}}]
        payload['additional_fees']={'sorting':{'amount':'2','unit':'pages','currency':'CNY','tax_basis':'excl_tax'}}
        payload['workload_counts']={'pages':3}
        payload['settlement']['tax_basis']='excl_tax'
        finance.append(db,'annotation',entity,payload,users[0])
    db.commit()
    value=finance.context(db,'annotation',parent)
    assert value['totals_excl_tax']==({} if missing else {'CNY':'32.00'})
    assert value['children'][0]['totals_excl_tax']==({} if missing else {'CNY':'26.00'})
    token=sources.MODULE.set('annotation')
    try:
        rows=sources.lines(parent,finance.record(db,'annotation',parent.id).payload,'excl_tax')
        assert len([row for row in rows if row['language_pair']=='整理单价'])==2
        if not missing:assert sum(Decimal(row['subtotal']) for row in rows if row.get('counted_in_total',True))==Decimal('32')
    finally:sources.MODULE.reset(token)


@pytest.mark.parametrize('module',['annotation','recruitment'])
@pytest.mark.parametrize('manual',[False,True])
def test_service_fee_currency_is_included_in_context_and_statement(environment,module,manual):
    db,users=environment;_,annotation,recruitment=seed(db)
    owner=annotation if module=='annotation' else recruitment
    payload=finance.record(db,module,owner.id).payload
    payload['rates']=[];payload['additional_fees']={'layout':{'amount':'4','unit':'documents','currency':'USD','tax_basis':'excl_tax'}}
    payload['workload_counts']={'documents':2};payload['settlement']['tax_basis']='excl_tax'
    if manual:payload['additional_fees']['layout'].update(quantity_mode='manual',quantity_override='5')
    finance.append(db,module,owner,payload,users[0]);db.commit()
    value=finance.context(db,module,owner)
    assert value['amount_currencies']==['USD']
    expected='20.00' if manual else '8.00'
    assert value['billing_totals']=={'USD':expected}
    assert value['payload']['workload_counts']['documents']==2
    if manual:assert value['payload']['additional_fees']['layout']['quantity_override']=='5'
    token=sources.MODULE.set(module)
    try:
        rows=sources.lines(owner,payload,'excl_tax')
        assert len(rows)==1 and rows[0]['language_pair']=='排版单价' and rows[0]['subtotal']==expected
    finally:sources.MODULE.reset(token)


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_typed_prices_roundtrip_without_conversion(environment,monkeypatch,module):
    db,users=environment;monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    _,annotation,recruitment=seed(db);project=annotation if module=='annotation' else recruitment
    data=finance.Write(revision=0,salary_pricing=False,rates=[{'quantity':2,'tax_prices':{'unit_price_excl_tax':10,'unit_price_incl_tax':13,'total_excl_tax':19,'total_incl_tax':0}}],settlement={'tax_basis':'incl_tax'})
    saved=finance.put(module,project.id,data,db,users[0])
    assert saved['billing_totals']=={'CNY':'0.00'}
    assert saved['totals_excl_tax']=={'CNY':'19.00'}
    payload=deepcopy(saved['payload']);payload.pop('invoice',None);payload['rates'][0]['tax_prices']['total_excl_tax']=None;payload['rates'][0]['tax_prices']['unit_price_excl_tax']=None
    saved=finance.put(module,project.id,finance.Write.model_validate(payload),db,users[0])
    assert saved['totals_excl_tax']=={}
    assert saved['totals_incl_tax']=={'CNY':'0.00'}


def test_recursive_rollup_snapshot_no_duplicate_and_stale_guard(environment,monkeypatch):
    db,users=environment;actor=users[0];monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    monkeypatch.setattr('interpretation_customer_finance.user_has_permission',lambda *_:True)
    client,parent,_=seed(db)
    children=[AnnotationProject(id=uuid4(),order_no=f'AP-261101-90{i+2}',project_name=f'child {i}',client_id=client.id,parent_project_id=parent.id,child_sequence_no=i+1,project_types=['text']) for i in range(2)]
    db.add_all(children);db.commit()
    for entity,amount in [(parent,999),(children[0],10),(children[1],20)]:
        payload=finance.record(db,'annotation',entity.id).payload
        payload['rates']=[{'direction':'text','currency':'CNY','unit':'条','amount':str(amount),'quantity':2,'tax_prices':{'unit_price_excl_tax':str(amount),'unit_price_incl_tax':str(Decimal(amount)*Decimal('1.1'))}}]
        payload['explanation']='INTERNAL SECRET';payload['settlement'].update(payment_method='monthly',tax_basis='incl_tax',invoice_required=True,billing_month='2026-11',customer_explanation='customer note')
        finance.append(db,'annotation',entity,payload,actor)
    db.commit()
    parent_view=finance.context(db,'annotation',parent)
    assert parent_view['price_aggregate'] and parent_view['billing_totals']=={'CNY':'66.00'}
    assert parent_view['totals_excl_tax']=={'CNY':'60.00'}
    assert len(parent_view['children'])==2
    assert finance.context(db,'annotation',children[0])['billing_root_id']==str(parent.id)
    assert finance.invoice_scope(db,'annotation',children[0].id)['totals']=={'CNY':'66.00'}
    token=sources.MODULE.set('annotation')
    try:
        statement=workspace.preview(children[0].id,'monthly',['2026-11'],None,db,actor)['statement']
        assert statement['totals']=={'CNY':'66.00'}
        assert statement['tax_included']
        from customer_statements import tax_label
        assert tax_label(statement)=='含税'
        assert len([row for row in statement['rows'] if row.get('counted_in_total',True)])==2
        assert any(row.get('ordinary_parent_reference') for row in statement['rows'])
        assert 'INTERNAL SECRET' not in json.dumps(statement)
        assert all(row['root_id']==str(parent.id) for row in statement['rows'])
    finally:sources.MODULE.reset(token)
    child_payload=finance.record(db,'annotation',children[0].id).payload
    child_payload['rates'][0]['tax_prices']['unit_price_incl_tax']='30'
    finance.append(db,'annotation',children[0],child_payload,actor);db.commit()
    payload=deepcopy(parent_view['payload']);payload.pop('invoice',None);payload['aggregate_version']=parent_view['aggregate_version']
    with pytest.raises(HTTPException) as err:finance.put('annotation',parent.id,finance.Write.model_validate(payload),db,actor)
    assert err.value.status_code==409
    assert finance.context(db,'annotation',parent)['billing_totals']=={'CNY':'104.00'}


def test_restore_annotation_parent_amount(environment,monkeypatch):
    db,users=environment
    actor=users[0]
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client,parent,_=seed(db)
    child=AnnotationProject(id=uuid4(),order_no='AP-261101-990',project_name='child',client_id=client.id,
                            parent_project_id=parent.id,child_sequence_no=1,project_types=['text'])
    db.add(child)
    db.commit()
    original=finance.record(db,'annotation',parent.id).payload
    original['settlement_adjustments']=[dict(currency='CNY',excl_amount='230',excl_discount=90)]
    finance.append(db,'annotation',parent,original,actor)
    db.commit()
    data=deepcopy(finance.record(db,'annotation',child.id).payload)
    data.pop('invoice',None)
    data['reset_parent_revision']=finance.record(db,'annotation',parent.id).revision
    data['rates']=[dict(direction='text',currency='CNY',unit='条',amount='100',quantity='1')]
    finance.save_finance('annotation',child.id,finance.Write.model_validate(data),db,actor)
    db.commit()
    adjustment=finance.record(db,'annotation',parent.id).payload['settlement_adjustments'][0]
    assert adjustment.get('excl_amount') is None and adjustment['excl_discount']==90


def test_settlement_partial_update_preserves_prices_notes_and_revision(environment,monkeypatch):
    db,users=environment;monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    _,parent,_=seed(db)
    before=finance.record(db,'annotation',parent.id).payload
    saved=finance.save_settlement('annotation',parent.id,finance.SettlementWrite(revision=0,payment_method='monthly'),db,users[0])
    assert saved['payload']['rates']==before['rates']
    assert saved['payload']['explanation']==before['explanation']
    assert saved['settlement_mode']=='monthly'
    with pytest.raises(HTTPException) as err:finance.save_settlement('annotation',parent.id,finance.SettlementWrite(revision=0,payment_method='special'),db,users[0])
    assert err.value.status_code==409


def test_missing_child_manual_total_and_independent_billing(environment,monkeypatch):
    db,users=environment;actor=users[0]
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    monkeypatch.setattr('interpretation_customer_finance.user_has_permission',lambda *_:True)
    client,parent,_=seed(db)
    child=AnnotationProject(id=uuid4(),order_no='AP-261101-999',project_name='child missing price',parent_project_id=parent.id,child_sequence_no=1,client_id=client.id,project_types=['text'])
    db.add(child);db.commit()
    payload=finance.record(db,'annotation',child.id).payload
    payload['rates']=[{'direction':'missing','currency':'CNY','unit':'条','quantity':2,'tax_prices':{'unit_price_incl_tax':None}}]
    finance.append(db,'annotation',child,payload,actor)
    payload=finance.record(db,'annotation',parent.id).payload
    payload['settlement'].update(payment_method='individual',tax_basis='incl_tax',billing_month='2026-11')
    payload['settlement_adjustments']=[{'currency':'CNY','incl_amount':0}]
    finance.append(db,'annotation',parent,payload,actor);db.commit()
    assert finance.context(db,'annotation',parent)['billing_totals']=={'CNY':'0.00'}
    token=sources.MODULE.set('annotation')
    try:
        statement=workspace.preview(parent.id,None,['2026-11'],None,db,actor)['statement']
        assert statement['totals']=={'CNY':'0.00'}
        assert not statement['pending']
    finally:sources.MODULE.reset(token)
    payload=finance.record(db,'annotation',parent.id).payload
    payload['aggregate_children']=False
    finance.append(db,'annotation',parent,payload,actor);db.commit()
    child_view=finance.context(db,'annotation',child)
    assert not child_view['billed_by_parent']
    assert child_view['billing_root_id']==str(child.id)


def test_nested_missing_currency_is_never_partially_summed(environment):
    db,users=environment;client,parent,_=seed(db)
    middle=AnnotationProject(id=uuid4(),order_no='AP-261101-111',project_name='middle',parent_project_id=parent.id,child_sequence_no=1,client_id=client.id,project_types=['text'])
    sibling=AnnotationProject(id=uuid4(),order_no='AP-261101-112',project_name='sibling',parent_project_id=parent.id,child_sequence_no=2,client_id=client.id,project_types=['text'])
    db.add_all([middle,sibling]);db.flush()
    leaf=AnnotationProject(id=uuid4(),order_no='AP-261101-113',project_name='leaf',parent_project_id=middle.id,child_sequence_no=1,client_id=client.id,project_types=['text'])
    db.add(leaf);db.commit()
    for project,amount in [(leaf,None),(sibling,10)]:
        payload=finance.record(db,'annotation',project.id).payload
        payload['rates']=[{'direction':'text','currency':'EUR','unit':'条','quantity':2,'amount':None,'tax_prices':{'unit_price_incl_tax':amount}}]
        finance.append(db,'annotation',project,payload,users[0])
    db.commit()
    value=finance.context(db,'annotation',parent)
    assert value['amount_currencies']==['EUR']
    assert value['totals_incl_tax']=={}
    middle_view=next(row for row in value['children'] if row['id']==str(middle.id))
    assert middle_view['amount_currencies']==['EUR']
    payload=finance.record(db,'annotation',leaf.id).payload
    payload['rates'][0]['tax_prices']['unit_price_incl_tax']=5
    finance.append(db,'annotation',leaf,payload,users[0]);db.commit()
    value=finance.context(db,'annotation',parent)
    assert value['totals_incl_tax']=={'EUR':'30.00'}


def test_total_adjustment_without_rate_lines_is_printed(environment,monkeypatch):
    db,users=environment;_,project,_=seed(db)
    monkeypatch.setattr('interpretation_customer_finance.user_has_permission',lambda *_:True)
    payload=finance.record(db,'annotation',project.id).payload
    payload['rates']=[];payload['settlement'].update(tax_basis='incl_tax',billing_month='2026-11')
    payload['settlement_adjustments']=[{'currency':'CNY','incl_amount':0}]
    finance.append(db,'annotation',project,payload,users[0]);db.commit()
    token=sources.MODULE.set('annotation')
    try:assert workspace.preview(project.id,'individual',['2026-11'],None,db,users[0])['statement']['totals']=={'CNY':'0.00'}
    finally:sources.MODULE.reset(token)


def test_invoice_group_with_missing_tax_price_does_not_show_partial_total(environment):
    db,users=environment;client,first,_=seed(db)
    second=AnnotationProject(id=uuid4(),order_no='AP-261101-555',project_name='missing invoice tax',client_id=client.id,project_types=['text'])
    db.add(second);db.commit()
    for project,tax in [(first,{'unit_price_incl_tax':100}),(second,{'unit_price_excl_tax':90})]:
        payload=finance.record(db,'annotation',project.id).payload
        payload['rates']=[{'direction':'text','currency':'CNY','unit':'条','quantity':1,'tax_prices':tax}]
        payload['settlement'].update(payment_method='monthly',billing_month='2026-11',invoice_required=True)
        finance.append(db,'annotation',project,payload,users[0])
    db.commit()
    scope=finance.invoice_scope(db,'annotation',first.id)
    assert scope['totals']=={}
    assert scope['pending_currencies']==['CNY']
    payload=finance.record(db,'annotation',second.id).payload
    payload['rates'][0]['tax_prices']['unit_price_incl_tax']=0
    finance.append(db,'annotation',second,payload,users[0]);db.commit()
    scope=finance.invoice_scope(db,'annotation',first.id)
    assert scope['totals']=={'CNY':'100.00'}
    assert scope['pending_currencies']==[]
