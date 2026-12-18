"""拆页预览、我司统计、实际财务及对账单使用同一套凯琛证件价格。仅内存 SQLite。"""
from decimal import Decimal
from uuid import uuid4

import pytest

from customer_statements import build_statement
from models import Client, TranslationSubOrderChargeItem
from pricing_scope_metadata import PricingScopeMetadata
from tests.test_chat_participant_access import environment
from tests.test_translation_direction_children import case
from tests.test_translation_page_split import source
import translation_certificate_rates as certificates
import translation_customer_finance as finance
from translation_page_split_finance import certificate_preview


def certificate_file(case, monkeypatch, *, top=False, services='翻译'):
    db, _, _ = case
    root, owner, _, apply, file = source(case, monkeypatch, top=top)
    client = Client(id=uuid4(), client_name='留学客户', client_short_name=certificates.CLIENT)
    db.add(client)
    root.client_id = client.id
    root.service_content = services
    db.add(PricingScopeMetadata(kind=certificates.KIND, entity_id=client.id,
                                payload={'成绩单': '71.75', '身份证': '19.5'}))
    db.commit()
    db.expire_all()
    for page, word in zip(file['page_counts'], ['成绩单', '居民身份证', '公民身份号码']):
        page['certificate_features'] = {'keywords': [word]}
    return root, owner, apply


def group(category, *, pages=1, documents=1, chars=200, **extra):
    return dict(pages=list(range(1, pages + 1)), certificate=dict(category=category, **extra),
                word_count_matrix={'company': dict(documents=documents, pages=pages, characters_no_spaces=chars),
                                   'customer': dict(documents=999, pages=999, characters_no_spaces=999)})


def test_preview_uses_catalog_bank_tier_and_subtype(case, monkeypatch):
    db, _, _ = case
    root, owner, _ = certificate_file(case, monkeypatch, services='翻译；NAATI盖章')
    rows = certificate_preview(db, root, owner, [
        group('身份证', pages=2), group('银行流水'), group('银行流水', variant='下载版'),
        group('其余各类证明文件', chars=201), group('其余各类证明文件', chars=200),
    ])
    assert [row['prices'][0]['amount'] for row in rows] == ['19.50', None, '25.00', '25.13', '25.00']
    assert rows[1]['prices'][0]['unit_price'] is None and '版本' in rows[1]['price_note']
    assert rows[0]['prices'][1] == dict(project_subtype='NAATI盖章', quantity='2', unit_price='25',
                                         unit='页', amount='50.00')
    assert rows[3]['prices'][0] == dict(project_subtype='翻译', quantity='0.201', unit_price='125',
                                         unit='千字符', amount='25.13')
    assert not db.query(TranslationSubOrderChargeItem).count()


@pytest.mark.parametrize('top', [False, True])
def test_partial_then_full_split_charges_only_assigned_groups_and_undo(case, monkeypatch, top):
    db, _, _ = case
    root, owner, apply = certificate_file(case, monkeypatch, top=top)
    preview = certificate_preview(db, root, owner, [group('成绩单'), group('身份证', pages=2)])
    expected = [row['prices'][0]['amount'] for row in preview]
    assert expected == ['71.75', '19.50']
    first = apply(groups=[[1]], job_id='mine')['history'][0]
    for full in (False, True):
        if full:
            last = apply(groups=[[2, 3]])['history'][-1]
        db.expire_all()
        parent = finance.read(db, root.id)['item']
        file = parent if top else parent['children'][0]
        assert file['certificate_category'] == (None if full else '身份证')
        assert file['page_split_own']['billing_totals'] == {'CNY': '0.00' if full else '19.50'}
        assert parent['billing_totals'] == {'CNY': '91.25'} and not parent['incomplete']
        assert file['children'][0]['prices'][0]['total'] == expected[0]
        identity = file['children'][1] if full else file
        assert identity['prices'][0]['total'] == expected[1]
        assert identity['prices'][0]['metric'] == 'company_documents'
        assert identity['prices'][0]['quantity'] == 1
        assert not parent['missing_child_orders']['unit_price']
        assert not finance.matches_missing_fields(parent, unit_price=True)
        statement = build_statement(db, root.id, None, '2026-12', 'project')
        assert not statement['pending']
        assert statement['totals'] == {'CNY': '91.25'}
        assert {row['file_type_secondary']: row['subtotal'] for row in statement['rows']} == {
            '成绩单': '71.75', '身份证': '19.50'}
    apply(undo_id=last['id'])
    current = finance.read(db, root.id)['item']
    assert (current if top else current['children'][0])['certificate_category'] == '身份证'
    assert current['billing_totals'] == {'CNY': '91.25'}
    apply(undo_id=first['id'])
    assert not db.query(TranslationSubOrderChargeItem).count()


@pytest.mark.parametrize('mode', ['fixed', 'metric', 'cleared'])
def test_keep_explicit_charge_or_clear_on_split(case, monkeypatch, mode):
    from translation_document_requirements import TranslationProjectDocuments
    from translation_quantity_basis import TranslationChargeQuantityBasis
    db, _, _ = case
    root, owner, apply = certificate_file(case, monkeypatch)
    if mode == 'cleared':
        db.add(TranslationProjectDocuments(project_id=root.id, quotation_revision=1,
                quotation_data={'_cleared_price_orders': [str(owner.id)]}))
    else:
        charge = TranslationSubOrderChargeItem(id=uuid4(), sequence_no=1, item_name='翻译费',
            pricing_mode=mode, currency='CNY', metric_type='pages', unit_size=1)
        if mode == 'metric':
            charge.unit_price_incl_tax = Decimal('71.75')
            db.add(TranslationChargeQuantityBasis(charge_id=charge.id, mode='company_pages'))
        else:
            charge.total_incl_tax = Decimal('100')
        owner.customer_charge_items.append(charge)
    db.commit()
    preview, = certificate_preview(db, root, owner, [group('身份证', pages=2)])
    assert not preview['prices'] and preview['price_note']
    batch = apply(groups=[[2, 3]], job_id='mine')['history'][0]
    db.expire_all()
    result = finance.read(db, root.id)['item']
    child = result['children'][0]['children'][0]
    if mode == 'cleared':
        assert not child['prices'] and not result['billing_totals']
    elif mode == 'fixed':
        assert child['billing_totals'] == {'CNY': '66.67'}
        assert result['billing_totals'] == {'CNY': '100.00'}
    else:
        assert child['billing_totals'] == {'CNY': '143.50'}
        assert result['billing_totals'] == {'CNY': '215.25'}
    apply(undo_id=batch['id'])
    assert db.query(TranslationSubOrderChargeItem).count() == (0 if mode == 'cleared' else 1)


@pytest.mark.parametrize('version, total', [(None, '71.75'), ('下载版', '121.75'), ('柜台打印版', '141.75')])
def test_bank_remaining_pages_do_not_block_other_page_price(case, monkeypatch, version, total):
    db, _, _ = case
    root, _, apply = certificate_file(case, monkeypatch, top=True)
    apply(groups=[[1]], job_id='mine', certificates=[
        dict(category='成绩单', documents=1),
        dict(category='银行流水', variant=version, documents=2),
    ])
    db.expire_all()
    item = finance.read(db, root.id)['item']
    assert item['certificate_category'] == '银行流水'
    assert item['children'][0]['billing_totals'] == {'CNY': '71.75'}
    assert item['billing_totals'] == {'CNY': total}
    assert item['incomplete'] is (version is None)


def test_preview_and_actual_price_use_group_characters(case, monkeypatch):
    from translation_page_service import PageOperation, preview, read_context, revision_of
    db, user, _ = case
    root, owner, apply = certificate_file(case, monkeypatch, services='翻译；NAATI盖章')
    _, _, row, record, _ = read_context(db, 'suborder', owner.id)
    values = dict(groups=[[1, 3]], job_id='mine', certificates=[
        dict(category='其余各类证明文件', documents=1),
        dict(category='其余各类证明文件', documents=1),
    ])
    payload = PageOperation(revision=revision_of(row, record), **values)
    selected, rest = preview(db, 'suborder', owner.id, payload, user.id)['items']
    assert [p['amount'] for p in selected['prices']] == ['30.00', '50.00']
    assert [p['amount'] for p in rest['prices']] == ['25.00', '25.00']
    apply(**values)
    db.expire_all()
    item = finance.read(db, root.id)['item']
    assert item['billing_totals'] == {'CNY': '130.00'}
    original = item['children'][0]
    assert original['page_split_own']['billing_totals'] == {'CNY': '50.00'}
    assert original['children'][0]['billing_totals'] == {'CNY': '80.00'}


def test_split_with_only_subclient_reference_uses_the_same_parent_catalog(case, monkeypatch):
    from models import SubClient
    db, _, _ = case
    root, _, apply = certificate_file(case, monkeypatch)
    student = SubClient(id=uuid4(), parent_client_id=root.client_id, sub_client_code='CL-TEST.001',
                        client_name='测试学生', client_short_name='测试学生')
    db.add(student)
    root.client_id = None
    root.sub_client_id = student.id
    db.commit()
    db.expire_all()
    apply(groups=[[1]], job_id='mine')
    db.expire_all()
    assert finance.read(db, root.id)['item']['billing_totals'] == {'CNY': '91.25'}
