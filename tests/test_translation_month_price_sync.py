from uuid import uuid4
from decimal import Decimal
import pytest
from fastapi import HTTPException
from models import TranslationProject,TranslationSubOrder,Client
from word_count_models import WordCountMetric
from tests.test_chat_participant_access import environment
from tests.test_customer_translation_rates import context,item,write
import translation_customer_finance as finance
import translation_month_price_sync as sync
import translation_finance_audit as audit


def setup(db,owner):
    client,source,_,_=context(db,owner)
    source.service_content='翻译'
    db.commit()
    write(db,owner,source,source,[item(amount='.2',metric='customer_auto:foreign_words')],billing_month='2026-11')
    target=TranslationProject(id=uuid4(),order_no='TP-MATCH-001',project_name='目标.docx',client_id=client.id,language_pair='英语→简中')
    target.service_content='翻译'
    db.add(target);db.flush()
    child=TranslationSubOrder(id=uuid4(),parent_project_id=target.id,sub_order_no=target.order_no+'.001',sub_project_name='目标子订单.docx',language_pair='英语→简中')
    third=TranslationSubOrder(id=uuid4(),parent_project_id=target.id,sub_order_no=target.order_no+'.001.001',sub_project_name='目标三级.docx',language_pair='英语→简中')
    other_month=TranslationSubOrder(id=uuid4(),parent_project_id=target.id,sub_order_no=target.order_no+'.002',sub_project_name='上月.docx',language_pair='英语→简中')
    db.add_all([child,third,other_month]);db.flush()
    for row in (target,child,third,other_month):db.add(WordCountMetric(id=uuid4(),project_id=row.id if row is target else None,sub_order_id=None if row is target else row.id,dimension='customer',metric_type='foreign_words',count_value=10))
    db.commit()
    write(db,owner,target,target,[item(amount='.5',metric='customer_auto')],billing_month='2026-11')
    write(db,owner,target,child,[item(amount='.7',metric='customer_auto')],billing_month='2026-11',explanation='保留调价')
    finance.primary(child).total_excl_tax=Decimal('3.33')  # 历史记录仍应保留
    db.commit()
    write(db,owner,target,other_month,[item(amount='.9',metric='customer_auto')],billing_month='2026-10')
    # 当前保存入口统一账期；这里直接构造旧账期记录，验证同步不会修改历史跨月数据。
    finance.primary(other_month).billing_month='2026-10'
    db.commit()
    return source,target,child,third,other_month


def test_save_and_clear_do_not_scan_other_orders(environment,monkeypatch):
    db,(user,_,_)=environment
    source,target,_,_,child=setup(db,user)
    def forbidden(*args,**kwargs):
        pytest.fail('保存当前单价不应触发跨订单同步')
    monkeypatch.setattr('customer_finance_sync.auto_translation',forbidden)
    monkeypatch.setattr(sync,'plan',forbidden)
    data=write(db,user,target,child,[item(amount='.8',metric='customer_auto:foreign_words')])
    assert data['price_change']['price_ids']==[str(finance.primary(child).id)]
    assert finance.primary(source).unit_price_excl_tax==Decimal('.2')
    assert Decimal(sync.rates.library(db,source.client_id)['items'][0]['amount'])==Decimal('.8')
    result=finance.save_table_cell(db,user,target.id,finance.TablePatch(
        version=data['version'],order_id=child.id,prices=[dict(id=finance.primary(child).id,
        language_pair='英语→简中',metric='customer_auto:foreign_words',amount=None)]))
    assert result['price_change']['cleared'] and not result['price_change']['price_ids']
    assert not sync.rates.library(db,source.client_id)['items']
    assert finance.primary(child).unit_price_excl_tax is None
    assert finance.primary(source).unit_price_excl_tax==Decimal('.2')


def test_post_save_only_selected_months_and_changed_prices(environment,monkeypatch):
    db,(user,_,_)=environment
    now=sync.business_now().replace(year=2026,day=1)
    monkeypatch.setattr(sync,'business_now',lambda: now)
    source,target,child,_,other=setup(db,user)
    saved=write(db,user,source,source,[item(amount='.45',metric='customer_auto:foreign_words')])
    payload=sync.SyncScope(order_id=source.id,version=saved['version'],billing_month='2026-11',
                           period='current_year',months=['2026-10'],edited_price_ids=saved['price_change']['price_ids'])
    result,_=sync.plan(db,source.id,payload)
    assert result['months']==['2026-10']
    assert {r['order_id'] for r in result['targets']}=={str(other.id)}
    assert finance.primary(child).unit_price_excl_tax==Decimal('.7')
    payload.token=result['token']
    sync.apply(db,user,source.id,payload)
    assert finance.primary(child).unit_price_excl_tax==Decimal('.7')
    assert finance.primary(other).unit_price_excl_tax==Decimal('.45')


def test_missing_or_ambiguous_subtype_is_not_a_match():
    from types import SimpleNamespace
    project=SimpleNamespace(service_content=None)
    assert sync.scoped_price({},project,project) is None
    project.service_content='翻译+校对'
    assert sync.scoped_price({},project,project) is None
    assert sync.scoped_price({'project_subtype':'翻译'},project,project)['project_subtype']=='翻译'
    project.service_content='校对'
    assert sync.scoped_price({'project_subtype':'翻译'},project,project) is None


def test_period_validation(monkeypatch):
    from datetime import date
    monkeypatch.setattr(sync,'business_now',lambda: date(2027,1,1))
    def months(period,selected=None,scope='same_month'):
        return sync.target_months(sync.SyncScope(order_id=uuid4(),version='v',billing_month='2026-01',
                                                scope=scope,period=period,months=selected or []))
    assert months('previous_month')==['2025-12']
    assert months('past_years',['2025-11','2023-12','2025-11'])==['2023-12','2025-11']
    assert months('current_year',['2027-02'])==['2027-02']
    assert months('past_years',['2026-02'])==['2026-02']
    for period,values in [('current_year',[]),('past_years',[]),('past_years',['2027-01']),
                          ('current_year',['2026-12']),('previous_month',['2025-10']),('same_month',['2026-02'])]:
        with pytest.raises(HTTPException):months(period,values)
    with pytest.raises(HTTPException):months('previous_month',scope='project_children')


@pytest.mark.parametrize('period,months,scope',[('previous_month',[],'same_month'),
                                                ('current_year',['2026-10','2026-01'],'same_sub_client_month'),
                                                ('past_years',['2024-11','2025-10'],'same_sub_client_month')])
def test_period_sync_preserves_month_and_checks_subtype(environment,period,months,scope,monkeypatch):
    now=sync.business_now().replace(year=2026,day=1)
    monkeypatch.setattr(sync,'business_now',lambda: now)
    from models import SubClient
    db,(owner,_,_)=environment
    source,target,child,_,other=setup(db,owner)
    sub=SubClient(id=uuid4(),parent_client_id=source.client_id,sub_client_code='SUB',client_name='甲',client_short_name='甲')
    db.add(sub);db.flush()
    source.sub_client_id=sub.id
    source.service_content='翻译'
    target.service_content='校对'
    month='2025-10' if period=='past_years' else '2026-10'
    finance.primary(other).billing_month=month
    db.commit()
    path=sync.SyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],billing_month='2026-11',
                        scope=scope,period=period,months=months)
    assert not sync.plan(db,source.id,path)[0]['targets']
    target.service_content='翻译'
    db.commit()
    if scope=='same_sub_client_month':
        assert not sync.plan(db,source.id,path)[0]['targets']
        target.sub_client_id=sub.id
        db.commit()
    preview,_=sync.plan(db,source.id,path)
    assert [(t['order_id'],t['billing_month']) for t in preview['targets']]==[(str(other.id),month)]
    path.token=preview['token']
    if period=='current_year':
        with pytest.raises(HTTPException) as exc:sync.apply(db,owner,source.id,path.model_copy(update={'months':[month]}))
        assert exc.value.status_code==409
    assert sync.apply(db,owner,source.id,path)['updated_orders']==1
    assert finance.primary(other).billing_month==month
    assert finance.primary(other).unit_price_excl_tax==Decimal('.2')
    assert finance.primary(child).unit_price_excl_tax==Decimal('.7')
    assert sync.rates.order_rates(db,other)[0]['project_subtype']=='翻译'


def test_project_scope_syncs_matching_children_only_and_preserves_billing_month(environment):
    db,(owner,_,_)=environment
    source,other_project,_,_,_=setup(db,owner)
    _,branch,leaf=finance.hierarchy(source)[0]
    target_rate=item(amount='.6',metric='customer_auto:foreign_words')
    write(db,owner,source,branch,[target_rate])
    write(db,owner,source,leaf,[target_rate],adjusted_total='3.33')
    charge=finance.primary(leaf)
    charge.billing_month='2026-10'
    db.commit()
    scope=sync.SyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],scope='project_children')
    preview,_=sync.plan(db,source.id,scope)
    assert {target['order_id'] for target in preview['targets']}=={str(branch.id),str(leaf.id)}
    scope.token=preview['token']
    assert sync.apply(db,owner,source.id,scope)['updated_orders']==2
    assert finance.primary(leaf).unit_price_excl_tax==Decimal('.2')
    assert finance.primary(leaf).billing_month=='2026-10'
    assert finance.primary(leaf).total_excl_tax==Decimal('3.33')
    assert finance.primary(other_project).unit_price_excl_tax==Decimal('.5')
    source_history=audit.history(db,source.id,source.id)['items']
    assert any(row['after'].get('sync_operation',{}).get('type')=='project_child_prices' for row in source_history)


def test_preview_then_sync_all_order_levels_preserves_other_month_and_adjustment(environment):
    db,(owner,_,_)=environment;source,target,child,third,other_month=setup(db,owner)
    scope=sync.SyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],billing_month='2026-11')
    preview,_=sync.plan(db,source.id,scope)
    target_ids={row['order_id'] for row in preview['targets']}
    assert {str(target.id),str(child.id),str(third.id)}.issubset(target_ids)
    assert str(other_month.id) not in target_ids
    assert finance.primary(child).unit_price_excl_tax==Decimal('.7')
    scope.token=preview['token'];result=sync.apply(db,owner,source.id,scope)
    assert result['updated_orders']==len(preview['targets'])
    finance.read(db,target.id)
    assert finance.primary(child).unit_price_excl_tax==Decimal('.2')
    assert finance.primary(third).unit_price_excl_tax==Decimal('.2')
    assert finance.primary(other_month).unit_price_excl_tax==Decimal('.9')
    assert finance.primary(child).total_excl_tax==Decimal('3.33') and finance.primary(child).remarks=='保留调价'
    assert audit.history(db,target.id,child.id)['items'][0]['after']['prices'][0]['amount']=='0.2'


def test_same_sub_client_scope_excludes_other_sub_clients(environment):
    from models import SubClient

    db, (owner, _, _) = environment
    source, target, child, _, _ = setup(db, owner)
    sub_clients = [
        SubClient(id=uuid4(), parent_client_id=source.client_id, sub_client_code=code,
                  client_name=name, client_short_name=name)
        for code, name in [('SYNC-A', '甲分部'), ('SYNC-B', '乙分部')]
    ]
    db.add_all(sub_clients)
    db.flush()
    source.sub_client_id = sub_clients[0].id
    target.sub_client_id = sub_clients[1].id
    db.commit()

    path = sync.SyncScope(order_id=source.id, version=finance.read(db, source.id)['version'],
                          billing_month='2026-11', scope='same_sub_client_month')
    preview, _ = sync.plan(db, source.id, path)
    assert str(target.id) not in {row['project_id'] for row in preview['targets']}
    assert str(child.id) not in {row['order_id'] for row in preview['targets']}
    target.sub_client_id = sub_clients[0].id
    db.commit()
    preview, _ = sync.plan(db, source.id, path)
    path.token = preview['token']
    assert str(child.id) in {row['order_id'] for row in preview['targets']}
    assert sync.apply(db, owner, source.id, path)['sync_count'] == 1
    assert finance.primary(child).unit_price_excl_tax == Decimal('.2')


def test_other_customer_direction_and_stale_preview_are_not_overwritten(environment):
    db,(owner,_,_)=environment;source,target,child,_,_=setup(db,owner)
    customer=Client(id=uuid4(),client_name='其他',client_short_name='其他');db.add(customer);db.flush()
    foreign=TranslationProject(id=uuid4(),order_no='TP-OTHER',project_name='其他.docx',client_id=customer.id,language_pair='英语→简中')
    direction=TranslationProject(id=uuid4(),order_no='TP-DIRECTION',project_name='反向.docx',client_id=source.client_id,language_pair='简中→英语')
    db.add_all([foreign,direction]);db.commit()
    write(db,owner,foreign,foreign,[item(amount='.8')],billing_month='2026-11')
    write(db,owner,direction,direction,[item('简中→英语',amount='.8')],billing_month='2026-11')
    scope=sync.SyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],billing_month='2026-11')
    preview,_=sync.plan(db,source.id,scope)
    assert not {str(foreign.id),str(direction.id)}&{row['order_id'] for row in preview['targets']}
    write(db,owner,target,child,[item(amount='.6')],billing_month='2026-11')
    scope.token=preview['token']
    with pytest.raises(HTTPException) as stale:sync.execute(source.id,scope,db,owner)
    assert stale.value.status_code==409
    assert finance.primary(child).unit_price_excl_tax==Decimal('.6')


def test_mismatched_currency_is_skipped_without_overwriting(environment):
    db,(owner,_,_)=environment;source,target,child,_,_=setup(db,owner)
    finance.primary(child).currency='USD';db.commit()
    scope=sync.SyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],billing_month='2026-11')
    preview,_=sync.plan(db,source.id,scope)
    assert str(child.id) not in {row['order_id'] for row in preview['targets']}
    assert child.sub_order_no in {row['order_no'] for row in preview['skipped']}
    scope.token=preview['token'];sync.execute(source.id,scope,db,owner)
    finance.read(db,target.id)
    assert finance.primary(child).currency=='USD' and finance.primary(child).unit_price_excl_tax==Decimal('.7')


def test_different_unit_and_unit_size_are_not_matched(environment):
    db,(owner,_,_)=environment;source,target,child,third,_=setup(db,owner)
    write(db,owner,target,child,[item(amount='.7',metric='customer_auto:pages')],billing_month='2026-11')
    write(db,owner,target,third,[item(amount='.8',metric='customer_auto:foreign_words',unit_size=1000)],billing_month='2026-11')
    scope=sync.SyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],billing_month='2026-11')
    preview,_=sync.plan(db,source.id,scope)
    assert not {str(child.id),str(third.id)} & {row['order_id'] for row in preview['targets']}
    scope.token=preview['token'];sync.execute(source.id,scope,db,owner)
    finance.read(db,target.id)
    assert finance.primary(child).unit_price_excl_tax==Decimal('.7')
    assert finance.primary(third).unit_size==1000


def test_manual_sync_requires_same_statistics_source(environment):
    db,(owner,_,_)=environment
    source,target,child,_,_=setup(db,owner)
    scope=sync.SyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],
                         billing_month='2026-11',prices=[item(amount='.4',metric='customer_auto:foreign_words')])
    preview,_=sync.plan(db,source.id,scope)
    assert any(row['order_no']==child.sub_order_no for row in preview['targets'])
    scope.token=preview['token']
    scope.prices=[item(amount='.4',metric='company_foreign_words')]
    updated,_=sync.plan(db,source.id,scope)
    assert not any(row['order_no']==child.sub_order_no for row in updated['targets'])
    assert any(row['order_no']==child.sub_order_no and '统计口径不一致' in row['reason'] for row in updated['skipped'])
    with pytest.raises(HTTPException) as stale:
        sync.execute(source.id,scope,db,owner)
    assert stale.value.status_code==409


def test_draft_prices_sync_without_saving_source_and_preview_tracks_draft(environment):
    db,(owner,_,_)=environment;source,target,child,_,_=setup(db,owner)
    draft=item(amount='.345',metric='customer_auto:foreign_words')
    scope=sync.SyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],billing_month='2026-11',prices=[draft])
    preview,_=sync.plan(db,source.id,scope)
    assert finance.primary(source).unit_price_excl_tax==Decimal('.2')
    assert sync.sync_count(db,source.id)==0
    scope.token=preview['token']
    scope.prices[0].amount=Decimal('.346')
    with pytest.raises(HTTPException) as stale:sync.execute(source.id,scope,db,owner)
    assert stale.value.status_code==409
    scope.prices[0].amount=Decimal('.345')
    scope.token=sync.plan(db,source.id,scope)[0]['token']
    sync.apply(db,owner,source.id,scope)
    finance.read(db,target.id)
    assert finance.primary(child).unit_price_excl_tax==Decimal('.345')
    assert finance.primary(source).unit_price_excl_tax==Decimal('.2')
    assert sync.sync_count(db,source.id)==1
    scope.version=finance.read(db,source.id)['version']
    scope.token=sync.plan(db,source.id,scope)[0]['token']
    assert sync.apply(db,owner,source.id,scope)['sync_count']==2
    assert sync.status(source.id,source.id,db)['sync_count']==2


def test_draft_prices_work_when_source_has_no_saved_prices(environment):
    db,(owner,_,_)=environment;source,target,child,_,_=setup(db,owner)
    for charge in list(source.customer_charge_items):db.delete(charge)
    db.commit();db.expire_all()
    source=finance.crud.get_translation_project(db,source.id)
    scope=sync.SyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],billing_month='2026-11',prices=[item(amount='.4',metric='customer_auto:foreign_words')])
    # Without saved charges, the real order number still supplies the month.
    source.order_no='TP-261101-100';db.commit()
    scope.version=finance.read(db,source.id)['version']
    preview,_=sync.plan(db,source.id,scope)
    assert str(child.id) in {row['order_id'] for row in preview['targets']}
    assert not source.customer_charge_items


@pytest.mark.parametrize('mode,expected',[('prices','3'),('items','2')])
def test_fee_sync_preserves_translation_and_unselected_orders(environment,mode,expected):
    from additional_service_fees import save_translation,ServiceFees
    db,(owner,_,_)=environment
    source,target,child,third,_=setup(db,owner)
    save_translation(db,source,source.id,ServiceFees(courier=dict(amount=20,quantity_override=2,discount=90),
                     custom=[dict(name='装订',unit='本',amount=4)]),owner.id)
    save_translation(db,target,child.id,ServiceFees(courier=dict(amount=8,quantity_override=3)),owner.id)
    db.commit()
    scope=sync.FeeSyncScope(order_id=source.id,version=finance.read(db,source.id)['version'],
        billing_month='2026-11',keys=['courier','custom0'],mode=mode)
    preview=sync.preview_fees(source.id,scope,db)
    scope.token=preview['token']
    scope.target_ids=[child.id]
    assert sync.apply(db,owner,source.id,scope)['updated_orders']==1
    finance.read(db,target.id)
    fees=target.additional_service_fees[str(child.id)]
    assert fees['courier']['quantity_override']==expected
    assert fees['courier']['amount']=='20'
    assert fees['custom'][0]['name']=='装订'
    assert str(third.id) not in target.additional_service_fees
    assert finance.primary(child).unit_price_excl_tax==Decimal('.7')
