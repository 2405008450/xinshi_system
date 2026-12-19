"""只在隔离的内存数据库验证笔译母订单的客户合同。"""
from uuid import uuid4

import pytest
from sqlalchemy import event

from tests.test_chat_participant_access import environment


def test_translation_contract_managed_paths(monkeypatch):
    from schemas import TranslationProjectCreate, TranslationProjectUpdate

    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS', r'\\server\合同')
    for model, options in (
        (TranslationProjectCreate, {'project_name': '母订单.pdf', 'client_id': uuid4(), 'created_by': uuid4()}),
        (TranslationProjectUpdate, {}),
    ):
        assert model(**options, contract_path='   ').contract_path is None
        assert 'contract_path' not in model(**options).model_dump(exclude_unset=True)
        for path in (r'\\server\其他\文件.pdf', r'\\server\合同\脚本.exe'):
            with pytest.raises(ValueError):
                model(**options, contract_path=path)


def test_translation_contract_round_trip_and_clear(environment, monkeypatch):
    import crud
    from contract_attachments import save_contract_file
    from models import Client
    from routers.customer_contracts import project_contracts
    from schemas import TranslationProjectCreate, TranslationProjectResponse, TranslationProjectUpdate

    db, (owner, _, _) = environment
    db.info['number_actor'] = owner.id
    monkeypatch.setenv('OPENPATH_ALLOWED_ROOTS', r'\\server\合同')

    @event.listens_for(db, 'before_flush')
    def sqlite_generated_ids(session, *_):
        for row in session.new:
            if hasattr(row, 'id') and row.id is None:
                row.id = uuid4()

    client = Client(id=uuid4(), client_name='笔译合同验收')
    db.add(client)
    db.flush()
    files = [save_contract_file(db, owner.id, b'%PDF-test', name)['reference']
             for name in ['合同.pdf', '补充条款.pdf']]
    path = r'\\server\合同\笔译'
    payload = TranslationProjectCreate(
        project_name='母订单合同', client_id=client.id, created_by=owner.id,
        initial_sub_order_names=['甲.pdf', '乙.docx'], contract_path=f' {path} ', contract_files=files,
    )
    project_id = crud.create_translation_project(db, payload, order_no='TP-261219-900').id

    def assert_contract(expected_path, expected_files):
        db.expunge_all()
        restored = crud.get_translation_project(db, project_id)
        data = TranslationProjectResponse.model_validate(restored)
        assert (data.contract_path, data.contract_files) == (expected_path, expected_files)
        contracts = project_contracts(client.id, 'translation', page=1, page_size=10, db=db)
        if expected_path or expected_files:
            record, = contracts['items']
            assert record['id'] == project_id
            assert (record['path'], record['files']) == (expected_path or '', expected_files)
        else:
            assert contracts['total'] == 0

    assert_contract(path, files)
    crud.update_translation_project(db, project_id, TranslationProjectUpdate(project_name='合同改名'), owner.id)
    assert_contract(path, files)
    crud.update_translation_project(db, project_id, TranslationProjectUpdate(contract_path=None), owner.id)
    assert_contract(None, files)
    crud.update_translation_project(db, project_id, TranslationProjectUpdate(contract_files=files[1:]), owner.id)
    assert_contract(None, files[1:])
    crud.update_translation_project(db, project_id, TranslationProjectUpdate(contract_files=[]), owner.id)
    assert_contract(None, [])
