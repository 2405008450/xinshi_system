"""客户财务下拉统计，使用隔离的 SQLite 项目和财务快照。"""
from datetime import datetime
from uuid import uuid4

import pytest

from annotation_models import AnnotationProject
from customer_settlement_choices import project_choices
from interpretation_customer_finance import InterpretationCustomerFinance
from interpretation_models import InterpretationProject
from models import Client, SubClient
from project_customer_finance import ProjectCustomerFinanceHistory
from recruitment_models import RecruitmentProject
from tests.test_chat_participant_access import environment


MODULES = {
    'interpretation': (InterpretationProject, 'IP'),
    'annotation': (AnnotationProject, 'AP'),
    'recruitment': (RecruitmentProject, 'HP'),
}


def _date(day):
    return datetime.fromisoformat(f'2026-12-{day:02}T09:00:00+08:00')


def _history(module, project, after, day):
    return ProjectCustomerFinanceHistory(module=module, project_id=project.id,
                                         order_no=project.order_no, actor_name='测试',
                                         before={}, after=after, created_at=_date(day))


def _add(db, module, client_id, number, payload, day=1, **fields):
    model, prefix = MODULES[module]
    project = model(id=uuid4(), client_id=client_id, order_no=f'{prefix}-261201-{number:03}',
                    created_at=_date(day), **fields)
    db.add(project)
    if module == 'interpretation':
        db.add(InterpretationCustomerFinance(project_id=project.id, payload=payload))
    else:
        db.add(_history(module, project, {'_ledger': payload}, day))
    return project


def _settings(db, module, client_id, **settings):
    key = '_oral_settlement_settings' if module == 'interpretation' else f'_{module}_settlement_settings'
    db.add(InterpretationCustomerFinance(client_id=client_id, payload={key: settings}))


@pytest.mark.parametrize('module', MODULES)
def test_votes_are_independent_and_respect_cleared_choices(environment, module):
    db, _ = environment
    client_id = uuid4()
    _add(db, module, client_id, 3, {'_project_settlement_choices': {
        'payment_method': 'monthly', 'statement_subject_key': 'shanghai',
        'quotation_required': True, 'statement_required': True,
        'invoice_required': False, 'tax_mode': 'incl_tax',
    }})
    newer = _add(db, module, client_id, 1, {'_project_settlement_choices': {
        'payment_method': 'individual', 'statement_subject_key': 'guangzhou',
        'quotation_required': False, 'statement_required': False,
        'invoice_required': False, 'tax_mode': 'excl_tax',
    }}, day=2)
    newest = _add(db, module, client_id, 2, {
        '_project_settlement_choices': {'tax_mode': None, 'quotation_required': True},
        'settlement': {'tax_basis': 'incl_tax'},
    }, day=3)
    _add(db, module, uuid4(), 4, {'_project_settlement_choices': {'tax_mode': 'incl_tax'}})
    other_module = 'annotation' if module == 'recruitment' else 'recruitment'
    _add(db, other_module, client_id, 5, {'_project_settlement_choices': {'tax_mode': 'incl_tax'}})
    db.commit()
    votes = project_choices(db, client_id, module)
    assert len(votes) == 6
    for key, value in [('payment_method', 'individual'), ('statement_subject_key', 'guangzhou'),
                       ('statement_required', False), ('tax_mode', 'excl_tax')]:
        assert votes[key] == dict(value=value, count=1, total=2, tie=True, order_no=newer.order_no, module=module)
    assert votes['invoice_required'] == dict(value=False, count=2, total=2, tie=False,
                                            order_no=newer.order_no, module=module)
    assert votes['quotation_required'] == dict(value=True, count=2, total=3, tie=False,
                                              order_no=newest.order_no, module=module)


@pytest.mark.parametrize('module', MODULES)
def test_legacy_defaults_and_inherited_settings_do_not_count(environment, module):
    db, _ = environment
    client_id = uuid4()
    defaults = dict(quotation_required=True, statement_required=False, tax_mode='incl_tax',
                    invoice_required=True, statement_subject_key='shanghai')
    _settings(db, module, client_id, customer=defaults)
    _add(db, module, client_id, 1, {'settlement': {
        'payment_method': 'individual', 'quotation_required': False,
        'statement_required': True, 'invoice_required': False, 'tax_basis': 'legacy',
    }})
    _add(db, module, client_id, 2, {'settlement': {
        'payment_method': 'monthly', 'quotation_required': True, 'statement_required': False,
        'tax_basis': 'incl_tax', 'invoice_requirement_override': True, 'statement_subject_key': 'shanghai',
    }})
    db.commit()
    assert project_choices(db, client_id, module) == {}
    _add(db, module, client_id, 3, {'_settlement_mode_explicit': True, 'settlement': {
        'payment_method': 'monthly', 'tax_basis': 'excl_tax', 'invoice_requirement_override': False,
        'statement_subject_key': 'shenzhen',
    }})
    db.commit()
    assert {k: v['value'] for k, v in project_choices(db, client_id, module).items()} == {
        'payment_method': 'monthly', 'statement_subject_key': 'shenzhen',
        'invoice_required': False, 'tax_mode': 'excl_tax',
    }


@pytest.mark.parametrize('module', MODULES)
def test_scope_follows_the_settlement_party_for_the_period(environment, module):
    db, _ = environment
    client = Client(id=uuid4(), client_code='C1', client_name='客户')
    child = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code='C1.001', client_name='子客户')
    db.add_all([client, child])
    _settings(db, module, client.id, parties={f'{child.id}:2026-12:2': 'client'})
    child_order = _add(db, module, None, 1, {'_project_settlement_choices': {'invoice_required': True}},
                       sub_client_id=child.id)
    parent_order = _add(db, module, client.id, 2, {
        'settlement': {'period_number': 2}, '_project_settlement_choices': {'invoice_required': False},
    }, sub_client_id=child.id)
    db.commit()
    assert project_choices(db, client.id, module) == {
        'invoice_required': dict(value=False, count=1, total=1, tie=False, order_no=parent_order.order_no,
                                 module=module)}
    assert project_choices(db, client.id, module, child.id) == {
        'invoice_required': dict(value=True, count=1, total=1, tie=False, order_no=child_order.order_no,
                                 module=module)}
    assert project_choices(db, uuid4(), module, child.id) == {}
    change = (child_order, {'settlement': {'period_number': 2},
                            '_project_settlement_choices': {'invoice_required': False}})
    assert project_choices(db, client.id, module, pending=change)['invoice_required']['total'] == 2
    assert project_choices(db, client.id, module, child.id, pending=change) == {}


def test_count_only_latest_finance_record_of_active_parent_projects(environment):
    db, _ = environment
    client_id = uuid4()
    yes = {'_project_settlement_choices': {'quotation_required': True}}
    no = {'_project_settlement_choices': {'quotation_required': False}}
    first = _add(db, 'annotation', client_id, 1, yes)
    second = _add(db, 'annotation', client_id, 2, yes)
    db.add(_history('annotation', second, {'_ledger': no}, 2))
    db.add(_history('annotation', second, {'prices': []}, 3))
    _add(db, 'annotation', client_id, 3, yes, parent_project_id=first.id, child_sequence_no=1)
    deleted = _add(db, 'annotation', client_id, 4, yes)
    db.commit()
    db.delete(deleted)
    db.commit()
    assert project_choices(db, client_id, 'annotation') == {
        'quotation_required': dict(value=False, count=1, total=2, tie=True, order_no=second.order_no,
                                   module='annotation')}


def test_inherited_statement_subject_ignored_but_manual_choice_preserved(environment):
    from customer_statement_workspace import StatementWorkspace
    db, _ = environment
    client_id = uuid4()
    db.add(StatementWorkspace(client_id=client_id,
                              payload={'statement_subject_defaults': {'client': 'shanghai'}}))
    subject = {'statement_subject_key': 'shanghai'}
    _add(db, 'recruitment', client_id, 1, {'settlement': subject})
    project = _add(db, 'recruitment', client_id, 2,
                   {'settlement': subject, '_project_settlement_choices': subject})
    db.commit()
    assert project_choices(db, client_id, 'recruitment') == {
        'statement_subject_key': dict(value='shanghai', count=1, total=1, tie=False,
                                      order_no=project.order_no, module='recruitment')}


def test_shared_fields_do_not_hide_independent_child_project_choices(environment):
    db, _ = environment
    client_id = uuid4()
    child = SubClient(id=uuid4(), parent_client_id=client_id, sub_client_code='C.001', client_name='子客户')
    db.add(child)
    _settings(db, 'annotation', client_id, customer={
        'tax_mode': 'incl_tax', '_shared_fields': ['tax_mode'],
    }, sub_clients={str(child.id): {'invoice_required': True}})
    project = _add(db, 'annotation', client_id, 1, {
        'settlement': {'tax_basis': 'incl_tax', 'invoice_requirement_override': True},
    }, sub_client_id=child.id)
    db.commit()
    assert project_choices(db, client_id, 'annotation', child.id) == {
        'tax_mode': dict(value='incl_tax', count=1, total=1, tie=False,
                         order_no=project.order_no, module='annotation')}


def test_all_modules_count_projects_and_compare_business_dates(environment):
    from models import TranslationProject
    from translation_settlement_choices import record_project_choices

    db, _ = environment
    client_id = uuid4()
    translation = TranslationProject(id=uuid4(), order_no='TP-261201-001', client_id=client_id,
                                     project_name='笔译', created_at=_date(1).replace(minute=1))
    db.add(translation)
    record_project_choices(db, {translation.id: {'invoice_required': True, 'tax_mode': 'incl_tax'}}, None)
    yes = {'_project_settlement_choices': {'invoice_required': True}}
    no = {'_project_settlement_choices': {'invoice_required': False}}
    for n in range(1, 5):
        _add(db, 'annotation', client_id, n, no)
    _add(db, 'interpretation', client_id, 1, yes)
    order = _add(db, 'recruitment', client_id, 1, {
        '_project_settlement_choices': {'invoice_required': True, 'tax_mode': 'excl_tax'}})
    db.commit()
    votes = project_choices(db, client_id, 'all')
    assert votes['invoice_required'] == dict(value=False, count=4, total=7, tie=False,
                                            order_no='AP-261201-004', module='annotation')
    assert votes['tax_mode'] == dict(value='incl_tax', count=1, total=2, tie=True,
                                    order_no='TP-261201-001', module='translation')
    replaced = project_choices(db, client_id, 'all', pending=(order, no))
    assert replaced['invoice_required']['total'] == 7
    assert replaced['invoice_required']['count'] == 5
    assert replaced['tax_mode']['total'] == 1
    first_save = InterpretationProject(id=uuid4(), client_id=client_id, order_no='IP-261201-002',
                                       created_at=datetime.fromisoformat('2026-12-01T01:02:00+00:00'))
    tied = project_choices(db, client_id, 'all', pending=(first_save, yes))
    assert tied['invoice_required'] == dict(value=True, count=4, total=8, tie=True,
                                           order_no=first_save.order_no, module='interpretation')
