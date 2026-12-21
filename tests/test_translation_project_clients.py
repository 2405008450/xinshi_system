from types import SimpleNamespace
from uuid import uuid4
import pytest
from tests.test_translation_direction_children import case
from tests.test_chat_participant_access import environment

from crud import _attach_project_client_fields, _resolve_or_create_project_sub_client


@pytest.mark.parametrize('on_create', [True, False])
@pytest.mark.parametrize('name', ['仅填写全称的子客户有限公司', '长名称子客户' * 30])
def test_full_sub_client_name_without_short_name_is_saved_and_reloaded(case, on_create, name):
    from models import Client, SubClient
    from schemas import TranslationProjectCreate, TranslationProjectUpdate
    db, actor, crud = case
    parent = Client(client_code='CL-TEST-001', client_name='母客户全称', client_short_name='母客户')
    db.add(parent); db.commit()
    payload = dict(client_id=parent.id, sub_client_name=f'  {name}  ')
    root = crud.create_translation_project(db, TranslationProjectCreate(
        project_name='子客户回归.docx', created_by=actor.id,
        **(payload if on_create else dict(client_id=parent.id))), order_no='TP-261113-991')
    if not on_create:
        root = crud.update_translation_project(db, root.id, TranslationProjectUpdate(**payload), actor_user_id=actor.id)
    identifier = root.id
    db.expire_all()
    saved = crud.get_translation_project(db, identifier)
    assert saved.sub_client_id is not None
    assert saved.sub_client_name == name
    assert saved.sub_client_short_name == name[:100]
    assert saved.sub_client.parent_client_id == parent.id
    # 相同母客户下再次提交同一全称，应复用关联，不能重复新建。
    crud.update_translation_project(db, identifier, TranslationProjectUpdate(
        client_id=parent.id, sub_client_id=None, sub_client_name=name), actor_user_id=actor.id)
    assert db.query(SubClient).filter_by(parent_client_id=parent.id).count() == 1


def test_translation_project_response_keeps_parent_and_sub_client_separate():
    parent = SimpleNamespace(
        client_name="母客户全称",
        client_short_name="母客户",
        client_code="CL-001",
        client_manager="母客户旧联系人",
        manager_contact="parent@example.com",
    )
    sub_client = SimpleNamespace(
        client_name="子客户全称",
        client_short_name="子客户",
        sub_client_code="CL-001.001",
        client_manager="子客户旧联系人",
        manager_contact="sub@example.com",
    )
    project = SimpleNamespace(client=parent, sub_client=sub_client)

    _attach_project_client_fields(project)

    assert project.client_name == "母客户全称"
    assert project.client_short_name == "母客户"
    assert project.client_code == "CL-001"
    assert project.client_manager is None
    assert project.manager_contact == "parent@example.com"
    assert project.sub_client_name == "子客户全称"
    assert project.sub_client_short_name == "子客户"
    assert project.sub_client_code == "CL-001.001"


def test_translation_manager_and_contact_are_independent_in_project_views(environment):
    from crud import get_translation_project, get_translation_project_by_no, get_translation_projects
    from models import Client, TranslationProject
    from project_client_manager import apply
    from translation_list_projection import parse_fields, project_items
    from translation_project_contact import TranslationProjectContact

    db, (owner, member, _) = environment
    client = Client(id=uuid4(), client_name='甲公司', client_short_name='甲', client_manager=owner.full_name)
    projects = [TranslationProject(id=uuid4(), order_no=f'TP-261101-00{n}', project_name='测试',
                                   created_by=owner.id, client_id=client.id) for n in (1, 2, 3)]
    legacy, registered, cleared = projects
    db.add_all([client, *projects, *(TranslationProjectContact(project_id=p.id, contact_name='客户代表') for p in projects)])
    db.flush()
    for project in (registered, cleared):
        apply(db, 'translation', project, owner.id, None, owner.id, creating=True)
        apply(db, 'translation', project, member.id, '调整', owner.id)
    apply(db, 'translation', cleared, None, '移除', owner.id)
    db.commit()
    db.expunge_all()

    def result(fields='clientManager,clientManagerId,contactName', **filters):
        columns = parse_fields(fields)
        return project_items(db, get_translation_projects(db, list_fields=columns, **filters), columns)

    rows = result(sort='client_manager_asc')
    assert [r['client_manager'] for r in rows] == [member.full_name, None, None]
    assert [r['client_manager_id'] for r in rows] == [member.id, None, None]
    assert all(r['contact_name'] == '客户代表' for r in rows)
    assert result(fields='clientManagerId', order_no=registered.order_no)[0]['client_manager_id'] == member.id
    assert result(keyword=owner.full_name) == []
    assert [r['id'] for r in result(keyword=member.full_name)] == [registered.id]
    assert result(field_filters={'client_manager': {'op': 'contains', 'value': owner.full_name}}) == []
    assert {r['id'] for r in result(field_filters={'client_manager': {'op': 'is_empty'}})} == {legacy.id, cleared.id}
    assert len(result(field_filters={'contact_name': {'op': 'contains', 'value': '客户代表'}})) == 3
    assert get_translation_project(db, legacy.id).client_manager is None
    assert get_translation_project_by_no(db, cleared.order_no).client_manager is None
    assert get_translation_project(db, registered.id).client_manager == member.full_name
    assert db.get(Client, client.id).client_manager == owner.full_name


def test_translation_export_separates_employee_name_from_customer_contacts():
    from io import BytesIO
    from openpyxl import load_workbook
    from translation_project_export_service import translation_projects_to_xlsx
    record = dict(order_no='TP-261101-011', client_manager=None, contact_name='客户代表', manager_contact='external@example.org')

    def exported(visible):
        book = load_workbook(BytesIO(translation_projects_to_xlsx([[record]], contacts_visible=visible)))
        headers, values = book['母订单'].values
        return dict(zip(headers, values))

    public = exported(True)
    assert public['客户经理'] == '未登记'
    assert public['客户联系人'] == record['contact_name']
    assert public['客户联系方式'] == record['manager_contact']
    assert '客户经理联系方式' not in public
    restricted = exported(False)
    assert restricted['客户经理'] == '未登记'
    assert '客户联系方式' not in restricted and '客户联系人' not in restricted


def test_translation_creation_and_edits_do_not_copy_the_other_role(case):
    from models import AppUser, Client
    from project_client_manager import ProjectClientManagerChange
    from schemas import TranslationProjectCreate, TranslationProjectUpdate
    from client_contact_people import ClientContactPerson

    db, actor, crud = case
    colleague = db.query(AppUser).filter_by(username='member').one()
    client = Client(client_code='CL-TEST-002', client_name='乙公司', client_short_name='乙', client_manager='旧值')
    db.add(client)
    db.commit()
    project = crud.create_translation_project(db, TranslationProjectCreate(
        project_name='分离回归.docx', created_by=actor.id, client_id=client.id, contact_name='甲方代表',
        client_manager_id=colleague.id, client_manager_change_reason='委派专员',
    ), order_no='TP-261113-992')
    assert (project.client_manager_id, project.contact_name) == (colleague.id, '甲方代表')
    project = crud.update_translation_project(db, project.id, TranslationProjectUpdate(
        contact_name='乙方代表'), actor_user_id=actor.id)
    assert (project.client_manager_id, project.contact_name) == (colleague.id, '乙方代表')
    assert db.query(ProjectClientManagerChange).filter_by(project_id=project.id).count() == 1
    project = crud.update_translation_project(db, project.id, TranslationProjectUpdate(
        client_manager_id=None, client_manager_change_reason='暂未指定'), actor_user_id=actor.id)
    assert project.client_manager is None and project.client_manager_id is None
    assert project.contact_name == '乙方代表'
    assert db.get(Client, client.id).client_manager == '旧值'
    assert {row.contact_name for row in db.query(ClientContactPerson).filter_by(client_id=client.id)} == {'甲方代表', '乙方代表'}


def test_translation_project_response_allows_parent_without_sub_client():
    parent = SimpleNamespace(
        client_name="母客户全称",
        client_short_name="母客户",
        client_code="CL-001",
        client_manager=None,
        manager_contact=None,
    )
    project = SimpleNamespace(client=parent, sub_client=None)

    _attach_project_client_fields(project)

    assert project.client_short_name == "母客户"
    assert project.sub_client_name is None
    assert project.sub_client_short_name is None
    assert project.sub_client_code is None


def test_translation_project_response_falls_back_to_sub_client_short_name():
    parent = SimpleNamespace(
        client_name="Parent full name",
        client_short_name="Parent",
        client_code="CL-001",
        client_manager=None,
        manager_contact=None,
    )
    sub_client = SimpleNamespace(
        client_name="",
        client_short_name="Child",
        sub_client_code="CL-001.001",
    )
    project = SimpleNamespace(client=parent, sub_client=sub_client)

    _attach_project_client_fields(project)

    assert project.sub_client_name == "Child"


def test_manual_sub_client_name_reuses_match_under_current_parent(case):
    from models import Client, SubClient
    db, _, _ = case
    parent_id, existing_id = uuid4(), uuid4()
    db.add(Client(id=parent_id, client_code='CL-001', client_name='母客户', client_short_name='母客户'))
    db.add(SubClient(id=existing_id, parent_client_id=parent_id, sub_client_code='CL-001.001',
                     client_short_name='子客户A', client_name='子客户A公司'))
    db.flush()
    resolved_id = _resolve_or_create_project_sub_client(db, parent_id, "  子客户A  ")
    assert resolved_id == existing_id
    assert db.query(SubClient).filter_by(parent_client_id=parent_id).count() == 1


def test_manual_sub_client_name_creates_pending_record(case):
    from models import Client, SubClient
    db, _, _ = case
    parent_id = uuid4()
    db.add(Client(id=parent_id, client_code='CL-001', client_name='母客户', client_short_name='母客户'))
    db.flush()
    resolved_id = _resolve_or_create_project_sub_client(db, parent_id, "新子客户", "新子客户有限公司")
    created = db.get(SubClient, resolved_id)
    assert created.id == resolved_id
    assert created.parent_client_id == parent_id
    assert created.sub_client_code == "CL-001.001"
    assert created.client_name == "新子客户有限公司"
    assert created.client_short_name == "新子客户"
    assert created.client_status == "pending"
