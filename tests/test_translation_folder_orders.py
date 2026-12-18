"""目录层级导入、统计汇总、Excel：只用隔离 SQLite 与临时目录。"""
from io import BytesIO
from uuid import uuid4
import pytest
from sqlalchemy import create_engine,inspect,text
from openpyxl import load_workbook
from tests.test_chat_participant_access import environment
from tests.test_translation_direction_children import case
from translation_folder_orders import FolderImport,FolderEntry,import_folders,normalized_entries


def folder_payload(root):
    return FolderImport(parent_project_id=root.id,source_kind='local',root_path=r'D:\客户项目',entries=[
        FolderEntry(relative_path='客户项目',files=['根文件.pdf']),
        FolderEntry(relative_path='客户项目/一级资料',files=['一级文件.docx']),
        FolderEntry(relative_path='客户项目/一级资料/二级资料',files=[]),
        FolderEntry(relative_path='客户项目/一级资料/二级资料/三级资料',files=['末级文件.xlsx']),
    ])

def root_project(case):
    from models import TranslationProject
    db,user,crud=case
    root=TranslationProject(id=uuid4(),order_no='TP-261107-971',project_name='原名.docx',source_file_name='原名.docx',created_by=user.id)
    db.add(root);db.commit();return root


@pytest.mark.parametrize('via_consultation', [False, True], ids=['new-project', 'consultation'])
def test_new_project_unc_removed_rows_survive_draft_and_creation(case, tmp_path, monkeypatch, via_consultation):
    import translation_folder_orders as folders
    from consultation_translation_draft import KEY, preserve, project_values
    from schemas import TranslationProjectCreate
    db, user, crud = case
    path = r'\\allowed\share\资料'
    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS', r'\\allowed\share')
    monkeypatch.setattr(folders, 'Path', lambda _: tmp_path)
    (tmp_path / 'a.pdf').touch()
    (tmp_path / 'b.pdf').touch()
    (tmp_path / '移除').mkdir()
    (tmp_path / '移除' / 'c.pdf').touch()
    (tmp_path / '附件').mkdir()
    (tmp_path / '附件' / 'a.pdf').touch()
    original = folders.inspect_tree(path)['folder_entries']
    selected = [{'relative_path': '资料', 'files': ['b.pdf']},
                {'relative_path': '资料/附件', 'files': ['a.pdf']}]
    plan = {'source_kind': 'unc', 'root_path': path, 'entries': selected, 'original_entries': original}
    details = {'001': {'word_count_matrix': {'company': {'pages': 2}}},
               '002.001': {'word_count_matrix': {'company': {'words': 125}}}}
    values = {'project_name': '资料', 'initial_folder_import': plan, 'initial_sub_order_details': details}
    if via_consultation:
        draft = {'mode': 'folder', 'source_path': path, 'source_file_name': '资料', 'extracted': True,
                 'folder_import': plan, 'sub_order_details': details}
        values = project_values(preserve({}, {KEY: draft}))
    project = TranslationProjectCreate(**values, created_by=user.id, submission_mode='normal_children',
                                       sub_orders_reviewed=True)
    root = crud.create_translation_project(db, project, order_no='TP-261212-971', commit=False)
    rows = {row.sub_order_no.removeprefix(root.order_no + '.'): row for row in root.sub_orders}
    assert {key: row.sub_project_name for key, row in rows.items()} == {
        '001': 'b.pdf', '002': '附件', '002.001': 'a.pdf'}
    assert rows['001'].word_count_matrix['company']['pages'] == 2
    assert rows['002.001'].word_count_matrix['company']['words'] == 125
    assert project.initial_folder_import.model_dump()['original_entries'] == original


def test_existing_project_import_matches_counts_by_file_and_returns_saved_values(case):
    from schemas import TranslationFolderImportResponse
    db, user, crud = case
    root = root_project(case)
    payload = FolderImport(
        parent_project_id=root.id, require_empty_project=True,
        source_kind='local', root_path=r'D:\资料',
        entries=[
            {'relative_path': '资料', 'files': ['同名.pdf', '未统计.zip']},
            {'relative_path': '资料/空目录', 'files': []},
            {'relative_path': '资料/附件', 'files': ['同名.pdf']},
        ],
        file_counts=[
            {'relative_path': r'附件\同名.pdf', 'values': {'words': 0, 'foreign_words': 0, 'pages': 2, 'documents': 1}},
            {'relative_path': '同名.pdf', 'values': {
                'pages': 7, 'words': 123, 'foreign_words': 61, 'documents': 1, 'characters_no_spaces': 145, 'cjk_chars_korean_words': 58,
            }},
        ],
    )
    result = TranslationFolderImportResponse.model_validate(import_folders(db, payload, user.id))
    assert result.created_count == 4
    assert result.created[0].sub_order_no == root.order_no + '.001'
    assert result.created[0].word_count_matrix.company.words == 123
    assert result.created[0].word_count_matrix.company.foreign_words == 61
    assert result.created[-1].word_count_matrix.company.words == 0
    db.expunge_all()
    project = crud.get_translation_project(db, result.project_id)
    rows = {row.sub_order_no.removeprefix(project.order_no + '.'): row for row in project.sub_orders}
    counts = {suffix: row.word_count_matrix['company'] for suffix, row in rows.items()}
    expected = payload.file_counts[1].values.model_dump(exclude_none=True)
    assert {key: value for key, value in counts['001'].items() if value is not None} == expected
    assert counts['003.001']['pages'] == 2 and counts['003.001']['words'] == 0
    assert counts['003.001']['documents'] == 1
    assert counts['003.001']['foreign_words'] == 0
    assert all(value is None for suffix in ('002', '003') for value in counts[suffix].values())
    assert project.word_count_matrix['company']['documents'] is None
    assert project.word_count_matrix['company']['words'] is None
    assert rows['001'].word_count_matrix['customer']['words'] is None


def test_existing_project_unc_pages_only_keeps_words_empty_and_skips_duplicates(case, tmp_path, monkeypatch):
    import translation_folder_orders as folders
    db, user, crud = case
    root = root_project(case)
    path = r'\\allowed\share'
    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS', path)
    monkeypatch.setattr(folders, 'Path', lambda _: tmp_path)
    nested = tmp_path / '甲' / '乙' / '丙'
    nested.mkdir(parents=True)
    (nested / '文件.xlsx').write_bytes(b'')
    payload = FolderImport(
        parent_project_id=root.id, source_kind='unc', root_path=path,
        entries=folders.inspect_tree(path)['folder_entries'],
        file_counts=[{'relative_path': '甲/乙/丙/文件.xlsx', 'values': {'pages': 3, 'documents': 1}}],
    )
    result = import_folders(db, payload, user.id)
    assert result['created_count'] == 4
    payload.file_counts[0].values.pages = 9
    payload.file_counts[0].values.documents = 9
    assert import_folders(db, payload, user.id)['created_count'] == 0
    db.expunge_all()
    rows = crud.get_sub_orders_by_project(db, result['project_id'])
    file = next(row for row in rows if row.sub_order_no.endswith('.001.001.001.001'))
    assert {key: value for key, value in file.word_count_matrix['company'].items() if value is not None} == {'pages': 3, 'documents': 1}


def test_unc_preview_removals_require_unchanged_snapshot_and_only_allow_removing_rows(case, tmp_path, monkeypatch):
    import translation_folder_orders as folders
    db, user, _ = case
    root = root_project(case)
    path = r'\\allowed\share'
    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS', path)
    monkeypatch.setattr(folders, 'Path', lambda _: tmp_path)
    (tmp_path / 'a.pdf').touch()
    (tmp_path / 'b.pdf').touch()
    (tmp_path / '附件').mkdir()
    (tmp_path / '附件' / 'c.pdf').touch()
    original = folders.inspect_tree(path)['folder_entries']
    payload = FolderImport(
        parent_project_id=root.id, require_empty_project=True, source_kind='unc', root_path=path,
        entries=[{'relative_path': 'share', 'files': ['b.pdf']}],
        file_counts=[{'relative_path': 'b.pdf', 'values': {'pages': 5}}],
    )
    with pytest.raises(ValueError, match='共享文件夹内容已变化'):
        import_folders(db, payload, user.id)
    payload = FolderImport(**{**payload.model_dump(), 'original_entries': original})
    for invalid in [
        [FolderEntry(relative_path='share', files=['b.pdf', 'c.pdf'])],
        [FolderEntry(relative_path='share', files=['b.pdf', 'b.pdf'])],
        [*payload.entries, FolderEntry(relative_path='share/伪造目录', files=[])],
    ]:
        with pytest.raises(ValueError, match='只能从读取的共享目录'):
            import_folders(db, payload.model_copy(update={'entries': invalid, 'file_counts': []}), user.id)
    (tmp_path / '附件' / '新增.pdf').touch()
    with pytest.raises(ValueError, match='共享文件夹内容已变化'):
        import_folders(db, payload, user.id)
    payload = FolderImport(**{**payload.model_dump(), 'original_entries': folders.inspect_tree(path)['folder_entries']})
    result = import_folders(db, payload, user.id)
    assert result['created_count'] == 1
    file = result['created'][0]
    assert file.sub_order_no == root.order_no + '.001'
    assert file.sub_project_name == 'b.pdf'
    assert file.word_count_matrix['company']['pages'] == 5


@pytest.mark.parametrize(('files', 'paths'), [
    (['根文件.pdf'], ['不存在.pdf']),
    (['根文件.pdf'], ['根文件.pdf', '根文件.PDF']),
    (['根文件.pdf', '根文件.PDF'], ['根文件.pdf']),
])
def test_import_rejects_unknown_or_duplicate_file_counts_before_creation(case, files, paths):
    from models import TranslationSubOrder
    db, user, _ = case
    root = root_project(case)
    payload = FolderImport(
        parent_project_id=root.id, source_kind='local', root_path=r'D:\资料',
        entries=[{'relative_path': '资料', 'files': files}],
        file_counts=[{'relative_path': path, 'values': {'words': 35}} for path in paths],
    )
    with pytest.raises(ValueError, match='工作量统计'):
        import_folders(db, payload, user.id)
    assert db.query(TranslationSubOrder).count() == 0
    assert root.project_name == '原名.docx'


def test_empty_project_only_folder_import_rejects_existing_children(case):
    from models import TranslationSubOrder
    db, user, _ = case
    root = root_project(case)
    payload = folder_payload(root).model_copy(update={'require_empty_project': True})
    result = import_folders(db, payload, user.id)
    assert result['created_count'] > 0
    before_count = db.query(TranslationSubOrder).count()
    before_name = root.project_name
    with pytest.raises(ValueError, match='只有一级母订单'):
        import_folders(db, payload, user.id)
    assert db.query(TranslationSubOrder).count() == before_count
    assert root.project_name == before_name


def test_batch_replace_paths_requires_current_preview_and_preserves_relative_paths(case):
    from fastapi import HTTPException
    from models import TranslationSubOrder
    from translation_folder_orders import TranslationOrderFolder
    from translation_suborder_paths import SubOrderPathReplacement, replace_project_suborder_paths

    db, user, _ = case
    root = root_project(case)
    root.network_file_path = r'D:\客户项目'
    db.commit()
    import_folders(db, folder_payload(root), user.id)
    skipped = [
        TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=root.order_no + suffix,
                            sub_project_name=name, network_file_path=path)
        for suffix, name, path in [
            ('.090', '独立.pdf', r'D:\客户项目备份\独立.pdf'),
            ('.091', '继承.pdf', '同上一级订单'),
        ]
    ]
    db.add_all(skipped)
    db.commit()
    payload = SubOrderPathReplacement(old_root=r'"d:\客户项目\"', new_root=r'E:\新目录')
    preview = replace_project_suborder_paths(db, root.id, payload)
    assert preview['changed_count'] == 6
    assert preview['unchanged_count'] == 2
    assert all(item['new_path'].startswith('E:\\新目录\\') for item in preview['changes'])
    assert db.query(TranslationOrderFolder).first().root_path == r'D:\客户项目'
    apply = payload.model_copy(update={'preview_token': preview['preview_token']})
    moved = replace_project_suborder_paths(db, root.id, apply)
    assert moved['changed_count'] == 6
    assert root.network_file_path == r'D:\客户项目'
    assert skipped[0].network_file_path == r'D:\客户项目备份\独立.pdf'
    assert skipped[1].network_file_path == '同上一级订单'
    assert all(folder.root_path == r'E:\新目录' and folder.relative_path.startswith('新目录/')
               for folder in db.query(TranslationOrderFolder))
    with pytest.raises(HTTPException) as conflict:
        replace_project_suborder_paths(db, root.id, apply)
    assert conflict.value.status_code == 409


def test_project_file_move_updates_only_matching_paths_and_keeps_workloads(case, monkeypatch):
    from models import TranslationSubOrder
    from schemas import ProjectFileCreate, ProjectFileUpdate
    from translation_folder_orders import FolderFileCount, TranslationOrderFolder, import_records
    from word_count_service import get_word_count_matrix

    db, user, crud = case
    root = root_project(case)
    payload = folder_payload(root)
    payload.file_counts = [FolderFileCount(
        relative_path='一级资料/一级文件.docx', values={'words': 123, 'pages': 4})]
    import_folders(db, payload, user.id)
    file = crud.create_project_file(db, ProjectFileCreate(
        translation_project_id=root.id, file_name=root.order_no, storage_path=payload.root_path,
        dispatch_path=r'D:\派稿'))
    # 历史数据以路径组中的原文路径为准，备用路径可能早已过期。
    root.network_file_path = r'F:\旧路径'
    extra = [
        TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=root.order_no + suffix,
                            sub_project_name='独立.pdf', network_file_path=path)
        for suffix, path in [
            ('.090', r'D:\客户项目备份\独立.pdf'), ('.091', '同上一级订单'),
            ('.092', r'F:\旧路径\独立.pdf'), ('.093', None),
        ]
    ]
    db.add_all(extra)
    db.commit()
    before = {row.id: (row.sub_order_no, row.sub_project_name, row.network_file_path)
              for row in db.query(TranslationSubOrder)}
    shared = r'\\allowed\share'
    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS', shared)
    crud.update_project_file(db, file.id, ProjectFileUpdate(storage_path=shared))
    db.expire_all()
    assert root.network_file_path == file.storage_path == shared
    assert file.dispatch_path == r'D:\派稿'
    for row in db.query(TranslationSubOrder):
        no, name, old = before[row.id]
        assert (row.sub_order_no, row.sub_project_name) == (no, name)
        assert row.network_file_path == (old if row in extra else old.replace(payload.root_path, shared, 1))
        if name == '一级文件.docx':
            result = get_word_count_matrix(db, 'suborder', row.id)['company']
            assert (result['words'], result['pages']) == (123, 4)
    for folder in db.query(TranslationOrderFolder):
        assert folder.root_path == shared
        assert folder.source_kind == 'unc'
        assert folder.relative_path.startswith('share/一级资料')
    assert import_records(db, root.id)[0]['root_path'] == payload.root_path


def test_first_path_group_and_direct_project_edit_use_the_existing_root(case):
    from schemas import ProjectFileCreate, TranslationProjectUpdate
    from models import TranslationSubOrder
    db, user, crud = case
    root = root_project(case)
    import_folders(db, folder_payload(root), user.id)
    file = crud.create_project_file(db, ProjectFileCreate(
        translation_project_id=root.id, file_name=root.order_no, storage_path=r'E:\第二版'))
    child = db.query(TranslationSubOrder).filter_by(sub_project_name='一级文件.docx').one()
    assert child.network_file_path == r'E:\第二版\一级资料\一级文件.docx'
    crud.update_translation_project(db, root.id, TranslationProjectUpdate(network_file_path=r'E:\第三版'))
    db.expire_all()
    assert root.network_file_path == file.storage_path == r'E:\第三版'
    assert child.network_file_path == r'E:\第三版\一级资料\一级文件.docx'


def test_moved_folder_reimport_reuses_nested_orders(case):
    from models import TranslationSubOrder
    db, user, _ = case
    db.autoflush = False
    root = root_project(case)
    payload = folder_payload(root)
    import_folders(db, payload, user.id)
    before = {row.id for row in db.query(TranslationSubOrder)}
    payload.root_path = r'E:\客户项目'
    assert import_folders(db, payload, user.id)['created_count'] == 0
    db.expire_all()
    assert {row.id for row in db.query(TranslationSubOrder)} == before
    assert all(row.network_file_path.startswith('E:\\客户项目\\') for row in db.query(TranslationSubOrder))


def test_exact_file_moves_with_parent_but_is_not_replaced_by_a_folder(case):
    from models import TranslationSubOrder
    from schemas import ProjectFileCreate, ProjectFileUpdate
    db, user, crud = case
    root = root_project(case)
    file = crud.create_project_file(db, ProjectFileCreate(
        translation_project_id=root.id, file_name=root.order_no, storage_path=r'D:\原名.docx'))
    child = TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=root.order_no + '.001',
                                sub_project_name='原名.docx', network_file_path=r'd:\原名.docx')
    db.add(child)
    db.commit()
    crud.update_project_file(db, file.id, ProjectFileUpdate(storage_path=r'E:\第二版\原名.docx'))
    assert child.network_file_path == file.storage_path == r'E:\第二版\原名.docx'
    crud.update_project_file(db, file.id, ProjectFileUpdate(storage_path=r'E:\第二版'))
    assert child.network_file_path == r'E:\第二版\原名.docx'
    assert file.storage_path == root.network_file_path == r'E:\第二版'


def test_move_dotted_root_preserves_descendants(case):
    from models import TranslationSubOrder
    from schemas import ProjectFileCreate, ProjectFileUpdate
    db, user, crud = case
    root = root_project(case)
    file = crud.create_project_file(db, ProjectFileCreate(
        translation_project_id=root.id, file_name=root.order_no, storage_path=r'D:\目录.pdf'))
    child = TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=root.order_no + '.001',
                                sub_project_name='原名.docx', network_file_path=r'd:\目录.pdf\原名.docx')
    db.add(child)
    db.commit()
    crud.update_project_file(db, file.id, ProjectFileUpdate(storage_path=r'E:\目录.pdf'))
    assert child.network_file_path == r'E:\目录.pdf\原名.docx'
    crud.update_project_file(db, file.id, ProjectFileUpdate(storage_path=r'E:\目录.001'))
    assert child.network_file_path == r'E:\目录.001\原名.docx'


def test_source_move_is_atomic_on_permission_validation_or_length_error(case):
    from fastapi import HTTPException
    from models import TranslationSubOrder
    from routers.project_files import update_project_file_endpoint
    from schemas import ProjectFileCreate, ProjectFileUpdate
    from translation_folder_orders import TranslationOrderFolder
    db, user, crud = case
    root = root_project(case)
    payload = folder_payload(root)
    import_folders(db, payload, user.id)
    file = crud.create_project_file(db, ProjectFileCreate(
        translation_project_id=root.id, file_name=root.order_no, storage_path=payload.root_path))
    for path, code in [(r'E:\新目录', 403), (r'E:\单个文件.pdf', 400), ('E:\\' + 'a' * 487, 400)]:
        with pytest.raises(HTTPException) as error:
            update_project_file_endpoint(file.id, ProjectFileUpdate(storage_path=path), db, user)
        assert error.value.status_code == code
        assert root.network_file_path == file.storage_path == payload.root_path
        assert all(row.network_file_path.startswith('D:\\客户项目\\') for row in db.query(TranslationSubOrder))
        assert all(folder.root_path == payload.root_path for folder in db.query(TranslationOrderFolder))


def test_folder_migration_only_creates_one_new_table_and_is_repeatable():
    from tools.apply_translation_order_folder_migration import apply_migration
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE translation_sub_order (id CHAR(32) PRIMARY KEY)'))
        apply_migration(connection);apply_migration(connection)
        assert set(inspect(connection).get_table_names())=={'translation_sub_order','translation_order_folder','translation_folder_import_log'}


def test_root_is_mother_dirs_are_first_through_third_files_reach_fourth_and_export(case):
    from models import TranslationSubOrder
    from word_count_service import patch_word_count_matrix
    from word_count_schemas import WordCountMatrixPatch
    from translation_suborder_export import build_workbook
    db,user,crud=case;root=root_project(case)
    result=import_folders(db,folder_payload(root),user.id)
    assert result['created_count']==6
    root=crud.get_translation_project(db,root.id)
    assert root.project_name=='客户项目' and root.network_file_path==r'D:\客户项目'
    by_name={row.sub_project_name:row for row in root.sub_orders}
    assert by_name['一级资料'].sub_order_no.count('.')==1
    assert by_name['二级资料'].sub_order_no.count('.')==2
    assert by_name['三级资料'].sub_order_no.count('.')==3
    leaf=by_name['末级文件.xlsx']
    assert leaf.sub_order_no.count('.')==4
    assert leaf.network_file_path==r'D:\客户项目\一级资料\二级资料\三级资料\末级文件.xlsx'
    assert by_name['三级资料'].folder_info['relative_path']=='客户项目/一级资料/二级资料/三级资料'
    assert by_name['一级资料'].folder_info['files']==['一级文件.docx']
    payload=WordCountMatrixPatch(changes=[dict(scope='entity',dimension='company',metric_type='words',value=123),dict(scope='entity',dimension='customer',metric_type='words',value=100)])
    patch_word_count_matrix(db,'suborder',leaf.id,payload,updated_by=user.id)
    root=crud.get_translation_project(db,root.id)
    assert root.word_count_matrix['company']['words'] is None
    assert root.word_count_matrix['customer']['words'] is None
    for name in ['一级资料','二级资料','三级资料']:assert by_name[name].word_count_matrix['company']['words'] is None
    repeated=import_folders(db,folder_payload(root),user.id)
    assert repeated['created_count']==0 and db.query(TranslationSubOrder).count()==6
    book=load_workbook(BytesIO(build_workbook(crud.get_translation_project(db,root.id))));sheet=book.active
    file_row=next(row[0].row for row in sheet.iter_rows(min_row=4) if row[3].value=='末级文件.xlsx')
    assert [sheet.cell(3,col).value for col in (6,7,8)]==['根路径','相对路径','完整路径']
    assert sheet.cell(file_row,6).value==r'D:\客户项目'
    assert sheet.cell(file_row,7).value==r'客户项目\一级资料\二级资料\三级资料\末级文件.xlsx'
    assert sheet.cell(file_row,8).value==leaf.network_file_path
    assert sheet.cell(4,7).value=='客户项目'
    assert sheet.cell(file_row,4).alignment.indent==4 and sheet.row_dimensions[file_row].outlineLevel==4
    assert sheet.freeze_panes=='E4' and sheet.cell(4,4).value=='客户项目'
    with pytest.raises(ValueError,match='先删除下级'):
        crud.delete_sub_order(db,by_name['一级资料'].id)
    db.rollback()


def test_export_paths_match_root_boundaries_and_preserve_unmatched_paths():
    from types import SimpleNamespace
    from translation_suborder_export import path_columns
    roots=[r'\\server\share\项目']
    assert path_columns(SimpleNamespace(network_file_path=r'\\server\share\项目\资料\a.pdf'),roots)==[roots[0],r'项目\资料\a.pdf',r'\\server\share\项目\资料\a.pdf']
    outside=r'\\server\share\项目旧\a.pdf'
    assert path_columns(SimpleNamespace(network_file_path=outside),roots)==['','',outside]
    assert path_columns(SimpleNamespace(network_file_path=None),roots)==['','','']


def test_invalid_depth_and_missing_parent_are_rejected(case):
    from schemas import TranslationSubOrderCreate
    db,user,crud=case;root=root_project(case)
    with pytest.raises(ValueError,match='四级'):
        normalized_entries([FolderEntry(relative_path='根/a/b/c/d',files=['文件.docx'])])
    with pytest.raises(ValueError,match='缺少上级'):
        normalized_entries([FolderEntry(relative_path='根',files=[]),FolderEntry(relative_path='根/a/b',files=['文件.docx'])])
    with pytest.raises(ValueError,match='先创建上级'):
        crud.create_sub_order(db,TranslationSubOrderCreate(parent_project_id=root.id,sub_order_no=root.order_no+'.001.001',sub_project_name='文件.docx'))
    db.rollback()


def test_import_failure_rolls_back_root_name_and_all_children(case,monkeypatch):
    from models import TranslationSubOrder
    db,user,crud=case;root=root_project(case);original=crud._create_sub_order_in_transaction;calls=[]
    def fail(db,payload,**kw):
        calls.append(payload)
        if len(calls)==3:raise ValueError('模拟目录写入失败')
        return original(db,payload,**kw)
    monkeypatch.setattr(crud,'_create_sub_order_in_transaction',fail)
    with pytest.raises(ValueError,match='模拟'):
        import_folders(db,folder_payload(root),user.id)
    db.rollback()
    assert root.project_name=='原名.docx' and db.query(TranslationSubOrder).count()==0


def test_empty_folders_are_logged_and_skipped_but_nonempty_ancestors_kept(case):
    from translation_folder_orders import TranslationFolderImportLog,import_records
    from translation_suborder_export import build_workbook
    db,user,crud=case;root=root_project(case)
    payload=folder_payload(root)
    payload.entries += [FolderEntry(relative_path='客户项目/空目录',files=[]),FolderEntry(relative_path='客户项目/空目录/空下级',files=[])]
    result=import_folders(db,payload,user.id)
    assert result['created_count']==6 and result['skipped_count']==2
    records=import_records(db,root.id)
    assert len(records)==1 and records[0]['actor_name']==user.full_name
    assert set(records[0]['empty_folders'])=={'客户项目/空目录','客户项目/空目录/空下级'}
    assert records[0]['created_at'].endswith('+08:00')
    root=crud.get_translation_project(db,root.id)
    assert '二级资料' in {row.sub_project_name for row in root.sub_orders}
    assert not any(row.sub_project_name in ('空目录','空下级') for row in root.sub_orders)
    book=load_workbook(BytesIO(build_workbook(root,records)))
    sheet=book['目录导入与空文件夹记录']
    assert sheet.max_row==3 and sheet.cell(2,6).value=='空文件夹，不生成子订单'
    assert db.query(TranslationFolderImportLog).count()==1


def test_all_empty_root_only_records_and_never_renames_existing_mother(case):
    from models import TranslationSubOrder
    from translation_folder_orders import import_records
    db,user,crud=case;root=root_project(case)
    payload=FolderImport(parent_project_id=root.id,source_kind='local',root_path=r'D:\空目录',entries=[FolderEntry(relative_path='空目录',files=[])])
    result=import_folders(db,payload,user.id)
    assert result['created_count']==0 and result['skipped_count']==1
    assert db.query(TranslationSubOrder).count()==0 and root.project_name=='原名.docx'
    assert import_records(db,root.id)[0]['empty_folders']==['空目录']


def test_folder_first_creates_pending_mother_and_children_with_idempotent_retry(case):
    from models import TranslationProject,TranslationSubOrder
    from schemas import TranslationProjectUpdate
    db,user,crud=case
    payload=FolderImport(order_no='TP-261107-978',source_kind='local',root_path=r'D:\客户项目',entries=[FolderEntry(relative_path='客户项目',files=['文档.docx']),FolderEntry(relative_path='客户项目/一级目录',files=['附件.pdf'])])
    result=import_folders(db,payload,user.id,'folder-first-unique-request')
    assert result['created_root'] and result['created_count']==3
    root=crud.get_translation_project(db,result['project_id'])
    assert root.order_no=='TP-261107-978' and root.project_name=='客户项目'
    assert root.project_status=='pending_confirmation' and root.client_id is None and root.created_by==user.id
    assert root.folder_root is True
    repeated=import_folders(db,payload,user.id,'folder-first-unique-request')
    assert repeated['project_id']==root.id and repeated['created_count']==0
    assert db.query(TranslationProject).count()==1 and db.query(TranslationSubOrder).count()==3
    changed=crud.update_translation_project(db,root.id,TranslationProjectUpdate(remarks='稍后补填'),actor_user_id=user.id)
    assert changed.remarks=='稍后补填'
    with pytest.raises(ValueError,match='不属于当前账号'):
        import_folders(db,payload,uuid4(),'folder-first-unique-request')
    db.rollback()


def test_folder_first_failure_rolls_back_mother_and_children_together(case,monkeypatch):
    from models import TranslationProject,TranslationSubOrder
    db,user,crud=case
    payload=FolderImport(order_no='TP-261107-979',source_kind='local',root_path=r'D:\客户项目',entries=[FolderEntry(relative_path='客户项目',files=['文档.docx','附件.pdf'])])
    original=crud._create_sub_order_in_transaction;calls=[]
    def fail(db,payload,**kw):
        calls.append(payload)
        if len(calls)==2:raise ValueError('模拟失败')
        return original(db,payload,**kw)
    monkeypatch.setattr(crud,'_create_sub_order_in_transaction',fail)
    with pytest.raises(ValueError,match='模拟失败'):
        import_folders(db,payload,user.id,'folder-first-failure')
    db.rollback()
    assert db.query(TranslationProject).count()==0 and db.query(TranslationSubOrder).count()==0


def test_empty_folder_first_records_without_children_and_allows_later_basic_edit(case):
    from models import TranslationSubOrder
    from schemas import TranslationProjectUpdate
    db,user,crud=case
    payload=FolderImport(order_no='TP-261107-980',source_kind='local',root_path=r'D:\空目录',entries=[FolderEntry(relative_path='空目录',files=[])])
    result=import_folders(db,payload,user.id,'empty-folder-first')
    assert result['created_root'] and result['created_count']==0 and db.query(TranslationSubOrder).count()==0
    root=crud.get_translation_project(db,result['project_id'])
    assert root.folder_root is True and root.network_file_path==r'D:\空目录'
    root=crud.update_translation_project(db,root.id,TranslationProjectUpdate(project_name='空目录',source_file_name='空目录',language_pair='中文→英语；中文→法语'),actor_user_id=user.id)
    assert root.project_name=='空目录'
    assert not root.sub_orders

def test_new_project_directory_waits_for_outer_save_and_keeps_edited_root(case):
    from schemas import TranslationProjectCreate
    from models import TranslationProject,TranslationSubOrder
    db,user,crud=case
    plan=folder_payload(root_project(case)).model_dump(exclude={'parent_project_id','preserve_original_file','order_no'})
    baseline=db.query(TranslationProject).count()
    # 构造/校验新增表单数据没有业务写入；只有 create 才正式登记。
    payload=TranslationProjectCreate(project_name='人工修改后的母订单',created_by=user.id,
        initial_folder_import=plan,submission_mode='normal_children',sub_orders_reviewed=True,
        initial_sub_order_details={'001':{'word_count_matrix':{'company':{'words':10}}},
          '002.001':{'word_count_matrix':{'company':{'words':20}}},
          '002.002.001.001':{'word_count_matrix':{'company':{'words':30}}}})
    assert db.query(TranslationProject).count()==baseline
    root=crud.create_translation_project(db,payload,order_no='TP-261108-979',commit=False)
    assert root.project_name=='人工修改后的母订单'
    assert len(root.sub_orders)==6
    assert root.word_count_matrix['company']['words'] is None
    assert sum(row.word_count_matrix['company']['words'] or 0 for row in root.sub_orders)==60
    assert max(row.sub_order_no.count('.') for row in root.sub_orders)==4
    db.rollback()
    assert db.query(TranslationProject).count()==baseline
    assert db.query(TranslationSubOrder).count()==0


def test_outer_save_splits_deep_file_but_not_folders(case):
    from schemas import TranslationProjectCreate
    from translation_folder_orders import TranslationOrderFolder
    db, user, crud = case
    plan = {'source_kind': 'local', 'root_path': r'D:\资料', 'entries': [
        {'relative_path': path, 'files': ['原文.docx'] if path.endswith('/三级') else []}
        for path in ['资料', '资料/一级', '资料/一级/二级', '资料/一级/二级/三级']
    ]}
    suffix = '001.001.001.001'
    root = crud.create_translation_project(db, TranslationProjectCreate(
        project_name='资料', created_by=user.id, project_status='confirmed', initial_folder_import=plan,
        initial_sub_order_details={
            suffix: {'language_pair': '中文→英语；中文→法语', 'word_count_matrix': {'company': {'words': 25, 'documents': 1}}},
            suffix+'.002': {'word_count_matrix': {'company': {'words': 40}}},
        }, submission_mode='normal_children', sub_orders_reviewed=True,
    ), order_no='TP-261108-975')
    assert db.query(TranslationOrderFolder).count() == 3
    assert len(root.sub_orders) == 6
    assert root.word_count_matrix['company']['words'] is None
    assert {row.status for row in root.sub_orders} == {'confirmed'}
    assert all(row.network_file_path == '同上一级订单' for row in root.sub_orders if row.sub_order_no.count('.') == 5)
    from schemas import TranslationSubOrderResponse
    from word_count_service import get_word_count_matrix
    orders = {row.sub_order_no.removeprefix(root.order_no + '.'): row
              for row in crud.get_sub_orders_by_project(db, root.id)}
    folder = TranslationSubOrderResponse.model_validate(orders['001.001.001'])
    assert folder.word_count_matrix.company.words is None
    assert folder.word_count_matrix.company.documents is None
    assert root.word_count_matrix['company']['documents'] is None
    assert orders[suffix].word_count_matrix['company']['documents'] == 1
    assert folder.word_count_matrix_source == 'suborder'
    assert {item.language_pair: item.word_count_matrix.company.words
            for item in folder.word_count_by_direction} == {'中文→英语': 25, '中文→法语': 40}
    for direction_suffix, expected, matches in [('.001', 25, True), ('.002', 40, False)]:
        counts = get_word_count_matrix(db, 'suborder', orders[suffix + direction_suffix].id)
        assert counts['company']['words'] == expected
        assert counts['word_count_parent_order_no'] == orders[suffix].sub_order_no
        assert counts['word_count_matches_parent'] is matches


def test_outer_save_failure_does_not_leave_directory_orders(case):
    from schemas import TranslationProjectCreate
    from models import TranslationProject,TranslationSubOrder
    from translation_folder_orders import TranslationFolderImportLog
    db,user,crud=case
    plan={'source_kind':'local','root_path':r'D:\客户项目','entries':[{'relative_path':'客户项目','files':['a.pdf']}]}
    with pytest.raises(ValueError,match='我司统计或客户统计'):
        crud.create_translation_project(db,TranslationProjectCreate(project_name='客户项目',created_by=user.id,
          initial_folder_import=plan,submission_mode='normal_children',sub_orders_reviewed=True),order_no='TP-261108-978')
    db.rollback()
    assert db.query(TranslationProject).count()==0
    assert db.query(TranslationSubOrder).count()==0
    assert db.query(TranslationFolderImportLog).count()==0

def test_legacy_directory_endpoint_cannot_register_unsaved_parent():
    from fastapi import HTTPException
    from types import SimpleNamespace
    from routers.sub_orders import import_suborder_folders
    payload=FolderImport(source_kind='local',root_path=r'D:\测试目录',entries=[FolderEntry(relative_path='测试目录',files=['a.pdf'])])
    class NoDatabaseAccess:
        def __getattr__(self,name):raise AssertionError('不应访问数据库：'+name)
    with pytest.raises(HTTPException,match='') as error:
        import_suborder_folders(payload,db=NoDatabaseAccess(),current_user=SimpleNamespace(id=uuid4()),idempotency_key=None)
    assert error.value.status_code==400 and '保存后才正式登记' in error.value.detail


def test_directory_and_supplement_save_together_without_number_collision(case):
    from schemas import TranslationProjectCreate
    db,user,crud=case
    root=crud.create_translation_project(db,TranslationProjectCreate(project_name='测试母订单',created_by=user.id,
       initial_folder_import={'source_kind':'local','root_path':r'D:\测试目录','entries':[
         {'relative_path':'测试目录','files':['a.pdf']},{'relative_path':'测试目录/附件','files':['b.pdf']}]},
       initial_sub_order_names=['补充.pdf'],initial_sub_order_details={'003':{'word_count_matrix':{'company':{'words':23}}}}),order_no='TP-261108-977')
    assert next(row for row in root.sub_orders if row.sub_project_name=='补充.pdf').sub_order_no.endswith('.003')
    assert root.word_count_matrix['company']['words'] is None
    assert next(row for row in root.sub_orders if row.sub_project_name=='补充.pdf').word_count_matrix['company']['words']==23



def test_local_folder_save_replaces_stale_unc_and_never_inspects_network(case, monkeypatch):
    from schemas import TranslationProjectCreate
    import translation_folder_orders as folders
    db,user,crud=case
    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS',r'\\allowed\share')
    def unexpected_inspection(*args, **kwargs):
        raise AssertionError('本地导入不得重新读取 UNC')
    monkeypatch.setattr(folders,'inspect_tree',unexpected_inspection)
    plan={'source_kind':'local','root_path':r'D:\本地项目','entries':[{'relative_path':'本地项目','files':['a.pdf']}]}
    source={'project_name':'本地项目','created_by':user.id,'network_file_path':r'\\old-server\outside\本地项目','initial_folder_import':plan,
        'language_pair':'中文→英语','initial_sub_order_details':{'001':{'language_pair':'中文→法语'}}}
    payload=TranslationProjectCreate.model_validate(source)
    assert source['network_file_path']==r'\\old-server\outside\本地项目'
    assert payload.network_file_path==r'D:\本地项目'
    root=crud.create_translation_project(db,payload,order_no='TP-261110-976')
    assert root.network_file_path==r'D:\本地项目'
    assert root.sub_orders[0].network_file_path==r'D:\本地项目\a.pdf'
    assert root.sub_orders[0].language_pair=='中文→法语'


def test_selected_unc_still_requires_allowed_root(case, monkeypatch):
    from schemas import TranslationProjectCreate
    from translation_folder_orders import FolderDraft
    from pydantic import ValidationError
    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS',r'\\allowed\share')
    for source_kind in ['local','unc']:
        plan={'source_kind':source_kind,'root_path':r'\\outside\share\项目','entries':[{'relative_path':'项目','files':['a.pdf']}]}
        with pytest.raises(ValidationError,match='网络路径不在企业允许的目录中'):
            TranslationProjectCreate(project_name='项目',network_file_path=r'D:\旧路径',initial_folder_import=plan)
    plan=FolderDraft(source_kind='unc',root_path=r'\\allowed\share\项目',entries=[{'relative_path':'项目','files':['a.pdf']}])
    assert TranslationProjectCreate(project_name='项目',initial_folder_import=plan).network_file_path==plan.root_path


def test_unc_share_root_uses_share_name_and_same_order_hierarchy(case, tmp_path, monkeypatch):
    from schemas import TranslationProjectCreate
    import translation_folder_orders as folders

    db, user, crud = case
    path = r'\\allowed\share'
    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS', path)
    monkeypatch.setattr(folders, 'Path', lambda _: tmp_path)
    (tmp_path / 'root.txt').write_text('root')
    (tmp_path / '附件').mkdir()
    (tmp_path / '附件' / 'nested.txt').write_text('nested')
    (tmp_path / '空目录').mkdir()
    entries = folders.inspect_tree(path)['folder_entries']
    assert entries[0]['relative_path'] == 'share'
    root = crud.create_translation_project(db, TranslationProjectCreate(
        project_name='share', created_by=user.id, network_file_path=path,
        initial_folder_import={'source_kind': 'unc', 'root_path': path, 'entries': entries},
    ), order_no='TP-261110-976')
    rows = {row.sub_project_name: row for row in root.sub_orders}
    assert set(rows) == {'root.txt', '附件', 'nested.txt'}
    assert rows['root.txt'].sub_order_no.endswith('.001')
    assert rows['nested.txt'].sub_order_no.endswith('.002.001')
    assert rows['nested.txt'].network_file_path == path + r'\附件\nested.txt'
