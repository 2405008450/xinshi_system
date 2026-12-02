from uuid import uuid4
from decimal import Decimal

import pytest

import business_finance as finance
import business_finance_source as sources
import interpretation_customer_finance as oral
import interpretation_statement_workspace as workspace
from recruitment_models import RecruitmentProject
from models import Client
from tests.test_chat_participant_access import environment


def test_recruitment_month_merge_preserves_projects_amounts_and_history(environment,monkeypatch):
    db,(actor,*_)=environment
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    client=Client(id=uuid4(),client_code='CL-MERGE-RECRUIT',client_name='招聘月份合并测试客户')
    db.add(client);db.flush()
    projects=[]
    for month,amount in [('2026-10','1000.00'),('2026-11','2500.00')]:
        project=RecruitmentProject(id=uuid4(),client_id=client.id,order_no=f'RP-{month[2:4]}{month[5:7]}01-901',
            project_name=month+'招聘项目',position_title='工程师',service_fee_type='fixed',
            service_fee_currency='CNY',service_fee_amount=Decimal(amount),headcount_min=1,headcount_max=1)
        db.add(project);db.flush()
        payload=finance.initial('recruitment',project)
        payload['rates'][0]['quantity']='1'
        payload['settlement'].update(payment_method='monthly',billing_month=month)
        finance.append(db,'recruitment',project,payload,actor)
        projects.append(project)
    db.commit()
    before={str(item.id):finance.record(db,'recruitment',item.id).payload for item in projects}
    token=sources.MODULE.set('recruitment')
    try:
        first=workspace.write(projects[0].id,workspace.Write(revision=0,mode='monthly',action='generate',months=['2026-10']),db,actor)
        second=workspace.write(projects[0].id,workspace.Write(revision=first['revision'],mode='monthly',action='generate',months=['2026-11']),db,actor)
        ids=[item['id'] for item in second['documents'] if item['status']=='active']
        merged=workspace.write(projects[0].id,workspace.Write(revision=second['revision'],mode='monthly',action='merge',data={'board_ids':ids}),db,actor)
        active=[item for item in merged['documents'] if item['status']=='active']
        assert len(active)==1
        assert active[0]['months']==['2026-10','2026-11']
        assert active[0]['statement']['totals']=={'CNY':'3500.00'}
        assert {row['root_id'] for row in active[0]['statement']['rows']}==set(before)
        assert all(item['status']=='void' for item in merged['documents'] if item['id'] in ids)
        assert merged['history'][0]['action']=='merge'
        for month in ['2026-10','2026-11']:
            read=workspace.read(projects[0].id,mode='monthly',months=[month],db=db,user=actor)
            assert any(item['id']==active[0]['id'] and month in item['months'] for item in read['documents'])
        assert {str(item.id):finance.record(db,'recruitment',item.id).payload for item in projects}==before
    finally:
        sources.MODULE.reset(token)
