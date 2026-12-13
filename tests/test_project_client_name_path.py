from types import SimpleNamespace

from project_client_name_path import attach_client_name_paths
from tests.test_sub_client_numbering import ROOT, child, db, root


def test_complete_paths_keep_duplicate_names_at_different_levels(db):
    root_id = root(db)
    first = child(db, root_id, ROOT + '.001')
    second = child(db, root_id, ROOT + '.001.001', first.id)
    rows = [SimpleNamespace(sub_client_id=value) for value in (None, first.id, second.id)]
    attach_client_name_paths(db, rows)
    assert [row.client_name_path for row in rows] == [
        [], ['母客户', '子客户'], ['母客户', '子客户', '子客户'],
    ]
    assert rows[2].sub_client_id == second.id


def test_short_names_preferred_with_full_name_fallback(db):
    root_id = root(db)
    first = child(db, root_id, ROOT + '.001')
    first.client_short_name = ''
    first.client_name = '一级全称'
    second = child(db, root_id, ROOT + '.001.001', first.id)
    second.client_short_name = '二级简称'
    db.flush()
    row = SimpleNamespace(sub_client_id=second.id)
    attach_client_name_paths(db, [row])
    assert row.client_name_path == ['母客户', '一级全称', '二级简称']
