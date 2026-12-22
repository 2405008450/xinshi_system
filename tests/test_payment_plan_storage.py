"""四类项目付款计划存储回归。测试全程使用内存 SQLite。"""
from copy import deepcopy

import pytest
from fastapi import HTTPException

import business_finance as business
import interpretation_customer_finance as oral
import interpretation_board_payments as boards
import translation_customer_finance as finance
import translation_payment_confirmation as confirmation
import translation_payment_service as payments
from tests.test_business_finance_workspace import seed as business_seed
from tests.test_chat_participant_access import environment
from tests.test_customer_statement_workspace import setup, change, imported
from tests.test_customer_statements import context, project
from tests.test_incoming_currency import payment, record
from tests.test_interpretation_board_payments import generate, seed as board_seed
from tests.test_interpretation_payment_registration import seed as oral_seed
from tests.test_statement_special_documents import generate as special
from tests.test_translation_payment_filters import independent
from tests.test_translation_direction_children import case


def once(total):
    return dict(mode='once',currency='CNY',total=str(total),items=[dict(stage='full',amount=str(total),timing={'date':'2026-12-22'})])


def split():
    return dict(mode='installments',currency='CNY',total='100.00',items=[
        dict(stage='deposit',amount='20.00',timing={'date':'2026-12-20'}),
        dict(stage='mid',amount='20.00',timing={'date':'2026-12-21','time':'12:30:00'}),
        dict(stage='mid',amount='30.00',timing={'start':'2026-12-22','end':'2026-12-25'}),
        dict(stage='final',amount='30.00',timing='pending')])


def test_translation_unpaid_plan_clear_actual_and_explicit_clear(context):
    _, db, clients, _, actor = context
    row = project(db, clients[0], fixed=True)
    independent(db, actor, row)

    def update(revision, **fields):
        data = confirmation.PaymentConfirmationWrite(revision=revision, **fields)
        result = confirmation.save(db,row.id,data,actor.id)
        db.commit()
        return result

    with pytest.raises(HTTPException,match='结算单元应收'):
        update(0,payment_plan=once('499.99'))
    initial=update(0,payment_plan=once('500'))
    assert not initial['is_paid'] and initial['payment_plan']==once('500.00')
    assert not payments.read(db,row)['payments']
    full=update(1,is_paid=True,payment_option='full',full_payment_amount='500',full_payment_total_key='excl:CNY')
    assert full['payment_plan']==initial['payment_plan']
    unpaid=update(2,is_paid=False,clear_details=True)
    assert unpaid['payment_plan']==initial['payment_plan'] and not unpaid['is_paid']
    with pytest.raises(HTTPException,match='已被修改'):
        update(2,payment_plan=None)
    cleared=update(3,payment_plan=None)
    assert not cleared['payment_plan']
    event=confirmation.history(db,row.id)['items'][0]
    assert event['before']['payment_plan']==once('500.00')
    assert event['after']['action']=='清除付款计划'


def test_translation_linked_plan_is_independent(context):
    _, db, clients, _, actor = context
    row=project(db,clients[0],fixed=True)
    independent(db,actor,row)
    target=dict(module='translation',roots=[str(row.id)],period='2026-11')
    record(db,actor,[payment(target,'500.00',currency='CNY')])
    initial=payments.read(db,row)
    assert initial['confirmation']['incoming_matched']
    result=payments.save(db,row,[],initial['version'],actor.id,
                         confirmation.PaymentConfirmationWrite(payment_plan=once('500')))
    assert result['confirmation']['payment_plan']==once('500.00')
    assert result['confirmation']['incoming_matched']
    raw=confirmation.record_value(db.get(confirmation.TranslationPaymentConfirmation,row.id))
    assert not raw['is_paid'] and raw['payment_plan']==once('500.00') and not raw['receipt_proofs']


def test_new_translation_saves_plan_with_initial_price(case):
    from schemas import TranslationProjectCreate
    db,actor,crud=case
    row=crud.create_translation_project(db,TranslationProjectCreate(
        project_name='计划验证.docx',created_by=actor.id,
        customer_charge_items=[dict(item_name='翻译费',pricing_mode='fixed',total_excl_tax=100)],
        payment_draft=[],payment_confirmation=dict(payment_plan=split(),is_paid=False),
    ),order_no='TP-261111-992')
    saved=payments.read(db,row)
    assert saved['confirmation']['payment_plan']==split()
    assert not saved['confirmation']['is_paid'] and not saved['payments']


def test_translation_monthly_plan_must_cover_all_projects(context):
    from translation_document_requirements import save as documents
    _,db,clients,_,actor=context
    first,second=[project(db,clients[0],n,fixed=True) for n in ('A','B')]
    for row in [first,second]:
        documents(db,row,payment_method='monthly',actor_id=actor.id)
    db.commit()
    prior=finance.read(db,second.id)['item']['payment_confirmation']
    with pytest.raises(HTTPException,match='结算单元应收'):
        confirmation.save(db,first.id,confirmation.PaymentConfirmationWrite(payment_plan=once(500)),actor.id)
    result=confirmation.save(db,first.id,confirmation.PaymentConfirmationWrite(payment_plan=once(1000)),actor.id)
    assert result['payment_plan']==once('1000.00')
    db.commit()
    other=finance.read(db,second.id)
    shared=other['item']['payment_confirmation']
    assert shared['payment_plan']==once('1000.00') and not shared['is_paid']
    assert other['payment']['confirmation']['payment_plan']==shared['payment_plan']
    assert shared['payment_plan_version']!=prior['payment_plan_version']
    with pytest.raises(HTTPException,match='结算范围已变化'):
        confirmation.save(db,second.id,confirmation.PaymentConfirmationWrite(
            payment_plan=None,payment_plan_version=prior['payment_plan_version']),actor.id)
    changed=dict(mode='installments',currency='CNY',total='1000.00',items=[
        dict(stage='deposit',amount='300.00',timing='pending'),dict(stage='final',amount='700.00',timing='pending')])
    confirmation.save(db,second.id,confirmation.PaymentConfirmationWrite(
        payment_plan=changed,payment_plan_version=shared['payment_plan_version']),actor.id)
    db.commit()
    assert finance.read(db,first.id)['item']['payment_confirmation']['payment_plan']==changed
    assert finance.read(db,second.id)['item']['payment_confirmation']['payment_plan']==changed
    assert db.query(confirmation.TranslationPaymentConfirmation).count()==1
    confirmation.save(db,second.id,confirmation.PaymentConfirmationWrite(payment_plan=None),actor.id)
    db.commit()
    assert not finance.read(db,first.id)['item']['payment_confirmation']['payment_plan']


def test_translation_statement_actual_overrides_original_charge(setup):
    _,db,_,_,actor,first,_=setup
    state=imported(setup,['2026-10'])
    board=state['documents'][0]
    change(setup,state,'edit_row',dict(board_id=board['id'],row_id=board['statement']['rows'][0]['_row_id'],
                                       fields={'subtotal':'216.73'}))
    item=finance.read(db,first.id)['item']
    assert item['payment_plan_statement_totals']=={'CNY':'216.73'}
    with pytest.raises(HTTPException,match='结算单元应收'):
        confirmation.save(db,first.id,confirmation.PaymentConfirmationWrite(payment_plan=once('123.40')),actor.id)
    result=confirmation.save(db,first.id,confirmation.PaymentConfirmationWrite(payment_plan=once('216.73')),actor.id)
    assert result['payment_plan']==once('216.73')


def test_special_plan_and_payment_omit_vs_clear(setup):
    http,db,clients,_,actor,project,_=setup
    special(setup)
    with pytest.raises(HTTPException,match='对应结算单元'):
        confirmation.save(db,project.id,confirmation.PaymentConfirmationWrite(payment_plan=once('123.40')),actor.id)
    path=f'/translation-statement-workspaces/{clients[0].id}/special-payment/2026-10'
    def save(revision,fields):
        result=http.put(path,json=dict(revision=revision,confirmation=fields,payments=[]))
        assert result.status_code==200,result.text
        return result.json()['confirmation']
    assert save(0,dict(payment_plan=once('123.40')))['payment_plan']==once('123.40')
    result=save(1,dict(is_paid=True,payment_option='full',full_payment_amount='123.40'))
    assert result['payment_plan']==once('123.40')
    result=save(2,dict(is_paid=False))
    assert not result['is_paid'] and result['payment_plan']==once('123.40')
    assert not save(3,dict(payment_plan=None))['payment_plan']


@pytest.mark.parametrize('method',['special','monthly'])
def test_oral_merged_plan_cannot_be_stored_on_single_project(environment,monkeypatch,method):
    db,actor,_,project,initial=oral_seed(environment,monkeypatch)
    initial['settlement']['payment_method']=method
    initial['payment_registration']=dict(confirmation=dict(payment_plan=split()))
    with pytest.raises(HTTPException,match='结算单元应收'):
        oral.save(db,actor,'project',project.id,oral.FinanceWrite(**initial))


def test_oral_legacy_save_and_plan_only_leave_receipts_untouched(environment,monkeypatch):
    db,actor,_,project,initial=oral_seed(environment,monkeypatch)
    def update(revision,confirmation,rows=None):
        data=oral.FinanceWrite(**{**initial,'revision':revision,'payment_registration':dict(
            confirmation=confirmation,payments=rows or [])})
        result=oral.save(db,actor,'project',project.id,data)
        return result['payload']['payment_registration'],result['received_totals']
    state,received=update(0,dict(payment_plan=split()))
    assert state['confirmation']['payment_plan']==split() and not received
    old,received=update(1,dict(is_paid=True,payment_option='deposit'),[dict(stage_type='deposit',actual_amount=20)])
    assert old['confirmation']['payment_plan']==split() and received=={'CNY':'20.00'}
    revised,received=update(2,dict(payment_plan=once(100)))
    assert revised['payments']==old['payments'] and received=={'CNY':'20.00'}
    cleared,received=update(3,dict(payment_plan=None))
    assert not cleared['confirmation']['payment_plan'] and received=={'CNY':'20.00'}


def test_reprice_does_not_discard_prior_installments(environment,monkeypatch):
    db,actor,_,project,initial=oral_seed(environment,monkeypatch)
    initial['payment_registration']=dict(confirmation=dict(payment_plan=split()))
    oral.save(db,actor,'project',project.id,oral.FinanceWrite(**initial))
    initial.update(revision=1,fixed_totals=[{'amount':120,'tax_prices':{'total_incl_tax':'120'}}])
    revised=oral.save(db,actor,'project',project.id,oral.FinanceWrite(**initial))
    assert revised['billing_totals']=={'CNY':'120.00'}
    assert revised['payload']['payment_registration']['confirmation']['payment_plan']==split()
    initial['revision']=2
    initial['payment_registration']['confirmation']['payment_plan']=once('100')
    with pytest.raises(HTTPException,match='结算单元应收'):
        oral.save(db,actor,'project',project.id,oral.FinanceWrite(**initial))


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_business_project_plan_round_trip(environment,monkeypatch,module):
    db,(actor,*_)=environment
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    _,annotation,recruitment=business_seed(db)
    project=annotation if module=='annotation' else recruitment
    payload=deepcopy(business.read(module,project.id,db,actor)['payload'])
    if module=='annotation':
        payload['rates'][0]['quantity']='800'
    else:
        payload['salary_basis']='500'
        payload['rates'][0]['quantity']='1'
    payload['payment_registration']=dict(confirmation=dict(payment_plan=split()))
    saved=business.put(module,project.id,business.Write.model_validate(payload),db,actor)
    assert saved['payload']['payment_registration']['confirmation']['payment_plan']==split()
    assert saved['received_totals']=={}


def test_board_plan_validates_actual_and_preserves_existing_payments(environment,monkeypatch):
    db,actor,_,_,projects=board_seed(environment,monkeypatch)
    target=projects[0].id
    _,board=generate(db,actor,projects[0])
    current=boards.read(target,board['id'],'sub_client',db,actor)
    def update(revision,fields):
        data=boards.Write(revision=revision,registration=dict(confirmation=fields))
        return boards.save(target,board['id'],data,'sub_client',db,actor)
    with pytest.raises(HTTPException,match='结算单元应收'):
        update(current['revision'],dict(payment_plan=once('50')))
    saved=update(current['revision'],dict(payment_plan=split()))
    assert not saved['registration']['confirmation']['is_paid']
    paid=update(saved['revision'],dict(is_paid=True,payment_option='full',full_payment_amount='100'))
    assert paid['registration']['confirmation']['payment_plan']==split()
    revised=update(paid['revision'],dict(payment_plan=None))
    assert revised['registration']['confirmation']['is_paid'] and not revised['registration']['confirmation']['payment_plan']


def test_unbilled_plan_shared_by_unit_and_reused_once_on_statement(environment,monkeypatch):
    import interpretation_statement_workspace as workspace
    db,actor,_,_,projects=board_seed(environment,monkeypatch)
    first,second,next_period,other_child,special_project=projects
    def read(project):
        return boards.read(project.id,'unbilled','sub_client',db,actor)
    current=read(first)
    assert current['totals']=={'CNY':'200.00'}
    with pytest.raises(HTTPException,match='仅可保存付款计划'):
        boards.save(first.id,'unbilled',boards.Write(revision=current['revision'],registration=dict(
            confirmation=dict(is_paid=True,payment_option='full',full_payment_amount=200))),'sub_client',db,actor)
    data=boards.Write(revision=current['revision'],registration=dict(confirmation=dict(payment_plan=once(200))))
    saved=boards.save(first.id,'unbilled',data,'sub_client',db,actor)
    assert read(second)['registration']['confirmation']['payment_plan']==once('200.00')
    assert not read(next_period)['registration']['confirmation']['payment_plan']
    assert not read(other_child)['registration']['confirmation']['payment_plan']
    with pytest.raises(HTTPException,match='计划已变化'):
        boards.save(second.id,'unbilled',data,'sub_client',db,actor)
    with pytest.raises(HTTPException,match='请先生成'):
        boards.read(special_project.id,'unbilled','special',db,actor)
    target=dict(module='interpretation',roots=[str(first.id),str(second.id)],period='2026-11')
    record(db,actor,[payment(target,'20.00',stage='deposit',currency='CNY')])
    result=workspace.write(first.id,workspace.Write(revision=saved['revision'],mode='sub_client',
        action='generate',months=['2026-11'],period_number=1,project_ids=[first.id,second.id]),db,actor)
    board=next(row for row in result['documents'] if row['status']=='active')
    issued=boards.read(second.id,board['id'],'sub_client',db,actor)
    assert issued['registration']['confirmation']['payment_plan']==once('200.00')
    assert issued['registration']['confirmation']['incoming_matched']
    assert [item['actual_amount'] for item in issued['registration']['payments']]==['20.00']
    data=boards.Write(revision=issued['revision'],registration=dict(confirmation=dict(payment_plan=None)))
    changed=boards.save(second.id,board['id'],data,'sub_client',db,actor)
    assert [item['actual_amount'] for item in changed['registration']['payments']]==['20.00']
    assert not changed['registration']['confirmation']['payment_plan']
    with pytest.raises(HTTPException,match='已出单'):
        read(first)


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_business_unbilled_monthly_plan(environment,monkeypatch,module):
    from business_finance_source import MODULE
    db,(actor,*_)=environment
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    _,annotation,recruitment=business_seed(db)
    project=annotation if module=='annotation' else recruitment
    payload=business.record(db,module,project.id).payload
    payload['settlement']['payment_method']='monthly'
    if module=='annotation':
        payload['rates'][0]['quantity']='800'
    else:
        payload['salary_basis']='500'
        payload['rates'][0]['quantity']='1'
    business.append(db,module,project,payload,actor)
    db.commit()
    token=MODULE.set(module)
    try:
        current=boards.read(project.id,'unbilled','monthly',db,actor)
        data=boards.Write(revision=current['revision'],registration=dict(confirmation=dict(payment_plan=split())))
        boards.save(project.id,'unbilled',data,'monthly',db,actor)
        saved=boards.read(project.id,'unbilled','monthly',db,actor)
        assert saved['registration']['confirmation']['payment_plan']==split()
        assert saved['registration']['payments']==[]
    finally:
        MODULE.reset(token)


def test_business_individual_effective_board_amount(environment,monkeypatch):
    import interpretation_statement_workspace as workspace
    from business_finance_source import MODULE
    db,(actor,*_)=environment
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    _,project,_=business_seed(db)
    payload=business.record(db,'annotation',project.id).payload
    payload['rates'][0]['quantity']='800'
    payload['settlement']['payment_method']='individual'
    business.append(db,'annotation',project,payload,actor)
    db.commit()
    token=MODULE.set('annotation')
    try:
        result=workspace.write(project.id,workspace.Write(revision=0,mode='individual',action='generate',
            months=['2026-11']),db,actor)
        board=result['documents'][0]
        workspace.write(project.id,workspace.Write(revision=result['revision'],mode='individual',action='edit_row',
            board_id=board['id'],data={'row_id':board['statement']['rows'][0]['line_id'],'fields':{'subtotal':'125'}}),db,actor)
        current=business.read('annotation',project.id,db,actor)
        assert current['payment_plan_statement_totals']=={'CNY':'125.00'}
        fields={key:value for key,value in current['payload'].items() if key in business.Write.model_fields}
        fields['payment_registration']=dict(confirmation=dict(payment_plan=once('125')))
        result=business.put('annotation',project.id,business.Write(**fields),db,actor)
        assert result['payload']['payment_registration']['confirmation']['payment_plan']==once('125.00')
        assert result['billing_totals']=={'CNY':'100.00'}
    finally:
        MODULE.reset(token)
