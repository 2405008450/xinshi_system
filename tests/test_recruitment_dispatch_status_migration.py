from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, MetaData, Table, Column, Uuid, String, DateTime, JSON, Boolean, select

from tools.apply_recruitment_dispatch_status_migration import migrate


def test_dispatch_migration_is_atomic_and_repeatable(tmp_path):
    engine = create_engine('sqlite:///:memory:')
    schema = MetaData()
    projects = Table('recruitment_project', schema, Column('id', Uuid, primary_key=True),
                     Column('order_no', String), Column('project_status', String), Column('updated_at', DateTime))
    metadata = Table('pricing_scope_metadata', schema, Column('kind', String, primary_key=True),
                     Column('entity_id', Uuid, primary_key=True), Column('payload', JSON), Column('updated_at', DateTime))
    progress = Table('recruitment_project_progress', schema, Column('id', Uuid, primary_key=True),
                     Column('project_id', Uuid), Column('from_status', String), Column('to_status', String),
                     Column('note', String), Column('is_system', Boolean), Column('occurred_at', DateTime))
    schema.create_all(engine)
    uid, untouched = uuid4(), uuid4()
    with engine.begin() as conn:
        conn.execute(projects.insert(), [dict(id=uid, order_no='HP-1', project_status='full_time_dispatch'),
                                       dict(id=untouched, order_no='HP-2', project_status='closed')])
        conn.execute(metadata.insert().values(kind='recruitment_project', entity_id=uid,
                     payload={'project_subtype': '全职猎头', 'other': 'keep'}, updated_at=datetime(2026, 1, 1)))
    with pytest.raises(ValueError, match='已有其他项目子类型'), engine.begin() as conn:
        migrate(conn, apply=True, backup_path=tmp_path / 'backup.json')
    with engine.begin() as conn:
        conn.execute(metadata.update().values(payload={'other': 'keep'}))
        assert migrate(conn) == ['HP-1']
        assert conn.execute(select(projects.c.project_status).where(projects.c.id == uid)).scalar_one() == 'full_time_dispatch'
        assert migrate(conn, apply=True, backup_path=tmp_path / 'backup.json', expected_count=1) == ['HP-1']
        assert migrate(conn, apply=True, backup_path=tmp_path / 'backup.json', expected_count=1) == []
        assert conn.execute(select(metadata.c.payload)).scalar_one() == {'other': 'keep', 'project_subtype': '全职外派'}
        statuses = dict(conn.execute(select(projects.c.order_no, projects.c.project_status)).all())
        assert statuses == {'HP-1': 'sourcing', 'HP-2': 'closed'}
        assert len(conn.execute(select(progress)).all()) == 1
    assert 'full_time_dispatch' in (tmp_path / 'backup.json').read_text(encoding='utf-8')
