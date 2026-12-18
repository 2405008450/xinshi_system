"""预览并一次替换同一笔译项目内子订单的路径前缀。"""

import hashlib
import json
import ntpath
import re

from fastapi import HTTPException
from pydantic import BaseModel, Field

from annotation_progress_time import business_now
from models import ProjectFile, TranslationProject, TranslationSubOrder
from path_security import validate_managed_path
from permission_service import user_has_permission
from translation_file_name_rules import EXTENSIONS
from translation_folder_orders import TranslationOrderFolder, folder_root_name, ready as folder_metadata_ready
from translation_page_split import guard_identity


class SubOrderPathReplacement(BaseModel):
    old_root: str = Field(min_length=1, max_length=502)
    new_root: str = Field(min_length=1, max_length=502)
    preview_token: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


def absolute_path(value):
    path = str(value or '').strip()
    if path.startswith('"') and path.endswith('"'):
        path = path[1:-1].strip()
    path = path.replace('/', '\\')
    if not (re.match(r'^[a-zA-Z]:\\', path) or re.match(r'^\\\\[^\\]+\\[^\\]+', path)):
        return None
    if re.search(r'[<>:"|?*\x00-\x1f]', path[2:]) or any(
        part in {'.', '..'} for part in path.split('\\')
    ):
        return None
    return ntpath.normpath(path)


def replace_root(path, old_root, new_root):
    normalized = absolute_path(path)
    if not normalized:
        return None
    prefix = old_root.rstrip('\\') + '\\'
    if ntpath.normcase(normalized.rstrip('\\')) == ntpath.normcase(old_root.rstrip('\\')):
        replacement = new_root
    elif ntpath.normcase(normalized).startswith(ntpath.normcase(prefix)):
        replacement = ntpath.join(new_root, normalized[len(prefix):])
    else:
        return None
    if replacement == path:
        return None
    if len(replacement) > 500:
        raise ValueError('替换后的路径超过 500 个字符，请缩短新根路径')
    return validate_managed_path(replacement)


def _path_changes(db, project_id, old_root, new_root, *, applying):
    query = db.query(TranslationSubOrder).filter_by(parent_project_id=project_id).order_by(TranslationSubOrder.sub_order_no)
    if applying:
        query = query.with_for_update().populate_existing()
    rows = query.all()
    changes = []
    for row in rows:
        replacement = replace_root(row.network_file_path, old_root, new_root)
        if replacement:
            changes.append((row, replacement))

    metadata_changes = []
    if changes and folder_metadata_ready(db):
        folders = db.query(TranslationOrderFolder).filter(
            TranslationOrderFolder.sub_order_id.in_([row.id for row, _ in changes])
        ).order_by(TranslationOrderFolder.sub_order_id)
        if applying:
            folders = folders.with_for_update().populate_existing()
        for folder in folders:
            replacement = replace_root(folder.root_path, old_root, new_root)
            if replacement:
                relative = folder.relative_path
                root_name, separator, rest = relative.partition('/')
                new_root_name = folder_root_name(replacement)
                if new_root_name and ntpath.normcase(root_name) == ntpath.normcase(folder_root_name(folder.root_path)):
                    relative = new_root_name + separator + rest
                metadata_changes.append((folder, replacement, relative))
    return rows, changes, metadata_changes


def _apply_changes(db, changes, metadata_changes):
    if not changes:
        return
    for row, replacement in changes:
        guard_identity(db, row, {'network_file_path': replacement})
    updated_at = business_now().replace(tzinfo=None)
    for row, replacement in changes:
        row.network_file_path = replacement
        row.updated_at = updated_at
    for folder, replacement, relative in metadata_changes:
        folder.root_path = replacement
        folder.relative_path = relative
        if folder.source_kind in ('local', 'unc'):
            folder.source_kind = 'unc' if replacement.startswith('\\\\') else 'local'


def _file_path(path):
    return ntpath.splitext(path)[1][1:].casefold() in EXTENSIONS


def sync_project_source_path(db, project, file, new_path, *, actor_id=None, directory=False):
    """调用方先锁定母订单及其路径组。原文、备用路径、子单和目录元数据一并写入，不提交事务。"""
    current = (file.storage_path if file else None) or project.network_file_path
    new_path = validate_managed_path(absolute_path(new_path) or new_path)
    if not new_path:
        raise ValueError('请填写原文路径')
    old_root = absolute_path(current)
    new_root = absolute_path(new_path)
    changes = []
    if current != new_path or project.network_file_path != new_path:
        if len(new_path) > 500:
            raise ValueError('原文路径超过 500 个字符，请缩短路径')
        guard_identity(db, project, {'network_file_path': new_path})
        if old_root and old_root != new_root:
            if not new_root:
                raise ValueError('请输入带盘符或 UNC 的完整原文路径')
            _, changes, metadata = _path_changes(db, project.id, old_root, new_root, applying=True)
            # 真实下级路径优先于后缀。单文件转目录时不把保留原件的子单改成目录。
            has_nested = any(path != new_root for _, path in changes)
            target_file = not directory and _file_path(new_root)
            if not has_nested and _file_path(old_root) and not target_file:
                changes = []
            if has_nested and target_file and ntpath.normcase(folder_root_name(old_root)) != ntpath.normcase(folder_root_name(new_root)):
                raise ValueError('当前原文目录下有子订单，请填写新的文件夹路径，不能改为单个文件')
            if changes and actor_id and not user_has_permission(db, actor_id, 'projects:write'):
                raise HTTPException(403, '同步子订单原文路径需要笔译项目管理权限')
            _apply_changes(db, changes, metadata)
        project.network_file_path = new_path
        project.updated_at = business_now().replace(tzinfo=None)
    if file is not None:
        file.storage_path = new_path
    return len(changes)


def sync_order_source_path(db, project, new_path, *, actor_id, directory=False):
    """从项目编辑或目录导入修改母单路径，已有项目文件同时更新。"""
    file = db.query(ProjectFile).filter_by(translation_project_id=project.id).with_for_update().populate_existing().first()
    if file and file.storage_path != new_path and actor_id and not user_has_permission(db, actor_id, 'project_files:write'):
        raise HTTPException(403, '同步项目原文路径需要项目文件管理权限')
    return sync_project_source_path(db, project, file, new_path, directory=directory)


def replace_project_suborder_paths(db, project_id, payload):
    old_root = absolute_path(payload.old_root)
    new_root = absolute_path(payload.new_root)
    if not old_root or not new_root:
        raise ValueError('请输入带盘符或 UNC 的完整根路径')
    if old_root == new_root:
        raise ValueError('请填写不同的新根路径')
    validate_managed_path(new_root)

    applying = payload.preview_token is not None
    project_query = db.query(TranslationProject.id).filter_by(id=project_id)
    if applying:
        project_query = project_query.with_for_update()
    if project_query.first() is None:
        raise HTTPException(404, '母订单不存在')

    rows, changes, metadata_changes = _path_changes(db, project_id, old_root, new_root, applying=applying)
    preview = [
        {'order_no': row.sub_order_no, 'old_path': row.network_file_path, 'new_path': replacement}
        for row, replacement in changes
    ]
    snapshot = [str(project_id), old_root, new_root, preview, [
        (str(folder.sub_order_id), folder.root_path, folder.relative_path, replacement, relative)
        for folder, replacement, relative in metadata_changes
    ]]
    token = hashlib.sha256(json.dumps(snapshot, ensure_ascii=False).encode()).hexdigest()
    if applying:
        if token != payload.preview_token:
            raise HTTPException(409, '子订单路径已变化，请重新预览后再保存')
        if changes:
            _apply_changes(db, changes, metadata_changes)
            db.commit()
    return {
        'preview_token': token,
        'changes': preview,
        'changed_count': len(changes),
        'unchanged_count': len(rows) - len(changes),
    }
