"""拆页计价、对账单、发票结算及撤回。只使用隔离内存数据库。"""
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook

import crud
import customer_statements as statements
import customer_statement_workspace as workspace
import translation_customer_finance as finance
import translation_special_settlement as special
from finance_settlement_ledger import order_details, statement_details
from invoice_workflow import selected_incl_totals
from models import TranslationSubOrder, TranslationSubOrderChargeItem
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_direction_children import case
from tests.test_translation_page_split import source as sample_file
from translation_page_split import TranslationPageSplit
from word_count_models import WordCountMetric


def make_split(db, client, actor, *, nested=True, fixed=False, full=False):
    root = project(db, client, fixed=fixed)
    source = root
    number = root.order_no
    original = root.customer_charge_items[0]
    words = db.query(WordCountMetric).filter_by(project_id=root.id).one()
    if nested:
        number += '.001'
        source = TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=number,
                                     sub_project_name='待拆文件.pdf', language_pair=root.language_pair)
        source.customer_charge_items.append(TranslationSubOrderChargeItem(id=uuid4(), **{
            col.name:getattr(original,col.name) for col in original.__table__.columns
            if col.name not in ('id','translation_project_id','sub_order_id')
        }))
        db.add(source)
        root.customer_charge_items.remove(original)
        words.project_id = None
        words.sub_order_id = source.id
    words.count_value = 0 if full else 600
    children = []
    groups = [[1], [2, 3]] if full else [[1], [2]]
    for index, pages in enumerate(groups, 1):
        child = TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=f'{number}.{index:03}',
                                    sub_project_name=f'拆出{index}.pdf', language_pair=root.language_pair)
        db.add(child)
        children.append(child)
        db.add(WordCountMetric(id=uuid4(), sub_order_id=child.id, dimension='customer',
                               metric_type='words', count_value=400 if index == 1 else 800 if full else 200))
    record = TranslationPageSplit(source_id=source.id, project_id=root.id, file_name='待拆文件.pdf',
        page_counts=[{'page':i, 'words':n} for i,n in enumerate([400,200,600],1)],
        batches=[{'source_no':number,'children':[{'id':str(child.id),'pages':pages} for child,pages in zip(children,groups)]}])
    db.add(record)
    db.flush()
    db.expire(root, ['sub_orders'])
    crud._attach_word_count_matrices(db, projects=[root])
    finance.check_page_split_finance(db, root, source)
    undo = finance.after_page_split(db, root, source, children, actor_id=actor.id)
    return root, source, children, undo


@pytest.mark.parametrize('nested,full', [(True, False), (True, True), (False, False), (False, True)])
def test_split_prices_statements_and_invoices(context, nested, full):
    _, db, clients, _, actor = context
    root, source, children, _ = make_split(db, clients[0], actor, nested=nested, full=full)
    node = finance.read(db, root.id)['item']
    file = node['children'][0] if nested else node
    assert file['page_split']['role'] == 'source' and not file.get('price_aggregate')
    expected = ['0.00','40.00','80.00'] if full else ['60.00','40.00','20.00']
    assert file['page_split_own']['billing_totals'] == {'CNY':expected[0]}
    assert [row['billing_totals']['CNY'] for row in file['children']] == expected[1:]
    assert [row['amounts']['CNY'] for row in order_details(node)] == expected
    from translation_payment_confirmation import matched_order_total
    from translation_revenue import translation_order_details
    assert matched_order_total([finance.payment_match_order(node)], [source.id, *[row.id for row in children]], 'CNY')['amount'] == '120.00'
    details = list(translation_order_details(node))
    assert [row['billing_totals']['CNY'] for row in details if row['page_split']['role'] != 'summary'] == expected
    assert node['billing_totals'] == {'CNY':'120.00'}
    assert node['totals_incl_tax'] == {'CNY':'127.20'}
    selected = finance.paginate_child_orders([node],0,10,expand_all_orders=False)[0]
    assert selected and selected[0]['children']
    for mode in ('children', 'parents', 'all'):
        data = statements.build_statement(db, root.id, None, '2026-11', 'project', mode)
        assert data['totals'] == {'CNY':'120.00'}
        counted = [row for row in data['rows'] if row.get('counted_in_total',True)]
        assert [row['page_split']['role'] for row in counted] == ['source','child','child']
        assert [row['subtotal'] for row in counted] == expected
        assert [row['amounts']['CNY'] for row in statement_details(data['rows'])] == expected
        if mode == 'parents':
            sheet = load_workbook(BytesIO(statements.excel_bytes(data))).active
            text = ' '.join(str(cell.value or '') for row in sheet for cell in row)
            assert '已拆页' in text and '拆页子单' in text
    special.apply_settings(node, {str(root.id):{'tax_mode':'incl_tax'}})
    if nested:
        assert special.billing_totals(node, tax_mode='incl_tax') == {'CNY':Decimal('127.20')}
    else:
        assert Decimal(special.billing_totals(node)['CNY']) == Decimal(expected[0])*Decimal('1.06')
    node['effective_billing_tax_mode'] = 'incl_tax'
    node['billing_totals'] = node['totals_incl_tax']
    assert selected_incl_totals(node) == {'CNY':Decimal('127.20')}


@pytest.mark.parametrize('full', [False, True])
def test_split_fixed_rounding_and_undo(context, full):
    _, db, clients, _, actor = context
    root, source, children, undo = make_split(db,clients[0],actor,nested=False,fixed=True,full=full)
    node = finance.read(db, root.id)['item']
    expected = ['0.00','166.67','333.33'] if full else ['166.66','166.67','166.67']
    assert [row['amounts']['CNY'] for row in order_details(node)] == expected
    assert not any(child['fixed_pricing_from'] for child in node['children'])
    data = statements.build_statement(db, root.id, None, '2026-11', 'project', 'parents')
    assert [row['subtotal'] for row in data['rows']] == expected
    assert data['totals'] == {'CNY':'500.00'}
    finance.after_page_split(db, root, source, children, undo=True, snapshot=undo, actor_id=actor.id)
    assert source.customer_charge_items[0].total_excl_tax == Decimal('500')
    assert source.customer_charge_items[0].total_incl_tax == Decimal('530')
    assert db.query(TranslationSubOrderChargeItem).count() == 1


def test_split_guard_rejects_current_statement_and_invoice(context):
    _, db, clients, _, actor = context
    root = project(db, clients[0])
    current = workspace.StatementWorkspace(client_id=clients[0].id, revision=1, payload={
        'boards':[{'id':'board','name':'已生效'}],
        'tasks':{'file':{'board_id':'board','rows':[{'root_id':str(root.id)}]}}})
    db.add(current)
    db.flush()
    with pytest.raises(HTTPException, match='对账单'):
        finance.check_page_split_finance(db, root, root)
    current.payload = {'boards':[{'id':'board','status':'void'}], 'tasks':current.payload['tasks']}
    finance.check_page_split_finance(db, root, root)
    from translation_document_requirements import TranslationProjectDocuments
    db.add(TranslationProjectDocuments(project_id=root.id, quotation_revision=1,
        quotation_data={'_invoice':{'invoice_status':'issued'}}))
    db.flush()
    with pytest.raises(HTTPException, match='开票'):
        finance.check_page_split_finance(db, root, root)


@pytest.mark.parametrize('top',[False,True])
def test_real_split_two_batches_then_reverse_with_pricing(case, monkeypatch, top):
    from translation_quantity_basis import TranslationChargeQuantityBasis
    from customer_translation_rates import TranslationChargeDirection
    from pricing_scope_metadata import PricingScopeMetadata
    from translation_document_requirements import TranslationProjectDocuments
    db, actor, _ = case
    root, file, show, apply, _ = sample_file(case, monkeypatch, top=top)
    charge = TranslationSubOrderChargeItem(id=uuid4(), sequence_no=1, item_name='翻译费', pricing_mode='metric',
        currency='CNY', metric_type='words', unit_size=1, unit_price_excl_tax=Decimal('0.50'))
    file.customer_charge_items.append(charge)
    db.flush()
    db.add_all([
        TranslationChargeQuantityBasis(charge_id=charge.id,mode='company_words'),
        TranslationChargeDirection(charge_id=charge.id,language_pair=file.language_pair),
        PricingScopeMetadata(kind='translation_charge',entity_id=charge.id,payload={'project_subtype':'翻译'}),
        TranslationProjectDocuments(project_id=root.id,quotation_revision=1,quotation_data={
            '_additional_service_fees':{str(file.id):{'layout':{'amount':'5','unit':'pages','currency':'CNY'}}}}),
    ])
    db.commit()
    for i, groups in enumerate(([[1]], [[2,3]])):
        result = apply(groups=groups, **({'job_id':'mine'} if not i else {}))
        db.expire_all()
        node = finance.read(db,root.id)['item']
        own = node if top else node['children'][0]
        assert node['billing_totals'] == {'CNY':'75.00'}
        assert own['page_split_own']['billing_totals'] == {'CNY':'50.00' if not i else '0.00'}
        assert own['children'][0]['prices'][0]['metric']=='company_words'
        assert own['children'][0]['prices'][0]['project_subtype']=='翻译'
        assert own['children'][0]['billing_totals'] == {'CNY':'25.00'}
    for batch in reversed(result['history']):
        apply(undo_id=batch['id'])
        db.expire_all()
        assert finance.read(db,root.id)['item']['billing_totals']=={'CNY':'75.00'}
    assert show()['owner_words']==120
    for model in (TranslationSubOrderChargeItem, TranslationChargeDirection, TranslationChargeQuantityBasis, PricingScopeMetadata):
        assert db.query(model).count()==1
    fees = db.get(TranslationProjectDocuments,root.id).quotation_data['_additional_service_fees']
    assert list(fees)==[str(file.id)]


def test_prices_saved_independently_for_source_and_child(context):
    _,db,clients,_,actor=context
    root,source,children,_ = make_split(db,clients[0],actor)
    before=finance.read(db,root.id)
    result=finance.update(root.id,finance.PriceWrite(version=before['version'],order_id=source.id,
        pricing_mode='metric',metric='words',unit_size=1000,amount=200),db,actor)
    file=result['item']['children'][0]
    assert file['billing_totals']=={'CNY':'120.00'}
    assert file['children'][0]['billing_totals']=={'CNY':'40.00'}
    assert result['item']['billing_totals']=={'CNY':'180.00'}
    with pytest.raises(HTTPException, match='下级含拆页'):
        finance.update(root.id,finance.PriceWrite(version=result['version'],order_id=root.id,
            order_pricing_mode='fixed',pricing_mode='fixed',adjusted_total=100),db,actor)


def test_undo_cannot_delete_new_pricing(case,monkeypatch):
    db,actor,_ = case
    root,file,show,apply,_ = sample_file(case, monkeypatch)
    batch = apply(groups=[[1]],job_id='mine')['history'][0]
    child = db.query(TranslationSubOrder).filter_by(sub_order_no=batch['order_nos'][0]).one()
    child.customer_charge_items.append(TranslationSubOrderChargeItem(id=uuid4(),sequence_no=1,
        item_name='翻译费',pricing_mode='fixed',currency='CNY',total_excl_tax=Decimal('15.50')))
    db.commit()
    db.expire_all()
    with pytest.raises(HTTPException,match='财务资料已变动'):
        apply(undo_id=batch['id'])
    assert show()['owner_pages']==2
    assert child.customer_charge_items[0].total_excl_tax==Decimal('15.50')


def test_statement_workspace_never_hides_zero_source_or_double_counts_ordinary_orders(context):
    from statement_pdf import pdf_bytes
    _,db,clients,_,actor=context
    root,source,children,_ = make_split(db,clients[0],actor,full=True)
    other=TranslationSubOrder(id=uuid4(),parent_project_id=root.id,sub_order_no=root.order_no+'.002',
        sub_project_name='普通订单.pdf',language_pair=root.language_pair)
    other.customer_charge_items.append(TranslationSubOrderChargeItem(id=uuid4(),sequence_no=1,
        item_name='翻译费',pricing_mode='fixed',currency='CNY',total_excl_tax=Decimal('18')))
    db.add(other)
    db.commit()
    db.expire_all()
    node=finance.read(db,root.id)['item']
    assert node['billing_totals']=={'CNY':'138.00'}
    rows=statements.build_statement(db,root.id,None,'2026-11','project',group_directions=False)['rows']
    board=dict(id='b1',tax_included=False,fields=dict(company=statements.COMPANY,title='测试',
        client_name='测试客户',client_code='CL-TEST'))
    tasks={row['task_id']:dict(id=row['task_id'],month='2026-11',board_id='b1',rows=[row]) for row in rows}
    payload=dict(boards=[board],tasks=tasks,roots={str(root.id):workspace.outline(node)})
    doc=workspace.display_data(payload,board,mode='parents',include_private=False)
    assert doc['totals']=={'CNY':'138.00'}
    summary,remaining,first,second=doc['rows']
    assert summary['task_ids']==[str(other.id)] and summary['subtotal']=='18.00'
    assert remaining['task_id']==str(source.id) and remaining['subtotal']=='0.00'
    assert [first['task_id'],second['task_id']]==[str(row.id) for row in children]
    assert pdf_bytes([doc]).startswith(b'%PDF')
