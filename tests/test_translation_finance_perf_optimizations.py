"""验证笔译项目与财务专项优化：对账单倒排索引缓存与实时失效、Consultation.client_source 批量消除 N+1。"""
from uuid import uuid4

from sqlalchemy import event

import translation_statement_status as statement_status
from customer_statement_workspace import StatementWorkspace
from models import Client, Consultation, TranslationProject
from tests.test_chat_participant_access import environment  # noqa: F401


def test_statement_workspace_index_caches_and_invalidates_on_flush(environment):  # noqa: F811
    db, _ = environment
    engine = db.get_bind()
    sql_count = []
    listener = lambda *a: sql_count.append(1)
    event.listen(engine, 'before_cursor_execute', listener)
    try:
        client = Client(id=uuid4(), client_name='测试客户A', client_short_name='客户A')
        project = TranslationProject(id=uuid4(), order_no='TP-261205-001', project_name='项目1', client_id=client.id)
        db.add_all([client, project])
        db.flush()
        ws = StatementWorkspace(
            client_id=client.id,
            revision=1,
            payload={
                'boards': [{'id': 'b1', 'name': '12月对账单', 'status': 'active'}],
                'tasks': {
                    't1': {
                        'id': 't1',
                        'board_id': 'b1',
                        'month': '2026-12',
                        'rows': [{'root_id': str(project.id), 'order_no': project.order_no}],
                    }
                },
                'roots': {str(project.id): True},
            },
        )
        db.add(ws)
        db.commit()

        # 第一次加载构建索引
        sql_count.clear()
        statement_status.attach(db, [project])
        assert len(project.statement_status) == 1
        assert project.statement_status[0]['board_name'] == '12月对账单'
        assert len(sql_count) >= 1

        # 第二次命中进程内缓存，0 条 SQL
        sql_count.clear()
        statement_status.attach(db, [project])
        boards = statement_status.customer_boards(db, [client.id])
        assert len(sql_count) == 0
        assert len(boards[str(client.id)]) == 1

        # 修改对账单工作区后，after_flush 自动失效缓存并立刻读到新名称
        ws.payload = {
            **ws.payload,
            'boards': [{'id': 'b1', 'name': '12月对账单-已改名', 'status': 'active'}],
        }
        db.commit()
        statement_status.attach(db, [project])
        assert project.statement_status[0]['board_name'] == '12月对账单-已改名'
    finally:
        event.remove(engine, 'before_cursor_execute', listener)


def test_consultation_client_source_batch_loads_without_n_plus_one(environment):  # noqa: F811
    db, _ = environment
    engine = db.get_bind()
    consultation_queries = []

    def count_consultation(_conn, _cursor, statement, *_rest):
        if 'FROM consultation' in ' '.join(statement.split()):
            consultation_queries.append(statement)

    event.listen(engine, 'before_cursor_execute', count_consultation)
    try:
        client = Client(id=uuid4(), client_name='测试客户B', client_short_name='客户B')
        db.add(client)
        db.flush()
        for idx in range(15):
            cons = Consultation(id=uuid4(), client_id=client.id, client_source=f'来源-{idx}')
            proj = TranslationProject(
                id=uuid4(),
                order_no=f'TP-261205-{idx + 10:03d}',
                project_name=f'项目{idx}',
                client_id=client.id,
                consultation_id=cons.id,
            )
            db.add_all([cons, proj])
        db.commit()

        # 在新查询中批量加载 15 个项目并逐个读取 client_source，只应触发 1 次 consultation 查询
        db.expire_all()
        loaded = db.query(TranslationProject).order_by(TranslationProject.order_no).all()
        consultation_queries.clear()
        sources = [item.client_source for item in loaded]
        assert len(sources) == 15
        assert sources[0] == '来源-0'
        assert len(consultation_queries) == 1
    finally:
        event.remove(engine, 'before_cursor_execute', count_consultation)
