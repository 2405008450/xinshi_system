from datetime import datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import event

from annotation_progress_time import BUSINESS_TIMEZONE
from recruitment_models import RecruitmentProject, RecruitmentProjectProgress
import recruitment_service as service
from tests.test_chat_participant_access import environment


@pytest.mark.parametrize('first', ['2026-12', '2027-01'])
def test_dispatch_orders(environment, monkeypatch, first):
    db, (actor, _, _) = environment
    monkeypatch.setattr(service, 'business_now', lambda: datetime(2026, 12, 31, 23, tzinfo=BUSINESS_TIMEZONE))

    @event.listens_for(db, 'before_flush')
    def fill_sqlite_ids(session, *_):
        for row in session.new:
            if hasattr(row, 'id') and row.id is None:
                row.id = uuid4()

    parent = RecruitmentProject(id=uuid4(), order_no='HP-261231-009', project_name='译员',
                                project_status='sourcing', project_subtype='全职猎头', client_manager_id=actor.id)
    db.add(parent)
    db.commit()
    with pytest.raises(HTTPException, match='全职外派'):
        service.create_dispatch_child(db, parent.id, first, None, actor.id)
    parent.project_subtype = '全职外派'
    db.commit()
    assert service.dispatch_options(db, parent.id)[1]['months'] == ['2026-12', '2027-01']
    with pytest.raises(HTTPException, match='月份'):
        service.create_dispatch_child(db, parent.id, '2027-03', None, actor.id)
    created = service.create_dispatch_child(db, parent.id, first, None, actor.id)
    child = db.get(RecruitmentProject, created['id'])
    assert child.order_no == parent.order_no + ('.012' if first == '2026-12' else '.001')
    assert child.project_subtype == '全职外派' and child.project_name == parent.project_name
    assert child.client_manager_id == actor.id and child.consultation_id is None
    with pytest.raises(HTTPException, match='主订单'):
        service.dispatch_options(db, child.id)
    with pytest.raises(HTTPException, match='月份'):
        service.create_dispatch_child(db, parent.id, '2027-01', None, actor.id)
    following = '2027-01' if first == '2026-12' else '2027-02'
    assert service.dispatch_options(db, parent.id)[1] == {'months': [following], 'previous': first}
    service.create_dispatch_child(db, parent.id, following, first, actor.id)
    assert db.query(RecruitmentProject).count() == 3
    assert db.query(RecruitmentProjectProgress).filter_by(project_id=parent.id).count() == 2
    with pytest.raises(HTTPException, match='子订单'):
        service.delete_recruitment_project(db, parent.id)
