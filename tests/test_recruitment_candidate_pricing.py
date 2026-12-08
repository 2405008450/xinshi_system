from uuid import uuid4
from decimal import Decimal
import pytest
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed
import business_finance as finance
from recruitment_candidate_salary import RecruitmentCandidateSalary,SalaryWrite,save as save_salary
from recruitment_candidate_pricing import bind
from recruitment_models import RecruitmentCandidate


def test_groups_reference_live_salary_and_count_each_person_once(environment,monkeypatch):
    db,(user,*_)=environment
    monkeypatch.setattr('interpretation_customer_finance.user_has_permission',lambda *_:True)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    _,_,project=seed(db)
    people=[]
    for name,monthly,annual,currency in [('甲',2000,24000,'CNY'),('乙',2000,None,'CNY'),('丙',3000,36000,'USD')]:
        person=RecruitmentCandidate(id=uuid4(),project_id=project.id,candidate_name=name,stage='onboarded')
        db.add(person);db.flush()
        db.add(RecruitmentCandidateSalary(candidate_id=person.id,monthly_salary=monthly,annual_salary=annual,currency=currency,revision=1))
        people.append(person)
    db.commit()
    value=finance.context(db,'recruitment',project)
    payload=finance.record(db,'recruitment',project.id).payload;payload.update(salary_pricing=True,salary_period='monthly',salary_multiplier='0.5')
    payload['settlement']['tax_basis']='incl_tax'
    # 老项目未绑定候选人时，由其薪资派生组数和人数。
    result=finance.put('recruitment',project.id,finance.Write.model_validate(payload),db,user)
    assert len(result['payload']['rates'])==2
    assert sum(row['quantity'] for row in result['payload']['rates'])==3
    assert result['totals_incl_tax']=={'CNY':'2000.00','USD':'1500.00'}
    assert set(next(row for row in result['payload']['rates'] if row['currency']=='CNY')['salary_candidate_ids'])=={str(p.id) for p in people[:2]}
    # 同一组中的甲改按年薪，乙继续月薪；其他候选人的币种、倍数保留。
    payload={k:v for k,v in result['payload'].items() if k in finance.Write.model_fields};first=next(row for row in payload['rates'] if row['currency']=='CNY')
    first['salary_candidate_ids']=[str(people[1].id)]
    payload['rates'].append({**first,'salary_candidate_ids':[str(people[0].id)],'salary_period':'annual'})
    result=finance.put('recruitment',project.id,finance.Write.model_validate(payload),db,user)
    assert len(result['payload']['rates'])==3
    assert result['totals_incl_tax']=={'CNY':'13000.00','USD':'1500.00'}
    # 候选人薪资保存后，下次读取财务及开票总价直接采用新值。
    save_salary(people[0].id,SalaryWrite(revision=1,monthly_salary=2000,annual_salary=30000,currency='CNY'),db,user)
    value=finance.context(db,'recruitment',project)
    assert value['totals_incl_tax']['CNY']=='16000.00'
    assert finance.invoice_scope(db,'recruitment',project.id)['totals']['CNY']=='16000.00'
    assert {p['name'] for p in value['candidate_salaries']}=={'甲','乙','丙'}
    import business_finance_source as source
    token=source.MODULE.set('recruitment')
    try:lines=source.lines(project,value['payload'],'incl_tax')
    finally:source.MODULE.reset(token)
    assert all(row['project_name']==project.position_title for row in lines)
    assert len(lines)==3 and sum(Decimal(str(row['quantity'])) for row in lines)==3
    assert any('年薪' in row['language_pair'] for row in lines)
    assert all('薪资类型' in row['language_pair'] for row in lines)
    assert {row['basis'] for row in lines}=={'月薪 × 0.5倍','年薪 × 0.5倍'}


def test_missing_salary_is_pending_and_duplicate_person_is_rejected():
    people=[dict(id='a',name='甲',monthly_salary=None,annual_salary=None,currency='CNY')]
    payload=dict(salary_pricing=True,salary_period='monthly',salary_basis=99999,salary_multiplier='.5',rates=[])
    row=bind(payload,people)['rates'][0]
    assert row['salary_basis'] is None and row['quantity']==1
    payload['rates']=[dict(salary_candidate_ids=['a']),dict(salary_candidate_ids=['a'])]
    with pytest.raises(ValueError,match='重复计费'):bind(payload,people)


def test_currency_and_zero_salary_are_preserved():
    people=[dict(id='a',name='甲',monthly_salary='0',annual_salary=None,currency='USD'),dict(id='b',name='乙',monthly_salary=None,annual_salary='120000',currency='CNY')]
    result=bind(dict(salary_pricing=True,salary_period='monthly',salary_multiplier='1',rates=[]),people)
    assert [(row['salary_period'],row['salary_basis'],row['currency']) for row in result['rates']]==[('monthly','0','USD'),('annual','120000','CNY')]


def test_unonboarded_candidates_never_contribute_fees():
    payload=dict(salary_pricing=True,salary_period='monthly',salary_multiplier='1',rates=[dict(salary_candidate_ids=['old'],salary_group=True,salary_basis='99999')])
    pending=dict(id='a',name='未入职',monthly_salary='80000',annual_salary=None,currency='CNY',onboarded=False)
    assert bind(payload,[pending])['rates']==[]
    pending['onboarded']=True
    assert bind(payload,[pending])['rates'][0]['salary_candidate_ids']==['a']


def test_onboarding_accepts_either_actual_date_or_stage(environment):
    from datetime import date
    from recruitment_candidate_pricing import candidates
    db,_=environment;project_id=uuid4()
    db.add_all([RecruitmentCandidate(id=uuid4(),project_id=project_id,candidate_name='状态入职',stage='onboarded'),RecruitmentCandidate(id=uuid4(),project_id=project_id,candidate_name='日期入职',stage='screening',actual_onboard_date=date(2026,12,8)),RecruitmentCandidate(id=uuid4(),project_id=project_id,candidate_name='未入职',stage='screening')]);db.commit()
    assert {person['name']:person['onboarded'] for person in candidates(db,[project_id])[project_id]}=={'状态入职':True,'日期入职':True,'未入职':False}
