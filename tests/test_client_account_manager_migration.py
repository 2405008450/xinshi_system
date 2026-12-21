"""只使用内存 SQLite 验证档案经理表，不读取应用数据库配置。"""
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError

from tools.apply_client_account_manager_migration import apply_migration


@pytest.fixture
def isolated():
    engine = create_engine('sqlite://')
    with engine.begin() as connection:
        connection.exec_driver_sql('PRAGMA foreign_keys=ON')
        ids = {table: uuid4() for table in ('client', 'sub_client', 'app_user')}
        for table, uid in ids.items():
            connection.exec_driver_sql(f'CREATE TABLE {table} (id CHAR(32) PRIMARY KEY)')
            connection.exec_driver_sql(f'INSERT INTO {table} (id) VALUES (?)', (uid.hex,))
        yield connection, ids
    engine.dispose()


def test_account_manager_migration_is_scoped_and_repeatable(isolated):
    connection, ids = isolated
    before = set(inspect(connection).get_table_names())
    apply_migration(connection)
    from client_account_manager import ClientAccountManager

    table = ClientAccountManager.__table__
    inspector = inspect(connection)
    assert set(inspector.get_table_names()) == before | {'client_account_manager'}
    assert inspector.get_pk_constraint(table.name)['constrained_columns'] == ['id']
    assert {tuple(item['column_names']) for item in inspector.get_unique_constraints(table.name)} == {
        ('client_id', 'manager_id'), ('sub_client_id', 'manager_id'),
    }
    assert [item['column_names'] for item in inspector.get_indexes(table.name)] == [['manager_id']]
    assert {fk['constrained_columns'][0]: fk['referred_table'] for fk in inspector.get_foreign_keys(table.name)} == {
        'client_id': 'client', 'sub_client_id': 'sub_client', 'manager_id': 'app_user',
    }
    assert table.c.created_at.type.timezone
    row = connection.execute(table.insert().values(
        client_id=ids['client'], manager_id=ids['app_user'], source='legacy_name',
        source_name='示例员工', reason='按历史登记核实',
    ))
    assert row.last_inserted_params()['created_at'].utcoffset() == timedelta(hours=8)
    apply_migration(connection)
    assert connection.execute(select(table.c.id)).scalars().all() == [row.inserted_primary_key[0]]
    for table_name, uid in ids.items():
        assert connection.exec_driver_sql(f'SELECT * FROM {table_name}').all() == [(uid.hex,)]


def test_account_manager_owner_source_and_identity_constraints(isolated):
    connection, ids = isolated
    apply_migration(connection)
    from client_account_manager import ClientAccountManager

    table = ClientAccountManager.__table__
    base = dict(manager_id=ids['app_user'], source='legacy_name', source_name='示例员工', reason='核实历史记录')
    parent = dict(base, client_id=ids['client'])
    child = dict(base, sub_client_id=ids['sub_client'], source='contact', source_contact_id=uuid4())
    for invalid in (
        base, dict(parent, sub_client_id=ids['sub_client']), dict(parent, source='other'),
        dict(parent, source_name='  '), dict(parent, reason=''), dict(parent, manager_id=None),
        dict(parent, manager_id=uuid4()), dict(parent, client_id=uuid4()), dict(child, sub_client_id=uuid4()),
    ):
        with pytest.raises(IntegrityError):
            connection.execute(table.insert().values(**invalid))
    for valid in (parent, child):
        connection.execute(table.insert().values(**valid))
        with pytest.raises(IntegrityError):
            connection.execute(table.insert().values(**dict(valid, source='contact', source_contact_id=uuid4())))
    assert len(connection.execute(select(table.c.id)).all()) == 2
