from decimal import Decimal
from uuid import uuid4
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from tests.test_arrangement_order_targets import orders
from word_count_models import WordCountMetric
import translation_customer_finance as finance


def setup(db, owner):
    root,child,third,_=orders(db,owner)
    old_number=root.order_no;root.order_no='TP-261101-001'
    child.sub_order_no=child.sub_order_no.replace(old_number,root.order_no)
    third.sub_order_no=third.sub_order_no.replace(old_number,root.order_no)
    for row,count in [(root,999),(child,300),(third,20)]:
        for metric,value in [('characters_no_spaces',count),('documents',2),('pages',4)]:
            db.add(WordCountMetric(id=uuid4(),project_id=row.id if row is root else None,sub_order_id=None if row is root else row.id,dimension='customer',metric_type=metric,count_value=value))
    db.commit()
    return root,child,third


def test_finance_read_batches_child_charge_queries(environment):
    from sqlalchemy import event
    from models import TranslationSubOrder

    db,(owner,_,_)=environment
    root,_,_=setup(db,owner)
    root_id=root.id
    queries=[]

    def track(_connection, _cursor, statement, _params, _context, _many):
        if 'FROM translation_sub_order_charge_item' in statement:
            queries.append(statement)

    def read_charge_query_count():
        queries.clear()
        event.listen(db.bind,'before_cursor_execute',track)
        try:
            result=finance.read(db,root_id)
        finally:
            event.remove(db.bind,'before_cursor_execute',track)
        return len(queries),result['item']

    baseline,_=read_charge_query_count()
    db.add_all([TranslationSubOrder(id=uuid4(),parent_project_id=root_id,sub_order_no=f'{root.order_no}.{index:03}',
                                    sub_project_name=f'批量子订单 {index}') for index in range(10,50)])
    db.commit()
    expanded,node=read_charge_query_count()
    assert len(node['children'])>=40
    assert 0<expanded<=baseline+1


def test_finance_read_batches_child_charge_queries_after_expiration(environment):
    """子单增加时，收费读取不得退化为逐条 SQL；仅使用隔离数据库。"""
    from sqlalchemy import event
    from models import TranslationSubOrder
    db,(owner,_,_)=environment
    root,_,_=setup(db,owner)
    project_id=root.id

    def measure():
        db.expire_all()
        statements=[]
        def capture(conn,cursor,statement,parameters,context,executemany):
            if statement.lstrip().upper().startswith('SELECT') and 'translation_sub_order_charge_item' in statement:
                statements.append(statement)
        event.listen(db.bind,'before_cursor_execute',capture)
        try:
            finance.read(db,project_id)
        finally:
            event.remove(db.bind,'before_cursor_execute',capture)
        return len(statements)

    initial=measure()
    db.add_all([TranslationSubOrder(id=uuid4(),parent_project_id=root.id,
        sub_order_no=f'{root.order_no}.{index:03}',sub_project_name='批量查询测试')
        for index in range(2,22)])
    db.commit()
    assert initial > 0
    assert measure() == initial


def write(db,owner,root,order,amount,**kwargs):
    data=finance.read(db,root.id)
    return finance.save(db,owner,root.id,finance.PriceWrite(version=data['version'],order_id=order.id,amount=amount,**kwargs))


def test_editor_commit_and_refresh_failure(environment, monkeypatch):
    db,(owner,_,_)=environment
    root,_,child=setup(db,owner)
    def submit(amount):
        payload=finance.PriceWrite(version=finance.read(db,root.id)['version'],order_id=child.id,amount=amount)
        return finance.update(root.id,payload,db,owner)
    result=submit('0.5')
    assert Decimal(result['saved_charge_items'][0]['unit_price_excl_tax']) == Decimal('0.5')
    def fail(*args):
        raise RuntimeError('refresh failed')
    monkeypatch.setattr(finance,'finance_order_response',fail)
    with pytest.raises(HTTPException) as captured:
        submit('0.6')
    assert captured.value.detail['code']=='finance_saved_refresh_failed'
    db.rollback()
    saved=finance.read(db,root.id,saved_order_id=child.id)
    assert Decimal(saved['saved_charge_items'][0]['unit_price_excl_tax']) == Decimal('0.6')


def test_document_requirements_and_quotation_save_with_customer_prices(environment):
    db,(owner,_,_)=environment;root,child,third=setup(db,owner)
    quote={'title':'测试报价单','client_name':'测试客户','items':[{'description':'翻译','quantity':10,'unit':'字','unit_price':'0.5','currency':'CNY'}],'notes':'随价格保存'}
    write(db,owner,root,third,'0.5')
    result=write(db,owner,root,third,'0.5',payment_method='special',quotation_required=True,statement_required=False,quotation_draft=quote)
    assert result['item']['quotation_required'] is True
    assert result['item']['statement_required'] is True
    assert result['item']['quotation_draft']['notes']=='随价格保存'
    assert result['item']['children'][0]['statement_required'] is True
    assert result['item']['children'][0]['children'][0]['statement_required'] is False
    from translation_finance_audit import history
    changes=history(db,root.id)['items']
    assert any(item['after'].get('quotation_required') is True for item in changes)


@pytest.mark.parametrize('method', ['statement', 'invoice'])
def test_default_settlement_rejects_manual_documents_and_unifies_requirements(environment, method):
    from models import TranslationSubOrder
    db, (owner, _, _) = environment
    root, _, leaf = setup(db, owner)
    extra = TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=f'{root.order_no}.009')
    db.add(extra)
    db.commit()
    for order, totals in [(leaf, {'adjusted_total': 100}), (extra, {'adjusted_total_incl_tax': 120})]:
        write(db, owner, root, order, None, pricing_mode='fixed', **totals)
    original = finance.read(db, root.id)
    with pytest.raises(HTTPException) as manual:
        finance.save(db, owner, root.id, finance.PriceWrite(version=original['version'], order_id=root.id,
            documents_only=True, payment_method='monthly', **{method+'_required':True}))
    assert manual.value.status_code == 422
    assert finance.read(db, root.id)['version'] == original['version']
    saved = finance.save(db, owner, root.id, finance.PriceWrite(version=original['version'], order_id=root.id,
        documents_only=True, payment_method='monthly', document_consistency_review={'snapshot': []}))
    assert saved['item']['payment_method'] == 'monthly'
    assert saved['document_consistency_review'] is None
    rows = finance.document_consistency_rows(saved['item'])
    assert len({(row['quotation'],row['statement'],row['invoice'],row['tax']) for row in rows}) == 1
    assert Decimal(next(row for row in rows if row['id']==str(extra.id))['totals_incl_tax']['CNY']) == 120
    unified = finance.save(db, owner, root.id, finance.PriceWrite(version=saved['version'],
        order_id=root.id, order_pricing_mode='fixed', pricing_mode='fixed', adjusted_total=220,
        document_consistency_review={'snapshot': []}))
    assert unified['document_consistency_review'] is None


def test_parent_aggregate_can_save_documents_without_rewriting_prices(environment):
    db,(owner,_,_)=environment;root,child,third=setup(db,owner)
    initial=write(db,owner,root,third,'0.5')
    before=initial['item']['totals']
    result=finance.save(db,owner,root.id,finance.PriceWrite(version=initial['version'],order_id=root.id,documents_only=True,payment_method='special',quotation_required=True,statement_required=False))
    assert result['item']['totals']==before
    assert result['item']['children'][0]['children'][0]['amount']=='0.5'
    assert result['item']['quotation_required'] is True and result['item']['statement_required'] is False
    with pytest.raises(HTTPException) as error:
        finance.save(db,owner,root.id,finance.PriceWrite(version=initial['version'],order_id=root.id,documents_only=True,quotation_required=False))
    assert error.value.status_code==409


def test_inherit_tree_leaf_rollup_override_and_reprice(environment):
    db,(owner,_,_)=environment;root,child,third=setup(db,owner)
    data=write(db,owner,root,root,'0.5')
    assert data['item']['totals']=={'CNY':'10.00'} # 仅最低层计入，避免999+300+20重复。
    assert data['item']['children'][0]['children'][0]['amount']=='0.5'
    data=write(db,owner,root,third,'1')
    assert data['item']['totals']=={'CNY':'20.00'}
    data=write(db,owner,root,root,'0.8')
    assert data['item']['children'][0]['amount']=='0.8'
    assert data['item']['children'][0]['children'][0]['amount']=='1' # 单独修改保留。
    assert data['item']['totals']=={'CNY':'20.00'}


@pytest.mark.parametrize('metric,expected',[('documents','6.00'),('pages','12.00')])
def test_documents_pages_zero_and_missing(environment,metric,expected):
    db,(owner,_,_)=environment;root,child,third=setup(db,owner)
    data=write(db,owner,root,root,'3',metric=metric)
    assert data['item']['totals']=={'CNY':expected}
    data=write(db,owner,root,third,'0',metric=metric,currency='USD')
    assert data['item']['totals']=={'USD':'0.00'}
    db.query(WordCountMetric).filter_by(sub_order_id=third.id,metric_type=metric).delete();db.commit()
    data=finance.read(db,root.id)
    assert data['item']['incomplete'] and not data['item']['totals']


def test_foreign_order_stale_and_decimal_rounding(environment):
    db,(owner,_,_)=environment;root,child,third=setup(db,owner)
    before=finance.read(db,root.id)
    data=write(db,owner,root,root,'0.1234')
    assert data['item']['totals']=={'CNY':'2.47'}
    with pytest.raises(HTTPException) as stale:finance.save(db,owner,root.id,finance.PriceWrite(version=before['version'],order_id=root.id,amount=1))
    assert stale.value.status_code==409;db.rollback()
    with pytest.raises(HTTPException) as foreign:write(db,owner,root,type('Order',(),{'id':uuid4()})(),1)
    assert foreign.value.status_code==422


def test_new_child_inherits_without_adjustments(environment):
    from models import TranslationSubOrder
    db,(owner,_,_)=environment;root,_,_=setup(db,owner)
    write(db,owner,root,root,'2',explanation='说明')
    # Simulate an adjustment recorded on the parent by older versions.
    finance.primary(root).total_excl_tax=Decimal('100')
    db.commit()
    assert finance.read(db,root.id)['item']['adjusted_totals_excl_tax']=={}
    child=TranslationSubOrder(id=uuid4(),parent_project_id=root.id,sub_order_no=root.order_no+'.002',sub_project_name='新文件.docx')
    db.add(child);db.flush();finance.inherit_new_order(db,child);db.flush()
    assert finance.primary(child).unit_price_excl_tax==Decimal('2')
    assert finance.primary(child).total_excl_tax is None


def test_filters_and_client_subtotals_cover_all_pages(environment):
    from models import Client
    from project_client_manager import ProjectClientManagerChange
    db,(owner,_,_)=environment;root,child,third=setup(db,owner)
    client=Client(id=uuid4(),client_name='甲测试公司',client_short_name='甲客户',client_manager='其他联系人')
    owner.full_name='客户经理甲'
    db.add(ProjectClientManagerChange(project_type='translation',project_id=root.id,revision=1,
        new_manager_id=owner.id,new_manager_name=owner.full_name,reason='登记客户经理'))
    db.add(client);root.client_id=client.id;db.commit()
    write(db,owner,root,root,'0.5',billing_month='2026-11')
    data=finance.page(skip=0,limit=1,keyword=None,project_status=None,billing_month='2026-11',client='测试 甲',client_manager='经理 甲',db=db)
    assert data['total']==1 and len(data['items'])==1
    assert data['client_subtotals'][0]['totals']=={'CNY':'10.00'}
    assert finance.page(skip=0,limit=1,keyword=None,project_status=None,billing_month='2026-10',client=None,client_manager=None,db=db)['total']==0
    assert finance.page(skip=0,limit=1,keyword=None,project_status=None,billing_month=None,client=None,client_manager='其他',db=db)['total']==0
    # 移至不存在的分页也保留全量客户小计。
    second=finance.page(skip=10,limit=1,keyword=None,project_status=None,billing_month='2026-11',client=None,client_manager=None,db=db)
    assert not second['items'] and second['client_subtotals'][0]['totals']=={'CNY':'10.00'}


def test_sub_client_filter_combines_with_customer_and_subtotals(environment):
    from models import Client, SubClient, TranslationProject

    db, (owner, _, _) = environment
    root, _, _, foreign = orders(db, owner)
    other = db.get(TranslationProject, foreign.parent_project_id)
    client = Client(id=uuid4(), client_name='海湾翻译服务', client_short_name='海湾')
    db.add(client)
    db.flush()
    sub_client = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code='CL-TEST.001',
                           client_name='杭州海湾翻译团队', client_short_name='杭州海湾')
    db.add(sub_client)
    db.flush()
    root.client_id = other.client_id = client.id
    root.sub_client_id = sub_client.id
    db.commit()

    params = dict(db=db, user=owner, skip=0, limit=1, billing_month=None)
    result = finance.page(**params, client='海湾', sub_client='翻译团队 cl-test.001')
    assert result['total'] == 1
    assert result['items'][0]['id'] == str(root.id)
    assert result['client_subtotals'][0]['project_count'] == 1
    assert finance.page(**params, client='其他', sub_client='杭州')['total'] == 0
    assert finance.page(**params, sub_client='cl-test_001')['total'] == 0


def test_order_number_month_includes_descendants_regardless_of_charge_month(environment):
    from models import TranslationSubOrder
    db,(owner,_,_)=environment;root,child,third=setup(db,owner)
    write(db,owner,root,root,'0.5',billing_month='2026-11')
    write(db,owner,root,third,'1',billing_month='2026-10')
    sibling=TranslationSubOrder(id=uuid4(),parent_project_id=root.id,sub_order_no=root.order_no+'.002',sub_project_name='第二份.docx')
    db.add(sibling);db.flush();finance.inherit_new_order(db,sibling)
    db.add(WordCountMetric(id=uuid4(),sub_order_id=sibling.id,dimension='customer',metric_type='characters_no_spaces',count_value=10));db.commit()
    finance.read(db,root.id)
    loaded=finance.crud.get_translation_project(db,root.id)
    assert finance.tree(loaded)['item']['totals']=={'CNY':'25.00'}
    assert finance.tree(loaded,'2026-11')['item']['totals']=={'CNY':'25.00'}
    assert finance.tree(loaded,'2026-10')['item']['totals']=={}


def test_only_mine_uses_registered_manager_id_not_same_name_contact(environment):
    from models import Client,TranslationProject
    from project_client_manager import ProjectClientManagerChange
    from annotation_progress_time import business_now
    db,(owner,member,_)=environment
    client=Client(id=uuid4(),client_name='自己负责的客户',client_short_name='本人客户',client_manager=owner.full_name)
    db.add(client);db.flush()
    projects=[TranslationProject(id=uuid4(),order_no=f'TP-SELF-{index}',project_name='测试.docx',client_id=client.id) for index in range(4)]
    db.add_all(projects);db.flush()
    for project,manager_id,name in [(projects[1],member.id,owner.full_name),(projects[2],owner.id,'经理旧姓名'),(projects[3],None,None)]:
        db.add(ProjectClientManagerChange(project_type='translation',project_id=project.id,revision=1,new_manager_id=manager_id,new_manager_name=name,actor_user_id=owner.id,actor_name=owner.full_name,reason='隔离测试',changed_at=business_now()))
    db.commit()
    kwargs=dict(skip=0,limit=10,keyword=None,project_status=None,billing_month=None,client=None,client_manager=None,db=db,user=owner)
    data=finance.page(**kwargs,only_mine=True,manager_basis='project')
    assert {row['id'] for row in data['items']}=={str(projects[2].id)}
    assert data['total']==1 and sum(row['project_count'] for row in data['client_subtotals'])==1
    # 两位项目登记经理各一单、并列主负责，按客户筛选仍可看该客户全部项目。
    assert finance.page(**kwargs,only_mine=True,manager_basis='customer')['total']==4
    assert finance.page(**kwargs,only_mine=False)['total']==4
