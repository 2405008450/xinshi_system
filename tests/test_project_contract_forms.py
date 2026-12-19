"""口译、标注、招聘项目的合同提交与详情回显，仅使用隔离的 SQLite。"""
from importlib import import_module
from uuid import uuid4

import pytest
from sqlalchemy import event

from annotation_progress_time import business_now
from tests.test_chat_participant_access import environment


@pytest.mark.parametrize('module', ['interpretation', 'annotation', 'recruitment'])
def test_project_contract_files_and_path(environment, monkeypatch, module):
    from contract_attachments import save_contract_file

    db, users = environment
    actor = users[0].id
    db.info['number_actor'] = actor
    service = import_module(module + '_service')
    schemas = import_module(module + '_schemas')
    prefix = module.title() + 'Project'
    create_payload = getattr(schemas, prefix + 'Create')
    update_payload = getattr(schemas, prefix + 'Update')
    response = getattr(schemas, prefix + 'DetailResponse')
    create = getattr(service, f'create_{module}_project')
    update = getattr(service, f'update_{module}_project')
    get = getattr(service, f'get_{module}_project')
    monkeypatch.setattr(service, f'generate_{module}_order_no', lambda *_: module[0].upper() + 'P-CONTRACT-1')

    @event.listens_for(db, 'before_flush')
    def sqlite_defaults(session, *_):
        for row in session.new:
            if hasattr(row, 'id') and row.id is None:
                row.id = uuid4()
            if getattr(row, '__tablename__', None) == module + '_project':
                row.created_at = row.created_at or business_now()
                row.updated_at = row.updated_at or business_now()

    files = [save_contract_file(db, actor, b'%PDF-test', name)['reference']
             for name in ['客户合同.pdf', '补充合同.pdf']]
    path = '客户合同.pdf'
    created = create(db, create_payload(project_name='合同验证', contract_path=path, contract_files=files), actor)
    if module == 'interpretation':
        assert created.project_status == 'client_contract_signed'
    if module == 'annotation':
        child = service._child_create_payload(created, create_payload(
            parent_project_id=created.id, language_items=[{'source_language_id': uuid4()}],
        ))
        assert (child.contract_path, child.contract_files) == (path, files)
    project_id = created.id
    original = dict(project_name='合同验证', project_status=created.project_status,
                    client_manager_id=created.client_manager_id)

    def edit(**changes):
        update(db, project_id, update_payload(**(original | changes)), actor)

    def check(expected_path, expected_files):
        db.expunge_all()
        detail = response.model_validate(get(db, project_id))
        assert (detail.contract_path, detail.contract_files) == (expected_path, expected_files)

    check(path, files)
    edit(project_name='只调整项目名称')
    check(path, files)
    edit(contract_files=files[1:])
    check(path, files[1:])
    edit(contract_path=None, contract_files=[])
    check(None, [])
