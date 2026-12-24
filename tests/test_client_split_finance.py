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


def test_both_customers_keep_settings_terms_invoice_and_contract_without_revising_original(setup):
    from customer_finance_settings import read_shared
    db, user, source, target, _ = setup
    now = business_now()
    preferences = dict(revision=2, statement_subject_key='guangzhou', invoice_subject_key='shenzhen',
        _subjects_independent=True, _subject_leader='statement_subject_key',
        _manual={'quotation_required': dict(kind='manual', actor_name='原登记人', at=now.isoformat())},
        quotation_required=False, document_notes={'quotation': '免报价'})
    oral = split.oral.InterpretationCustomerFinance(client_id=source.id, revision=3, payload={
        '_all_settlement_settings': {'customer': preferences},
        '_oral_settlement_settings': {'customer': dict(collection_terms='季结', quotation_required=False,
            _shared_fields=['quotation_required'], revision=2)},
        '_oral_workspace': {'boards': [{'id': '原单'}]}})
    ws = split.statements.StatementWorkspace(client_id=source.id, revision=4, payload={
        **split.statements.empty_payload(), 'boards': [{'id': '原单'}],
        'collection_terms': {'value': '月结', 'revision': 2},
        'statement_subject_defaults': {'client': 'guangzhou', 'child': 'shanghai'}})
    invoice = split.ClientInvoiceProfile(client_id=source.id, revision=5, subject_key='shenzhen',
        invoice_kind='special', data={'title': '甲', '_parties': [{'title': '甲'}, {'title': '乙'}],
                                      '_subject_keys': ['shenzhen'], '_invoice_type': 'paper_special'})
    contract = split.CustomerContract(client_id=source.id, revision=6, module='translation',
                                      path='合同路径', files=['ref&name=a.pdf', 'ref&name=b.pdf'])
    tax = split.CustomerStatementPreference(client_id=source.id, revision=7, tax_included=True)
    db.add_all([oral, ws, invoice, contract, tax,
        split.CustomerStatementDefault(client_id=source.id, choice='required'),
        split.CustomerTranslationFinanceDefault(client_id=source.id, payment_method='monthly',
            quotation_required=False, invoice_required=True)])
    db.commit()
    before = split.items(db, source, user)
    keys = {e['key'] for e in before}
    assert {'finance:setting:statement_required', 'finance:setting:tax_mode', 'finance:buyer',
            'finance:setting:statement_subject_key', 'finance:contract:translation'} <= keys
    split.transfer(db, source, target, keys, user, now, shared_keys=keys)
    db.expire_all()
    assert split.items(db, source, user) == before
    assert [r.revision for r in (oral, ws, invoice, contract, tax)] == [3, 4, 5, 6, 7]
    assert db.query(split.statements.StatementWorkspaceHistory).count() == 1
    assert db.query(split.oral.InterpretationCustomerFinanceHistory).count() == 1
    for client in (source, target):
        settings = read_shared(db, client.id)
        assert settings['statement_subject_key'] == 'guangzhou' and settings['invoice_subject_key'] == 'shenzhen'
        assert settings['choice_sources']['quotation_required']['actor_name'] == '原登记人'
        assert settings['document_notes']['quotation'] == '免报价'
        assert settings['quotation_required'] is False and settings['invoice_required'] is True
        assert settings['statement_required'] is True and settings['tax_mode'] == 'incl_tax'
        assert settings['payment_method'] == 'monthly'
    copied = db.query(type(contract)).filter_by(client_id=target.id).one()
    assert copied.id != contract.id and copied.path == contract.path and copied.files == contract.files
    assert db.get(type(invoice), target.id).data == invoice.data
    workspace = db.get(type(ws), target.id).payload
    assert workspace['boards'] == [] and workspace['statement_subject_defaults'] == {'client': 'guangzhou'}
    assert workspace['collection_terms'] == {'value': '月结', 'revision': 1}
    payload = db.query(type(oral)).filter_by(client_id=target.id).one().payload
    assert '_oral_workspace' not in payload
    assert payload['_oral_settlement_settings']['customer']['collection_terms'] == '季结'


def test_copy_and_move_different_parts_of_same_invoice_and_preference(setup):
    db, user, source, target, _ = setup
    invoice = split.ClientInvoiceProfile(client_id=source.id, revision=5, subject_key='shenzhen',
        invoice_kind='special', data={'title': '甲', '_subject_keys': ['shenzhen']})
    finance = split.oral.InterpretationCustomerFinance(client_id=source.id, payload={
        '_oral_settlement_settings': {'customer': dict(revision=2, payment_method='monthly',
            _shared_fields=['payment_method', 'quotation_required'], quotation_required=False,
            document_notes={'quotation': '免报价'})}})
    db.add_all([invoice, finance])
    db.commit()
    keys = {e['key'] for e in split.items(db, source, user)}
    split.transfer(db, source, target, keys, user, business_now(),
                   shared_keys={'finance:buyer', 'finance:setting:quotation_required'})
    db.expire_all()
    assert invoice.data == {'title': '甲'} and invoice.invoice_kind == 'special' and invoice.subject_key is None
    assert invoice.revision == 6 and db.get(type(invoice), target.id).data == {'title': '甲', '_subject_keys': ['shenzhen']}
    a = finance.payload['_oral_settlement_settings']['customer']
    b = db.query(type(finance)).filter_by(client_id=target.id).one().payload['_oral_settlement_settings']['customer']
    assert a['_shared_fields'] == ['quotation_required'] and 'payment_method' not in a
    assert b['payment_method'] == 'monthly' and a['quotation_required'] is b['quotation_required'] is False
    assert a['document_notes'] == b['document_notes'] == {'quotation': '免报价'}


def test_both_customers_have_independent_reference_prices(setup):
    db, user, source, target, _ = setup
    now = business_now()
    rate = split.translation.CustomerTranslationRate(id=uuid4(), client_id=source.id, revision=3, active=True,
        rate_key='a', language_pair='中英', amount=Decimal('100'), currency='CNY', metric='documents',
        unit_size=1, updated_by=user.id, updated_at=now, tax_prices={'unit_price_excl_tax': '100'})
    annotation = split.annotation.CustomerAnnotationRate(id=uuid4(), client_id=source.id, project_type='text',
        currency='CNY', unit='item', amount=Decimal('12'), updated_at=now)
    finance = split.oral.InterpretationCustomerFinance(client_id=source.id, revision=3, payload={
        'rates': [dict(direction='中英', amount='100')], 'explanation': '说明',
        'has_overtime': True, 'overtime': {'base_rate_index': 0, 'multiplier': '1.5'},
        split._RECRUIT: dict(version=2, items=[dict(direction='工程师', amount='800'),
                                               dict(direction='翻译', amount='600')])})
    db.add_all([rate, annotation, finance])
    db.commit()
    keys = {e['key'] for e in split.items(db, source, user)}
    assert 'finance:interpretation:group' in keys
    split.transfer(db, source, target, keys, user, now, shared_keys=keys - {'finance:recruitment:1'})
    db.expire_all()
    assert rate.active and rate.revision == 3
    assert db.query(split.translation.CustomerTranslationRateHistory).one().client_id == target.id
    clone = db.query(type(rate)).filter_by(client_id=target.id).one()
    assert clone.id != rate.id and clone.active and clone.metric == 'documents' and clone.tax_prices == rate.tax_prices
    assert split.scoped.rows(db, source.id)[0].id == annotation.id
    assert split.scoped.rows(db, target.id)[0].id != annotation.id
    payload = db.query(type(finance)).filter_by(client_id=target.id).one().payload
    for field in ('rates', 'has_overtime', 'overtime', 'explanation'):
        assert finance.payload[field] == payload[field]
    assert [r['direction'] for r in finance.payload[split._RECRUIT]['items']] == ['工程师']
    assert [r['direction'] for r in payload[split._RECRUIT]['items']] == ['工程师', '翻译']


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


def test_group_invoice_cross_customer_blocks_transfer_of_root_and_suborder(setup):
    from invoice_workflow import InvoiceRequest
    from models import TranslationSubOrder
    from sqlalchemy import insert
    db, user, source, target, allowed = setup
    root, child, another = uuid4(), uuid4(), uuid4()
    db.execute(insert(TranslationSubOrder.__table__).values(id=child, parent_project_id=root))
    db.add(InvoiceRequest(idempotency_key='test', project_id=uuid4(), client_id=target.id, subject_key='shenzhen',
        recipients=[], snapshot={'projects': [{'project_id': str(another)}, {'task_id': str(child)}]}, created_by=user.id))
    db.commit()
    for uid in (root, another):
        with pytest.raises(HTTPException) as exc:
            split.check_project_finance(db, source, {'translation': {uid: None}})
        assert exc.value.status_code == 422 and '开票申请' in exc.value.detail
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


def _project(db, source, module, number):
    from client_consolidation_projects import TYPES
    uid = uuid4()
    db.execute(TYPES[module][1].__table__.insert().values(id=uid, client_id=source.id, order_no=number))
    return uid


@pytest.mark.parametrize('module', ['annotation', 'interpretation', 'recruitment'])
def test_current_ledger_payment_follows_project_but_invoice_still_blocks(setup, module):
    from client_consolidation_projects import TYPES
    from project_customer_finance import ProjectCustomerFinanceHistory
    db, user, source, target, allowed = setup
    allowed.update({'projects:read', 'projects:write'})
    uid = _project(db, source, module, 'ORDER')
    moving = {module: {uid: None}}
    payload = {'payment_registration': {'confirmation': {'is_paid': True, 'receipt_proofs': '原凭证'},
                                         'payments': [{'actual_amount': '123.45'}]}}
    if module == 'interpretation':
        record = split.oral.InterpretationCustomerFinance(project_id=uid, payload=payload)
    else:
        record = ProjectCustomerFinanceHistory(module=module, project_id=uid, order_no='ORDER', before={},
            after={'_ledger': payload}, actor_name='经办人', created_at=business_now())
    db.add(record)
    db.commit()
    preview = split.check_project_finance(db, source, moving, user=user)
    assert preview['items'] == [dict(label=f'{split.MODULES[module]} · ORDER', detail='付款确认、付款明细、收付款凭证')]
    assert '原凭证' not in str(preview) and '123.45' not in str(preview)
    assert split.check_project_finance(db, source, moving, user=user, lock=True) == preview
    changed = {**payload, 'invoice': {'invoice_status': 'issued'}}
    if module == 'interpretation':
        record.payload = changed
    else:
        record.after = {'_ledger': changed}
    db.flush()
    with pytest.raises(HTTPException, match='开票记录'):
        split.check_project_finance(db, source, moving, user=user)
    db.rollback()
    model = TYPES[module][1]
    db.execute(model.__table__.update().where(model.id == uid).values(client_id=target.id))
    audit = split.transfer_project_finance(db, source, target, preview, user, business_now())
    assert audit[0]['before'] == source.client_code and audit[0]['after'] == target.client_code
    assert (record.payload if module == 'interpretation' else record.after['_ledger']) == payload
    assert db.query(type(record)).count() == 1


def test_translation_payment_follows_project_without_copy_and_detects_changes(setup):
    from models import FinancePayment, FinanceRecord, TranslationProject
    from translation_payment_confirmation import TranslationPaymentConfirmation
    db, user, source, target, allowed = setup
    uid = _project(db, source, 'translation', 'TP1')
    moving = {'translation': {uid: None}}
    finance = FinanceRecord(id=uuid4(), project_id=uid)
    detail = FinancePayment(id=uuid4(), finance_id=finance.id, stage_type='deposit',
                            actual_amount=Decimal('123.45'), confirmed_by=user.id)
    confirmation = TranslationPaymentConfirmation(project_id=uid, proofs='原始凭证', is_paid=True, revision=3)
    db.add_all([finance, detail, confirmation])
    db.commit()
    with pytest.raises(HTTPException) as exc:
        split.check_project_finance(db, source, moving, user=user)
    assert exc.value.status_code == 403
    allowed.update({'projects:read', 'projects:write'})
    preview = split.check_project_finance(db, source, moving, user=user)
    assert preview['items'] == [dict(label='笔译 · TP1', detail='付款确认、付款明细、收付款凭证')]
    assert '原始凭证' not in str(preview) and '123.45' not in str(preview)
    detail.actual_amount = Decimal('67.89')
    db.flush()
    changed = split.check_project_finance(db, source, moving, user=user, lock=True)
    assert changed['fingerprint'] != preview['fingerprint']
    with pytest.raises(HTTPException) as exc:
        split.transfer_project_finance(db, source, target, changed, user, business_now())
    assert exc.value.status_code == 409
    db.execute(TranslationProject.__table__.update().where(TranslationProject.id == uid).values(client_id=target.id))
    changes = split.transfer_project_finance(db, source, target, changed, user, business_now())
    assert changes == [dict(section='项目收款', label='笔译 · TP1 · 付款确认、付款明细、收付款凭证',
                            before='SOURCE', after='TARGET', source_code='SOURCE')]
    db.expire_all()
    assert db.query(FinancePayment).one().finance_record.project.client_id == target.id
    assert detail.confirmed_by == user.id and confirmation.proofs == '原始凭证' and confirmation.revision == 3


def test_translation_payment_matched_orders_must_stay_together(setup):
    from translation_payment_confirmation import TranslationPaymentConfirmation
    from models import TranslationSubOrder
    db, user, source, target, allowed = setup
    allowed.update({'projects:read', 'projects:write'})
    first = _project(db, source, 'translation', 'TP1')
    second = _project(db, source, 'translation', 'TP2')
    child = uuid4()
    db.execute(TranslationSubOrder.__table__.insert().values(id=child, parent_project_id=second))
    option = json.dumps({'full_payment': {'matched_order_ids': [str(child)]}, 'receipt_proofs': '凭证'})
    db.add(TranslationPaymentConfirmation(project_id=first, payment_option=option))
    db.commit()
    for uid in (first, second):
        with pytest.raises(HTTPException, match='跨订单付款'):
            split.check_project_finance(db, source, {'translation': {uid: None}}, user=user)
    moving = {'translation': {first: None, second: None}}
    preview = split.check_project_finance(db, source, moving, user=user)
    assert preview['items'] == [dict(label='笔译 · TP1', detail='收付款凭证')]
    allowed.remove('projects:write')
    with pytest.raises(HTTPException) as exc:
        split.check_project_finance(db, source, moving, user=user, lock=True)
    assert exc.value.status_code == 403


def test_translation_shared_plan_cannot_be_split_from_other_monthly_projects(setup):
    from translation_document_requirements import TranslationProjectDocuments
    from translation_payment_confirmation import TranslationPaymentConfirmation
    db, user, source, _, allowed = setup
    allowed.update({'projects:read', 'projects:write'})
    first = _project(db, source, 'translation', 'TP-261201-001')
    second = _project(db, source, 'translation', 'TP-261202-001')
    for uid in (first, second):
        db.add(TranslationProjectDocuments(project_id=uid, quotation_data={'_payment_method': 'monthly'}))
    db.add(TranslationPaymentConfirmation(project_id=first, payment_option=json.dumps({
        'payment_plan': {'currency': 'CNY', 'total': '500'}, 'detail_proofs': {'old': ''}})))
    db.commit()
    for uid in (first, second):
        with pytest.raises(HTTPException, match='合并付款'):
            split.check_project_finance(db, source, {'translation': {uid: None}}, user=user)
    moving = {'translation': {first: None, second: None}}
    preview = split.check_project_finance(db, source, moving, user=user, lock=True)
    assert preview['items'] == [dict(label='笔译 · TP-261201-001', detail='付款计划')]
