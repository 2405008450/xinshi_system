from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from tests.test_chat_participant_access import environment


def test_migration():
    from tools.apply_development_project_migration import apply
    with create_engine('sqlite://').begin() as conn:
        assert apply(conn) == {'development_project': True, 'development_contract': True}
        assert not any(apply(conn).values())


def test_assignee_priority():
    from routers.development_projects import person_key
    people = [dict(name=name, username=name, departments=departments) for name,departments in [
        ('其他', []), ('Thomas', []), ('Ethan', []), ('技术人员', ['IT部']), ('赵震锋', [])]]
    assert [p['name'] for p in sorted(people, key=person_key)] == ['技术人员','赵震锋','Ethan','Thomas','其他']


def test_development(environment):
    from routers import development_projects as api
    from models import Client
    from client_cooperation_projects import client_project_groups
    import business_finance as finance
    import business_finance_source as source
    db, (actor, manager, worker) = environment
    from models import RolePermission, UserRole
    db.add(RolePermission(id=uuid4(), role_id=db.query(UserRole).filter_by(user_id=actor.id).first().role_id, permission_code='projects:write'))
    client = Client(id=uuid4(), client_short_name='研发', client_name='系统研发', client_code='DP')
    db.add(client)
    db.commit()
    assert len(api.options(db, actor)['types']) == 8
    data = api.ProjectWrite(client_id=client.id, client_manager_id=actor.id, project_manager_id=manager.id,
        assignee_id=worker.id, project_name='AI平台', project_subtype='AI应用服务', project_status='进行中',
        customer_consultation_time='2026-12-19T16:00:00Z', delivery_time='2026-12-25T12:00:00+08:00',
        update=dict(task='接口', percentage=60, content='联调'))
    from routers import customer_contracts as contracts
    assert contracts.update_contract(client.id, 'development', contracts.ContractWrite(revision=0, path='', files=[]), db, actor)['revision'] == 1
    assert contracts.get_contract(client.id, 'development', db)['revision'] == 1
    row = api.create(data, db, actor)
    assert contracts.project_contracts(client.id, 'development', page=1, page_size=10, db=db)['total'] == 0
    from consultation_project_link import get_project_consultation_link_status
    assert get_project_consultation_link_status(db, project_type='development', project_id=row['id']).order_no == row['order_no']
    assert row['order_no'].startswith('DP-') and row['order_no'].endswith('-001')
    uid = row['id']
    other = api.create(data, db, actor)
    assert other['order_no'].endswith('-002')
    assert api.page(keyword='研发 ai', demand_from=api.date(2026,12,20), skip=0, limit=1, db=db, user=actor)['total'] == 2
    assert client_project_groups(db, client.id)['groups'][0]['module'] == 'development'
    with pytest.raises(HTTPException):
        api.edit(uid, data, db, actor)
    data.revision = 1
    data.update.percentage = 20
    with pytest.raises(HTTPException):
        api.edit(uid, data, db, actor)
    data.update.reason = '需求变更'
    assert len(api.edit(uid, data, db, actor)['progress']) == 2
    item = finance.page('development', skip=0, limit=10, db=db, user=actor)['items'][-1]
    assert item['payload']['rates'][0]['unit'] == '项'
    write = finance.Write(revision=0, rates=[dict(direction='接口开发', unit='小时', quantity=3, amount=200)])
    finance.put('development', uid, write, db, actor)
    token = source.MODULE.set('development')
    try:
        import my_project_tasks, report_project_picker
        assert my_project_tasks.search(db, worker, 'development')['total'] == 2
        assert report_project_picker.search(db, '开发/AI项目', 'ai', 1, 20)['total'] == 2
        import business_quotations
        import interpretation_statement_workspace as statements
        import project_statistics
        import translation_revenue
        from datetime import date
        assert business_quotations.read('development', uid, db, actor)['document']['title'] == '开发/AI服务报价单'
        import project_customer_finance
        import invoice_settlement_units
        from client_cohort import order_records
        assert project_customer_finance.read_page('development',client.id,skip=0,limit=1,db=db,user=actor)['total'] == 2
        assert len(order_records(db,[client.id])) == 2
        invoice_settlement_units.ledger(db,actor,'development',client_id=client.id)
        finance.ledger('development', only_mine=False, manager_ids=[], db=db, user=actor)
        statements.read(uid, months=[], db=db, user=actor, manager_ids=[])
        project_statistics.report(db, 'development', start=date(2026,1,1), end=date(2026,12,31), all_dates=True)
        assert len(translation_revenue.other_entries(db, 'development', client.id, {}, date.min, date.max)[0]) == 2
        entity = source.owner(db, uid)
        payload = source.record(db, uid).payload
        line = source.lines(entity, payload, 'legacy')[0]
        assert line['subtotal'] == '600.00' and line['received_date'] == '2026-12-20'
        preview = statements.preview(uid, months=[item['billing_month']],project_ids=[uid],db=db,user=actor)
        assert preview['statement']['title'] == '开发/AI对账单'
    finally:
        source.MODULE.reset(token)
    with pytest.raises(HTTPException):
        api.delete(uid, 2, db, actor)
    assert api.delete(other['id'], 1, db, actor)['ok']
