from uuid import uuid4
import importlib
import pytest
from sqlalchemy import event
from models import Client, SubClient
from tests.test_chat_participant_access import environment


@pytest.mark.parametrize('module', ['interpretation', 'annotation', 'recruitment'])
def test_project_child_input_creates_reuses_and_rolls_back(environment, module):
    db, _ = environment
    parent = Client(id=uuid4(), client_code='CHILD-PARENT', client_name='母公司', client_short_name='母公司')
    db.add(parent)
    db.commit()
    def identifier(mapper, connection, row):
        if row.id is None:
            row.id = uuid4()
    event.listen(SubClient, 'before_insert', identifier)
    try:
        service = importlib.import_module(module + '_service')
        data = dict(client_id=parent.id, sub_client_id=None,
                    sub_client_short_name='子简称', sub_client_name='子公司全称')
        service._resolve_client(db, data)
        db.commit()
        child = db.get(SubClient, data['sub_client_id'])
        assert child.parent_client_id == parent.id
        assert child.client_short_name == '子简称' and child.client_name == '子公司全称'
        same = dict(data, sub_client_id=None)
        service._resolve_client(db, same)
        assert same['sub_client_id'] == child.id
        assert {'sub_client_short_name','sub_client_name'} <= service.WRITE_ONLY_CLIENT_FIELDS
        other = dict(data, sub_client_id=None, sub_client_short_name='回滚', sub_client_name='回滚公司')
        service._resolve_client(db, other)
        db.rollback()
        assert db.query(SubClient).filter_by(parent_client_id=parent.id).count() == 1
        model = importlib.import_module(module + '_models')
        entity = getattr(model, {'interpretation':'InterpretationProject','annotation':'AnnotationProject','recruitment':'RecruitmentProject'}[module])()
        entity.sub_client = child
        assert entity.sub_client_short_name == '子简称'
    finally:
        event.remove(SubClient, 'before_insert', identifier)
