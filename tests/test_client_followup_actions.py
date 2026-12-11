from datetime import date, timedelta
from datetime import datetime, timezone
from pydantic import ValidationError
from uuid import UUID, uuid4
import pytest
from fastapi import HTTPException
from models import Client
from tests.test_chat_participant_access import environment
from client_followup_actions import (
    ActionWrite, ItemWrite, create_action, add_client, save_item, read_action, read_item_history, list_actions,
    FollowUpActionItem, FollowUpActionHistory, ActionUpdate, update_action, read_action_history,
    PlanWrite, LeaderWrite, MatchWrite, match_clients, save_plan,
    delete_action, list_deleted_actions, deleted_action_detail, FollowUpActionDeletion,
    FollowUpAction, FollowUpActionPlan,
)
from client_followups import read_followups, create_followup, FollowUpWrite
from tools.apply_client_followup_actions_migration import apply_migration


@pytest.mark.parametrize('region,indices',[('all',list(range(10))),('1',[4,5,6]),('2',[0,1]),('3',[2,3]),('4',[7,8,9])])
def test_clear_clients_by_region_preserves_archives_and_history(environment,region,indices):
    from client_followup_actions import clear_clients, ClearClientsWrite
    from client_followups import ClientFollowUp
    db,users=environment
    clients=[Client(id=uuid4(),client_code='CLEAR-'+str(i),client_name='清空测试'+str(i),client_short_name=f'清空{i:02d}') for i in range(10)]
    db.add_all(clients);db.commit()
    action_id=uuid4();create_action(ActionWrite(id=action_id,action_description='区域清空回归'),db=db,user=users[0])
    for client in clients:add_client(action_id,client.id,db=db,user=users[0])
    data=read_action(action_id,db=db,user=users[0]);items=data['items']
    node_ids=[uuid4() for _ in range(4)]
    leaders=[LeaderWrite(id=node_ids[0],user_id=users[0].id),LeaderWrite(id=node_ids[1],user_id=users[1].id),LeaderWrite(id=node_ids[2],user_id=users[2].id),LeaderWrite(id=node_ids[3],user_id=users[2].id,parent_id=node_ids[0])]
    assignments={items[i]['id']:node_ids[target] for i,target in enumerate([0,3,1,2])}
    plan=save_plan(action_id,PlanWrite(revision=data['plan']['revision'],nodes=leaders,assignments=assignments),db=db,user=users[0])
    for row in items:save_item(action_id,UUID(row['id']),ItemWrite(revision=1,content='保留跟进原文',followed_on=date(2026,12,10),followed_by='预选人'),db=db,user=users[0])
    create_followup(clients[0].id,FollowUpWrite(id=uuid4(),content='独立跟进记录',followed_on=date(2026,12,10)),db=db,user=users[0])
    current=read_action(action_id,db=db,user=users[0]);targets={UUID(items[i]['id']):2 for i in indices}
    with pytest.raises(HTTPException) as conflict:
        clear_clients(action_id,ClearClientsWrite(region=region,plan_revision=plan['revision'],item_revisions={key:1 for key in targets}),db=db,user=users[0])
    assert conflict.value.status_code==409;db.rollback()
    result=clear_clients(action_id,ClearClientsWrite(region=region,plan_revision=plan['revision'],item_revisions=targets),db=db,user=users[1])
    assert result['removed_count']==len(indices) and len(result['items'])==10-len(indices)
    assert db.query(Client).filter(Client.id.in_([client.id for client in clients])).count()==10
    assert result['plan']['nodes']==current['plan']['nodes']
    assert not set(map(str,targets)).intersection(result['plan']['assignments'])
    assert db.query(ClientFollowUp).count()==11-len(indices)
    history=read_action_history(action_id,db=db)['items']
    cleared=next(event for event in history if event['before'] and event['before'].get('kind')=='clear_clients')
    assert {row['item_id'] for row in cleared['before']['clients']}==set(map(str,targets))
    assert all(row['content']=='保留跟进原文' for row in cleared['before']['clients'])
    assert cleared['actor_name']==users[1].full_name and cleared['created_at'].endswith('+08:00')
    assert db.query(FollowUpActionHistory).filter(FollowUpActionHistory.item_id.in_(targets)).count()==0
    assert len(history)>=len(indices)*2+2  # original add/edit events plus plan and clear
    removed_client=UUID(items[indices[0]]['client_id'])
    add_client(action_id,removed_client,db=db,user=users[0])
    assert len(read_action(action_id,db=db,user=users[0])['items'])==11-len(indices)


def test_postgresql_locks_only_action_or_item_not_nullable_join(environment):
    """SQLite ignores row locks; inspect real endpoint queries using the PostgreSQL dialect."""
    from sqlalchemy import event
    from sqlalchemy.dialects import postgresql

    db, users = environment
    locked_sql = []

    def capture_lock(state):
        if getattr(state.statement, '_for_update_arg', None) is not None:
            sql = str(state.statement.compile(dialect=postgresql.dialect()))
            if 'FROM client_follow_up_action ' in sql or 'FROM client_follow_up_action_item ' in sql:
                locked_sql.append(sql)

    event.listen(db, 'do_orm_execute', capture_lock)
    try:
        client = Client(id=uuid4(), client_code='LOCK-C', client_name='加锁回归客户')
        db.add(client); db.commit()
        action_id = uuid4()
        create_action(ActionWrite(id=action_id, action_description='加锁回归行动'), db=db, user=users[0])
        matched = match_clients(action_id, MatchWrite(names=['加锁回归']), db=db)['items'][0]
        assert matched['candidates'][0]['id'] == str(client.id)
        item = add_client(action_id, client.id, db=db, user=users[0])
        assert add_client(action_id, client.id, db=db, user=users[0]) == item
        save_item(action_id, UUID(item['id']), ItemWrite(revision=1, content='确认加入后填写',
            followed_on=date(2026,12,10), followed_by='跟进人'), db=db, user=users[0])
        update_action(action_id, ActionUpdate(revision=1, responsible_id=users[0].id,
            action_description='修改后的说明'), db=db, user=users[0])
        delete_action(action_id, db=db, user=users[0])
    finally:
        event.remove(db, 'do_orm_execute', capture_lock)
    assert locked_sql
    targets = set()
    for sql in locked_sql:
        assert 'LEFT OUTER JOIN' in sql  # the optional details/time records remain loaded
        target = sql.rsplit('FOR UPDATE OF ', 1)
        assert len(target) == 2, sql
        assert target[1] in {'client_follow_up_action', 'client_follow_up_action_item'}, sql
        targets.add(target[1])
    assert targets == {'client_follow_up_action', 'client_follow_up_action_item'}


def test_action_add_edit_history_and_customer_sync(environment):
    db, users = environment
    apply_migration(db.connection()); apply_migration(db.connection())
    client = Client(id=uuid4(), client_code='ACTION-C', client_name='客户全称', client_short_name='客户简称')
    db.add(client); db.commit()
    payload = ActionWrite(action_description='测试行动说明',id=uuid4(), action_date=date(2026,12,9), responsible_id=users[1].id)
    action = create_action(payload, db=db, user=users[0])
    assert create_action(payload, db=db, user=users[0])==action
    item = add_client(payload.id, client.id, db=db, user=users[0])
    assert add_client(payload.id, client.id, db=db, user=users[0])==item
    assert db.query(FollowUpActionItem).count()==1
    linked = read_followups(client.id,page=1,page_size=10,db=db,user=users[0])
    assert linked['total']==1
    assert linked['items'][0]['source']=='action' and linked['items'][0]['content']==''
    assert linked['items'][0]['action_id']==str(payload.id)
    assert linked['items'][0]['responsible_name']==(users[1].full_name or users[1].username)
    detail = read_action(payload.id, db=db, user=users[0])
    assert detail['responsible_id']==str(users[1].id)
    row = detail['items'][0]
    assert row['followed_on']==__import__('annotation_progress_time').business_now().date().isoformat() and row['followed_by']==(users[0].full_name or users[0].username)
    draft = ItemWrite(revision=1, customer_description='客户拟扩大合作',content='已发送方案',
                      followed_on=date(2026,12,8),followed_by='指定跟进人',planned_contact_id=users[2].id)
    item_id = db.query(FollowUpActionItem).one().id
    assert save_item(payload.id,item_id,draft,db=db,user=users[0])['revision']==2
    saved = read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['items'][0]
    assert saved['content']=='已发送方案' and saved['followed_by']==users[0].full_name
    assert saved['followed_on']==__import__('annotation_progress_time').business_now().date().isoformat()
    assert saved['customer_description']=='客户拟扩大合作'
    assert saved['planned_contact_name']==(users[2].full_name or users[2].username)
    assert read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['total']==1
    assert save_item(payload.id,item_id,draft,db=db,user=users[0])['revision']==2
    assert db.query(FollowUpActionHistory).filter_by(item_id=item_id).count()==2
    with pytest.raises(HTTPException) as error:
        save_item(payload.id,item_id,draft.model_copy(update={'content':'过期修改'}),db=db,user=users[1])
    assert error.value.status_code==409
    db.rollback()
    revised = draft.model_copy(update={'revision':2,'content':'已确认需求','followed_by':'修正跟进人'})
    save_item(payload.id,item_id,revised,db=db,user=users[1])
    events=read_item_history(payload.id,item_id,db=db)['items']
    assert events[0]['before']['content']=='已发送方案' and events[0]['after']['content']=='已确认需求'
    assert events[0]['actor_name']==(users[1].full_name or users[1].username)
    assert events[0]['created_at'].endswith('+08:00')
    assert events[0]['after']['planned_contact_id']==str(users[2].id)
    assert events[0]['after']['planned_contact_name']==(users[2].full_name or users[2].username)
    assert read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['items'][0]['content']=='已确认需求'
    page=list_actions(page=1,page_size=10,db=db,user=users[0])
    assert page['total']==1 and page['items'][0]['client_count']==1
    assert str(users[2].id) in {person['id'] for person in page['staff_options']}
    update_action(payload.id,ActionUpdate(revision=1,responsible_id=users[0].id),db=db,user=users[1])
    changes=read_action_history(payload.id,db=db)['items']
    assert changes[0]['before']['responsible_id']==str(users[1].id)
    assert changes[0]['after']['responsible_id']==str(users[0].id)
    assert read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['items'][0]['responsible_name']==(users[0].full_name or users[0].username)
    create_followup(client.id,FollowUpWrite(id=uuid4(),content='档案单独登记',followed_on=__import__('annotation_progress_time').business_now().date()+timedelta(days=1)),db=db,user=users[0])
    combined=read_followups(client.id,page=1,page_size=1,db=db,user=users[0])
    assert combined['total']==2 and combined['items'][0]['source']=='manual'
    assert read_followups(client.id,page=2,page_size=1,db=db,user=users[0])['items'][0]['source']=='action'
    other=Client(id=uuid4(),client_code='ACTION-OTHER',client_name='其他客户')
    db.add(other);db.commit()
    assert read_followups(other.id,page=1,page_size=10,db=db,user=users[0])['total']==0
    save_item(payload.id,item_id,revised.model_copy(update={'revision':3,'content':''}),db=db,user=users[0])
    cleared=read_followups(client.id,page=2,page_size=1,db=db,user=users[0])['items'][0]
    assert cleared['content']=='' and cleared['source']=='action'
    with pytest.raises(HTTPException):
        read_item_history(uuid4(),item_id,db=db)


def test_matching_confirmation_and_two_level_distribution(environment):
    db, users = environment
    from tools.apply_client_followup_action_plan_migration import apply_migration as migrate_plan
    migrate_plan(db.connection());migrate_plan(db.connection())
    clients=[Client(id=uuid4(),client_code='MATCH-'+str(i),client_name=name,client_short_name=short)
             for i,(name,short) in enumerate([('AABBCC','甲'),('AAB第二家公司','乙'),('AA BB','丙'),('文字百分号%公司','特殊_客户')])]
    db.add_all(clients);db.commit()
    action_id=uuid4()
    create_action(ActionWrite(action_description='测试行动说明',id=action_id),db=db,user=users[0])
    default_plan=read_action(action_id,db=db,user=users[0])['plan']
    assert default_plan['nodes'][0]['user_id']==str(users[0].id)
    assert list_actions(page=1,page_size=10,db=db,user=users[0])['items'][0]['first_level_names']==users[0].full_name
    matches=match_clients(action_id,MatchWrite(names=['aab','%','_','未找到']),db=db)['items']
    assert {row['id'] for row in matches[0]['candidates']}=={str(clients[0].id),str(clients[1].id)}
    assert len(matches[1]['candidates'])==len(matches[2]['candidates'])==1
    assert matches[3]['candidates']==[]
    assert read_action(action_id,db=db,user=users[0])['items']==[]  # 匹配不会自动加入
    add_client(action_id,clients[0].id,db=db,user=users[0])
    item=read_action(action_id,db=db,user=users[0])['items'][0]
    root,child=uuid4(),uuid4()
    nodes=[LeaderWrite(id=root,user_id=users[1].id),LeaderWrite(id=child,user_id=users[2].id,parent_id=root)]
    plan=save_plan(action_id,PlanWrite(revision=1,nodes=nodes,assignments={item['id']:child}),db=db,user=users[0])
    assert plan['assignments']=={item['id']:str(child)} and plan['revision']==2
    assert save_plan(action_id,PlanWrite(revision=1,nodes=nodes,assignments={item['id']:child}),db=db,user=users[0])==plan
    summary=list_actions(page=1,page_size=10,db=db,user=users[0])['items'][0]
    assert summary['first_level_names']==users[1].full_name and summary['second_level_names']==users[2].full_name
    assert read_action(action_id,db=db,user=users[0])['plan']==plan
    assert read_followups(clients[0].id,page=1,page_size=10,db=db,user=users[0])['total']==1
    with pytest.raises(HTTPException) as err:
        save_plan(action_id,PlanWrite(revision=0,nodes=nodes,assignments={}),db=db,user=users[0])
    assert err.value.status_code==409
    db.rollback()
    for bad_nodes,bad_assignments in [
        ([*nodes,LeaderWrite(id=uuid4(),user_id=users[0].id,parent_id=child)],{}),
        ([nodes[0],LeaderWrite(id=uuid4(),user_id=users[1].id)],{}),
        (nodes,{uuid4():root}),
        (nodes,{item['id']:uuid4()}),
    ]:
        with pytest.raises(HTTPException) as err:
            save_plan(action_id,PlanWrite(revision=1,nodes=bad_nodes,assignments=bad_assignments),db=db,user=users[0])
        assert err.value.status_code==422
        db.rollback()
    cleared=save_plan(action_id,PlanWrite(revision=2,nodes=[],assignments={}),db=db,user=users[1])
    assert cleared['revision']==3 and cleared['assignments']=={}
    assert read_action(action_id,db=db,user=users[0])['items'][0]['id']==item['id']
    events=read_action_history(action_id,db=db)['items']
    event=next(row for row in events if row['after'].get('kind')=='plan' and row['after']['revision']==3)
    assert event['before']['assignments']=={item['id']:str(child)}
    assert event['after']['client_names'][item['id']]=='甲'
    second=uuid4()
    create_action(ActionWrite(action_description='测试行动说明',id=second,leaders=nodes),db=db,user=users[0])
    initial=read_action(second,db=db,user=users[0])['plan']
    assert initial['revision']==1 and len(initial['nodes'])==2


def test_delete_preserves_snapshot_and_blocks_all_edits(environment):
    db, users = environment
    from tools.apply_client_followup_action_deletion_migration import apply_migration as migrate
    migrate(db.connection());migrate(db.connection())
    client=Client(id=uuid4(),client_code='DELETED-C',client_name='原客户全称',client_short_name='原简称')
    db.add(client);db.commit()
    action_id=uuid4()
    create_action(ActionWrite(action_description='测试行动说明',id=action_id),db=db,user=users[0])
    add_client(action_id,client.id,db=db,user=users[0])
    item=read_action(action_id,db=db,user=users[0])['items'][0]
    payload=ItemWrite(revision=1,content='删除前跟进',customer_description='客户情况',followed_on=date(2026,12,10),followed_by='跟进人')
    save_item(action_id,UUID(item['id']),payload,db=db,user=users[0])
    root=uuid4()
    save_plan(action_id,PlanWrite(revision=1,nodes=[LeaderWrite(id=root,user_id=users[1].id)],assignments={item['id']:root}),db=db,user=users[0])
    result=delete_action(action_id,db=db,user=users[1])
    assert result['deleted_by_name']==users[1].full_name and result['deleted_at'].endswith('+08:00')
    assert delete_action(action_id,db=db,user=users[2])==result
    assert db.query(FollowUpActionDeletion).count()==1
    assert list_actions(page=1,page_size=10,db=db,user=users[0])['total']==0
    assert read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['total']==0
    records=list_deleted_actions(page=1,page_size=10,db=db)
    assert records['total']==1 and records['items'][0]['client_count']==1
    content=deleted_action_detail(action_id,db=db)['snapshot']
    assert content['items'][0]['content']=='删除前跟进'
    assert content['plan']['assignments']=={item['id']:str(root)} and content['history']
    client.client_short_name='后续改名';db.commit()
    assert deleted_action_detail(action_id,db=db)['snapshot']['items'][0]['client_short_name']=='原简称'
    operations=[lambda:read_action(action_id,db=db,user=users[0]),
        lambda:add_client(action_id,client.id,db=db,user=users[0]),
        lambda:save_item(action_id,UUID(item['id']),payload.model_copy(update={'revision':2}),db=db,user=users[0]),
        lambda:save_plan(action_id,PlanWrite(revision=1),db=db,user=users[0]),
        lambda:update_action(action_id,ActionUpdate(revision=1,responsible_id=users[2].id),db=db,user=users[0]),
        lambda:create_action(ActionWrite(action_description='测试行动说明',id=action_id),db=db,user=users[0])]
    for operation in operations:
        with pytest.raises(HTTPException) as error:operation()
        assert error.value.status_code in (404,409)
        db.rollback()


def test_legacy_action_gets_stable_default_leader_without_writing(environment):
    db, users=environment
    from annotation_progress_time import business_now
    action_id=uuid4()
    db.add(FollowUpAction(id=action_id,action_date=date(2026,12,10),responsible_id=users[0].id,
        responsible_name=users[0].full_name,created_by_name=users[0].full_name,created_at=business_now()))
    db.commit()
    first=read_action(action_id,db=db,user=users[0])['plan']
    assert first['nodes'][0]['user_id']==str(users[0].id)
    assert read_action(action_id,db=db,user=users[0])['plan']==first
    assert db.get(FollowUpActionPlan,action_id) is None
    assert list_actions(page=1,page_size=10,db=db,user=users[0])['items'][0]['first_level_names']==users[0].full_name


def test_action_description_and_followup_time_audit(environment, monkeypatch):
    db, users=environment
    from tools.apply_client_followup_details_migration import apply_migration
    apply_migration(db.connection());apply_migration(db.connection())
    with pytest.raises(ValidationError):ActionWrite(id=uuid4(),action_description='   ')
    action_id=uuid4()
    create_action(ActionWrite(id=action_id,action_name='十二月行动',action_description=' 本次行动说明 '),db=db,user=users[0])
    data=read_action(action_id,db=db,user=users[0])
    assert data['action_name']=='十二月行动' and data['action_description']=='本次行动说明'
    update_action(action_id,ActionUpdate(revision=1,responsible_id=users[0].id,action_name='新名称',action_description='新说明'),db=db,user=users[1])
    assert read_action_history(action_id,db=db)['items'][0]['after']['action_name']=='新名称'
    client=Client(id=uuid4(),client_code='TIME-C',client_name='时间客户',client_short_name='时间客户')
    db.add(client);db.commit();add_client(action_id,client.id,db=db,user=users[0])
    row=read_action(action_id,db=db,user=users[0])['items'][0]
    assert row['followed_at'].endswith('+08:00')
    from annotation_progress_time import BUSINESS_TIMEZONE
    clock=[datetime(2026,12,10,20,15,tzinfo=BUSINESS_TIMEZONE)]
    monkeypatch.setattr('client_followup_actions.business_now',lambda:clock[0])
    payload=ItemWrite(revision=1,content='改期联系',followed_on=date(2026,12,10),followed_by='修正跟进人',followed_at=datetime(2026,12,10,18,30,tzinfo=timezone.utc))
    save_item(action_id,UUID(row['id']),payload,db=db,user=users[1])
    result=read_action(action_id,db=db,user=users[0])['items'][0]
    assert result['followed_at']=='2026-12-10T20:15:00+08:00' and result['followed_on']=='2026-12-10'
    assert result['followed_by']==users[1].full_name
    event=next(item for item in read_item_history(action_id,UUID(row['id']),db=db)['items'] if item['before'] is not None and item['after']['content']==payload.content)
    assert event['before']['followed_at']==row['followed_at'] and event['after']['followed_by']==users[1].full_name
    assert event['actor_name']==users[1].full_name
    assert save_item(action_id,UUID(row['id']),payload,db=db,user=users[1])['revision']==2
    reference='![截图](screenshot://11111111-1111-4111-8111-111111111111)'
    attachment_payload=payload.model_copy(update={'revision':2,'content':'跟进附件 '+reference,'customer_description':'客户资料 '+reference})
    clock[0]=datetime(2026,12,11,0,5,tzinfo=BUSINESS_TIMEZONE)
    save_item(action_id,UUID(row['id']),attachment_payload,db=db,user=users[1])
    linked=read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['items'][0]
    assert linked['revision']==3 and linked['action_name']=='新名称' and linked['action_description']=='新说明'
    assert linked['customer_description']==attachment_payload.customer_description and linked['content']==attachment_payload.content
    assert linked['followed_at']=='2026-12-11T00:05:00+08:00' and linked['followed_on']=='2026-12-11'
    from_profile=ItemWrite(**{**linked,'content':'客户档案修改 '+reference})
    save_item(action_id,UUID(row['id']),from_profile,db=db,user=users[0])
    profile_result=read_action(action_id,db=db,user=users[0])['items'][0]
    assert profile_result['content']=='客户档案修改 '+reference and profile_result['followed_by']==users[0].full_name
    clock[0]=datetime(2026,12,12,12,0,tzinfo=BUSINESS_TIMEZONE)
    other_fields=ItemWrite(**{**profile_result,'customer_description':'只改客户情况','followed_by':'其他指定人','followed_on':'2026-12-01','followed_at':'2026-12-01T01:00:00+08:00'})
    response=save_item(action_id,UUID(row['id']),other_fields,db=db,user=users[1])
    assert response['followed_by']==users[0].full_name and response['followed_at']==profile_result['followed_at']
    assert response['followed_on']==profile_result['followed_on']
    with pytest.raises(ValidationError):ItemWrite(revision=1,followed_on=date(2026,12,10),followed_by='某人',followed_at=datetime(2026,12,10,10))
