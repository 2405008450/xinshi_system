"""同一份内存 SQLite 客户档案贯通网银、手机及人工核对。"""
from datetime import datetime

import pytest

import icbc_matching as mobile
import icbc_receipt
import incoming_payments as incoming
from incoming_search import search_units
from tests.test_boc_receipt import receipt
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_mobile_receipt_matching import table, upload
from tests.test_translation_payment_filters import independent


@pytest.fixture
def ledger(context, monkeypatch):
    _, db, clients, _, actor = context
    def now():
        return datetime(2026, 12, 17, 18, tzinfo=incoming.ZONE)
    monkeypatch.setattr(incoming, 'now', now)
    monkeypatch.setattr(icbc_receipt, 'now', now)
    clients[0].english_name = 'Acme Global　Ltd'
    order = project(db, clients[0], fixed=True)
    independent(db, actor, order)
    return db, actor, clients, order


def web(payer, value='500.00'):
    return table(['交易时间', '对方户名', '收入'], ['2026-12-15 09:01:00', payer, value])


@pytest.mark.parametrize('account', ['gz_gf', 'sh_gf', 'zzf_boc'])
def test_english_payer_keeps_ledger_name_and_ocr_text(ledger, account):
    db, actor, clients, order = ledger
    payer = 'aＣME GLoBaL LTd'
    source = receipt(amount='500.00', payer=payer) if account == 'zzf_boc' else web(payer)
    counts, (row,) = upload(db, actor, account, source)
    assert not counts['booked'] and not row.get('target') and row['name_review']
    assert incoming.clean(row['payer']) == incoming.clean(payer)
    assert row['amount_comparison']['payer_count']==1
    assert '英文全称' in row['reason']


def test_chinese_name_alone_suffices_even_with_a_different_english_name(ledger):
    db, actor, clients, order = ledger
    assert clients[0].english_name and clients[0].english_name != clients[0].client_name
    counts, (row,) = upload(db, actor, 'gz_gf', web(clients[0].client_name))
    assert counts['booked'] == 1
    assert row['target']['roots'] == [str(order.id)]


def test_manual_search_and_fuzzy_alias_prefer_the_real_customer(ledger):
    db, actor, clients, order = ledger
    match, = search_units(db, actor, 'globalLTD  ACME 客户0 TP-')
    assert match['clientName'] == clients[0].client_name and match['id'] == str(order.id)
    _, (row,) = upload(db, actor, 'gz_gf', web('Acme GloBal XYD'))
    assert row['reason'] == incoming.SIMILAR_NAME and not row.get('target')
    assert row['similar'][0]['name'] == clients[0].client_name
    manual = dict(row, match_name='aCMEgLOBAL Ltd')
    options = incoming.options_for(db, actor, manual, [], include_paid=True)
    assert not options.get('amount_only')
    assert options['options'][0]['clientName'] == clients[0].client_name
    directory = incoming.client_directory(db)
    assert incoming.unmatched_name('ACME G...', directory)['suggestions'] == [clients[0].client_name]
    assert not incoming._amount_lookup_allowed(dict(row, payer='Acme Global Ltd'), directory)


def test_duplicate_alias_of_same_client_and_fuzzy_suggestions_are_unique(ledger):
    db, actor, clients, _ = ledger
    clients[0].client_name = 'ACMEGLOBAL LTD'
    db.commit()
    directory = incoming.client_directory(db)
    assert directory['acmegloballtd'] == [clients[0].id]
    assert not incoming.similar_names('AcMe Global Ltd', directory)
    clients[0].client_name = 'Acme Global Inc'
    db.commit()
    hits = incoming.similar_names('ACME GlobAl Lnd', incoming.client_directory(db))
    assert len(hits) == 1 and hits[0]['name'] == clients[0].client_name
    assert hits[0]['matched'] == 12


@pytest.mark.parametrize('account', ['gz_gf', 'zzf_boc'])
def test_duplicate_across_clients_requires_manual_even_when_one_receivable(ledger, account):
    db, actor, clients, order = ledger
    clients[1].client_name = 'ACMEGLOBAL LTD'
    db.commit()
    payer = 'Acme GLOBAL ltd'
    source = receipt(amount='500.00', payer=payer) if account == 'zzf_boc' else web(payer)
    counts, (row,) = upload(db, actor, account, source)
    assert not counts['booked'] and not row.get('target') and not incoming.index(db)
    assert row['reason'] == incoming.DUPLICATE_NAME
    if account == 'gz_gf':
        choices = incoming.options_for(db, actor, row, [], include_paid=True)
        assert choices['amount_only']
        option, = choices['options']
    else:
        option, = mobile.registration_options(db, actor, dict(row, account=account), [])['direct']
    assert option['clientName'] == clients[0].client_name and option['id'] == str(order.id)


def test_masked_english_alias_only_suggests_the_real_customer(ledger):
    db, actor, clients, _ = ledger
    payer = 'Ａc** GloBal lTd'
    source = table(['2026年12月15日'], [payer, '￥500.00'], ['09:01:00'])
    counts, (row,) = upload(db, actor, 'lulu', source)
    assert not counts['booked'] and row['reason'] == mobile.MASKED_REVIEW
    choices = mobile.registration_options(db, actor, dict(row, account='lulu'), [])
    assert choices['masked_names'] == [clients[0].client_name]
    assert choices['direct'][0]['clientName'] == clients[0].client_name


def test_duplicate_english_names_block_payment_registration_fallback(ledger):
    db, actor, clients, _ = ledger
    clients[1].english_name = 'acme GLOBAL ltd'
    db.commit()
    for account in mobile.PERSONAL:
        row = dict(account=account, payer='AcMe Global Ltd', amount='123.45', currency='CNY',
                   at='2026-12-15T09:01:00+08:00', shop_payment_amount='123.45',
                   icbc_detail_amount='123.45', icbc_transaction_amount='123.45')
        result = mobile.resolve_personal(db, actor, row, [], {})
        assert not result.get('target') and result['reason'] == incoming.DUPLICATE_NAME


def test_client_form_create_update_and_clear_english_name(environment, monkeypatch):
    from uuid import UUID, uuid4
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import event
    from database import get_db
    from models import Client
    from routers import auth, clients

    db, (actor, *_) = environment

    @event.listens_for(db, 'before_flush')
    def generate_sqlite_ids(session, *_):
        for item in session.new:
            if isinstance(item, Client) and item.id is None:
                item.id = uuid4()

    app = FastAPI()
    app.include_router(clients.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[auth.get_current_user] = lambda: actor
    monkeypatch.setattr(auth, 'user_has_permission', lambda *_: True)
    with TestClient(app) as http:
        created = http.post('/clients/', json=dict(client_code='CL-EN-001', client_name='测试母客户',
                                                   client_short_name='母客户', english_name='First Name Inc'))
        assert created.status_code == 201, created.text
        uid = UUID(created.json()['id'])
        path = f'/clients/{uid}'
        previous = 'First Name Inc'
        for value in ['New Name Ltd', '']:
            row = http.get(path).json()
            assert row['english_name'] == previous
            saved = http.put(path, json=dict(english_name=value, expected_updated_at=row['updated_at']))
            assert saved.status_code == 200, saved.text
            db.expire_all()
            assert db.get(Client, uid).english_name == value
            assert http.get(path).json()['english_name'] == value
            directory = incoming.client_directory(db)
            assert incoming.client_key(previous) not in directory
            if value:
                assert directory['newnameltd'] == [uid]
            assert directory['测试母客户'] == [uid] and '' not in directory
            previous = value


def test_contact_candidates_are_manual_and_ignore_company_accounts(ledger):
    from client_contact_people import ClientContactPerson as Person
    db,actor,clients,order=ledger
    assert db.get_bind().dialect.name=='sqlite'
    Person.__table__.create(db.connection(),checkfirst=True)
    for client,active in [(clients[0],True),(clients[1],False)]:
        db.add(Person(client_id=client.id,contact_name='测试小星',normalized_name='测试小星',is_active=active))
    db.commit()
    row=dict(account='alipay',payer='测试小星',amount='500.00',currency='CNY',
             at='2026-12-15T09:01:00+08:00',fingerprint='contact')
    cache={}
    result=incoming.resolve(db,actor,row,[],cache)
    assert result['name_review'] and not result.get('target')
    assert not mobile.contact_clients(db,dict(row,account='gz_gf'),cache)
    assert list(mobile.contact_clients(db,dict(row,payer='***星'),cache))==[str(clients[0].id)]
    options=mobile.registration_options(db,actor,row,[])
    assert options['contact_names']==[clients[0].client_name]
    clients[0].client_name='测试小星'
    db.add(Person(client_id=clients[1].id,contact_name='测试小星二',normalized_name='测试小星二',is_active=True))
    db.flush()
    db.query(Person).filter(Person.client_id==clients[1].id).update({Person.is_active:True})
    db.commit()
    outcome=incoming.resolve(db,actor,row,[],{})
    assert outcome['target']['roots']==[str(order.id)]
