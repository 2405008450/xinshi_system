from uuid import uuid4
from tests.test_mobile_receipt_matching import ledger, unit

import pytest
from fastapi import HTTPException

import incoming_assignments as work
import incoming_payments as payments
import incoming_bindings as bindings
from incoming_comparisons import save_snapshot
from client_primary_managers import ClientPrimaryManagerChange
from finance_payment_screenshots import Receipt, Review, _summary_status
from models import AppUser
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent
from tests.test_incoming_payments import sample


@pytest.mark.parametrize('link',[False,True])
def test_claim_by_order(context,monkeypatch,link):
    _,db,clients,_,boss=context
    boss.username='williamzhao'
    owner,other=db.query(AppUser).filter(AppUser.id!=boss.id).all()
    owner.department,other.department='客户部','销售部'
    client=clients[0]
    order=project(db,client,'1','2026-10',True)
    independent(db,boss,order)
    db.add(ClientPrimaryManagerChange(owner_type='client',owner_id=client.id,revision=1,action='adjust',
        actor_id=boss.id,actor_name='行政',reason='测试',
        new_managers=[dict(key=str(owner.id),id=str(owner.id),name=owner.username)]))
    db.commit()
    monkeypatch.setattr(work,'broadcast_to_users',lambda *a:None)
    monkeypatch.setattr(work,'dispatch_personal_message',lambda *a:None)
    uid=str(client.id)
    image=uuid4()
    receipt=Receipt(account='gz_gf',content='test',created_by=boss.id,results={})
    db.add(receipt)
    db.flush()
    table=sample('99.00')
    table['rows'][1][0]['text']='*春'
    payments.process(db,boss,receipt,image,table)
    unit=payments.candidates(db,boss,client.id)[0]
    people={str(p.id):p.username for p in (owner,other)}
    row=dict(receipt.results[payments.KEY][0],transaction_no=1)
    row['delivery']=dict(client=None,managers=people,thread_owners=list(people),events=[],notes=[],
                         fingerprint=work.identity(row),sent_at=row['processed_at'])
    row['amount_comparison']={'amount':'99.00'}
    existing=[]
    if link:
        from tests.test_icbc_matching import registered
        import icbc_matching as bank
        plan=registered(unit=unit,amount='99.00',method=bank.COMPANY['gz_gf'])
        monkeypatch.setattr(bank,'payment_plans',lambda *a:[plan])
        existing.append(dict(unit,names=[],payment_id=plan['payment_id'],amount='99.00'))
    save_snapshot(receipt,row,dict(names={},exact=[dict(unit,names=[])],projects=[],near=[],payments=existing))
    receipt.results={**receipt.results,payments.KEY:[row]}
    db.commit()
    def submit(actor,**kw):
        return work.match(receipt.id,image,row['line'],Review(candidate_client=uid,**kw),
                          work.identity(row),actor.id,db,actor)
    params=dict(action='options',registration_only=link,include_paid=True,candidate_page=dict(unit=unit['key']))
    with pytest.raises(HTTPException) as err:
        submit(other,**params)
    assert err.value.status_code==403
    if link:
        with pytest.raises(HTTPException) as err:
            submit(owner,**dict(params,registration_only=False))
        assert err.value.status_code==409
    option,=submit(owner,**params)['options']
    assert option['binding_preview']['alias']=='*春'
    submit(owner,action='manual',signature=option['signature'],choice=option['key'],stage='mid',
           registration_only=link,bind_payer=not link,match_note='原图已核实')
    saved=receipt.results[payments.KEY][0]
    assert _summary_status(saved)=='人工已核对'
    assert saved['delivery']['client']==uid and saved['delivery']['final']['owner_id']==str(owner.id)
    assert set(work.confirmed_managers(saved))==set(people)
    if link:
        assert saved['registered_link']['payment_id']==plan['payment_id']
        assert not bindings.source(saved)
        return
    assert bindings.source(saved)['image']==str(image)
    assert bindings.source(saved)['note']=='原图已核实'
    later=dict(row,amount='101.00',fingerprint='next')
    assert payments.resolve(db,boss,later,[saved],{})['bound_client']==uid
    assert later['payer']=='*春'
    assert not bindings.source(dict(saved,target=None))


def test_mask_scope():
    b=dict(alias='**春',number='001',client='a')
    group={('wallet','**春'):[b]}
    row=dict(account='wallet',payer='**春')
    assert bindings.lookup(row,group)==(b,'')
    assert bindings.lookup(dict(row,counterparty='002'),group)[1]
    for changed in (dict(account='other'),dict(payer='*春'),dict(payer='春**')):
        assert bindings.lookup(dict(row,**changed),group)==(None,'')
    group['wallet','**春'].append(dict(b,client='b'))
    assert bindings.lookup(row,group)[1]


@pytest.mark.parametrize('account',['lulu','alipay'])
def test_bound_wallet_reuse(environment,ledger,monkeypatch,account):
    db,(actor,*_)=environment
    directory=payments.ClientDirectory([('a','李安','Li An'),('b','张安','Zhang An')])
    monkeypatch.setattr(payments,'client_directory',lambda db:directory)
    ledger[0].append(unit('next'))
    old=dict(payer='*安',account=account,counterparty='01',target=unit('old'),
             payer_binding=dict(unit='old',client='a',root='a',alias='*安',number='01',account=account))
    current=dict(payer='*安',account=account,counterparty='01',amount='230.00',currency='CNY',
                 at='2026-11-27T15:33:00+08:00',fingerprint='next')
    assert payments.resolve(db,actor,current,[],{})['mask_priority']
    result=payments.resolve(db,actor,current,[old],{})
    assert result['bound_client']=='a' and result['name_review'] and not result.get('target')
    conflict=payments.resolve(db,actor,dict(current,counterparty='02'),[old],{})
    assert '对方账号' in conflict['reason'] and not conflict.get('target')
    assert not bindings.preview(dict(current,payer='Li An'),old['target'],directory,[])
    assert bindings.preview(current,dict(client='b'),directory,[old])['warning']
