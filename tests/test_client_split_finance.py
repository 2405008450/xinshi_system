"""客户拆分财务边界，仅使用内存 SQLite。"""
import json
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
import pytest

from annotation_progress_time import business_now
import client_split_finance as split
from models import Client
from routers import auth
from tests.test_chat_participant_access import environment


@pytest.fixture
def setup(environment, monkeypatch):
    db, users = environment
    db.autoflush = False
    allowed = {'clients:read', 'clients:write'}
    monkeypatch.setattr(auth, 'user_has_permission', lambda db, uid, perm: perm in allowed)
    source, target = (Client(id=uuid4(), client_code=c, client_short_name=c, client_name=c)
                      for c in ('SOURCE', 'TARGET'))
    db.add_all([source, target])
    db.commit()
    return db, users[0], source, target, allowed


@pytest.mark.parametrize('mode, size, expected', [
    ('customer_auto', 1, ''),
    ('customer_auto:documents', 1, '1 份'),
    ('documents', 1, '1 份'),
    ('company_pages', 2, '2 页'),
    ('customer_auto:words', 1000, '1000 字'),
    ('company_hours', '1.5000', '1.5 小时'),
    ('customer_auto:minutes', 30, '30 分钟'),
])
def test_split_unit_display_does_not_expose_internal_modes(mode, size, expected):
    row = dict(metric=mode, unit_size=size, currency='CNY', amount='140')
    assert split._price(row) == '140 · CNY' + (' · ' + expected if expected else '')
    assert row['metric'] == mode


def test_auto_price_uses_only_same_client_matching_order_metrics(setup):
    from models import TranslationProject, TranslationSubOrderChargeItem
    from word_count_models import WordCountMetric
    db, user, source, other, allowed = setup
    direction = '俄语→中文（简体）'
    rate = split.translation.CustomerTranslationRate(id=uuid4(), client_id=source.id, active=True,
        rate_key='auto', language_pair=direction, amount=Decimal('140'), currency='CNY',
        metric='customer_auto', unit_size=1, updated_by=user.id, updated_at=business_now(),
        tax_prices={'unit_price_excl_tax': '140'})
    db.add(rate)

    def order(client, unit, amount=140):
        uid, charge = uuid4(), uuid4()
        db.execute(TranslationProject.__table__.insert().values(
            id=uid, client_id=client.id, order_no=str(uid), language_pair=direction))
        db.execute(TranslationSubOrderChargeItem.__table__.insert().values(
            id=charge, translation_project_id=uid, pricing_mode='metric', unit_size=1, currency='CNY',
            unit_price_excl_tax=amount, item_name='翻译费', metric_type='words'))
        db.add(split.basis.TranslationChargeQuantityBasis(charge_id=charge, mode='customer_auto'))
        db.execute(WordCountMetric.__table__.insert().values(
            id=uuid4(), project_id=uid, metric_type=unit, dimension='company', count_value=7))
        db.commit()
        return uid

    def label():
        return next(e['value'] for e in split.items(db, source, user) if e['key'].startswith('finance:translation:'))

    first = order(source, 'documents')
    order(other, 'pages')
    order(source, 'words', 80)
    assert 'customer_auto' not in label() and '份' not in label()
    allowed.add('projects:read')
    assert label().endswith(' · 1 份')
    order(source, 'pages')
    assert '项目单位不同' in label() and '1 份' in label() and '1 页' in label()
    db.execute(WordCountMetric.__table__.insert().values(
        id=uuid4(), project_id=first, metric_type='pages', dimension='customer', count_value=3))
    db.commit()
    assert label().endswith(' · 1 页')
    assert rate.metric == 'customer_auto'


def test_selected_settings_move_all_mirrors_preserve_documents_and_history(setup):
    from customer_finance_settings import read_shared
    from invoice_parties import OrganizationInvoiceSubject
    db, user, source, target, allowed = setup
    stamp = business_now()
    profile = dict(revision=3, payment_method='monthly', quotation_required=False,
                   statement_subject_key='guangzhou', invoice_subject_key='shenzhen',
                   _subjects_independent=True, _translation_auto_tax_revision=2,
                   _manual={'quotation_required': dict(kind='manual', at=stamp.isoformat(), actor_name='原登记人')},
                   document_notes={'quotation': '免报价', 'invoice': '专票'})
    secondary = dict(revision=1, payment_method='monthly', quotation_required=False,
        _shared_fields=['quotation_required', 'payment_method'], collection_terms='次月',
        document_notes={'quotation': '免报价', 'invoice': '专票'}, statement_subject_key='guangzhou')
    ws = split.statements.StatementWorkspace(client_id=source.id, revision=4, payload={
        **split.statements.empty_payload(), 'boards': [{'id': 'A', 'status': 'active'}],
        'statement_subject_defaults': {'client': 'guangzhou', 'child': 'shanghai'},
        'collection_terms': {'revision': 2, 'value': '月结'}})
    finance = split.oral.InterpretationCustomerFinance(client_id=source.id, revision=2, payload={
        '_all_settlement_settings': {'customer': profile},
        '_oral_settlement_settings': {'customer': secondary, 'sub_clients': {'child': {'payment_method': 'special'}}},
        '_oral_workspace': {'boards': [{'id': 'O', 'status': 'active'}]}})
    invoice = split.ClientInvoiceProfile(client_id=source.id, revision=5, subject_key='shenzhen',
        invoice_kind='special', data={'title': '甲', '_parties': [{'title': '甲'}, {'title': '乙'}],
        '_subject_keys': ['shenzhen', 'guangzhou'], '_invoice_type': 'electronic_special'})
    db.add_all([ws, finance, invoice, OrganizationInvoiceSubject(key='shenzhen', data={}),
        split.CustomerTranslationFinanceDefault(client_id=source.id, payment_method='monthly', quotation_required=False),
        split.CustomerStatementPreference(client_id=source.id, revision=2, tax_included=False)])
    db.commit()
    entries = split.items(db, source, user, lock=True)
    json.dumps(entries)
    keys = {r['key'] for r in entries}
    assert 'finance:setting:tax_mode' not in keys
    assert {'finance:setting:statement_subject_key', 'finance:setting:quotation_required',
            'finance:terms:interpretation', 'finance:terms:translation', 'finance:buyer'} <= keys
    selected = {'finance:setting:statement_subject_key', 'finance:setting:quotation_required',
                'finance:terms:interpretation', 'finance:terms:translation', 'other:field'}
    split.transfer(db, source, target, selected, user, stamp)
    db.expire_all()
    a, b = read_shared(db, source.id), read_shared(db, target.id)
    assert a['invoice_subject_key'] is None and a['statement_subject_key'] is None
    assert b['invoice_subject_key'] == 'shenzhen' and b['statement_subject_key'] == 'guangzhou'
    assert b['choice_sources']['quotation_required']['actor_name'] == '原登记人'
    assert b['quotation_required'] is False and a['quotation_required'] is None
    assert a['payment_method'] == 'monthly' and b['payment_method'] is None
    assert b['tax_mode'] is a['tax_mode'] is None
    assert b['document_notes']['quotation'] == '免报价'
    assert invoice.data['_parties'][1]['title'] == '乙' and invoice.subject_key is None
    assert db.get(split.ClientInvoiceProfile, target.id).data == {'_subject_keys': ['shenzhen', 'guangzhou']}
    assert ws.payload['statement_subject_defaults'] == {'child': 'shanghai'}
    assert ws.payload['boards'][0]['id'] == 'A' and ws.payload['collection_terms']['value'] == ''
    assert db.get(split.statements.StatementWorkspace, target.id).payload['boards'] == []
    assert db.query(split.statements.StatementWorkspaceHistory).count() == 2
    assert db.query(split.oral.InterpretationCustomerFinanceHistory).count() == 2
    assert 'child' in finance.payload['_oral_settlement_settings']['sub_clients']
    assert finance.payload['_oral_workspace']['boards'][0]['id'] == 'O'
    db.rollback()
    assert invoice.subject_key == 'shenzhen'
    assert db.get(split.statements.StatementWorkspace, target.id) is None


def test_contract_and_invoice_independent_of_project_and_subject(setup):
    db, user, source, target, allowed = setup
    contract = split.CustomerContract(client_id=source.id, module='recruitment', path='档案路径',
                                      files=['ref&name=a.pdf', 'ref2&name=b.pdf'])
    project_contract = split.CustomerContract(translation_id=uuid4(), module='translation', path='项目合同')
    invoice = split.ClientInvoiceProfile(client_id=source.id, subject_key='shenzhen',
        invoice_kind='special', data={'title': '甲', '_parties': [{'title': '甲'}, {'title': '乙'}],
                                      '_subject_keys': ['shenzhen'], '_invoice_type': 'paper_special'})
    db.add_all([contract, project_contract, invoice])
    db.commit()
    values = {e['key']: e['value'] for e in split.items(db, source, user)}
    assert 'finance:contract:translation' not in values
    assert 'a.pdf' in values['finance:contract:recruitment'] and '乙' in values['finance:buyer']
    selected = {'finance:contract:recruitment', 'finance:buyer'}
    split.transfer(db, source, target, selected, user, business_now())
    db.expire_all()
    assert contract.client_id == target.id and len(contract.files) == 2 and contract.revision == 2
    assert project_contract.translation_id and project_contract.client_id is None
    assert invoice.subject_key == 'shenzhen' and invoice.data == {'_subject_keys': ['shenzhen']}
    assert db.get(split.ClientInvoiceProfile, target.id).data['_parties'][1]['title'] == '乙'


def test_selected_reference_prices_keep_sub_prices_references_and_deleted_overrides(setup):
    db, user, source, target, allowed = setup
    now = business_now()
    def price(key):
        return split.translation.CustomerTranslationRate(id=uuid4(), client_id=source.id, active=True,
            rate_key=key, language_pair='中英', project_subtype='笔译', amount=Decimal('40.01'), currency='CNY',
            metric='pages', unit_size=Decimal('1'), updated_by=user.id, updated_at=now,
            tax_prices={'unit_price_excl_tax': '40.01'})
    main, child = price('a'), price('sub:c')
    old = split.annotation.CustomerAnnotationRate(id=uuid4(), client_id=source.id, project_type='text',
        currency='CNY', unit='item', amount=Decimal('12'), updated_at=now)
    override = dict(project_type='text', currency='CNY', unit='item', amount='15', revision=2,
                    id=str(old.id), updated_at=now.isoformat(), tax_prices=None)
    finance = split.oral.InterpretationCustomerFinance(client_id=source.id, revision=3, payload={
        'rates': [dict(direction='中英', amount='100'), dict(direction='中日', amount='90')],
        '_recruitment_reference_prices': {'version': 1, 'items': [dict(direction='业务员', salary_pricing=True,
                                            salary_period='annual', salary_multiplier='0.3')]},
        split.scoped.KEY: {str(old.id): override, 'deleted': {'deleted': True}},
        '_oral_workspace': {'history': ['不迁移']}})
    db.add_all([main, child, old, finance])
    db.commit()
    entries = split.items(db, source, user)
    assert len(entries) == 5
    json.dumps(entries)
    selected = {e['key'] for e in entries if e['key'] != 'finance:interpretation:1'}
    split.transfer(db, source, target, selected, user, now)
    db.expire_all()
    assert not main.active and main.client_id == source.id and child.active and child.client_id == source.id
    clone = db.query(type(main)).filter_by(client_id=target.id).one()
    assert clone.project_subtype == '笔译' and clone.id != main.id
    assert Decimal(clone.tax_prices['unit_price_excl_tax']) == Decimal('40.01')
    assert db.query(split.translation.CustomerTranslationRateHistory).count() == 2
    assert split.scoped.rows(db, source.id) == []
    assert split.scoped.rows(db, target.id)[0].amount == '15'
    assert len(split.items(db, source, user)) == 1
    assert len(split.items(db, target, user)) == 4
    assert finance.payload['rates'][0]['direction'] == '中日'
    assert finance.payload['_oral_workspace']['history'] == ['不迁移']


def test_empty_auto_fields_permissions_and_stale_keys(setup):
    db, user, source, target, allowed = setup
    db.add(split.oral.InterpretationCustomerFinance(client_id=source.id, payload={
        '_annotation_settlement_settings': {'customer': {'statement_required': True,
                                            '_project_defaults': ['statement_required']}},
        '_oral_workspace': {'history': [1]}}))
    db.commit()
    assert split.items(db, source, user) == []
    with pytest.raises(HTTPException) as exc:
        split.transfer(db, source, target, {'finance:buyer'}, user, business_now())
    assert exc.value.status_code == 409
    allowed.clear()
    for call in (lambda: split.items(db, source, user),
                 lambda: split.transfer(db, source, target, {'finance:buyer'}, user, business_now())):
        with pytest.raises(HTTPException) as exc:
            call()
        assert exc.value.status_code == 403


def test_automatic_legacy_shadows_do_not_appear_as_customer_entries(setup):
    db, user, source, target, allowed = setup
    db.add_all([
        split.CustomerTranslationFinanceDefault(client_id=source.id, quotation_required=False),
        split.CustomerStatementPreference(client_id=source.id, tax_included=False),
        split.translation.CustomerTranslationRateHistory(client_id=source.id, origin='document_defaults_project',
            after_snapshot={'quotation_required': False}, before_snapshot={}, actor_name='测试', actor_id=user.id,
            created_at=business_now()),
        split.oral.InterpretationCustomerFinance(client_id=source.id, payload={
            '_all_settlement_settings': {'customer': {'statement_subject_key': 'shenzhen',
                'invoice_subject_key': 'shenzhen', '_manual': {'invoice_subject_key': {'kind': 'linked'}}}},
            '_oral_settlement_settings': {'customer': {'statement_subject_key': 'shenzhen',
                '_project_defaults': ['statement_subject_key']}}}),
        split.statements.StatementWorkspace(client_id=source.id, payload={
            'statement_subject_defaults': {'client': 'shenzhen'}}),
        split.ClientInvoiceProfile(client_id=source.id, data={'_subject_keys': ['shenzhen']}, subject_key='shenzhen')])
    db.commit()
    assert split.items(db, source, user) == []


def test_suborder_receipt_and_group_invoice_cross_customer_block_transfer(setup):
    from finance_payment_screenshots import Receipt
    from invoice_workflow import InvoiceRequest
    from models import TranslationSubOrder
    from sqlalchemy import insert
    db, user, source, target, allowed = setup
    root, child, another = uuid4(), uuid4(), uuid4()
    db.execute(insert(TranslationSubOrder.__table__).values(id=child, parent_project_id=root))
    db.add(Receipt(account='test', content='demo', created_by=user.id,
                   results={'_incoming': [{'target': {'roots': [str(child)]}}]}))
    db.add(InvoiceRequest(idempotency_key='test', project_id=uuid4(), client_id=target.id, subject_key='shenzhen',
                          recipients=[], snapshot={'projects': [{'project_id': str(another)}]}, created_by=user.id))
    db.commit()
    for uid, description in ((root, '进账匹配记录'), (another, '开票申请')):
        with pytest.raises(HTTPException) as exc:
            split.check_project_finance(db, source, {'translation': {uid: None}})
        assert exc.value.status_code == 422 and description in exc.value.detail
    split.check_project_finance(db, source, {'translation': {uuid4(): None}})


def test_project_finance_live_vs_archived(setup):
    db, user, source, target, allowed = setup
    uid = uuid4()
    moving = {'translation': {uid: None}}
    row = split.statements.StatementWorkspace(client_id=source.id, payload={
        'boards': [{'id': 'B', 'status': 'void'}],
        'tasks': {'x': {'board_id': 'B', 'rows': [{'root_id': str(uid)}]}}})
    db.add(row)
    db.commit()
    split.check_project_finance(db, source, moving)
    row.payload = {**row.payload, 'boards': [{'id': 'B', 'status': 'active'}]}
    db.flush()
    with pytest.raises(HTTPException) as exc:
        split.check_project_finance(db, source, moving)
    assert exc.value.status_code == 422
    split.check_project_finance(db, source, {'translation': {uuid4(): None}})


@pytest.mark.parametrize('module', ['annotation', 'interpretation', 'recruitment'])
def test_current_ledger_payment_blocks_transfer(setup, module):
    from project_customer_finance import ProjectCustomerFinanceHistory
    db, user, source, target, allowed = setup
    uid = uuid4()
    moving = {module: {uid: None}}
    payload = {'payment_registration': {'confirmation': {'is_paid': True}}}
    if module == 'interpretation':
        db.add(split.oral.InterpretationCustomerFinance(project_id=uid, payload=payload))
    else:
        db.add(ProjectCustomerFinanceHistory(module=module, project_id=uid, order_no='ORDER', before={},
            after={'_ledger': payload}, actor_name='经办人', created_at=business_now()))
    db.commit()
    with pytest.raises(HTTPException) as exc:
        split.check_project_finance(db, source, moving)
    assert exc.value.status_code == 422
