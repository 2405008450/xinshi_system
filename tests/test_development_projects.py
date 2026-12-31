from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from tests.test_chat_participant_access import environment


def test_migration():
    from tools.apply_development_project_migration import apply
    with create_engine('sqlite://').begin() as conn:
        assert apply(conn) == {'development_project': True, 'development_contract': True, 'development_project_member': True}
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


@pytest.mark.parametrize("inline", [False, True])
def test_confirm_development_consultation(environment, inline):
    from routers import consultations as api
    from models import Client, Consultation, RolePermission, UserRole
    from development_models import DevelopmentProject
    from crud import create_consultation

    db, (actor, manager, worker) = environment
    from sqlalchemy import event

    @event.listens_for(db, "before_flush")
    def supply_sqlite_uuid(session, context, instances):
        for obj in session.new:
            if isinstance(obj, Consultation) and not obj.id:
                obj.id = uuid4()

    role = db.query(UserRole).filter_by(user_id=actor.id).first()
    db.add(RolePermission(id=uuid4(), role_id=role.role_id, permission_code="projects:write"))
    client = Client(id=uuid4(), client_short_name="研发", client_name="系统研发", client_code="DP")
    db.add(client)
    db.commit()
    source = api.ConsultationCreate(
        consultation_type="开发/AI项目" if inline else "development", client_id=client.id,
        contact_name="张先生", consultation_description="测试需求", client_source="网站",
        consultation_method="phone", consultation_time="2026-12-20T10:00:00+08:00",
        source_keyword="AI", editor_id=actor.id, sales_person_id=actor.id,
    )
    uid = create_consultation(db, source, actor=actor).id if inline else None
    preview = api.preview_consultation_confirmation(api.ConsultationConfirmationPreviewRequest(
        consultation_id=uid, consultation_type=source.consultation_type, client_id=client.id,
    ), db, actor)
    assert preview["order_no"].startswith("DP-")
    fields = api.ConsultationConfirmationFields(
        expected_order_no=preview["order_no"], project_name="测试系统", supplementary_notes="需求说明",
        development=dict(client_manager_id=actor.id, project_manager_ids=[manager.id, actor.id],
                         assignee_ids=[worker.id, manager.id], project_subtype="行业系统开发项目",
                         customer_consultation_time=source.consultation_time,
                         delivery_time="2026-12-21T12:00:00+08:00"),
    )

    def submit():
        if inline:
            return api.update_confirmed_consultation(uid, api.UpdateConfirmedConsultationRequest(
                confirmation=fields), db, actor)
        return api.create_confirmed_consultation(api.CreateConfirmedConsultationRequest(
            consultation=source, confirmation=fields), db, actor, "create-development-test")

    if inline:
        with pytest.raises(HTTPException, match="确认建项窗口"):
            api.update_consultation_endpoint(uid, api.ConsultationUpdate(status="success"), db, actor)
    fields.expected_order_no = "DP-stale"
    with pytest.raises(HTTPException) as exc:
        submit()
    assert exc.value.status_code == 409
    assert not db.query(Consultation).filter_by(status="success").count()
    assert not db.query(DevelopmentProject).count()
    fields.expected_order_no = preview["order_no"]
    result = submit()
    assert result["consultation"].status == "success"
    assert result["consultation"].development_project_id == result["project_id"]
    response = api.ConsultationConfirmationResponse.model_validate(result)
    assert response.consultation.linked_project_order_no == preview["order_no"]
    assert submit()["project_id"] == result["project_id"]
    if inline:
        with pytest.raises(HTTPException, match="不能修改为其他咨询类型"):
            api.update_consultation_endpoint(uid, api.ConsultationUpdate(consultation_type="招聘项目"), db, actor)
        retry = api.UpdateConfirmedConsultationRequest(
            consultation=api.ConsultationUpdate(remarks="编辑咨询"),
            confirmation=api.ConsultationConfirmationFields(expected_order_no=result["order_no"]),
        )
        assert api.update_confirmed_consultation(uid, retry, db, actor)["project_id"] == result["project_id"]
    project = db.query(DevelopmentProject).one()
    assert project.order_no == preview["order_no"]
    assert project.client_id == client.id and project.assignee_id == worker.id
    assert project.team_ids('project_manager') == [manager.id, actor.id]
    assert project.team_ids('assignee') == [worker.id, manager.id]
    assert project.project_name == "测试系统" and project.remarks == "需求说明"
    assert project.project_status == "待启动" and project.project_manager_id == manager.id



def test_multiple_development_members(environment):
    import my_project_tasks
    from models import Client
    from development_models import DevelopmentProjectMember
    from routers import development_projects as api
    from pydantic import ValidationError
    db, (owner, second, third) = environment
    client = Client(id=uuid4(), client_short_name="研发", client_name="系统研发", client_code="DP")
    db.add(client)
    db.commit()
    data = dict(client_id=client.id, client_manager_id=owner.id, project_name="应用",
                project_manager_ids=[owner.id, second.id, second.id], assignee_ids=[owner.id, third.id],
                project_subtype="AI应用服务", project_status="待启动",
                customer_consultation_time="2026-12-20T10:00:00+08:00", delivery_time="2026-12-21T12:00:00+08:00",
                update=dict(task="研发", percentage=20, content="设计"))
    with pytest.raises(ValidationError):
        api.ProjectWrite(**{**data, "assignee_ids": []})
    row = api.create(api.ProjectWrite(**data), db, owner)
    uid = row["id"]
    db.expire_all()
    row = api.detail(uid, db, owner)
    assert row["project_manager_ids"] == [owner.id, second.id]
    assert row["assignee_ids"] == [owner.id, third.id]
    assert row["project_manager"] == "owner、member"
    assert row["progress"][0]["assignee_ids"] == [str(owner.id), str(third.id)]
    for person in [second, third]:
        assert my_project_tasks.search(db, person, "development")["total"] == 1
    def count(**filters):
        return api.page(skip=0, limit=10, db=db, user=owner, **filters)["total"]
    assert count(project_manager_id=second.id, assignee_id=third.id) == 1
    assert count(project_manager_ids=f"{owner.id},{second.id}", assignee_ids=str(third.id)) == 1
    assert count(project_manager_id=third.id) == 0
    data.update(revision=1, project_manager_ids=[second.id, owner.id], assignee_ids=[owner.id, third.id])
    row = api.edit(uid, api.ProjectWrite(**data), db, owner)
    assert row["project_manager_ids"] == [second.id, owner.id]
    assert row["assignee_ids"] == [owner.id, third.id]
    data.update(revision=2, assignee_ids=[owner.id])
    api.edit(uid, api.ProjectWrite(**data), db, owner)
    assert count(assignee_id=third.id) == 0
    assert my_project_tasks.search(db, third, "development")["total"] == 0
    api.delete(uid, 3, db, owner)
    assert not db.query(DevelopmentProjectMember).count()
