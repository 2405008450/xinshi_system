from uuid import uuid4
from decimal import Decimal
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from test_chat_participant_access import environment
import recruitment_candidate_salary as salary
import business_finance as finance


def test_salary_is_separate_revisioned_and_audited(environment):
    from recruitment_models import RecruitmentCandidate
    db,(user,*_)=environment
    candidate=RecruitmentCandidate(id=uuid4(),project_id=uuid4(),candidate_name='隔离薪资测试')
    db.add(candidate);db.commit()
    assert salary.read(candidate.id,db)['revision']==0
    saved=salary.save(candidate.id,salary.SalaryWrite(revision=0,monthly_salary='12345.67',annual_salary='150000'),db,user)
    assert saved['monthly_salary']=='12345.67' and saved['revision']==1 and saved['updated_at'].endswith('+08:00')
    with pytest.raises(HTTPException) as conflict:salary.save(candidate.id,salary.SalaryWrite(revision=0),db,user)
    assert conflict.value.status_code==409
    row=db.get(salary.RecruitmentCandidateSalary,candidate.id)
    assert len(row.history)==1 and row.history[0]['actor_id']==str(user.id)


def test_salary_migration_only_creates_new_table(environment):
    from sqlalchemy import inspect
    from tools.apply_recruitment_salary_migration import apply_migration
    db,_=environment
    salary.RecruitmentCandidateSalary.__table__.drop(db.connection())
    before=set(inspect(db.connection()).get_table_names())
    apply_migration(db.connection());apply_migration(db.connection())
    assert set(inspect(db.connection()).get_table_names())-before=={'recruitment_candidate_salary'}


def test_salary_multiple_headcount_and_legacy_percentage():
    project=SimpleNamespace(position_title='工程师',service_fee_type='annual_salary_rate',service_fee_amount=None,service_fee_rate=Decimal('20'),service_fee_multiplier=None,service_fee_currency='CNY',headcount_min=3,headcount_max=5,tax_prices=None)
    data=finance.initial('recruitment',project)
    assert data['rates'][0]['quantity']==3 and data['salary_multiplier']=='0.2'
    data['salary_basis']='100000';data['salary_multiplier']='0.25';data['rates'][0]['quantity']=2
    data['rates'][0]['tax_prices']={'unit_price_incl_tax':'999999'}
    actual=finance.normalized('recruitment',project,data)
    assert actual['rates'][0]['amount']=='25000.00' and actual['rates'][0]['tax_prices'] is None
    assert finance.totals(actual)['totals']=={'CNY':'50000.00'}
    data.pop('salary_period');data.pop('salary_multiplier');data['salary_basis']='300000'
    assert finance.normalized('recruitment',project,data)['rates'][0]['amount']=='60000.0'


def test_new_category_time_is_not_replaced_on_retry(environment):
    import work_report_custom_categories as categories
    db,(user,*_)=environment
    first=categories.save_path(db,user,'管理工作','隔离新增时间测试')
    again=categories.save_path(db,user,'管理工作','隔离新增时间测试')
    assert first['created_at']==again['created_at'] and first['created_at'].isoformat().endswith('+08:00')
    assert db.query(categories.ReportCustomCategory).filter_by(user_id=user.id,path_key='管理工作::隔离新增时间测试').count()==1


def test_deadline_uses_conversation_scope_and_utc8(environment,monkeypatch):
    from datetime import datetime
    from models import TranslationProject
    from routers.chat_sessions import conversation_deadline_context
    import chat_project_views
    db,(user,*_)=environment
    row=TranslationProject(id=uuid4(),order_no='TP-DEADLINE',project_name='隔离交稿时间',language_pair='英语→中文；日语→中文',customer_deadline_time=datetime(2026,12,1,15,30))
    db.add(row);db.commit()
    calls=[]
    def context(*args):
        calls.append(args)
        return {'project':{'type':'translation','id':str(row.id)}}
    monkeypatch.setattr(chat_project_views,'work_report_context',context)
    result=conversation_deadline_context('translation',row.id,db,user)
    assert result['deadline']=='2026-12-01T15:30:00+08:00' and calls[0][1]==user
    assert result['order_no']=='TP-DEADLINE'
    assert result['project_name']=='隔离交稿时间'
    assert result['language_pair']=='英语→中文；日语→中文'
    monkeypatch.setattr(chat_project_views,'work_report_context',lambda *_:{'project':None})
    assert conversation_deadline_context('discussion',uuid4(),db,user)=={'applicable':False}


def test_translation_heading_loads_parent_and_subclient_short_names(environment, monkeypatch):
    from models import Client, SubClient, TranslationProject
    from routers.chat_sessions import conversation_deadline_context
    import chat_project_views
    db, (user, *_) = environment
    client = Client(id=uuid4(), client_code='C-HEADER', client_name='母客户全称', client_short_name='母客户')
    sub = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code='SC-HEADER', client_name='子客户全称', client_short_name='子客户')
    row = TranslationProject(id=uuid4(), order_no='TP-HEADER', project_name='标题测试', client_id=client.id, sub_client_id=sub.id)
    db.add_all([client, sub, row]); db.commit()
    monkeypatch.setattr(chat_project_views, 'work_report_context', lambda *_: {'project': {'type': 'translation', 'id': str(row.id)}})
    for kind in ['translation', 'discussion']:
        result = conversation_deadline_context(kind, row.id, db, user)
        assert result['client_short_name'] == '母客户'
        assert result['sub_client_short_name'] == '子客户'
    row.sub_client_id = None; db.commit(); db.expire(row, ['sub_client'])
    assert conversation_deadline_context('translation', row.id, db, user)['sub_client_short_name'] is None
