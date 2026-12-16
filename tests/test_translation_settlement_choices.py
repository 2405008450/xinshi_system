"""仅使用内存 SQLite，验证笔译项目手选值与客户财务默认值分离。"""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from annotation_progress_time import business_now
from customer_settlement_choices import project_choices
from customer_statements import client_preference
from models import SubClient
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from translation_billing_tax_mode import save as save_tax
from translation_document_requirements import TranslationProjectDocuments, save as save_documents
from translation_settlement_choices import apply_translation_choices, read_translation_choices, translation_rows
import translation_customer_finance as finance


def test_only_real_parent_choices_and_no_inherited_or_inferred_fields(context):
    _, db, clients, _, actor = context
    client = clients[0]
    implicit = project(db, client)
    explicit = project(db, client, '002')
    migrated = project(db, client, '003')
    migrated.annotation_migrated_at = business_now().replace(tzinfo=None)
    other = project(db, clients[1], '004')
    for order in (explicit, migrated, other):
        save_documents(db, order, actor_id=actor.id, payment_method='statement',
                       statement_required=False, invoice_required=False, quotation_required=True)
        save_tax(db, actor, order, order, 'incl_tax')
    sub = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code='子001', client_name='子客户')
    db.add(sub)
    separate = project(db, client, '005')
    separate.sub_client_id = sub.id
    save_documents(db, separate, actor_id=actor.id, payment_method='sub_client', statement_required=True)
    db.commit()
    assert implicit.quotation_required is False
    assert list(translation_rows(db, client.id)) == [
        (explicit.created_at, explicit.order_no, dict(payment_method='monthly', statement_required=False,
            quotation_required=True, invoice_required=False, tax_mode='incl_tax')),
    ]


def test_project_choices_survive_automatic_customer_sync_and_count_once(context):
    _, db, clients, _, actor = context
    root = project(db, clients[0])
    peer = project(db, clients[0], '002')
    for order in (root, peer):
        save_documents(db, order, payment_method='monthly', actor_id=actor.id)
    db.commit()
    db.autoflush = False
    for value in (True, False):
        finance.save(db, actor, root.id, finance.PriceWrite(
            version=finance.read(db, root.id)['version'], order_id=root.id, documents_only=True,
            quotation_required=value, invoice_required=value, billing_tax_mode='incl_tax'))
    assert finance.read(db, peer.id)['item']['effective_billing_tax_mode'] == 'incl_tax'
    votes = project_choices(db, clients[0].id, 'translation')
    for key, expected in [('quotation_required', False), ('invoice_required', False), ('tax_mode', 'incl_tax')]:
        assert votes[key]['total'] == 1
        assert votes[key]['value'] == expected
        assert votes[key]['order_no'] == root.order_no
    finance.save(db, actor, peer.id, finance.PriceWrite(
        version=finance.read(db, peer.id)['version'], order_id=peer.id, documents_only=True, billing_tax_mode=None))
    assert 'tax_mode' not in project_choices(db, clients[0].id, 'translation')


def test_first_project_choice_shares_pending_document_and_only_matching_period_counts(context):
    http, db, clients, permissions, actor = context
    permissions.add('projects:write')
    http.app.include_router(finance.router)
    client = clients[0]
    parent = project(db, client)
    sub = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code='分001', client_name='分部')
    db.add(sub)
    for number in (1, 2):
        child = project(db, client, f'01{number}')
        child.client_id = None
        child.sub_client_id = sub.id
        db.add(TranslationProjectDocuments(project_id=child.id, quotation_data={
            '_billing_period': {'month': '2026-11', 'number': number},
            '_payment_method': 'individual', '_invoice_required': False,
        }))
    db.commit()
    response = http.put(f'/translation-customer-finance/sub-clients/{sub.id}/settlement-party', json={
        'month': '2026-11', 'period': 2, 'party': 'client', 'expected_party': 'sub_client',
    })
    assert response.status_code == 200, response.text
    db.autoflush = False
    finance.save(db, actor, parent.id, finance.PriceWrite(
        version=finance.read(db, parent.id)['version'], order_id=parent.id, documents_only=True,
        payment_method='individual', statement_required=False, billing_tax_mode='incl_tax'))
    values = {order: data for _, order, data in translation_rows(db, client.id)}
    assert values == {
        parent.order_no: {'payment_method': 'individual', 'statement_required': False, 'tax_mode': 'incl_tax'},
        child.order_no: {'payment_method': 'individual', 'invoice_required': False},
    }


def test_shared_preferences_use_existing_storage_without_changing_explicit_project_or_committing(context):
    _, db, clients, _, actor = context
    cid = clients[0].id
    root = project(db, clients[0])
    save_documents(db, root, payment_method='individual', quotation_required=False, actor_id=actor.id)
    db.commit()
    assert read_translation_choices(db, cid)['tax_mode'] is None
    changes = dict(payment_method='monthly', quotation_required=True, statement_required=False,
                   invoice_required=False, tax_mode='incl_tax')
    assert apply_translation_choices(db, actor, cid, changes, revision=0) == 1
    assert read_translation_choices(db, cid) == dict(changes, revision=1, statement_subject_key=None)
    assert client_preference(db, cid)['statement_default'] == 'not_required'
    assert db.get(TranslationProjectDocuments, root.id).quotation_data == {
        '_payment_method': 'individual', '_quotation_required': False,
    }
    with pytest.raises(HTTPException) as error:
        apply_translation_choices(db, actor, cid, changes, revision=0)
    assert error.value.status_code == 409
    apply_translation_choices(db, actor, cid, {'payment_method': 'special', 'statement_required': None}, revision=1)
    result = read_translation_choices(db, cid)
    assert result['payment_method'] is None and result['statement_required'] is None
    assert result['tax_mode'] == 'incl_tax' and result['quotation_required'] is True
    db.rollback()
    assert read_translation_choices(db, cid)['revision'] == 0


def test_missing_tables_are_empty_for_isolated_reads_but_never_accept_writes():
    with Session(create_engine('sqlite://')) as db:
        assert not list(translation_rows(db, uuid4()))
        assert read_translation_choices(db, uuid4()) == {}
        with pytest.raises(HTTPException) as error:
            apply_translation_choices(db, None, uuid4(), {'tax_mode': 'excl_tax'})
        assert error.value.status_code == 503
