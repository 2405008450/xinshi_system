from uuid import uuid4
from tests.test_chat_participant_access import environment


def test_service_filter_matches_multiselect_and_legacy_values_without_prefix_false_matches(environment):
    import crud
    from models import TranslationProject
    db, _ = environment
    values=['翻译','翻译+CAD排版','校对；盖章','其他排版：翻译+CAD排版','机器翻译','CAD排版','翻译；其他排版：A+B','A_%','ABCD','NAATI翻译；NAATI盖章']
    rows=[TranslationProject(id=uuid4(),order_no=f'TP-SERVICE-{index}',project_name='服务筛选',service_content=value) for index,value in enumerate(values)]
    db.add_all(rows);db.commit()
    def query(selected):
        return crud._apply_translation_project_filters(db.query(TranslationProject),field_filters={'service_content':{'op':'in','value':selected}})
    assert {row.service_content for row in query(['NAATI盖章'])} == {'NAATI翻译；NAATI盖章'}
    assert {row.service_content for row in query(['盖章'])} == {'校对；盖章'}
    assert {row.service_content for row in query(['翻译'])}=={'翻译','翻译+CAD排版','翻译；其他排版：A+B'}
    assert {row.service_content for row in query(['CAD排版'])}=={'翻译+CAD排版','CAD排版'}
    assert {row.service_content for row in query(['校对','盖章'])}=={'校对；盖章'}
    assert query(['其他排版']).count()==2
    assert query(['A_%']).one().service_content=='A_%'
    assert query([]).count()==0
    matched=query(['翻译']).order_by(TranslationProject.order_no)
    assert matched.count()==3 and len(matched.offset(1).limit(1).all())==1


def test_translation_chat_heading_context_contains_all_selected_services(environment,monkeypatch):
    from models import TranslationProject
    from routers.chat_sessions import conversation_deadline_context
    import chat_project_views
    db,(user,*_)=environment
    row=TranslationProject(id=uuid4(),order_no='TP-SERVICE-HEADER',project_name='会话服务',service_content='翻译；InDesign排版；盖章')
    db.add(row);db.commit()
    monkeypatch.setattr(chat_project_views,'work_report_context',lambda *_:{'project':{'type':'translation','id':str(row.id)}})
    for kind in ['translation','discussion']:
        assert conversation_deadline_context(kind,row.id,db,user)['service_content']==row.service_content
