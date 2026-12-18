"""定金后全额到账的只读状态、筛选及实收去重。仅使用隔离内存库。"""
import json
from uuid import uuid4

import pytest

import translation_customer_finance as finance
import translation_revenue as revenue
from finance_audit_presentation import filter_units, payment_counts
from invoice_settlement_units import standard_ledger
from payment_deposit_refund import FILTER, LABEL
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_incoming_currency import payment, record
from tests.test_translation_payment_filters import independent, paid


def incoming_full(target, amount='500.00', prior='100.00'):
    return payment(dict(target, possible_deposit_refund=True, prior_received=prior,
                        deposit_amount='100.00'), amount, currency='CNY')


def test_translation_full_with_prior_registered_deposit_is_still_full(context):
    http, db, clients, _, actor = context
    http.app.include_router(finance.router)
    http.app.include_router(revenue.router)
    client = clients[0]
    first, normal, unpaid = [project(db,client,key,fixed=True) for key in ('D','F','U')]
    independent(db,actor,first,normal,unpaid)
    paid(db,actor,first,[dict(stage_type='deposit',actual_amount=100)])
    paid(db,actor,normal,[],option='full')
    target = dict(module='translation', roots=[str(first.id)], period='2026-11')
    record(db,actor,[incoming_full(target)])
    for filters, expected in [
        ({'payment_status':FILTER},[first]),
        ({'payment_statuses':[FILTER,'unpaid']},[first,unpaid]),
        ({'payment_status':'full'},[first,normal]),
        ({'payment_status':'paid'},[first,normal]),
        ({},[first,normal,unpaid]),
    ]:
        result=http.get('/translation-customer-finance/page',params=dict(filters,include_payment_status=True))
        assert result.status_code==200,result.text
        items={row['id']:row for row in result.json()['items']}
        assert set(items)=={str(o.id) for o in expected}
        assert result.json()['total']==len(expected)
        assert {uid for uid,row in items.items() if row.get('possible_deposit_refund')}=={str(first.id)}
        assert items[str(first.id)]['payment_status']=='full'
        assert items[str(first.id)]['payment_actual_total']=='600.00'
    assert finance.read(db,first.id)['item']['payment_confirmation']['possible_deposit_refund']
    from models import TranslationProject
    from translation_payment_filters import payment_status_condition
    for status,expected in [(FILTER,[first]),('full',[first,normal]),('deposit',[])]:
        matches=db.query(TranslationProject).filter(payment_status_condition(db,status)).all()
        assert set(matches)==set(expected)
    result=http.get('/translation-revenue',params=dict(anchor='2026-11-15',client_id=str(client.id),
                    project_type='translation',payment_status=FILTER))
    assert result.status_code==200,result.text
    assert result.json()['overall']['amount']=='500.00'
    units=standard_ledger(db,actor,'translation',client_id=client.id)
    assert payment_counts(units)[FILTER]['unit_count']==1
    for value in (FILTER,LABEL):
        unit,=filter_units(units,json.dumps({'paymentStatus':value}))
        assert unit['ledger_received_totals']=={'CNY':'600.00'}
    assert len(filter_units(units,json.dumps({'paymentStatus':'已付全款'})))==2
    result=http.get('/translation-customer-finance/page',params=dict(ledger_view=True,ledger_audit=True,
                    audit_customer_groups=True,include_payment_status=True,
                    audit_filters=json.dumps({'paymentStatus':[FILTER,'unpaid']})))
    assert result.status_code==200,result.text
    assert {uid for row in result.json()['items'] for uid in row['ledger_root_ids']}=={str(first.id),str(unpaid.id)}


def test_audit_payment_header_combines_categories_and_rejects_invalid_lists():
    from fastapi import HTTPException
    units=[dict(id=i,payment_status=state) for i,state in enumerate(('unpaid','deposit','mid','full','full'))]
    units[4].update(possible_deposit_refund=True,ledger_payment_difference={'CNY':'10'})
    for statuses,expected in [(['paid'],[1,2,3,4]),(['partial'],[1,2]),(['full'],[3,4]),(['full_mismatch'],[4]),
                              ([FILTER,'unpaid'],[0,4]),(['deposit','mid',FILTER],[1,2,4]),([],[0,1,2,3,4])]:
        assert [r['id'] for r in filter_units(units,json.dumps({'paymentStatus':statuses}))]==expected
    with pytest.raises(HTTPException) as exc:
        filter_units(units,json.dumps({'paymentStatus':[{}]}))
    assert exc.value.status_code==422


def test_merged_bank_deposit_and_progress_in_prior_are_counted_only_once(context):
    from translation_document_requirements import save
    _,db,clients,_,actor=context
    orders=[project(db,clients[0],key,fixed=True) for key in ('A','B')]
    for order in orders:
        save(db,order,payment_method='monthly',actor_id=actor.id)
    db.commit()
    target=dict(module='translation',roots=[str(o.id) for o in orders],period='2026-11')
    record(db,actor,[payment(target,'100','deposit',12,'CNY'),payment(target,'20','mid',13,'CNY'),
                     incoming_full(target,'1000.00','120.00')])
    unit,=standard_ledger(db,actor,'translation',client_id=clients[0].id)
    assert unit['possible_deposit_refund']
    assert unit['ledger_received_totals']=={'CNY':'1120.00'}


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_non_translation_finance_and_revenue_preserve_full_and_refund(context,monkeypatch,module):
    from interpretation_models import InterpretationProject
    from annotation_models import AnnotationProject
    from recruitment_models import RecruitmentProject
    from interpretation_finance_schemas import InterpretationSettlement
    import interpretation_customer_finance as oral
    import business_finance as business

    http,db,clients,_,actor=context
    http.app.include_router(revenue.router)
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    model,prefix={'interpretation':(InterpretationProject,'IP'),'annotation':(AnnotationProject,'AP'),
                  'recruitment':(RecruitmentProject,'HP')}[module]
    row=model(id=uuid4(),order_no=f'{prefix}-261101-901',project_name='模拟服务',client_id=clients[0].id)
    if module=='annotation':
        row.project_types=['text']
    db.add(row)
    db.flush()
    is_oral=module=='interpretation'
    payload=oral.FinanceWrite(revision=0).model_dump(mode='json') if is_oral else business.record(db,module,row.id).payload
    payload['settlement']=InterpretationSettlement().model_dump(mode='json')
    payload['rates']=[dict(direction='服务',amount='500',quantity=1,unit='天' if is_oral else '个',currency='CNY',
                          tax_prices=dict(unit_price_excl_tax=500,unit_price_incl_tax=530))]
    payload['settlement'].update(tax_basis='excl_tax',payment_method='individual',billing_month='2026-11')
    if is_oral:
        db.add(oral.InterpretationCustomerFinance(project_id=row.id,revision=1,payload=payload))
    else:
        payload['salary_pricing']=False
        business.append(db,module,row,payload,actor)
    db.commit()
    target=dict(module=module,roots=[str(row.id)],period='2026-11')
    record(db,actor,[payment(target,'100','deposit',12,'CNY'),incoming_full(target)])
    for status in (FILTER,'full','paid'):
        params=dict(db=db,user=actor,skip=0,limit=10,only_mine=False,payment_status=status)
        if is_oral:
            result=oral.page(**params,field_filters=json.dumps({'payment_status':{'op':'in','value':[status]}}))
        else:
            result=business.page(module,**params)
        item,=result['items']
        assert item['possible_deposit_refund']
        assert item['payload']['payment_registration']['confirmation']['possible_deposit_refund']
        assert item['received_totals']=={'CNY':'600.00'}
    unit,=standard_ledger(db,actor,module,client_id=row.client_id)
    assert unit['possible_deposit_refund']
    assert unit['ledger_received_totals']=={'CNY':'600.00'}
    res=http.get('/translation-revenue',params=dict(anchor='2026-11-15',client_id=str(row.client_id),
                 project_type=module,payment_status=FILTER))
    assert res.status_code==200,res.text
    assert res.json()['overall']['amount']=='500.00'


def test_board_full_and_deposit_are_counted_once(environment,monkeypatch):
    from tests.test_interpretation_settlement_settings import seed
    from tests.test_interpretation_board_payments import generate
    import interpretation_board_payments as boards
    import interpretation_customer_finance as oral

    db,actor,_,_,projects=seed(environment,monkeypatch)
    order=projects[0]
    _,board=generate(db,actor,order)
    target=dict(module='interpretation',roots=[str(order.id)],board=board['id'],period='2026-11')
    record(db,actor,[payment(target,'100','deposit',12,'CNY'),incoming_full(target)])
    state=boards.read(order.id,board['id'],'sub_client',db,actor)
    assert state['possible_deposit_refund']
    assert state['registration']['confirmation']['possible_deposit_refund']
    units,_=boards.ledger_units(db,[oral.context(db,'project',order.id)])
    assert units[0]['possible_deposit_refund']
    assert units[0]['received_totals']=={'CNY':'600.00'}


def test_split_translation_statements_do_not_duplicate_refundable_receipts(context,monkeypatch):
    import finance_settlement_ledger as ledger
    from finance_audit_presentation import attach
    from customer_statement_workspace import StatementWorkspace
    from incoming_payments import confirmation
    _,db,clients,_,_=context
    root=str(uuid4())
    owner=clients[0].id
    boards=[dict(id=key,name=key) for key in ('A','B')]
    tasks={key:dict(board_id=key,rows=[dict(root_id=root)]) for key in ('A','B')}
    db.add(StatementWorkspace(client_id=owner,payload=dict(boards=boards,tasks=tasks)))
    db.flush()
    monkeypatch.setattr('statement_document_status.normalize',lambda payload:None)
    monkeypatch.setattr('customer_statement_workspace.display_data',lambda *args,**kwargs:
        dict(rows=[],months=['2026-11'],totals={'CNY':'500.00'},pending=[],client_name='演示客户'))
    monkeypatch.setattr('invoice_settlement_units.present',lambda *args,**kwargs:None)
    entry=incoming_full(dict(module='translation',roots=[root],board='A',period='2026-11'))
    from payment_deposit_refund import refund_fields
    state=confirmation(entry)
    node=dict(id=root,client_id=str(owner),order_no='TP-261202-001',project_name='拆单测试',
              payment_status='full',payment_received_totals={'CNY':'600.00'},
              payment_confirmation=state,**refund_fields(state))
    units,summary=ledger.build(db,[node],[node])
    hit,other=attach(units,[node])
    assert summary['received_totals']=={'CNY':'600.00'}
    assert hit['possible_deposit_refund'] and hit['audit_projects'][0]['possible_deposit_refund']
    assert not other.get('possible_deposit_refund') and not other['audit_projects'][0].get('possible_deposit_refund')
    assert filter_units(units,json.dumps({'paymentStatus':FILTER}))==[hit]


def test_special_receipt_is_attached_to_the_matching_board_only(context,monkeypatch):
    import invoice_special_units as special
    _,db,clients,_,actor=context
    order=project(db,clients[0],fixed=True)
    target=dict(module='translation',roots=[str(order.id)],client=str(clients[0].id),
                special=True,board='A',period='2026-11')
    record(db,actor,[incoming_full(target)])
    docs=[dict(client_id=target['client'],board_id=key,name=key,totals={'CNY':'500.00'},
               project_ids=target['roots'],statement=dict(month='2026-11',rows=[]),
               invoice_required=True) for key in ('A','B')]
    monkeypatch.setattr(special,'documents',lambda *a,**kw:docs)
    standard=[dict(audit_projects=[dict(id=str(order.id),possible_deposit_refund=True)])]
    hit,other=special.units(db,actor,'translation',standard=standard)
    assert hit['ledger_received_totals']=={'CNY':'600.00'}
    assert hit['ledger_payment_difference']=={'CNY':'100.00'}
    assert hit['possible_deposit_refund'] and hit['audit_projects'][0]['possible_deposit_refund']
    assert not other.get('possible_deposit_refund') and not other['audit_projects'][0].get('possible_deposit_refund')
