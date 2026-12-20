import json
from uuid import uuid4

from recruitment_models import RecruitmentProject
from recruitment_service import count_recruitment_projects, get_recruitment_projects
from routers.recruitment_projects import _field_filters
from tests.test_chat_participant_access import environment


def test_recruitment_subtype_filter(environment):
    db, (actor, _, _) = environment
    for index, subtype in enumerate(('全职外派', '兼职猎头', '全职猎头', None)):
        db.add(RecruitmentProject(id=uuid4(), order_no=f'HP-261201-00{index}', project_name='翻译',
                                  project_subtype=subtype, project_status='sourcing', client_manager_id=actor.id))
    db.commit()
    for selected in (['全职外派'], ['兼职猎头', '全职猎头'], []):
        condition = {'op': 'in', 'value': selected} if selected else {'op': 'is_empty'}
        filters = _field_filters(json.dumps({'project_subtype': condition}))
        expected = set(selected or [None])
        assert count_recruitment_projects(db, field_filters=filters) == len(expected)
        rows = get_recruitment_projects(db, field_filters=filters)
        assert {row.project_subtype for row in rows} == expected
        assert rows[0]._page_total == len(expected)
