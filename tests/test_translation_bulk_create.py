"""笔译新增回归。仅在内存 SQLite 运行，性能计数不含建表、构造请求和事后断言。"""
from collections import Counter
from time import perf_counter
from uuid import uuid4

import pytest
from sqlalchemy import event
from tests.test_translation_direction_children import environment, case


def test_twelve_prefilled_files_use_batch(case):
    from schemas import TranslationProjectCreate
    from workflow_models import WorkflowInstance
    db, user, crud = case
    db.info['number_actor'] = user.id
    names = [f'file{i}.pdf' for i in range(1, 13)]
    details = {f'{i:03}': {'sub_project_name': name, 'language_pair': '中文→英语',
                            'word_count_matrix': {'company': {'words': i}}}
               for i, name in enumerate(names, 1)}
    payload = TranslationProjectCreate(project_name='资料', created_by=user.id, language_pair='中文→英语',
        initial_sub_order_names=names, initial_sub_order_details=details,
        submission_mode='normal_children', sub_orders_reviewed=True)
    counts = Counter()
    def count(conn, cursor, sql, *args):
        counts[sql.split()[0]] += 1
    event.listen(db.bind, 'before_cursor_execute', count)
    try:
        root = crud.create_translation_project(db, payload, order_no='TP-261217-017')
    finally:
        event.remove(db.bind, 'before_cursor_execute', count)
    print('12 files:', counts)
    rows = sorted(root.sub_orders, key=lambda r: r.sub_order_no)
    assert [r.sub_project_name for r in rows] == names
    assert [r.word_count_matrix['company']['words'] for r in rows] == list(range(1, 13))
    assert db.query(WorkflowInstance).count() == 13
    assert counts['SELECT'] < 200


def test_bulk_create(case):
    from schemas import TranslationProjectCreate
    from workflow_models import WorkflowInstance, WorkflowLog
    from translation_order_inheritance import TranslationOrderInheritance
    from business_numbering import BusinessNumberLease

    db, user, crud = case
    from system_change_audit import bind_actor, SystemChangeAudit
    assert db.bind.dialect.name == 'sqlite'
    bind_actor(db, user)
    counts = Counter()

    def count(conn, cursor, statement, *args):
        counts[statement.split()[0]] += 1

    event.listen(db.bind, 'before_cursor_execute', count)
    sizes = [16, 41, 40]
    plan = {'source_kind':'local','root_path':r'D:\资料','entries':[{'relative_path':'资料','files':[]}]+[
        {'relative_path':f'资料/组{i}', 'files':[f'文件{j}.docx' for j in range(size)]}
        for i,size in enumerate(sizes,1)]}
    details = {f'{i:03}.{j:03}':{'word_count_matrix':{'company':{'words':j}}}
               for i,size in enumerate(sizes,1) for j in range(1,size+1)}
    payload=TranslationProjectCreate(project_name='资料',project_status='confirmed',created_by=user.id,language_pair='中文→英语',service_content='翻译',
        initial_folder_import=plan,submission_mode='normal_children',sub_orders_reviewed=True, initial_sub_order_details=details)
    db.info['number_actor']=user.id
    start=perf_counter()
    root=crud.create_translation_project(db,payload,order_no='TP-261217-017')
    elapsed = perf_counter() - start
    event.remove(db.bind, 'before_cursor_execute', count)
    print(f'{elapsed:.4f}s {sum(counts.values())} statements {dict(counts)}')
    # 包含系统审计前后快照和 SQLite 的 PRAGMA 探测。
    assert sum(counts.values()) < 500
    assert counts['SELECT'] < 220
    rows = {r.sub_order_no: r for r in root.sub_orders}
    assert len(rows) == 100
    audits = db.query(SystemChangeAudit).filter_by(resource='translation_sub_order', operation='create').all()
    assert len(audits) == 100
    assert {audit.after['sub_order_no'] for audit in audits} == set(rows)
    assert all(audit.actor_id == user.id for audit in audits)
    for suffix, data in details.items():
        row = rows[f'{root.order_no}.{suffix}']
        assert row.word_count_matrix['company']['words'] == data['word_count_matrix']['company']['words']
        assert row.language_pair == root.language_pair
    assert db.query(TranslationOrderInheritance).count() == 100
    assert db.query(WorkflowInstance).count() == db.query(WorkflowLog).count() == 101
    leases = db.query(BusinessNumberLease).filter_by(state='used').all()
    assert {lease.number for lease in leases} == set(rows)


def test_stale_creation_key_cannot_attach_a_new_draft_to_an_old_order(case):
    from fastapi import HTTPException
    from models import TranslationProject
    from project_audit_models import ProjectOperationAudit
    from routers.translation_projects import create_project_endpoint, verify_creation_result
    from schemas import TranslationProjectCreate

    db, user, _ = case
    key = str(uuid4())
    original = TranslationProjectCreate(project_name='旧项目', initial_sub_order_names=['old.pdf'])
    saved = create_project_endpoint(original, db, user, key)
    saved.project_name = '后来改名'
    db.commit()
    assert verify_creation_result(original, key, db, user).id == saved.id
    assert create_project_endpoint(original, db, user, key).id == saved.id
    for changed in (original.model_copy(update={'project_name': '新项目'}),
                    original.model_copy(update={'initial_sub_order_names': ['new.pdf']})):
        with pytest.raises(HTTPException) as error:
            create_project_endpoint(changed, db, user, key)
        assert error.value.status_code == 409
        with pytest.raises(HTTPException) as error:
            verify_creation_result(changed, key, db, user)
        assert error.value.status_code == 409
    assert db.query(TranslationProject).count() == 1
    assert saved.project_name == '后来改名'
    audit = db.query(ProjectOperationAudit).filter_by(project_id=saved.id, operation_type='create').one()
    audit.project_snapshot = {'work_report_required': True}
    db.commit()
    with pytest.raises(HTTPException) as error:
        create_project_endpoint(original, db, user, key)
    assert error.value.status_code == 409


def test_recover_after_response_loss(case):
    from fastapi import HTTPException
    from models import TranslationProject, TranslationSubOrder
    from routers.translation_projects import create_project_endpoint, creation_result
    from schemas import TranslationProjectCreate
    db, user, _ = case
    key = str(uuid4())
    payload = TranslationProjectCreate(project_name='资料', initial_sub_order_names=['a.pdf', 'b.pdf'])
    assert creation_result(key, db, user) is None
    saved = create_project_endpoint(payload, db, user, key)
    assert creation_result(key, db, user).id == saved.id
    assert create_project_endpoint(payload, db, user, key).id == saved.id
    assert db.query(TranslationProject).count() == 1
    assert db.query(TranslationSubOrder).count() == 2
    from types import SimpleNamespace
    other = SimpleNamespace(id=uuid4())
    for operation in (lambda: creation_result(key, db, other),
                      lambda: create_project_endpoint(payload, db, other, key)):
        with pytest.raises(HTTPException) as error:
            operation()
        assert error.value.status_code == 409


def test_batch_failure_rolls_back(case, monkeypatch):
    import workflow_crud
    from models import TranslationProject, TranslationSubOrder
    from schemas import TranslationProjectCreate
    from business_numbering import BusinessNumberLease
    db, user, crud = case
    db.info['number_actor'] = user.id

    def fail(db, rows):
        assert len(rows) == 2
        raise ValueError('工作流初始化失败')

    monkeypatch.setattr(workflow_crud, 'init_new_sub_order_workflows', fail)
    payload = TranslationProjectCreate(project_name='资料', created_by=user.id,
                                       initial_sub_order_names=['a.pdf', 'b.pdf'])
    with pytest.raises(ValueError, match='工作流初始化失败'):
        crud.create_translation_project(db, payload, order_no='TP-261217-017')
    db.rollback()
    assert db.query(TranslationProject).count() == db.query(TranslationSubOrder).count() == 0
    assert db.query(BusinessNumberLease).count() == 0
