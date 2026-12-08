from uuid import uuid4
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed

def test_recruitment_finance_directions_match_project_single_and_translation(environment):
    import business_finance as finance
    import project_customer_finance as source
    from interpretation_models import InterpretationLanguage
    from recruitment_models import RecruitmentProjectLanguageDirection
    db,_=environment
    _,_,project=seed(db)
    english=InterpretationLanguage(id=uuid4(),label='英语')
    chinese=InterpretationLanguage(id=uuid4(),label='中文')
    db.add_all([english,chinese]);db.flush()
    project.language_directions=[RecruitmentProjectLanguageDirection(id=uuid4(),sequence_no=1,direction_type='single',source_language=english),RecruitmentProjectLanguageDirection(id=uuid4(),sequence_no=2,direction_type='translation',source_language=english,target_language=chinese)]
    db.commit()
    item=source.project_query(db,'recruitment').filter_by(id=project.id).one()
    value=finance.context(db,'recruitment',item)
    assert value['language_items_display']=='英语；英语翻译成中文'
    assert [line['label'] for line in value['language_directions']]==[line.label for line in item.language_directions]
    assert value['language_directions'][0]['target_language_id'] is None
    assert value['language_directions'][1]['target_language_id']==str(chinese.id)
