from decimal import Decimal
import pytest
from fastapi import HTTPException
import customer_translation_rates as rates
from tests.test_chat_participant_access import environment
from tests.test_customer_translation_rates import context, item, write


def test_reference_save_preview_confirm(environment):
    db,(user,_,_)=environment
    client,root,_,leaf=context(db,user)
    root.service_content='翻译'
    db.commit()
    write(db,user,root,leaf,[item(amount='.2',project_subtype='翻译')])
    def amount():
        return Decimal(rates.order_rates(db,leaf)[0]['amount'])
    def save(value):
        payload=rates.LibraryWrite(version=rates.library(db,client.id)['version'],
            items=[item(amount=value,project_subtype='翻译')])
        return rates.put(client.id,payload,db,user)
    data=save('.45')
    assert amount()==Decimal('.2')
    body=rates.CustomerOrderSync(version=data['version'],rate_ids=data['changed_rate_ids'],period='all')
    preview=rates.sync_orders(client.id,body,db,user)
    assert any(t['order_id']==str(leaf.id) for t in preview['targets'])
    assert amount()==Decimal('.2')
    body.token='0'*64
    with pytest.raises(HTTPException) as stale:
        rates.sync_orders(client.id,body,db,user)
    assert stale.value.status_code==409 and amount()==Decimal('.2')
    body.token=preview['token']
    assert rates.sync_orders(client.id,body,db,user)['updated_orders']>0
    assert amount()==Decimal('.45')
    assert not save('.45')['changed_rate_ids']


def test_subclient_months_and_priority(environment,monkeypatch):
    from datetime import datetime,timezone,timedelta
    from uuid import uuid4
    from models import SubClient
    from tools.apply_sub_client_translation_rate_migration import apply_migration
    import translation_month_price_sync as period
    now=datetime(2026,12,1,tzinfo=timezone(timedelta(hours=8)))
    monkeypatch.setattr(period,'business_now',lambda:now)
    monkeypatch.setattr(rates,'business_now',lambda:now)
    db,(user,_,_)=environment
    client,root,_,leaf=context(db,user)
    apply_migration(db.connection())
    sub=SubClient(id=uuid4(),parent_client_id=client.id,sub_client_code='S1',client_name='child',client_short_name='child')
    db.add(sub)
    root.sub_client_id=sub.id
    root.service_content='翻译'
    db.commit()
    write(db,user,root,leaf,[item(amount='.2',project_subtype='翻译')])
    def change(sub_id,amount):
        payload=rates.LibraryWrite(version=rates.library(db,client.id,sub_id)['version'],
            items=[item(amount=amount,project_subtype='翻译')])
        data=rates.put(client.id,payload,db,user,sub_id)
        return rates.CustomerOrderSync(version=data['version'],rate_ids=data['changed_rate_ids'],period='all')
    body=change(sub.id,'.3')
    parent=change(None,'.4')
    assert not rates.sync_orders(client.id,parent,db,user)['targets']
    for scope,months,hit in [('same_month',[],False),('current_year',['2026-11'],True),
                             ('past_years',['2024-11','2025-11'],False),('previous_month',[],True)]:
        body.period,body.months=scope,months
        preview=rates.sync_orders(client.id,body,db,user,sub.id)
        assert any(t['order_id']==str(leaf.id) for t in preview['targets'])==hit
    assert Decimal(rates.order_rates(db,leaf)[0]['amount'])==Decimal('.2')
    body.token=preview['token']
    rates.sync_orders(client.id,body,db,user,sub.id)
    assert Decimal(rates.order_rates(db,leaf)[0]['amount'])==Decimal('.3')


def test_reprice_after_direction_and_hold_unknown_price(environment):
    import translation_price_review as review
    import translation_customer_finance as finance
    db,(user,_,_)=environment
    client,root,_,leaf=context(db,user)
    root.service_content='翻译'
    db.commit()
    write(db,user,root,leaf,[item(amount='.2',project_subtype='翻译')])
    rates.put(client.id,rates.LibraryWrite(version=rates.library(db,client.id)['version'],
        items=[item('日语→简中','.45',metric='foreign_words',project_subtype='翻译')]),db,user,None)
    def change(direction):
        prior=review.snapshot(db,root.id)
        leaf.language_pair=direction
        review.rematch(db,root.id,prior,user.id)
        db.commit()
        return rates.order_rates(db,leaf)[0]
    auto=change('日语→简中')
    assert auto['reference_id'] and Decimal(auto['amount'])==Decimal('.45')
    assert review.notice(db,[root.id])
    held=change('简中→英语')
    assert held['needs_price_review'] and not held['reference_id'] and held['amount']==auto['amount']
    node=finance.read(db,root.id)['item']['children'][0]['children'][0]
    assert node['prices'][0]['total'] is None and node['incomplete']
    draft=finance.TableRateDraft(**{k:v for k,v in held.items() if k in finance.TableRateDraft.model_fields})
    with pytest.raises(HTTPException) as failed:
        write(db,user,root,leaf,[draft])
    assert failed.value.status_code==422
    db.rollback()
    draft.review_confirmed=True
    write(db,user,root,leaf,[draft])
    assert not rates.order_rates(db,leaf)[0].get('needs_price_review')


def test_confirmed_price_direction_sync(environment):
    import translation_customer_finance as finance
    from translation_order_inheritance import TranslationOrderInheritance
    db,(user,_,_)=environment
    TranslationOrderInheritance.__table__.create(db.get_bind(),checkfirst=True)
    _,root,branch,leaf=context(db,user)
    write(db,user,root,leaf,[item()])
    old=rates.order_rates(db,leaf)[0]
    draft=finance.TableRateDraft(id=old['id'],language_pair='日语→简中',amount='.25',
        metric='foreign_words',sync_direction_from='英语→简中',review_confirmed=True)
    write(db,user,root,leaf,[draft])
    db.expire_all()
    assert leaf.language_pair==rates.order_rates(db,leaf)[0]['language_pair']=='日语→简中'
    assert branch.language_pair==root.language_pair=='英语→简中'
    draft.language_pair='简中→英语'
    with pytest.raises(HTTPException) as failed:
        write(db,user,root,leaf,[draft])
    assert failed.value.status_code==409
    db.rollback()
    assert leaf.language_pair=='日语→简中'


def test_auto_basis_switch_from_workload_patch(environment,monkeypatch):
    import word_count_service as workload
    from word_count_schemas import WordCountMatrixPatch
    from word_count_models import WordCountMetric
    from uuid import uuid4
    db,(user,_,_)=environment
    client,root,_,leaf=context(db,user)
    root.service_content='翻译'
    db.commit()
    write(db,user,root,leaf,[item(amount='.2',metric='customer_auto',project_subtype='翻译')])
    rates.put(client.id,rates.LibraryWrite(version=rates.library(db,client.id)['version'],
        items=[item(amount='.55',metric='words',project_subtype='翻译')]),db,user,None)
    original=workload._apply_cell
    def apply(*args,**kwargs):
        original(*args,**kwargs)
        for row in db.new:
            if isinstance(row,WordCountMetric) and not row.id:
                row.id=uuid4()
    monkeypatch.setattr(workload,'_apply_cell',apply)
    def patch(metric,value):
        workload.patch_word_count_matrix(db,'suborder',leaf.id,WordCountMatrixPatch(
            changes=[dict(scope='entity',dimension='customer',metric_type=metric,value=value)]),updated_by=user.id)
        return rates.order_rates(db,leaf)[0]
    assert Decimal(patch('foreign_words',11)['amount'])==Decimal('.2')
    assert Decimal(patch('words',12)['amount'])==Decimal('.55')
    assert patch('words',None)['needs_price_review']


def test_price_window_rematches_saved_basis_and_confirms_manual_price(environment):
    import translation_customer_finance as finance
    db,(user,_,_)=environment
    client,root,_,leaf=context(db,user)
    root.service_content='翻译'
    db.commit()
    write(db,user,root,leaf,[item(amount='.2',project_subtype='翻译')])
    rates.put(client.id,rates.LibraryWrite(version=rates.library(db,client.id)['version'],
        items=[item(amount='.65',currency='USD',project_subtype='翻译')]),db,user,None)
    def change(currency,confirmed=False):
        current=rates.order_rates(db,leaf)[0]
        price=finance.TableRateDraft(**{**current,'currency':currency,'reference_id':None,'reference_revision':None,'review_confirmed':confirmed})
        return finance.update(root.id,finance.PriceWrite(version=finance.read(db,root.id)['version'],
            order_id=leaf.id,prices=[price]),db,user)
    saved=change('USD')
    assert saved['price_change']['order_id']==str(leaf.id)
    assert Decimal(rates.order_rates(db,leaf)[0]['amount'])==Decimal('.65')
    with pytest.raises(HTTPException) as failed:
        change('EUR')
    assert failed.value.status_code==422
    db.rollback()
    change('EUR',True)
    assert rates.order_rates(db,leaf)[0]['currency']=='EUR'
