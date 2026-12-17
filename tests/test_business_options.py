"""共用选项仅使用内存数据库，验证迁移、权限、停用历史及浏览器导入。"""
from uuid import UUID,uuid4
import pytest
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from tests.test_chat_participant_access import environment
import business_options as options
from tools.apply_business_options_migration import apply_migration


@pytest.fixture
def catalog(environment,monkeypatch):
    db,users=environment
    options.BusinessOptionEvent.__table__.drop(db.connection())
    options.BusinessOption.__table__.drop(db.connection())
    apply_migration(db.connection());apply_migration(db.connection());db.commit()
    monkeypatch.setattr(options,'user_has_permission',lambda *_:True)
    return db,users


def test_repeatable_migration_and_defaults(catalog):
    db,(actor,*_)=catalog
    for kind,names in options.DEFAULTS.items():
        rows=options.listing(kind,False,db,actor)['items']
        assert {row['name'] for row in rows}==set(names)
        assert all(row['builtin'] and row['creator_name']=='系统预置' for row in rows)
    assert inspect(db.connection()).get_unique_constraints('business_option')[0]['name']=='uq_business_option_kind_name'


def test_luu_bank_choices_work_in_existing_catalog_without_writes(catalog):
    from finance_account_profiles import PRESET_TYPES
    db,(actor,*_)=catalog
    names=('LUU中行','LUU招行')
    assert all(PRESET_TYPES[name]=='bank' for name in names)
    query=db.query(options.BusinessOption).filter_by(kind='payment_account')
    def choices():
        return [row for row in options.listing('payment_account',False,db,actor)['items'] if row['name'] in names]
    initial=choices()
    assert sorted(row['name'] for row in initial)==sorted(names)
    query.filter(options.BusinessOption.name.in_(names)).delete(synchronize_session=False)
    db.commit()
    assert {row['id'] for row in choices()}=={row['id'] for row in initial}
    assert query.filter(options.BusinessOption.name.in_(names)).count()==0
    assert not db.new and not db.dirty
    # 已经添加过的同名选项只展示一次；管理人员停用后不再回填。
    created=options.create('payment_account',options.Add(name='luu中行'),db,actor)
    active=choices()
    assert len(active)==2
    assert next(row for row in active if row['name']=='LUU中行')['id']==created['id']
    options.change('payment_account',UUID(created['id']),options.Change(revision=1,active=False),db,actor)
    assert [row['name'] for row in choices()]==['LUU招行']
    apply_migration(db.connection())
    assert [row['name'] for row in choices()]==['LUU招行']


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
def test_luu_accounts_roundtrip_in_price_and_payment(environment,monkeypatch,module):
    db,(actor,*_)=environment
    names=['LUU中行','LUU招行']
    payments=[dict(stage_type=stage,actual_amount='20',payment_method=method,
                   payment_timing=dict(date='2026-12-17'))
              for stage,method in zip(['deposit','mid'],names)]
    registration=dict(confirmation=dict(is_paid=True,payment_option='deposit'),payments=payments)
    if module=='translation':
        from tests.test_translation_payments import project
        from translation_payment_service import PaymentWrite,read
        from routers.translation_payments import write
        order=project(db,actor)
        write(order.id,PaymentWrite(version=read(db,order)['version'],**registration),db,actor)
        saved=read(db,order)
    elif module=='interpretation':
        from tests.test_interpretation_payment_registration import seed
        import interpretation_customer_finance as finance
        _,_,_,order,data=seed(environment,monkeypatch)
        finance.save(db,actor,'project',order.id,finance.FinanceWrite(**data,payment_registration=registration))
        saved=finance.context(db,'project',order.id)['payload']['payment_registration']
    else:
        from tests.test_business_finance_workspace import seed
        import business_finance as finance
        monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
        _,annotation,recruitment=seed(db)
        order=annotation if module=='annotation' else recruitment
        data=finance.read(module,order.id,db,actor)['payload']
        data['payment_registration']=registration
        finance.put(module,order.id,finance.Write.model_validate(data),db,actor)
        saved=finance.read(module,order.id,db,actor)['payload']['payment_registration']
    assert [row['payment_method'] for row in saved['payments']]==names


def test_shared_persistence_normalization_and_actor(catalog):
    db,(actor,other,*_)=catalog
    first=options.create('payment_account',options.Add(name=' 演示ＡＢＣ '),db,actor)
    duplicate=options.create('payment_account',options.Add(name='演示abc'),db,other)
    assert first['id']==duplicate['id'] and first['created_by']==str(actor.id)
    assert first['created_at'].isoformat().endswith('+08:00')
    assert any(row['id']==first['id'] for row in options.listing('payment_account',False,db,other)['items'])
    assert options.create('consultation_failure_reason',options.Add(name='演示abc'),db,other)['id']!=first['id']
    assert len(options.history('payment_account',UUID(first['id']),db,actor)['items'])==1


def test_disable_revision_import_and_history(catalog):
    db,(actor,*_)=catalog
    first=options.create('payment_account',options.Add(name='停用账户'),db,actor);key=UUID(first['id'])
    result=options.change('payment_account',key,options.Change(revision=1,active=False),db,actor)
    assert not result['active'] and result['revision']==2
    assert not any(row['id']==first['id'] for row in options.listing('payment_account',False,db,actor)['items'])
    with pytest.raises(HTTPException) as conflict:options.create('payment_account',options.Add(name='停用账户'),db,actor)
    assert conflict.value.status_code==409
    imported=options.import_local('payment_account',options.Import(names=[{'name':'停用账户'},{'name':'新账户'},{'name':'新账户'}]),db,actor)
    assert imported=={'imported':1,'retained':1,'inactive':1}
    with pytest.raises(HTTPException) as stale:options.change('payment_account',key,options.Change(revision=1,active=True),db,actor)
    assert stale.value.status_code==409
    assert [row['action'] for row in options.history('payment_account',key,db,actor)['items']]==['disable','create']
    apply_migration(db.connection());db.expire_all()
    assert db.get(options.BusinessOption,key).active is False


def test_permission_read_only_and_manager(catalog,monkeypatch):
    db,(actor,*_)=catalog
    monkeypatch.setattr(options,'user_has_permission',lambda db,user,code:code=='projects:read')
    assert not options.listing('payment_account',False,db,actor)['can_add']
    with pytest.raises(HTTPException):options.create('payment_account',options.Add(name='无权新增'),db,actor)
    with pytest.raises(HTTPException):options.listing('payment_account',True,db,actor)
    monkeypatch.setattr(options,'user_has_permission',lambda db,user,code:code=='projects:write')
    row=options.create('payment_account',options.Add(name='有权新增'),db,actor)
    with pytest.raises(HTTPException):options.change('payment_account',UUID(row['id']),options.Change(revision=1,active=False),db,actor)


def test_api_validation_scope_and_missing_schema(catalog):
    db,(actor,*_)=catalog
    app=FastAPI();app.include_router(options.router)
    app.dependency_overrides[options.get_db]=lambda:db
    app.dependency_overrides[options.get_current_user]=lambda:actor
    with TestClient(app) as client:
        for name in ['', ' ', '__add_payment_account__','a'*51,'a\x01b']:
            assert client.post('/business-options/payment_account',json={'name':name}).status_code==422
        assert client.get('/business-options/not_allowed').status_code==422
        assert client.patch(f'/business-options/payment_account/{uuid4()}',json={'revision':1,'active':False}).status_code==404
        options.BusinessOptionEvent.__table__.drop(db.connection())
        assert client.get('/business-options/payment_account').status_code==503
