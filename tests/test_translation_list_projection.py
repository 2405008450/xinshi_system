"""列表投影仅使用隔离 SQLite，断言实际 SQL 不读取收费或完整子订单。"""
from uuid import uuid4
import pytest
from sqlalchemy import event
from tests.test_chat_participant_access import environment


def test_list_selects_visible_fields_and_counts_without_detail_sql(environment):
    from models import TranslationProject, TranslationSubOrder
    from crud import get_translation_projects
    from translation_list_projection import project_items, parse_fields
    db, users = environment
    root = TranslationProject(id=uuid4(), order_no='TP-261207-001', project_name='隐藏名称',
                              source_file_name='示例.pdf', project_status='confirmed', created_by=users[0].id)
    db.add(root)
    db.add_all(TranslationSubOrder(id=uuid4(), parent_project_id=root.id,
               sub_order_no=f'{root.order_no}.{n:03}', status='confirmed') for n in range(1, 4))
    db.commit(); db.expunge_all()
    sql = []
    def record(conn, cursor, statement, *args): sql.append(statement.lower())
    event.listen(db.bind, 'before_cursor_execute', record)
    try:
        fields = parse_fields('sourceFileName')
        rows = get_translation_projects(db, list_fields=fields)
        result = project_items(db, rows, fields)
    finally:
        event.remove(db.bind, 'before_cursor_execute', record)
    assert result[0]['source_file_name'] == '示例.pdf'
    assert result[0]['sub_order_count'] == 3
    assert 'sub_orders' not in result[0] and 'customer_charge_items' not in result[0]
    assert 'project_name' not in result[0] and 'assigned_translators' not in result[0]
    assert not any('charge' in s or 'manuscript_arrangement' in s for s in sql)
    child_sql = [s for s in sql if 'from translation_sub_order' in s]
    assert len(child_sql) == 1 and 'count(' in child_sql[0]
    assert not any('translation_project.remarks' in s for s in sql)


def test_workload_projection_keeps_statistics_without_customer_charges(environment):
    from models import TranslationProject
    from word_count_models import WordCountMetric
    from crud import get_translation_projects
    from translation_list_projection import project_items, parse_fields
    db, _ = environment
    root = TranslationProject(id=uuid4(), order_no='TP-261207-002', language_pair='中文→英语')
    db.add(root)
    db.add(WordCountMetric(id=uuid4(),project_id=root.id,dimension='company',metric_type='words',count_value=37))
    db.commit(); db.expunge_all()
    fields = parse_fields('wordCountMatrix,statementRequired,contactName,projectManagerName,assignedTranslators')
    result = project_items(db, get_translation_projects(db, list_fields=fields), fields)[0]
    assert result['word_count_matrix']['company']['words'] == 37
    assert result['sub_order_count'] == 0
    assert 'customer_charge_items' not in result


def test_all_configurable_columns_can_be_loaded_without_full_response(environment):
    from pathlib import Path
    import re
    from models import TranslationProject
    from crud import get_translation_projects
    from translation_list_projection import project_items, parse_fields
    db, _ = environment
    db.add(TranslationProject(id=uuid4(), order_no='TP-261207-003', project_status='confirmed'))
    db.commit(); db.expunge_all()
    source = Path('frontend/src/utils/translationProjectDetail.js').read_text(encoding='utf-8').split('export const translationSubOrderDetailItems')[0]
    keys = re.findall(r"key: '([^']+)'", source)
    fields = parse_fields(','.join(keys + ['aiSync']))
    result = project_items(db, get_translation_projects(db, list_fields=fields), fields)[0]
    assert 'ai_sync' in result and 'role_assignments' not in result
    assert 'sub_orders' not in result and 'customer_charge_items' not in result


def test_expanding_children_uses_projected_rows_without_charge_queries(environment):
    from models import TranslationProject, TranslationSubOrder
    from translation_list_projection import child_items
    db, _ = environment
    root = TranslationProject(id=uuid4(), order_no='TP-261207-004', project_status='confirmed')
    child = TranslationSubOrder(id=uuid4(),parent_project_id=root.id,sub_order_no=root.order_no+'.001',
                                sub_project_name='子文件.pdf',status='confirmed',remarks='隐藏备注')
    db.add_all([root,child]); db.commit(); db.expunge_all()
    sql=[]
    def record(conn,cursor,statement,*args): sql.append(statement.lower())
    event.listen(db.bind,'before_cursor_execute',record)
    try:
        result=child_items(db,root.id,'subProjectName,status,wordCountMatrix,translatorReturnTime')
    finally: event.remove(db.bind,'before_cursor_execute',record)
    assert len(result)==1 and result[0]['sub_project_name']=='子文件.pdf'
    assert 'word_count_matrix' in result[0]
    assert 'remarks' not in result[0] and 'customer_charge_items' not in result[0]
    assert not any('charge' in s for s in sql)
    assert not any('translation_sub_order.remarks' in s for s in sql)


def test_list_http_response_is_sparse_and_business_times_are_explicit(environment):
    from datetime import datetime
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from models import TranslationProject
    from routers.translation_projects import router
    from routers.auth import get_current_user
    from database import get_db
    db, users = environment
    db.add(TranslationProject(id=uuid4(),order_no='TP-261207-005',source_file_name='首屏.pdf',
                              project_status='confirmed',updated_at=datetime(2026,12,7,10,0)))
    db.commit()
    app=FastAPI(); app.include_router(router)
    app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[get_current_user]=lambda:users[0]
    response=TestClient(app).get('/projects/translation/list-page',params={'fields':'sourceFileName','limit':20})
    assert response.status_code==200, response.text
    data=response.json()
    assert data['total']==1 and data['items'][0]['source_file_name']=='首屏.pdf'
    assert data['items'][0]['updated_at']=='2026-12-07T10:00:00+08:00'
    assert 'customer_charge_items' not in data['items'][0] and 'sub_orders' not in data['items'][0]


def test_workload_keeps_translator_statistics_without_child_detail_or_prices(environment):
    from datetime import datetime
    from models import TranslationProject, TranslationSubOrder
    from manuscript_models import ManuscriptArrangement, ManuscriptDispatch
    from word_count_models import WordCountMetric
    from crud import get_translation_projects
    from translation_list_projection import project_items, parse_fields
    db, _ = environment
    root=TranslationProject(id=uuid4(),order_no='TP-261207-006',project_status='confirmed')
    dispatch=ManuscriptDispatch(id=uuid4(),status='confirmed',confirmed_at=datetime(2026,12,7,10))
    task=ManuscriptArrangement(id=uuid4(),translation_project_id=root.id,dispatch_id=dispatch.id,
        translator_id=uuid4(),translator_name_snapshot='统计译员',status='confirmed',translator_unit_price=100)
    db.add_all([root,dispatch,task,TranslationSubOrder(id=uuid4(),parent_project_id=root.id,sub_order_no=root.order_no+'.001',status='confirmed')])
    db.add(WordCountMetric(id=uuid4(),arrangement_id=task.id,dimension='planned',metric_type='words',count_value=75))
    db.commit(); db.expunge_all()
    sql=[]
    def record(conn,cursor,statement,*args): sql.append(statement.lower())
    event.listen(db.bind,'before_cursor_execute',record)
    try:
        fields=parse_fields('wordCountMatrix')
        result=project_items(db,get_translation_projects(db,list_fields=fields),fields)[0]
    finally: event.remove(db.bind,'before_cursor_execute',record)
    assert result['word_count_translators'][0]['planned']['words']==75
    assert 'assigned_translators' not in result
    assert 'translator_unit_price' not in str(result)
    assert not any('translator_unit_price' in statement or 'charge' in statement for statement in sql)
    assert all('count(' in statement for statement in sql if 'from translation_sub_order' in statement)


@pytest.mark.parametrize('value', ['customerChargeItems', 'subOrders', 'unknownField'])
def test_list_rejects_detail_relationships(value):
    from fastapi import HTTPException
    from translation_list_projection import parse_fields
    with pytest.raises(HTTPException): parse_fields(value)
