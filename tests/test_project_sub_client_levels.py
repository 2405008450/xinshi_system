"""四类项目使用真实表单及客户解析器，仅在 SQLite 内存库中登记和回滚客户。"""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import annotation_service
import interpretation_service
import recruitment_service
import schemas
from business_numbering import BusinessNumberLease
from models import SubClient
from project_sub_client_input import resolve_translation
from sub_client_hierarchy import SubClientHierarchy, parent_id_for
from tests.test_sub_client_numbering import ROOT, db, root


@pytest.fixture(params=[
    (schemas, 'TranslationProject'),
    (interpretation_service, 'InterpretationProject'),
    (recruitment_service, 'RecruitmentProject'),
    (annotation_service, 'AnnotationProject'),
], ids=['translation', 'interpretation', 'recruitment', 'annotation'])
def project(db, request):
    service, name = request.param
    db.connection().connection.driver_connection.create_function('gen_random_uuid', 0, lambda: uuid4().hex)
    root_id = root(db)
    db.commit()

    def submit(*, action='Create', first='一级', second='二级', selected=None, client_id=root_id):
        schema = getattr(service, name + action)
        form = schema(project_name='演示项目', client_id=client_id, sub_client_id=selected,
                      sub_client_short_name=first, sub_client_name=first + '演示客户' if first else None,
                      second_sub_client_short_name=second)
        if service is schemas:
            data = form.model_dump(exclude={'sub_client_short_name', 'sub_client_name'}, exclude_unset=True)
            resolve_translation(db, data, form)
        else:
            data = form.model_dump(exclude=service.NESTED_FIELDS)
            service._resolve_client(db, data)
            assert 'second_sub_client_short_name' in service.WRITE_ONLY_CLIENT_FIELDS
        assert 'second_sub_client_short_name' not in data
        assert data['client_id'] == client_id
        return data['sub_client_id']

    return root_id, submit


def test_nested_input_creates_reuses_and_keeps_selected_id(db, project):
    root_id, submit = project
    second_id = submit()
    db.commit()
    first_id = parent_id_for(db, second_id)
    first, second = db.get(SubClient, first_id), db.get(SubClient, second_id)
    assert first.parent_client_id == second.parent_client_id == root_id
    assert (first.client_short_name, first.client_name) == ('一级', '一级演示客户')
    assert (first.sub_client_code, second.sub_client_code) == (ROOT + '.001', ROOT + '.001.001')
    assert second.client_short_name == '二级'
    for action in ('Create', 'Update'):
        assert submit(action=action, second=' 二级 ') == second_id
        assert submit(action=action, selected=first_id) == second_id
        assert submit(action=action, selected=second_id) == second_id
        assert submit(action=action, selected=first_id, second=None) == first_id
        with pytest.raises(ValidationError):
            submit(action=action, second='长' * 101)
    assert db.query(SubClient).count() == 2
    assert db.query(SubClientHierarchy).count() == 1


def test_same_name_is_scoped_to_direct_parent(db, project):
    _, submit = project
    a = submit()
    b = submit(first='另一个一级', action='Update')
    standalone = submit(first='二级', second=None)
    assert len({a, b, standalone}) == 3
    assert parent_id_for(db, a) != parent_id_for(db, b)
    assert parent_id_for(db, standalone) is None
    assert db.get(SubClient, b).sub_client_code == ROOT + '.002.001'
    assert db.get(SubClient, standalone).sub_client_code == ROOT + '.003'
    assert db.query(SubClient).count() == 5


def test_cross_root_and_unknown_second_name_rejected(db, project):
    _, submit = project
    second_id = submit()
    first_id = parent_id_for(db, second_id)
    wrong_root = root(db, 'CL-261212-777')
    for selected in (first_id, second_id):
        with pytest.raises((ValueError, HTTPException)):
            submit(action='Update', selected=selected, client_id=wrong_root)
    with pytest.raises(ValueError):
        submit(action='Update', selected=second_id, second='错误的二级')
    with pytest.raises(ValueError):
        submit(first=None)
    assert db.query(SubClient).count() == 2


def test_rollback_restores_customers_links_and_numbers(db, project):
    _, submit = project
    submit()
    assert db.query(SubClientHierarchy).count() == 1
    assert db.query(BusinessNumberLease).count() == 2
    db.rollback()
    assert db.query(SubClient).count() == db.query(SubClientHierarchy).count() == 0
    assert db.query(BusinessNumberLease).count() == 0
    assert db.get(SubClient, submit()).sub_client_code == ROOT + '.001.001'


def test_translation_partial_update_falls_back_to_prior_first_level(db):
    db.connection().connection.driver_connection.create_function('gen_random_uuid', 0, lambda: uuid4().hex)
    previous = SimpleNamespace(client_id=root(db), sub_client_id=None)
    form = schemas.TranslationProjectUpdate(sub_client_short_name='一级')
    data = {}
    resolve_translation(db, data, form, previous)
    previous.sub_client_id = data['sub_client_id']
    form = schemas.TranslationProjectUpdate(second_sub_client_short_name='二级')
    data = form.model_dump(exclude_unset=True)
    resolve_translation(db, data, form, previous)
    assert parent_id_for(db, data['sub_client_id']) == previous.sub_client_id
    assert 'second_sub_client_short_name' not in data
