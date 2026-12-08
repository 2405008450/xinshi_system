"""四类单价关联回归；仅使用隔离 SQLite，不连接业务库。"""
from decimal import Decimal
from sqlalchemy import create_engine, inspect
from tests.test_chat_participant_access import environment
from tests.test_customer_translation_rates import context, item, write
from tests.test_customer_finance_sync import oral_setup, oral_rate, allowed
import customer_translation_rates as translation
import customer_finance_sync as sync
import interpretation_customer_finance as oral


def test_metadata_migration_is_repeatable():
    from tools.apply_pricing_scope_metadata_migration import apply_migration
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        apply_migration(connection)
        apply_migration(connection)
        assert inspect(connection).get_table_names()==['pricing_scope_metadata']


def test_translation_subtypes_separate_customer_prices_and_orders(environment,allowed):
    db,(user,*_)=environment
    client,root,child,leaf=context(db,user)
    root.service_content='翻译；校对'
    db.commit()
    write(db,user,root,leaf,[item(amount='1',project_subtype='翻译'),item(amount='2',project_subtype='校对')])
    saved=translation.order_rates(db,leaf)
    assert {row['project_subtype']:Decimal(row['amount']) for row in saved}=={'翻译':1,'校对':2}
    library=translation.library(db,client.id)
    assert len(library['items'])==2
    prices=[translation.RateInput(**{key:row[key] for key in translation.RateInput.model_fields if key in row}) for row in library['items']]
    next(price for price in prices if price.project_subtype=='翻译').amount=Decimal('3')
    translation.write_library(db,user,client.id,prices,library['version'])
    db.commit()
    result=translation.order_rates(db,leaf)
    assert {row['project_subtype']:Decimal(row['amount']) for row in result}=={'翻译':3,'校对':2}


def test_interpretation_same_direction_subtypes_do_not_overwrite(environment,allowed):
    db,(user,*_)=environment
    client,projects=oral_setup(db)
    for project,kind in zip(projects,['onsite','consecutive']):
        project.project_types=[kind]
        payload=oral.FinanceWrite(revision=0,rates=[{**oral_rate(100,3),'project_subtype':kind}])
        oral.save(db,user,'project',project.id,payload)
    before=oral.context(db,'client',client.id)
    oral.save(db,user,'client',client.id,oral.FinanceWrite(revision=before['revision'],rates=[{**oral_rate(250),'project_subtype':'onsite'},{**oral_rate(400),'project_subtype':'consecutive'}]))
    for project,amount in zip(projects,[250,400]):
        row=oral.record(db,'project',project.id).payload['rates'][0]
        assert Decimal(row['amount'])==amount
        assert Decimal(row['quantity'])==3


def test_recruitment_subtype_persists_and_reference_scope_isolated(environment):
    from tests.test_business_finance_workspace import seed
    from recruitment_schemas import RecruitmentProjectResponse
    from business_reference_prices import apply,key
    from recruitment_models import RecruitmentProject
    db,_=environment
    _,_,project=seed(db)
    project.project_subtype='全职猎头'
    db.commit();uid=project.id;db.expunge(project)
    project=db.get(RecruitmentProject,uid)
    assert project.project_subtype=='全职猎头'
    assert RecruitmentProjectResponse.model_fields['project_subtype']
    base={'direction':'工程师','currency':'CNY','unit':'人','amount':'10','project_subtype':'全职猎头'}
    other={**base,'project_subtype':'兼职猎头','amount':'90'}
    assert key('recruitment',base)!=key('recruitment',other)
    payload={'salary_pricing':False,'rates':[{**base,'quantity':'2'}]}
    assert apply('recruitment',payload,[other])==payload
    updated=apply('recruitment',payload,[{**base,'amount':'20'}])
    assert updated['rates'][0]['amount']=='20'
    assert updated['rates'][0]['quantity']=='2'
