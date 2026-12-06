"""继承结算设置的项目必须进入同一客户工作区；仅使用隔离 SQLite。"""
from uuid import uuid4
from copy import deepcopy
from tests.test_chat_participant_access import environment


def test_subclient_workspace_includes_minimal_and_explicit_finance(environment):
    from models import Client, SubClient
    from interpretation_models import InterpretationProject
    import interpretation_customer_finance as finance
    import interpretation_statement_workspace as workspace
    from tests.statement_materials_support import configure

    db, _ = environment
    configure(db)
    client = Client(id=uuid4(), client_code='INHERITED', client_name='隔离客户')
    db.add(client)
    db.flush()
    child = SubClient(id=uuid4(), parent_client_id=client.id,
                      sub_client_code='INHERITED-1', client_name='隔离子客户')
    db.add(child)
    db.flush()
    projects = []
    for index, payload in enumerate([
        {'settlement': {'statement_subject_key': 'shenzhen'}},
        {'_settlement_mode_explicit': True,
         'settlement': {'payment_method': 'sub_client', 'statement_subject_key': 'shenzhen'}},
    ]):
        project = InterpretationProject(id=uuid4(), order_no=f'IP-261126-{index+1:03}',
                                        project_name=f'隔离项目{index}', client_id=client.id,
                                        sub_client_id=child.id,
                                        project_status=['client_changed', 'initial_follow_up'][index])
        db.add(project)
        db.flush()
        db.add(finance.InterpretationCustomerFinance(project_id=project.id, revision=1, payload=payload))
        projects.append(project)
    db.commit()
    before = [deepcopy(finance.record(db, 'project', p.id).payload) for p in projects]
    # 从任何一个项目进入、未显式传模式时，也必须采用继承后的子客户模式。
    for project in projects:
        owner, customer, _, _, _, _, mode = workspace.context(db, project.id)
        assert mode == 'sub_client'
        items = workspace.candidates(db, owner, customer, mode, ['2026-11'])
        assert {item['id'] for item in items} == {str(p.id) for p in projects}
        assert {item['project_status'] for item in items} == {'client_changed', 'initial_follow_up'}
        assert not workspace.candidates(db, owner, customer, mode, ['2026-10'])
    assert [finance.record(db, 'project', p.id).payload for p in projects] == before
