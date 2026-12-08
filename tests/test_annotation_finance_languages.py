from uuid import uuid4
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed


def test_finance_languages_follow_project_languages_without_customer_price(environment):
    import business_finance as finance
    from interpretation_models import InterpretationLanguage
    from annotation_models import AnnotationProjectLanguageItem
    db, _ = environment
    _, project, _ = seed(db)
    chinese = InterpretationLanguage(id=uuid4(), label='中文')
    english = InterpretationLanguage(id=uuid4(), label='英语')
    db.add_all([chinese, english])
    db.flush()
    project.language_items = [
        AnnotationProjectLanguageItem(id=uuid4(), sequence_no=1, source_language=chinese, target_language=english),
        AnnotationProjectLanguageItem(id=uuid4(), sequence_no=2, source_language=english),
    ]
    project.price_items = []
    db.commit()
    value = finance.context(db, 'annotation', project)
    assert value['language_items_display'] == project.language_items_display == '中文→英语；英语'
    assert value['source_price']['prices'] == []
