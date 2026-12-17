from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

import customer_translation_rates as rates
import translation_certificate_rates as certificates
import translation_customer_finance as finance
from interpretation_models import InterpretationLanguage
from tests.test_chat_participant_access import environment
from tests.test_customer_translation_rates import context, item, write
from translation_order_inheritance import TranslationOrderInheritance
from word_count_models import WordCountMetric
from word_count_service import patch_word_count_matrix
from word_count_schemas import WordCountMatrixPatch


def test_certificate_catalog_is_separate_and_versioned(environment):
    db, (user, _, _) = environment
    client, root, _, _ = context(db, user)
    assert 'certificate_rates' not in rates.library(db, client.id)
    client.client_short_name = certificates.CLIENT
    db.commit()
    from models import ProjectFile
    child = min(root.sub_orders,key=lambda row:row.sub_order_no)
    db.add(ProjectFile(id=uuid4(), translation_project_id=root.id, file_name='test', storage_path='test',
                       file_type='证件类',file_type_secondary='成绩单'))
    db.add(TranslationOrderInheritance(sub_order_id=child.id,overrides={'certificate':{'category':'银行流水'}}))
    db.commit()
    db.expire_all()
    data = rates.library(db, client.id)
    catalog = data['certificate_rates']
    assert len(catalog['directions']) == 3
    amounts = {row['key']:row['amount'] for row in catalog['items']}
    assert list(map(int, amounts.values())) == [11,15,18,25,30,20,20,65,35,25,35,25,125,25]
    assert all(row['project_subtype'] == '翻译' for row in catalog['items'][:-1])
    assert catalog['items'][-1] == dict(key='NAATI盖章', project_subtype='NAATI盖章', category='',
                                        variant='', currency='CNY', metric='company_pages', unit_size=1, amount='25')
    result = finance.read(db, root.id)
    assert result['reference_prices']['certificate_rates'] == catalog
    assert result['item']['certificate_category'] == '成绩单'
    assert result['item']['children'][0]['certificate_category'] == '银行流水'
    from translation_list_projection import child_items
    rows = child_items(db, root.id, 'languagePair')
    assert next(row for row in rows if row['id'] == child.id)['certificate']['category'] == '银行流水'
    assert result['item']['project_file_id']
    page = finance.page(skip=0, limit=10, billing_month=None, client_id=client.id, db=db, user=user)
    parent = next(row for row in page['items'] if row['id'] == str(root.id))
    assert parent['certificate_category'] == '成绩单'
    assert parent['children'][0]['certificate_category'] == '银行流水'
    amounts['银行流水下载版'] = '26'
    amounts['NAATI盖章'] = '27.5'
    payload = rates.LibraryWrite(certificate_only=True, version=data['version'], items=[], certificate_amounts=amounts)
    updated = rates.put(client.id, payload, db, user)
    assert updated['items'] == []
    assert updated['certificate_rates']['items'][9]['amount'] == '26'
    assert updated['certificate_rates']['items'][8]['amount'] == '35'
    assert updated['certificate_rates']['items'][-1]['amount'] == '27.5'
    history = rates.history(client.id, page=1, db=db)['items'][0]
    assert history['after'][-1]['language_pair'] == 'NAATI盖章'
    assert history['after'][-1]['tax_prices'] == {'unit_price_incl_tax':'27.5'}
    with pytest.raises(HTTPException) as error:
        rates.put(client.id, payload, db, user)
    assert error.value.status_code == 409


@pytest.fixture
def catalog(monkeypatch):
    client = SimpleNamespace(id=uuid4(), client_short_name=certificates.CLIENT)
    # 老价目表已有人工调整，但没有盖章键。
    monkeypatch.setattr(certificates.metadata, 'read_many', lambda *_: {client.id:{'身份证':'19.5'}})
    return certificates.catalog(None, client)


def order(category='身份证', **values):
    row = dict(client_short_name=certificates.CLIENT, project_subtypes=['翻译'],
               language_pair=certificates.DIRECTIONS[0], certificate_category=category,
               word_count_matrix={'company':{'documents':1, 'pages':2, 'characters_no_spaces':201},
                                  'customer':{'documents':3, 'pages':4, 'characters_no_spaces':90}})
    return {**row, **values}


@pytest.mark.parametrize('pair', [*certificates.DIRECTIONS, '中-英', '中文（繁体）→英语（英国）'])
def test_automatic_stamp_and_translation_are_separate(catalog, pair):
    node = order(project_subtypes=['翻译', 'NAATI盖章'], language_pair=pair)
    translation, stamp = certificates.automatic_prices(catalog, node)
    assert translation['certificate_rule_key'] == '身份证'
    assert translation['metric'] == 'company_documents'
    assert translation['amount'] == '19.5'
    assert stamp['certificate_rule_key'] == stamp['project_subtype'] == 'NAATI盖章'
    assert stamp['amount'] == '25' and stamp['metric'] == 'company_pages'
    assert stamp['tax_prices'] == {'unit_price_incl_tax':'25'}
    for price in (translation, stamp):
        assert price['certificate_auto'] and price['currency'] == 'CNY'
        assert price['language_pair'] == pair and price['unit_size'] == '1'
        assert price['reference_id'] is None and certificates.scoped(price)
    assert certificates.automatic_prices(catalog, dict(node, certificate_category=None)) == [stamp]
    assert certificates.automatic_reference(catalog, node, dict(language_pair=pair)) is None
    assert certificates.automatic_reference(catalog, node, dict(language_pair=pair, project_subtype='NAATI盖章')) == stamp


def test_automatic_certificate_tiers_use_only_company_characters_and_bank_needs_choice(catalog):
    short = order('其余各类证明文件', word_count_matrix={'company':{'characters_no_spaces':200, 'words':350, 'pages':2}})
    long = order('其余各类证明文件')
    short_price, = certificates.automatic_prices(catalog, short)
    long_price, = certificates.automatic_prices(catalog, long)
    assert (short_price['metric'], short_price['unit_size'], short_price['amount']) == ('company_pages', '1', '25')
    assert (long_price['metric'], long_price['unit_size'], long_price['amount']) == ('company_characters_no_spaces', '1000', '125')
    auto_line = dict(language_pair=long['language_pair'], metric='customer_auto', unit_size=1)
    assert certificates.automatic_reference(catalog, long, auto_line) == long_price
    assert certificates.automatic_reference(catalog, long, dict(auto_line, metric='company_characters_no_spaces')) is None
    assert not certificates.automatic_prices(catalog, dict(short, word_count_matrix={'company':{'pages':2,'words':200}}))
    bank, = certificates.automatic_prices(catalog, order('银行流水'))
    assert bank['metric'] == 'company_pages' and bank['certificate_rule_key'] is None
    assert bank['amount'] is None and bank['tax_prices']['unit_price_incl_tax'] is None
    for variant, amount in [('柜台打印版','35'), ('下载版','25')]:
        selected = order('银行流水', certificate={'category':'银行流水','variant':variant})
        price, = certificates.automatic_prices(catalog, selected)
        assert price['certificate_rule_key'] == '银行流水' + variant and price['amount'] == amount


def test_no_auto_price_for_ineligible_or_existing_values(catalog):
    node = order()
    for change in [dict(client_short_name='其他客户'), dict(project_subtypes=['NAATI翻译','盖章']),
                   dict(language_pair='英语→中文'), dict(pricing_mode='fixed'), dict(price_aggregate=True),
                   dict(word_count_matrix={'customer':{'documents':1}}), dict(certificate_category='未知')]:
        assert not certificates.automatic_prices(catalog, dict(node, **change))
    price = dict(language_pair=node['language_pair'], project_subtype='翻译', currency='CNY',
                 metric='company_documents', unit_size=1)
    assert certificates.automatic_reference(catalog, node, price)['amount'] == '19.5'
    for change in [dict(currency='USD'), dict(unit_size=2), dict(metric='customer_auto:documents'),
                   dict(metric='company_pages'), dict(language_pair='日语→英语'), dict(amount=0),
                   dict(project_subtype='NAATI盖章'), dict(reference_id='other'),
                   dict(tax_prices={'unit_price_excl_tax':2}), dict(tax_prices={'unit_price_incl_tax':0}),
                   dict(tax_prices={'total_incl_tax':40})]:
        assert certificates.automatic_reference(catalog, node, dict(price, **change)) is None


def priced_context(db, user, subtype):
    client, root, child, leaf = context(db, user)
    client.client_short_name = certificates.CLIENT
    db.add(InterpretationLanguage(id=uuid4(), label='中文（简体）', is_active=True))
    for owner in (root, child, leaf):
        owner.language_pair = certificates.DIRECTIONS[1]
        owner.service_content = subtype
    for metric, count in [('pages',3), ('documents',1), ('characters_no_spaces',201)]:
        db.add(WordCountMetric(id=uuid4(), sub_order_id=leaf.id, dimension='company',
                               metric_type=metric, count_value=count))
    db.add(TranslationOrderInheritance(sub_order_id=leaf.id, overrides={'certificate':{'category':'身份证'}}))
    db.commit()
    db.expire_all()
    return client, root, leaf


def save_empty_prices(db, user, root, leaf, *subtypes):
    return finance.save_table_cell(db, user, root.id, finance.TablePatch(
        version=finance.read(db, root.id)['version'], order_id=leaf.id,
        prices=[dict(language_pair=leaf.language_pair, project_subtype=subtype,
                     currency='CNY', metric='customer_auto', unit_size=1, amount=None)
                for subtype in subtypes]
    ))['item']


def test_transcript_price_precedes_page_quantity(environment):
    db, (user, _, _) = environment
    _, root, leaf = priced_context(db, user, '翻译')
    db.get(TranslationOrderInheritance, leaf.id).overrides = {'certificate': {'category': '成绩单'}}
    db.query(WordCountMetric).filter_by(sub_order_id=leaf.id, dimension='company').filter(
        WordCountMetric.metric_type != 'documents').delete()
    db.add(WordCountMetric(id=uuid4(), project_id=root.id, dimension='company', metric_type='pages', count_value=2))
    db.add(WordCountMetric(id=uuid4(), sub_order_id=leaf.id, dimension='customer', metric_type='pages', count_value=5))
    db.commit()
    db.expire_all()
    def read_child():
        return finance.read(db, root.id)['item']['children'][0]['children'][0]
    child = read_child()
    price, = child['prices']
    assert price['certificate_auto'] and price['metric'] == 'company_pages'
    assert price['tax_prices'] == {'unit_price_incl_tax': '65'}
    assert price['quantity'] is None and price['total'] is None
    assert child['incomplete'] and not child['totals_incl_tax']
    assert not rates.order_rates(db, leaf)
    db.add(WordCountMetric(id=uuid4(), sub_order_id=leaf.id, dimension='company', metric_type='pages', count_value=3))
    db.commit()
    db.expire_all()
    assert read_child()['totals_incl_tax'] == {'CNY':'195.00'}


def test_finance_auto_prices_and_empty_table_patch_include_stamp_and_tax(environment):
    from customer_statements import build_statement
    db, (user, _, _) = environment
    client, root, leaf = priced_context(db, user, '翻译；NAATI盖章')
    data = finance.page(skip=0, limit=10, billing_month=None, client_id=client.id, db=db, user=user)
    assert data['certificate_rates_by_client'][str(client.id)] == rates.library(db, client.id)['certificate_rates']
    parent = next(row for row in data['items'] if row['id'] == str(root.id))
    node = parent['children'][0]['children'][0]
    assert [(row['project_subtype'],row['quantity'],row['total']) for row in node['prices']] == [
        ('翻译',1,'18.00'), ('NAATI盖章',3,'75.00')]
    assert node['totals_incl_tax'] == parent['totals_incl_tax'] == {'CNY':'93.00'}
    assert not parent['totals_excl_tax']
    statement = build_statement(db, root.id, None, '2026-11', 'project')
    assert statement['totals'] == parent['totals_incl_tax']
    assert [(row['file_type_secondary'],row['workload_unit'],row['subtotal']) for row in statement['rows']] == [
        ('身份证','份','18.00'), ('身份证','页','75.00')]
    assert not rates.order_rates(db, leaf)

    saved = save_empty_prices(db, user, root, leaf, '翻译', 'NAATI盖章')
    assert saved['totals_incl_tax'] == {'CNY':'93.00'}
    db.expire_all()
    actual = {row['project_subtype']:(row['metric'], Decimal(row['tax_prices']['unit_price_incl_tax']))
              for row in rates.order_rates(db, leaf)}
    assert actual == {'翻译':('company_documents',18), 'NAATI盖章':('company_pages',25)}
    assert not rates.library(db, client.id)['items']


def test_finance_client_subtotals_batch_certificate_lookup_across_months(environment):
    from sqlalchemy import event
    from models import Client, ProjectFile, TranslationProject

    db, (user, _, _) = environment
    client = Client(id=uuid4(), client_name='测试', client_short_name=certificates.CLIENT)
    db.add(client)
    # 跨月才能覆盖本页账期预加载范围之外的订单。
    for month in range(1, 11):
        project = TranslationProject(id=uuid4(), order_no=f'TP-26{month:02d}15-001', project_name='证件.pdf',
                                     client_id=client.id, language_pair=certificates.DIRECTIONS[0], service_content='翻译')
        db.add_all([project,
                    ProjectFile(id=uuid4(), translation_project_id=project.id, file_name='证件.pdf', storage_path='test',
                                file_type='证件类', file_type_secondary='身份证'),
                    WordCountMetric(id=uuid4(), project_id=project.id, dimension='company',
                                    metric_type='documents', count_value=1)])
    db.commit()
    lookups = []

    def capture(_conn, _cursor, sql, *_args):
        if 'JOIN project_file ON project_file.translation_project_id' in ' '.join(sql.split()):
            lookups.append(sql)

    event.listen(db.bind, 'before_cursor_execute', capture)
    try:
        result = finance.page(skip=0, limit=1, client_id=client.id, billing_month=None,
                              include_payment_status=True, paginate_children=False, db=db, user=user)
    finally:
        event.remove(db.bind, 'before_cursor_execute', capture)
    assert len(result['items']) == 1 and result['total'] == 10
    assert result['client_subtotals'][0]['totals_incl_tax'] == {'CNY':'180.00'}
    # 当前页、同月结算、跨页小计可各取一次，不能为每个未展示项目各查一次。
    assert 0 < len(lookups) <= 3


def test_finance_rereads_category_tier_and_bank_variant_before_saving(environment):
    db, (user, _, _) = environment
    _, root, leaf = priced_context(db, user, '翻译')
    for category, variant, total in [
        ('身份证',None,'18.00'), ('成绩单',None,'195.00'), ('其余各类证明文件',None,'25.13'),
        ('银行流水',None,None), ('银行流水','柜台打印版','105.00'), ('银行流水','下载版','75.00'),
    ]:
        patch_word_count_matrix(db, 'suborder', leaf.id, WordCountMatrixPatch(
            changes=[], certificate={'category':category, 'variant':variant}), updated_by=user.id)
        db.expire_all()
        parent = finance.read(db, root.id)['item']
        node = parent['children'][0]['children'][0]
        price, = node['prices']
        assert price['total'] == parent['totals_incl_tax'].get('CNY') == total
        assert not rates.order_rates(db, leaf)
    saved = save_empty_prices(db, user, root, leaf, '翻译')
    assert saved['totals_incl_tax'] == {'CNY':'75.00'}
    price, = rates.order_rates(db, leaf)
    assert Decimal(price['tax_prices']['unit_price_incl_tax']) == 25
    patch_word_count_matrix(db, 'suborder', leaf.id, WordCountMatrixPatch(
        certificate={'category':'银行流水','variant':'柜台打印版'}), updated_by=user.id)
    restored = finance.read(db, root.id)['item']['children'][0]['children'][0]
    assert restored['certificate']['variant'] == '柜台打印版'
    assert restored['totals_incl_tax'] == {'CNY':'75.00'}  # 已保存的单价不随分类改写


def test_classification_add_change_and_clear_refresh_all_views(environment):
    from crud import get_sub_orders_by_project
    from saved_data_sync import reads
    from translation_list_projection import child_items
    db, (user, _, _) = environment
    client, root, child, other = context(db, user)
    client.client_short_name = certificates.CLIENT
    root.file_type_secondary = '成绩单'
    db.commit()

    def verify(category):
        resources = set()
        token = reads.set(resources)
        try:
            projected = {row['id']: row for row in child_items(db, root.id, 'subProjectName')}
            assert TranslationOrderInheritance.__tablename__ in resources
            resources.clear()
            data = finance.page(skip=0, limit=10, billing_month=None, client_id=client.id, db=db, user=user)
            assert TranslationOrderInheritance.__tablename__ in resources
        finally:
            reads.reset(token)
        parent = next(row for row in data['items'] if row['id'] == str(root.id))
        assert parent['certificate_category'] == '成绩单'
        assert parent['project_file_id'] is None
        current = next(row for row in parent['children'] if row['id'] == str(child.id))
        assert current['certificate_category'] == category
        saved = next(row for row in get_sub_orders_by_project(db, root.id) if row.id == child.id)
        assert projected[child.id]['certificate'] == saved.certificate == current['certificate']
        assert projected[other.id]['certificate'] is None
        assert current['children'][0]['certificate_category'] is None

    previous = None
    verify(None)
    for category in ('身份证', '发票', None):
        patch_word_count_matrix(db, 'suborder', child.id, WordCountMatrixPatch(
            changes=[], certificate={'category': category} if category else None,
            expected_category=previous), updated_by=user.id)
        db.expire_all()
        verify(category)
        previous = category


@pytest.mark.parametrize('pair', ['中→英', '中-英', '中译英', '中文（简体）——美国英语', '中文（繁体）→英语（英国）', 'zh-CN→en-US'])
def test_certificate_english_scope(pair):
    price = dict(language_pair=pair, project_subtype='翻译', currency='CNY', metric='company_pages')
    assert certificates.scoped(price)
    assert not certificates.scoped(dict(price, language_pair='英语→中文'))


@pytest.mark.parametrize('subtype,metric,unit,amount', [
    ('翻译', 'company_characters_no_spaces', 1000, 125),
    ('NAATI盖章', 'company_pages', 1, 25),
])
def test_certificate_charge_does_not_create_generic_reference(environment, subtype, metric, unit, amount):
    db, (user, _, _) = environment
    client, root, child, leaf = context(db, user)
    client.client_short_name = certificates.CLIENT
    db.add(InterpretationLanguage(id=uuid4(),label='中文（简体）',is_active=True))
    for order in (root, child, leaf):
        order.language_pair = certificates.DIRECTIONS[1]
        order.service_content = subtype
    db.commit()
    write(db, user, root, leaf, [item(leaf.language_pair, str(amount), metric=metric,
                                    project_subtype=subtype, unit_size=unit, tax_prices={'unit_price_incl_tax':str(amount)})])
    assert rates.library(db, client.id)['items'] == []
    price = rates.order_rates(db, leaf)[0]
    assert float(price['unit_size']) == unit
    assert float(price['tax_prices']['unit_price_incl_tax']) == amount
    assert price['tax_prices'].get('unit_price_excl_tax') is None
