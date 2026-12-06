"""统计财务预加载不得随母订单数量产生逐条设置查询。"""
from uuid import uuid4
import pytest

from sqlalchemy import event

from models import Client, SubClient, TranslationProject
from project_statistics_finance import attach_finance
from tests.test_chat_participant_access import environment


def test_translation_statistics_batch_loads_pricing_and_subclient_settings(environment):
    db, _ = environment
    customer = Client(id=uuid4(), client_code='BATCH-STATS', client_name='统计客户')
    db.add(customer)
    selected = []
    for index in range(8):
        child = SubClient(id=uuid4(), parent_client_id=customer.id,
                         sub_client_code=f'BATCH-{index}', client_name=f'子客户{index}')
        db.add(child)
        project = TranslationProject(id=uuid4(), order_no=f'TP-261128-{index:03}',
                                     project_name='批量统计', client_id=customer.id,
                                     sub_client_id=child.id)
        db.add(project)
        selected.append(dict(id=str(project.id), client_name='统计客户', client_short_name='统计客户'))
    db.commit()
    db.expire_all()
    statements = []
    connection = db.connection()

    def capture(_conn, _cursor, statement, _parameters, _context, _many):
        statements.append(statement.lower())

    event.listen(connection, 'before_cursor_execute', capture)
    try:
        attach_finance(db, 'translation', selected)
    finally:
        event.remove(connection, 'before_cursor_execute', capture)
    for table in ('translation_project_documents', 'sub_client_finance_preference'):
        assert sum(f'from {table}' in sql for sql in statements) == 1
    assert all('finance' in row for row in selected)


@pytest.mark.parametrize('use_sub_client',[False,True])
def test_statistics_includes_automatic_customer_reference_prices(environment,use_sub_client):
    from decimal import Decimal
    from annotation_progress_time import business_now
    from customer_translation_rates import CustomerTranslationRate,SubClientTranslationRate
    from word_count_models import WordCountMetric
    db,users=environment
    customer=Client(id=uuid4(),client_name='参考价统计客户')
    child=SubClient(id=uuid4(),parent_client_id=customer.id,client_name='子客户')
    project=TranslationProject(id=uuid4(),client_id=customer.id,sub_client_id=child.id if use_sub_client else None,order_no='TP-261120-003',project_name='参考价订单',language_pair='英语→简中')
    db.add_all([customer,child,project]);db.flush()
    db.add(WordCountMetric(id=uuid4(),project_id=project.id,dimension='customer',metric_type='foreign_words',count_value=10))
    for key,amount in [('parent','1.5'),*([('sub:child','2.5')] if use_sub_client else [])]:
        rate=CustomerTranslationRate(id=uuid4(),client_id=customer.id,rate_key=key,language_pair='英语→简中',amount=Decimal(amount),currency='CNY',metric='foreign_words',unit_size=1,revision=1,active=True,updated_by=users[0].id,updated_at=business_now(),tax_prices={'unit_price_incl_tax':amount})
        db.add(rate);db.flush()
        if key.startswith('sub:'):db.add(SubClientTranslationRate(rate_id=rate.id,sub_client_id=child.id))
    db.commit();db.expire_all()
    selected=[dict(id=str(project.id),client_name='参考价统计客户',client_short_name='参考价统计客户')]
    attach_finance(db,'translation',selected)
    assert selected[0]['finance']['totals_incl_tax']=={'CNY':'25.00' if use_sub_client else '15.00'}
    assert selected[0]['finance']['totals_excl_tax']=={}
