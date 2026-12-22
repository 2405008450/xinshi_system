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
                                project_status='sourcing', project_subtype='全职猎头', client_manager_id=actor.id,
                                target_onboard_type='anytime', created_at=service.business_now(), updated_at=service.business_now())
    db.add(parent)
    db.commit()
    with pytest.raises(HTTPException, match='全职外派'):
        service.create_dispatch_child(db, parent.id, first, None, actor.id)
    parent.project_subtype = '全职外派'
    db.commit()
    assert service.dispatch_options(db, parent.id)[1]['months'] == ['2026-12', '2027-01']
    with pytest.raises(HTTPException, match='月份'):
        service.create_dispatch_child(db, parent.id, '2027-03', None, actor.id)
    candidate = service.RecruitmentCandidate(
        id=uuid4(), project_id=parent.id, candidate_name='初筛人选', stage='screening',
        resume_path='demo', contact_info='测试', remarks='待跟进',
        interviews=[service.RecruitmentCandidateInterview(round_no=1, details='一面反馈')],
        communications=[service.RecruitmentCandidateCommunication(
            sequence_no=1, communication_date=service.business_now().date(), details='沟通记录')])
    db.add(candidate)
    db.commit()
    created = service.create_dispatch_child(db, parent.id, first, None, actor.id)
    child = db.get(RecruitmentProject, created['id'])
    assert child.order_no == parent.order_no + ('.012' if first == '2026-12' else '.001')
    copied, = child.candidates
    assert copied.id != candidate.id and copied.stage == 'screening'
    assert copied.resume_path == 'demo' and copied.remarks == '待跟进'
    assert copied.interviews[0].details == '一面反馈' and copied.interviews[0].id != candidate.interviews[0].id
    assert copied.communications[0].details == '沟通记录'
    with pytest.raises(HTTPException, match='重复初始化'):
        service.copy_dispatch_resumes(db, parent, child)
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
    from recruitment_schemas import RecruitmentProjectListRow
    page = service.recruitment_project_families(db, limit=1)
    assert page['total'] == 1 and page['items'] == [parent]
    family = RecruitmentProjectListRow.model_validate(page['items'][0])
    assert [p.candidate_count for p in family.sub_orders] == [1, 1]
    assert [p.dispatch_month for p in family.sub_orders] == [first, following]
    assert service.recruitment_project_families(db, skip=1, limit=1) == dict(items=[], total=1)
    found = service.recruitment_project_families(db, keyword=child.order_no)
    assert found['total'] == 1 and found['items'][0].sub_orders == [child]
    assert service.recruitment_project_families(db, keyword='不存在') == dict(items=[], total=0)
    assert db.query(RecruitmentProjectProgress).filter_by(project_id=parent.id).count() == 2
    import dispatch_settlement as cycles
    with pytest.raises(HTTPException, match='已存在'):
        service.adjust_dispatch_month(db, child.id, following, first, actor.id)
    with pytest.raises(HTTPException, match='已变化'):
        service.adjust_dispatch_month(db, child.id, '2026-11', '2026-08', actor.id)
    service.adjust_dispatch_month(db, child.id, '2027-05', first, actor.id)
    assert child.dispatch_month == '2027-05' and child.order_no.endswith('.005')
    assert cycles.cycle(db, parent)['units'][0]['items'][0]['id'] == str(child.id)
    service.create_dispatch_child(db, parent.id, '2026-11', '2027-05', None, specified=True, commit=False)
    service.create_dispatch_child(db, parent.id, '2026-12', '2027-05', None, specified=True, commit=False)
    db.commit()
    assert [item['month'] for unit in cycles.cycle(db, parent)['units'] for item in unit['items']] == [
        '2027-05', following, '2026-11', '2026-12']
    assert service.dispatch_options(db, parent.id)[1]['months']==['2027-06']
    with pytest.raises(HTTPException, match='子订单'):
        service.delete_recruitment_project(db, parent.id)
