"""仅使用隔离 SQLite 和内存提取结果，包含真实订单、工作量、编号和财务逻辑。"""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect

from tests.test_chat_participant_access import environment
from tests.test_translation_direction_children import case
from models import TranslationSubOrder
from schemas import TranslationProjectCreate, TranslationSubOrderCreate
from translation_page_split import TranslationPageSplit
from translation_page_service import PageOperation, read_context, operate, describe
from word_count_service import attach_entity_matrices


def test_migration_twice():
    from tools.apply_translation_page_split_migration import apply_migration
    with create_engine('sqlite://').begin() as conn:
        apply_migration(conn)
        apply_migration(conn)
        assert inspect(conn).get_table_names() == ['translation_page_split']
        assert inspect(conn).get_indexes('translation_page_split')[0]['column_names'] == ['project_id']


def source(case, monkeypatch, *, top=False):
    import document_word_count_jobs as jobs
    db, user, crud = case
    matrix = dict(company=dict(words=120, pages=3, documents=1), customer=dict(words=90, pages=3))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        project_name='样本.pdf' if top else '测试资料.zip', created_by=user.id, language_pair='中文→英语',
        word_count_matrix=matrix if top else {}, project_status='confirmed',
    ), order_no='TP-261213-910')
    row = root if top else crud.create_sub_order(db, TranslationSubOrderCreate(
        parent_project_id=root.id, sub_project_name='样本.pdf', language_pair='中文→英语',
        network_file_path=r'D:\资料\样本.pdf', word_count_matrix=matrix, created_by=user.id))
    pages = [dict(page=i, words=words, foreign_words=words//2, characters_no_spaces=words*2,
                  cjk_chars_korean_words=words//3) for i, words in enumerate((40, 0, 80), 1)]
    file = dict(name='样本.pdf', status='counted', page_counts=pages, pages=3, words=120,
                foreign_words=60, characters_no_spaces=240, cjk_chars_korean_words=39)
    monkeypatch.setattr(jobs, 'status', lambda actor, job_id:
        dict(status='completed', files=[file]) if job_id == 'mine' and actor == user.id else None)
    kind = 'project' if top else 'suborder'
    def show():
        return describe(*read_context(db, kind, row.id))
    def apply(revision=None, **kw):
        data = PageOperation(revision=revision or show()['revision'], **kw)
        return operate(db, kind, row.id, data, user.id)
    return root, row, show, apply, file


@pytest.mark.parametrize('top', [False, True])
def test_split_group_then_remaining_and_restore(case, monkeypatch, top):
    db, user, crud = case
    root, row, show, apply, file = source(case, monkeypatch, top=top)
    original = show()
    result = apply(groups=[[1, 3]], job_id='mine')
    assert [bool(item['child_no']) for item in result['pages']] == [True, False, True]
    assert result['owner_words'] == 0 and result['owner_pages'] == 1
    assert (row.project_name if top else row.sub_project_name) == '样本.pdf'
    assert result['history'][0]['order_nos'] == [original['source_no'] + '.001']
    db.expire_all()
    result = apply(groups=[[2]])
    assert result['owner_pages'] == 0 and result['file_name'] == '样本.pdf'
    assert (row.project_name if top else row.sub_project_name) == '样本'
    data = attach_entity_matrices(db, [root])
    group = [item for item in data.values() if item.page_split['role'] != 'summary']
    assert len(group) == 3
    for key, expected in [('words',120), ('pages',3), ('foreign_words',60), ('documents',1)]:
        assert sum(r.word_count_matrix['company'][key] for r in group) == expected
    assert sum(r.word_count_matrix['customer']['words'] for r in group) == 90
    if not top:
        assert root.page_split['totals']['words'] == 120
        assert root.word_count_by_direction[0]['word_count_matrix']['company']['words'] == 120
    from translation_list_projection import child_items, project_items
    from word_count_service import get_word_count_matrix
    [project] = project_items(db, [root], {'word_count_matrix'})
    assert project['page_split']['role'] == ('source' if top else 'summary')
    items = child_items(db, root.id, 'wordCountMatrix')
    assert [item['page_split']['role'] for item in items] == ([] if top else ['source']) + ['child', 'child']
    matrix = get_word_count_matrix(db, 'project' if top else 'suborder', row.id)
    assert matrix['page_file_name'] == '样本.pdf' and matrix['page_split']['remaining_pages'] == 0
    db.expire_all()
    undo = apply(undo_id=result['history'][-1]['id'])
    assert (row.project_name if top else row.sub_project_name) == '样本.pdf'
    assert undo['owner_pages'] == 1 and len(undo['history']) == 1
    undo = apply(undo_id=undo['history'][0]['id'])
    assert undo['history'] == [] and undo['owner_words'] == 120 and undo['owner_pages'] == 3
    assert db.query(TranslationPageSplit).count() == 0
    assert db.query(TranslationSubOrder).count() == int(not top)
    assert row.word_count_matrix['company']['foreign_words'] is None


def test_split_numbers_skip_lease_and_archive_in_batches(case, monkeypatch):
    from datetime import timedelta
    from sqlalchemy import event
    from business_numbering import BusinessNumberLease, BusinessNumberDeletionHistory, now

    db, user, crud = case
    root, row, show, apply, file = source(case, monkeypatch)
    scope = f'translation_suborder:{row.id}'
    reserved = row.sub_order_no + '.002'
    db.add(BusinessNumberLease(scope=scope, number=reserved, owner_id=user.id,
                               window_id=uuid4(), expires_at=now() + timedelta(minutes=5)))
    db.commit()
    file.update(pages=12, page_counts=[
        dict(page=i, words=10, characters_no_spaces=20, foreign_words=5,
             cjk_chars_korean_words=6 if i == 1 else 3) for i in range(1, 13)])
    queries = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith('SELECT') and 'FROM business_number_lease' in statement:
            queries.append(statement)
    engine = db.get_bind()
    event.listen(engine, 'before_cursor_execute', capture)
    try:
        result = apply(groups=[[i] for i in range(1, 13)], job_id='mine', accept_recount=True)
        numbers = result['history'][0]['order_nos']
        assert len(numbers) == 12 and reserved not in numbers
        assert len(queries) <= 2
        queries.clear()
        apply(undo_id=result['history'][0]['id'])
        assert len(queries) <= 1
    finally:
        event.remove(engine, 'before_cursor_execute', capture)
    assert {x.number for x in db.query(BusinessNumberDeletionHistory).filter_by(scope=scope)} == set(numbers)
    assert db.query(BusinessNumberLease).filter_by(number=reserved).one().state == 'active'


def test_split_all_and_page_ownership(case, monkeypatch):
    db, user, crud = case
    root, row, show, apply, file = source(case, monkeypatch)
    revision = show()['revision']
    for groups in ([], [[1,1]], [[1],[1]], [[4]]):
        with pytest.raises(HTTPException):
            apply(groups=groups, job_id='mine')
    with pytest.raises(HTTPException):
        apply(groups=[[1]], job_id='other')
    result = apply(groups=[[1],[2],[3]], job_id='mine')
    assert len(result['history'][0]['order_nos']) == 3
    with pytest.raises(HTTPException):
        apply(revision=revision, groups=[[2]], job_id='mine')
    with pytest.raises(HTTPException):
        apply(groups=[[2]])
    children = [r for r in crud.get_sub_orders_by_project(db, root.id) if r.id != row.id]
    assert [r.word_count_matrix['company']['words'] for r in children] == [40, 0, 80]
    assert all(r.page_split['role'] == 'child' for r in children)
    with pytest.raises(ValueError):
        crud.delete_sub_order(db, children[0].id)
    apply(undo_id=result['history'][0]['id'])
    assert row.sub_project_name == '样本.pdf'


def test_ocr_recount_and_transaction_rollback(case,monkeypatch):
    import translation_customer_finance as finance
    db, user, crud = case
    root, row, show, apply, file = source(case, monkeypatch)
    file['ocr_used'] = True
    file['words'] += 1
    file['page_counts'][0]['words'] += 1
    with pytest.raises(HTTPException, match='OCR'):
        apply(groups=[[1]],job_id='mine')
    with pytest.raises(HTTPException, match='逐页合计'):
        apply(groups=[[1]],job_id='mine',ocr_confirmed=True)
    def fail(*args, **kw):
        raise ValueError('test rollback')
    monkeypatch.setattr(finance,'after_page_split', fail)
    with pytest.raises(ValueError, match='rollback'):
        apply(groups=[[1]],job_id='mine',ocr_confirmed=True,accept_recount=True)
    assert show()['owner_words'] == 120
    assert db.query(TranslationSubOrder).count() == 1
    assert not db.query(TranslationPageSplit).count()
