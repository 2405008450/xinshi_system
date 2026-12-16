from uuid import uuid4
from sqlalchemy import create_engine, inspect, text
from tests.test_chat_participant_access import environment


def test_migration_creates_only_new_table_and_is_repeatable():
    from tools.apply_client_contact_company_wechat_migration import apply_migration
    engine = create_engine('sqlite://')
    with engine.begin() as c:
        c.execute(text('CREATE TABLE client_contact_person (id UUID PRIMARY KEY)'))
        apply_migration(c)
        apply_migration(c)
        assert set(inspect(c).get_table_names()) == {'client_contact_person', 'client_contact_person_company_wechat'}


def test_company_wechat_saved_reloaded_omission_preserved_and_permissions(environment):
    from models import Client, SubClient
    from schemas import ClientContactPersonInput
    from client_contact_people import replace_details, attach
    from client_contact_privacy import redact_client_contacts
    db, _ = environment
    client = Client(id=uuid4(), client_code='CL-WECHAT', client_name='演示公司', client_short_name='演示')
    sub = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code='CL-WECHAT.001', client_name='演示子客户', client_short_name='子客户')
    db.add_all([client, sub]); db.flush()
    for owner in (client, sub):
        replace_details(db, owner, [ClientContactPersonInput(name='Amanda', company_wechat='公司手机01')])
    db.commit()
    attach(db, clients=[client])
    for owner in (client, sub):
        assert owner.contact_people[0]['company_wechat'] == '公司手机01'
        replace_details(db, owner, [ClientContactPersonInput(name='Amanda', description='补充说明')])
    db.commit(); attach(db, clients=[client])
    assert client.contact_people[0]['company_wechat'] == '公司手机01'
    db.info['client_contacts_visible'] = False
    replace_details(db, client, [ClientContactPersonInput(name='Amanda', company_wechat='越权覆盖')])
    db.commit(); attach(db, clients=[client])
    assert client.contact_people[0]['company_wechat'] == '公司手机01'
    assert redact_client_contacts({'contact_people':client.contact_people})['contact_people'][0]['company_wechat'] == ''
    db.info['client_contacts_visible'] = True
    replace_details(db, client, [ClientContactPersonInput(name='Amanda', company_wechat='')])
    db.commit(); attach(db, clients=[client])
    assert client.contact_people[0]['company_wechat'] == ''
    assert sub.contact_people[0]['company_wechat'] == '公司手机01'
