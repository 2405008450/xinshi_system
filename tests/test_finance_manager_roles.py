from tests.test_chat_participant_access import environment
from tests.test_client_primary_managers import seed
import client_primary_managers as service


def test_finance_roles_keep_registration_and_include_all_parent_owners_and_children(environment,monkeypatch):
    db,users=environment;client,sub,projects=seed(db,users)
    a,b,c=users
    service.save(db,'client',client.id,service.Change(revision=0,action='adjust',manager_ids=[c.id],reason='显示角色验收'),a);db.commit()
    calls=[];original=service.responsibility_states
    def states(*args,**kwargs):calls.append(1);return original(*args,**kwargs)
    monkeypatch.setattr(service,'responsibility_states',states)
    rows=[{'id':module,'client_id':str(client.id),'client_manager_name':a.full_name,'children':[{'id':module+'-child','client_manager':b.full_name}]} for module in service.MODELS]
    rows.append({'id':'sub-only','sub_client_id':str(sub.id),'client_manager':a.full_name})
    service.attach_finance_manager_roles(db,rows)
    for row in rows:
        assert set(row['client_primary_manager_names'])=={b.full_name,c.full_name}
        assert a.full_name not in row['client_primary_manager_names']
        assert '项目登记经理：'+a.full_name in row['manager_roles']
    for row in rows[:-1]:
        assert row['client_manager_name']==a.full_name
        assert row['children'][0]['client_manager']==b.full_name
        assert set(row['children'][0]['client_primary_manager_names'])=={b.full_name,c.full_name}
    service.attach_finance_manager_roles(db,rows)
    assert len(calls)==1
