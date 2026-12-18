from uuid import uuid4

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from client_consolidation_history import ClientConsolidationHistory, history_page
from tools.apply_client_consolidation_migration import apply_migration


def test_only_history_is_created_and_queryable_from_both_sides():
    import main  # noqa: F401 只注册关联模型，不运行服务启动钩子。
    engine = create_engine('sqlite://')
    with engine.begin() as conn:
        apply_migration(conn)
        apply_migration(conn)
        assert inspect(conn).get_table_names() == ['client_consolidation_history']
        assert len(inspect(conn).get_indexes('client_consolidation_history')) == 2
    with Session(engine) as db:
        target, first, second = uuid4(), uuid4(), uuid4()
        db.add(ClientConsolidationHistory(
            target_id=target, target_code='TARGET', target_name='演示',
            sources=[], source_ids=[str(first), str(second)], actor_id=uuid4(), actor_name='操作人',
            changes=[dict(section='客户联系人', label='小李', source_code='SRC', before='', after='小李',
                          contact_details={'before': '', 'after': '小李：仅授权可见'})]))
        db.commit()
        for key in (first, second, target):
            data = history_page(db, key, 1, 10)
            assert data['total'] == 1 and data['items'][0]['occurred_at'].endswith('+08:00')
            assert '仅授权可见' not in str(data)
        assert history_page(db, uuid4(), 1, 10)['total'] == 0
        db.info['client_contacts_visible'] = True
        assert '仅授权可见' in str(history_page(db, target, 1, 10))
        assert history_page(db, target, 2, 1)['items'] == []
    engine.dispose()
