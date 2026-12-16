"""已分开选择的发票主体和对账单主体不会被其他单据入口相互覆盖。仅使用内存 SQLite。"""
from copy import deepcopy
from uuid import uuid4

import pytest

import business_finance as business
import interpretation_customer_finance as oral
import invoice_parties as invoices
import statement_subject_sync as statements
from finance_subject_sync import synchronize
from interpretation_finance_schemas import InterpretationInvoiceWrite
from models import Client, SubClient
from tests.test_chat_participant_access import environment
from tests.test_customer_finance_settings import read, write
from tests.test_customer_statements import project as translation
from tests.test_finance_subject_sync import seed, payload


@pytest.fixture
def account(environment, monkeypatch):
    db, users = environment
    db.autoflush = False
    monkeypatch.setattr(oral, 'user_has_permission', lambda *_: True)
    monkeypatch.setattr('permission_service.user_has_permission', lambda *_: True)
    client = Client(id=uuid4(), client_name='主体隔离客户', client_code='CL-PAIR')
    db.add(client)
    for key in invoices.SUBJECTS:
        if not db.get(invoices.OrganizationInvoiceSubject, key):
            db.add(invoices.OrganizationInvoiceSubject(key=key, data={}))
    db.commit()
    return db, users[0], client


def split(db, user, client):
    return write(db, user, client, read(db, user, client),
                 statement_subject_key='shanghai', invoice_subject_key='guangzhou')


def test_profile_first_save_link_and_explicit_clear_preserve_options(account):
    db, user, client = account

    def save(**changes):
        profile = invoices.profile(db, client.id)
        data = invoices.ClientProfileWrite(revision=profile['revision'], party={'title': '客户抬头'}, **changes)
        return invoices.update_profile(client.id, data, db, user)

    save(subject_key='guangzhou', subject_keys=['guangzhou', 'shenzhen'])
    assert statements.read(db, client.id) == 'guangzhou'
    current = split(db, user, client)
    save()
    assert invoices.profile(db, client.id)['subject_key'] == 'guangzhou'
    assert read(db, user, client)['subject_history'] == current['subject_history']
    cleared = save(subject_key=None)
    assert cleared['subject_key'] is None
    assert cleared['subject_keys'] == ['guangzhou', 'shenzhen']
    assert statements.read(db, client.id) == 'shanghai'
    assert read(db, user, client)['invoice_subject_key'] is None
    assert invoices.read_order_subject(translation(db, client).id, db, user)['subject_key'] is None


@pytest.mark.parametrize('module', ['interpretation', 'annotation', 'recruitment'])
def test_external_invoice_and_statement_updates_are_isolated(account, module):
    db, user, client = account
    projects = {name: seed(db, user, name, client) for name in ('interpretation', 'annotation', 'recruitment')}
    special = seed(db, user, module, client, '002', special=True)
    initial_special = deepcopy(payload(db, module, special))
    order = translation(db, client)
    invoices.store_order_invoice_selection(db, order.id, 'shenzhen', 'paper_normal', user.id)
    db.commit()
    current = split(db, user, client)
    project = projects[module]
    if module == 'interpretation':
        revision = oral.record(db, 'project', project.id).revision
        oral.put_invoice(project.id, InterpretationInvoiceWrite(revision=revision, subject_key='shenzhen'), db, user)
    else:
        revision = business.record(db, module, project.id).revision
        business.save_invoice(module, project.id, business.InvoiceWrite(revision=revision, subject_key='shenzhen'), db, user)
    assert statements.read(db, client.id) == 'shanghai'
    assert invoices.profile(db, client.id)['subject_key'] == 'shenzhen'
    assert invoices.read_order_subject(order.id, db, user)['order_subject_key'] == 'shenzhen'
    statements.write(db, user, client.id, 'guangzhou')
    db.commit()
    after = read(db, user, client)
    assert after['invoice_subject_key'] == 'shenzhen'
    assert after['statement_subject_key'] == 'guangzhou'
    assert len(after['subject_history']) == len(current['subject_history']) + 2
    assert invoices.read_order_subject(order.id, db, user)['order_subject_key'] == 'shenzhen'
    for name, item in projects.items():
        values = payload(db, name, item)
        assert values['settlement']['statement_subject_key'] == 'guangzhou'
        assert values['invoice']['subject_key'] == 'shenzhen'
    assert payload(db, module, special) == initial_special


def test_child_defaults_and_blank_parent_invoice_keep_independent_scope(account):
    db, user, client = account
    sub = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code='CL-PAIR.001', client_name='独立结算子客户')
    db.add(sub)
    db.flush()
    child = seed(db, user, 'recruitment', client, sub=sub)
    synchronize(db, user, client.id, 'shenzhen', sub.id, source='invoice')
    db.commit()
    before = deepcopy(payload(db, 'recruitment', child))
    current = split(db, user, client)
    write(db, user, client, current, invoice_subject_key=None)
    assert statements.read(db, client.id, sub.id) == 'shenzhen'
    assert invoices.profile(db, client.id, sub.id)['subject_key'] == 'shenzhen'
    assert payload(db, 'recruitment', child) == before
    for module in ('interpretation', 'annotation', 'recruitment'):
        new = seed(db, user, module, client, '002')
        if module == 'interpretation':
            assert oral.invoice_context(new, oral.record(db, 'project', new.id))['subject_key'] is None
        else:
            values = payload(db, module, new)
            assert values['settlement']['statement_subject_key'] == 'shanghai'
            assert not values.get('invoice', {}).get('subject_key')


def test_parent_invoice_profile_does_not_create_a_subject_for_an_independent_child(account):
    db, user, client = account
    child = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code='CL-PAIR.003', client_name='独立子客户')
    db.add(child)
    db.flush()
    project = seed(db, user, 'interpretation', client, sub=child)
    invoices.update_profile(client.id, invoices.ClientProfileWrite(
        revision=0, subject_key='guangzhou', party={'title': '母客户'}), db, user)
    assert statements.read(db, client.id, child.id) is None
    assert oral.invoice_context(project, oral.record(db, 'project', project.id))['subject_key'] is None


def test_translation_uses_actual_billing_party_and_preserves_invoice_on_statement_clear(account):
    from sub_client_finance import PeriodPartyWrite, write_period_party

    db, user, client = account
    child = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code='CL-PAIR.002', client_name='分期子客户')
    db.add(child)
    db.flush()
    parent_order = translation(db, client, '001', month='2026-11')
    child_order = translation(db, client, '002', month='2026-12')
    for order in (parent_order, child_order):
        order.sub_client_id = child.id
        invoices.store_order_invoice_selection(db, order.id, 'shenzhen', 'paper_normal', user.id)
    db.commit()
    write_period_party(db, child.id, PeriodPartyWrite(
        month='2026-11', party='client', expected_party='sub_client'), user)
    split(db, user, client)
    statements.write(db, user, client.id, None)
    db.commit()
    assert read(db, user, client)['statement_subject_key'] is None
    assert invoices.read_order_subject(parent_order.id, db, user)['order_subject_key'] == 'guangzhou'
    assert invoices.read_order_subject(child_order.id, db, user)['order_subject_key'] == 'shenzhen'
    data = invoices.OrderInvoiceSelectionsWrite(items=[dict(project_id=parent_order.id, revision=2,
                                                            subject_key='shenzhen', invoice_type='paper_normal')])
    invoices.update_order_selections(data, db, user)
    assert statements.read(db, client.id) is None
    assert invoices.profile(db, client.id)['subject_key'] == 'shenzhen'
    assert invoices.profile(db, client.id, child.id)['subject_key'] is None


@pytest.mark.parametrize('module', ['interpretation', 'annotation', 'recruitment'])
def test_project_statement_subject_uses_majority_but_keeps_the_actual_project_choice(account, module):
    from tests.test_customer_settlement_choices import _add
    db, user, client = account
    other = [name for name in ('interpretation', 'annotation', 'recruitment') if name != module]
    for number, name in enumerate(other, 1):
        _add(db, name, client.id, number, {
            'revision': 1, 'rates': [], 'settlement': {'statement_subject_key': 'shanghai'},
            '_project_settlement_choices': {'statement_subject_key': 'shanghai'},
        })
    db.commit()
    project = seed(db, user, module, client)

    def update(key):
        values = deepcopy(payload(db, module, project))
        values['settlement']['statement_subject_key'] = key
        model = oral.FinanceWrite if module == 'interpretation' else business.Write
        if module == 'interpretation':
            values['revision'] = oral.record(db, 'project', project.id).revision
        data = model.model_validate({field: value for field, value in values.items() if field in model.model_fields})
        if module == 'interpretation':
            oral.save(db, user, 'project', project.id, data)
        else:
            business.put(module, project.id, data, db, user)
        assert payload(db, module, project)['settlement']['statement_subject_key'] == key

    update('shenzhen')
    current = read(db, user, client)
    assert current['statement_subject_key'] == current['invoice_subject_key'] == 'shanghai'
    assert statements.read(db, client.id) == 'shanghai'
    source = current['choice_sources']['statement_subject_key']
    assert (source['kind'], source['count'], source['total']) == ('project', 2, 3)
    write(db, user, client, current, statement_subject_key='guangzhou')
    assert payload(db, module, project)['settlement']['statement_subject_key'] == 'shenzhen'
    update('shanghai')
    assert statements.read(db, client.id) == 'guangzhou'
    assert read(db, user, client)['choice_sources']['statement_subject_key']['kind'] == 'manual'
