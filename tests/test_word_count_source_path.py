"""工作量弹窗与订单原文路径联动。仅使用内存 SQLite。"""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from models import Client, ProjectFile, RolePermission, UserRole
from routers.word_counts import read_word_count_matrix, update_word_count_matrix
from tests.test_arrangement_order_targets import orders
from tests.test_chat_participant_access import environment
from word_count_schemas import WordCountMatrixPatch
from word_count_service import patch_word_count_matrix


def grant(db, user, *codes):
    role_id = db.query(UserRole.role_id).filter_by(user_id=user.id).scalar()
    db.add_all(RolePermission(id=uuid4(), role_id=role_id, permission_code=code) for code in codes)
    db.commit()


def test_saved_path_precedence_and_sync_with_identical_workload(environment):
    db, (actor, _, _) = environment
    root, child, leaf, other = orders(db, actor)
    root.network_file_path = r'D:\备用'
    file = ProjectFile(id=uuid4(), translation_project_id=root.id, file_name='原文', storage_path=r'D:\原文')
    db.add(file)
    child.network_file_path = r'D:\原文\第一份.pdf'
    leaf.network_file_path = '同上一级订单'
    other.network_file_path = child.network_file_path
    grant(db, actor, 'projects:write', 'project_files:read', 'project_files:write')
    read = read_word_count_matrix('project', root.id, db=db, current_user=actor)
    assert read['source_path'] == file.storage_path and read['can_sync_source_path']
    inherited = read_word_count_matrix('suborder', leaf.id, db=db, current_user=actor)
    assert inherited['source_path'] == child.network_file_path and not inherited['can_sync_source_path']
    payload = WordCountMatrixPatch(expected_path=read['source_path'], source_path=r'E:\原文', changes=[])
    result = update_word_count_matrix('project', root.id, payload, db=db, current_user=actor)
    assert result['synced_suborder_count'] == 1
    assert file.storage_path == root.network_file_path == result['source_path'] == r'E:\原文'
    assert child.network_file_path == r'E:\原文\第一份.pdf'
    assert leaf.network_file_path == '同上一级订单'
    assert other.network_file_path == r'D:\原文\第一份.pdf'
    assert result['company'] == read['company']
    with pytest.raises(HTTPException) as error:
        update_word_count_matrix('project', root.id, payload, db=db, current_user=actor)
    assert error.value.status_code == 409


def test_source_and_company_count_commit_or_rollback_together(environment):
    db, (actor, _, _) = environment
    root, child, leaf, _ = orders(db, actor)
    child.network_file_path = '同上一级订单'
    leaf.network_file_path = r'D:\原文.xlsx'
    db.commit()
    changes = [dict(scope='entity', dimension='company', metric_type='words', value=300)]
    payload = WordCountMatrixPatch(expected_path=leaf.network_file_path, source_path=r'D:\改稿.xlsx', changes=changes)
    saved = patch_word_count_matrix(db, 'suborder', leaf.id, payload, updated_by=actor.id)
    assert saved['company']['words'] == 300
    assert leaf.network_file_path == saved['source_path'] == payload.source_path
    assert leaf.sub_project_name == '三级订单.xlsx'
    assert child.network_file_path == '同上一级订单'
    assert root.network_file_path is None
    for old, new, code in [(r'D:\原文.xlsx', r'E:\失效.xlsx', 409), (r'D:\改稿.xlsx', r'..\伪造.xlsx', 422)]:
        with pytest.raises(HTTPException) as error:
            patch_word_count_matrix(db, 'suborder', leaf.id, WordCountMatrixPatch(
                expected_path=old, source_path=new, changes=[{**changes[0], 'value':500}]), updated_by=actor.id)
        assert error.value.status_code == code
        db.rollback()
    with pytest.raises(HTTPException):
        patch_word_count_matrix(db, 'suborder', leaf.id, WordCountMatrixPatch(
            expected_path=leaf.network_file_path, source_path=r'D:\应回滚.xlsx',
            changes=[{**changes[0], 'value':600}, dict(scope='translator', arrangement_id=uuid4(),
                     dimension='planned', metric_type='words', value=100)]), updated_by=actor.id)
    result = read_word_count_matrix('suborder', leaf.id, db=db, current_user=actor)
    assert result['company']['words'] == 300 and result['source_path'] == r'D:\改稿.xlsx'
    with pytest.raises(HTTPException) as error:
        patch_word_count_matrix(db, 'suborder', child.id, WordCountMatrixPatch(
            expected_path='同上一级订单', source_path=r'D:\另稿.pdf'), updated_by=actor.id)
    assert error.value.status_code == 409


def test_source_access_requires_original_file_permissions(environment):
    db, (actor, _, _) = environment
    root, child, _, _ = orders(db, actor)
    root.network_file_path = r'D:\测试.docx'
    db.commit()
    result = read_word_count_matrix('project', root.id, db=db, current_user=actor)
    assert result.get('source_path') is None
    assert not read_word_count_matrix('suborder', child.id, db=db, current_user=actor)['can_sync_source_path']
    for kind, row in [('project',root), ('suborder',child)]:
        with pytest.raises(HTTPException) as error:
            update_word_count_matrix(kind, row.id, WordCountMatrixPatch(
                source_path=r'E:\另稿.docx', expected_path=row.network_file_path or ''), db=db, current_user=actor)
        assert error.value.status_code == 403
    with pytest.raises(ValidationError):
        WordCountMatrixPatch(source_path=r'D:\缺少原值.docx')


def test_register_source_and_certificate_in_one_save(environment):
    db, (actor, _, _) = environment
    root, _, _, _ = orders(db, actor)
    client = Client(id=uuid4(), client_short_name='凯琛留学教育', client_name='凯琛留学教育')
    root.client_id = client.id
    db.add(client)
    db.commit()
    result = patch_word_count_matrix(db, 'project', root.id, WordCountMatrixPatch(
        expected_path='', source_path=r'D:\成绩单.pdf', certificate={'category':'成绩单'},
        changes=[dict(scope='entity', dimension='company', metric_type='pages', value=3)]), updated_by=actor.id)
    file = db.query(ProjectFile).filter_by(translation_project_id=root.id).one()
    assert file.id == result['project_file_id'] and file.file_type_secondary == '成绩单'
    assert file.storage_path == root.network_file_path == r'D:\成绩单.pdf'
    assert result['company']['pages'] == 3
