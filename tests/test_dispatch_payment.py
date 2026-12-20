from uuid import uuid4
from datetime import date
from decimal import Decimal
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from models import AppNotification
from recruitment_models import RecruitmentCandidate, RecruitmentProject
import recruitment_candidate_salary as salary
import recruitment_dispatch_payment as pay
from dispatch_salary import DispatchSalary
from tools.apply_dispatch_payment_migration import apply_migration

def test_payment(environment,monkeypatch):
    db,(user,*_)=environment
    pay.DispatchPayment.__table__.drop(db.connection(),checkfirst=True)
    apply_migration(db.connection())
    apply_migration(db.connection())
    project=RecruitmentProject(id=uuid4(),order_no='HP-261201-001',project_name='测试',project_subtype='全职外派',project_status='sourcing')
    person=RecruitmentCandidate(id=uuid4(),project_id=project.id,candidate_name='候选甲')
    db.add_all([project,person]);db.commit()
    plan=dict(mode='weekly',rate=500,quantity=4,overtime=dict(mode='rates',lines=[dict(rate=10,quantity=3),dict(rate=15,quantity=1,adjusted=20)]))
    saved=salary.save(person.id,salary.SalaryWrite(revision=0,dispatch_salary=plan),db,user)
    assert saved['monthly_salary']=='2050.00'
    request=pay.Request(revision=1,amount=2050,due=date(2027,1,1))
    with pytest.raises(HTTPException,match='子订单'):pay.request_payment(person.id,request,db,user)
    project.order_no+='.012'
    project.idempotency_key=f'dispatch-month:{uuid4()}:2026-12'
    db.commit()
    with pytest.raises(HTTPException,match='月薪'):pay.request_payment(person.id,request.model_copy(update={'amount':1}),db,user)
    result=pay.request_payment(person.id,request,db,user)
    assert result['month']=='2026-12' and not result['paid']
    with pytest.raises(HTTPException,match='已申请'):pay.request_payment(person.id,request,db,user)
    with pytest.raises(HTTPException,match='已申请'):salary.save(person.id,salary.SalaryWrite(revision=1,dispatch_salary=plan),db,user)
    monkeypatch.setattr(pay,'require_hr',lambda *_:None)
    import notification_ws
    monkeypatch.setattr(notification_ws,'dispatch_personal_message',lambda *_:None)
    uid=db.query(pay.DispatchPayment).one().id
    result=pay.update_payment(uid,pay.Status(paid=True,revision=1),db,user)
    assert result['paid_at'].endswith('+08:00')
    pay.update_payment(uid,pay.Status(paid=True,revision=2),db,user)
    assert db.query(AppNotification).filter_by(recipient_user_id=user.id,notification_type='dispatch_paid').count()==1
    assert salary.read(person.id,db)['payment']['paid']

def test_amount():
    assert DispatchSalary(mode='monthly',rate=3000,overtime=dict(mode='total',total=100)).amount()==3100
    assert DispatchSalary(mode='daily',rate=200,quantity=20,overtime=dict(mode='multiplier',base=30,multiplier=1.5,quantity=3)).amount()==Decimal('4135')


def test_customer_salary_separate_and_child_inherits_people(environment,monkeypatch):
    from sqlalchemy import event
    import business_finance as finance
    from recruitment_service import dispatch_options,create_dispatch_child
    from models import Client, SubClient
    db,(user,*_)=environment
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    @event.listens_for(db, 'before_flush')
    def fill_ids(session,*_):
        for obj in session.new:
            if hasattr(obj,'id') and obj.id is None and obj.__table__.c.id.default is None:obj.id=uuid4()
    client=Client(id=uuid4(),client_code='TEST-CLIENT',client_name='模拟',client_short_name='模拟')
    child=SubClient(id=uuid4(),parent_client_id=client.id,sub_client_code='sub',client_name='模拟二')
    project=RecruitmentProject(id=uuid4(),order_no='HP-261202-001',project_name='测试',project_subtype='全职外派',project_status='sourcing',
                               client_id=client.id,sub_client_id=child.id,client_manager_id=user.id)
    person=RecruitmentCandidate(id=uuid4(),project_id=project.id,candidate_name='甲',stage='onboarded')
    other=RecruitmentCandidate(id=uuid4(),project_id=project.id,candidate_name='乙',stage='screening')
    db.add_all([client,child,project,person,other]);db.commit()
    salary.save(person.id,salary.SalaryWrite(revision=0,dispatch_salary=dict(mode='monthly',rate=4100)),db,user)
    data=finance.record(db,'recruitment',project.id).payload
    assert data['settlement']['payment_method']=='individual'
    data['rates'][0].update(amount=1,quantity=1,dispatch_salary=dict(mode='weekly',rate=2000,quantity=4,overtime=dict(mode='rates',lines=[dict(rate=100,quantity=3)])))
    finance.save_finance('recruitment',project.id,finance.Write.model_validate(data),db,user)
    db.commit()
    view=finance.context(db,'recruitment',project)
    assert view['settlement_mode']=='individual'
    assert Decimal(view['billing_totals']['CNY'])==8300
    assert Decimal(view['candidate_salaries'][0]['monthly_salary'] or view['candidate_salaries'][1]['monthly_salary'])==4100
    person.actual_onboard_date=other.actual_onboard_date=date(2026,12,1)
    db.commit()
    db.info.pop('recruitment_pricing_candidates',None)
    draft=finance.record(db,'recruitment',project.id).payload
    draft.pop('invoice',None)
    with pytest.raises(HTTPException,match='逐人'):
        finance.save_finance('recruitment',project.id,finance.Write.model_validate(draft),db,user)
    draft['rates'][0]['salary_candidate_ids']=[person.id]
    draft['rates'].append(dict(currency='CNY',quantity=1,salary_candidate_ids=[other.id],dispatch_salary=dict(mode='daily',rate=300,quantity=20,overtime=dict(mode='total',total=200))))
    finance.save_finance('recruitment',project.id,finance.Write.model_validate(draft),db,user)
    db.commit()
    assert finance.context(db,'recruitment',project)['billing_totals']=={'CNY':'14500.00'}
    import incoming_payments
    assert not any(item['module']=='recruitment' for item in incoming_payments.candidates(db,user,client.id))
    fixed=finance.record(db,'recruitment',project.id).payload
    fixed.pop('invoice',None)
    fixed['settlement']['tax_basis']='incl_tax'
    fixed['rates']=[dict(currency='CNY',quantity=1,salary_candidate_ids=[item.id],
                         tax_prices=dict(unit_price_incl_tax=value,unit_price_excl_tax=value-100,total_incl_tax=99999))
                    for item,value in ((other,6000),(person,8000))]
    finance.save_finance('recruitment',project.id,finance.Write.model_validate(fixed),db,user)
    db.commit()
    reopened=finance.context(db,'recruitment',project)
    assert reopened['billing_totals']=={'CNY':'14000.00'}
    assert reopened['totals_excl_tax']=={'CNY':'13800.00'}
    assert reopened['payload']['rates'][0]['salary_candidate_ids']==[str(other.id)]
    assert reopened['dispatch_cycle']['months']==3
    with pytest.raises(HTTPException,match='付款周期'):
        finance.save_settlement('recruitment',project.id,finance.SettlementWrite(revision=reopened['revision'],payment_method='special'),db,user)
    from datetime import datetime, timezone, timedelta
    monkeypatch.setattr('recruitment_service.business_now',lambda:datetime(2026,9,1,tzinfo=timezone(timedelta(hours=8))))
    month=dispatch_options(db,project.id)[1]['months'][0]
    result=create_dispatch_child(db,project.id,month,None,user.id)
    roster=db.query(RecruitmentCandidate).filter_by(project_id=result['id']).all()
    assert len(roster)==2
    copied=next(p for p in roster if p.candidate_name=='甲')
    assert copied.candidate_name=='甲' and copied.id!=person.id
    assert salary.read(copied.id,db)['monthly_salary'] is None

    import business_finance_source as source
    import interpretation_statement_workspace as workspace
    ids=[result['id']]
    for _ in range(3):
        month=dispatch_options(db,project.id)[1]['months'][0]
        ids.append(create_dispatch_child(db,project.id,month,dispatch_options(db,project.id)[1]['previous'],user.id)['id'])
    for uid in ids:
        draft=finance.record(db,'recruitment',uid).payload
        draft['rates']=[dict(currency='CNY',quantity=1,amount=50,salary_candidate_ids=[p.id]) for p in db.query(RecruitmentCandidate).filter_by(project_id=uid)]
        draft['settlement']['tax_basis']='legacy'
        finance.save_finance('recruitment',uid,finance.Write.model_validate(draft),db,user)
    db.commit()
    parent=finance.read('recruitment',project.id,db,user)
    assert parent['dispatch_summary']['total']=={'CNY':'400.00'}
    assert [[i['id'] for i in u['items']] for u in parent['dispatch_cycle']['units']]==[list(map(str,ids[:3])),[str(ids[3])]]
    assert [i['month'] for i in parent['dispatch_cycle']['units'][0]['items']]==['2026-09','2026-10','2026-11']
    assert len(finance.invoice_scope(db,'recruitment',ids[0])['items'])==3
    amounts=[Decimal(str(item['amount'])) for item in incoming_payments.candidates(db,user,client.id) if item['module']=='recruitment']
    assert sorted(amounts)==[100,300]
    assert parent['dispatch_summary']['unpaid']=={'CNY':'400.00'}
    cycle=finance.save_cycle(ids[0],finance.CycleWrite(months=2,revision=0),db,user)
    assert len(cycle['units'][0]['items'])==2
    from tests.statement_materials_support import configure
    configure(db)
    token=source.MODULE.set('recruitment')
    try:
        monkeypatch.setattr(workspace.finance,'permission',lambda *_:None)
        view=workspace.read(ids[1],'individual',[],db,user)
        assert [row['id'] for row in view['candidates']]==list(map(str,ids[:2]))
        board=workspace.write(ids[1],workspace.Write(action='generate',mode='individual',revision=view['revision'],months=[month]),db,user)
        assert board['documents'][0]['statement']['totals']=={'CNY':'200.00'}
        with pytest.raises(HTTPException,match='已有对账单'):
            finance.save_cycle(project.id,finance.CycleWrite(months=1,revision=1),db,user)
        workspace.write(ids[1],workspace.Write(action='set_status',mode='individual',revision=board['revision'],
            board_id=board['documents'][0]['id'],data={'status':'void'}),db,user)
        assert finance.save_cycle(project.id,finance.CycleWrite(months=12,revision=1),db,user)['months']==12
    finally:
        source.MODULE.reset(token)
