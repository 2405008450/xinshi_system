from datetime import date
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest


def test_all_owners_receive_one_summary_each_and_inactive_users_are_skipped(monkeypatch):
    import crud
    from resource_arrangement_notifications import create_arrangement_notifications, dispatch_arrangement_notifications
    import notification_ws
    a,b,inactive=uuid4(),uuid4(),uuid4()
    cells=[NS(platform_name='账号一',owners=[{'id':str(a),'name':'甲'},{'id':str(b),'name':'乙'}],targets=[{'label':'粤语'}],role_tags=['客服'],remarks='执行要求'),
           NS(platform_name='账号二',owners=[{'id':str(a),'name':'甲'},{'id':str(inactive),'name':'停用'}],targets=[],role_tags=[],remarks='')]
    class Query:
        def filter(self,*args):return self
        def all(self):return [NS(id=a),NS(id=b)]
    db=NS(info={},query=lambda *_:Query())
    calls=[]
    def create(db,recipients,**kwargs):
        calls.append((recipients,kwargs))
        return [NS(id=uuid4(),notification_type=kwargs['notification_type'])]
    monkeypatch.setattr(crud,'create_notifications_for_users',create)
    day=NS(id=uuid4(),work_date=date(2026,12,14),remarks='每日说明')
    actor=NS(full_name='统筹',username='manager')
    sent=[]
    monkeypatch.setattr(notification_ws,'dispatch_personal_message',lambda uid,payload:sent.append((uid,payload)))
    create_arrangement_notifications(db,day,actor,cells)
    assert len(calls)==2 and not sent
    assert calls[0][0]==[a] and '账号一' in calls[0][1]['content'] and '账号二' in calls[0][1]['content']
    assert '粤语' in calls[0][1]['content'] and '每日说明' in calls[0][1]['content']
    assert all(call[1]['commit'] is False for call in calls)
    dispatch_arrangement_notifications(db)
    assert {uid for uid,_ in sent}=={a,b}
    assert all(payload['notification']['created_at'].endswith('+08:00') for _,payload in sent)
    dispatch_arrangement_notifications(db)
    assert len(sent)==2


def test_save_service_notifies_changes_but_not_identical_save(monkeypatch):
    import resource_arrangement_service as service
    import resource_arrangement_notifications as notices
    from resource_development_schemas import ArrangementWrite
    owner,platform=uuid4(),uuid4()
    day=NS(id=uuid4(),revision=1,work_date=date(2026,12,14),remarks='')
    actor=NS(id=uuid4())
    cell=NS(platform_id=platform,owners=[{'id':str(owner),'name':'甲'}],owner_id=owner,owner_name='甲',targets=[],role_tags=[],projects=[],remarks='',completed=False)
    class DB:
        def get(self,*args):return NS(id=platform,kind='platform',name='测试账号')
        def flush(self):pass
    db=DB()
    for name in ['lock_writes','check_day_revision','require_daily_editor','audit']:
        monkeypatch.setattr(service,name,lambda *args,**kwargs:None)
    monkeypatch.setattr(service,'get_day',lambda *args,**kwargs:day)
    monkeypatch.setattr(service,'get_cells',lambda *args:[cell])
    monkeypatch.setattr(service,'snapshot',lambda obj:dict(vars(obj)))
    monkeypatch.setattr(service,'normalize_targets',lambda *args:[])
    monkeypatch.setattr(service,'normalize_projects',lambda *args:[])
    calls=[]
    monkeypatch.setattr(notices,'create_arrangement_notifications',lambda db,day,user,cells:calls.append(list(cells)))
    request=lambda remarks:ArrangementWrite(revision=day.revision,cells=[{'platform_id':platform,'owner_ids':[owner],'remarks':remarks}])
    service.save_arrangement(db,actor,day.work_date,request(''))
    assert calls==[]
    service.save_arrangement(db,actor,day.work_date,request('变更备注'))
    assert len(calls)==1 and calls[0]==[cell]
    service.save_arrangement(db,actor,day.work_date,request('变更备注'))
    assert len(calls)==1
    service.save_arrangement(db,actor,day.work_date,ArrangementWrite(revision=day.revision,cells=[],remarks='新的每日备注'))
    assert len(calls)==2 and calls[-1]==[cell]


@pytest.mark.parametrize('endpoint',['save_day','assign_request_date'])
def test_route_pushes_only_after_commit_and_not_when_commit_fails(monkeypatch,endpoint):
    from routers import resource_arrangements as route
    events=[]
    db=NS(commit=lambda:events.append('commit'))
    day=NS()
    monkeypatch.setattr(route,'save_arrangement',lambda *args:day)
    monkeypatch.setattr(route,'assign_request',lambda *args:day)
    monkeypatch.setattr(route,'read_arrangement',lambda *args:{})
    monkeypatch.setattr(route,'dispatch_arrangement_notifications',lambda db:events.append('push'))
    def call():
        if endpoint=='save_day':route.save_day(date(2026,12,14),None,db,None)
        else:route.assign_request_date(uuid4(),date(2026,12,14),None,db,None)
    call()
    assert events==['commit','push']
    events.clear()
    def fail():raise RuntimeError('failed')
    db.commit=fail
    with pytest.raises(RuntimeError):call()
    assert events==[]
