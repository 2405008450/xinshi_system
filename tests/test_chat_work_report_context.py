"""工作报告入口只读取当前参与会话的项目；使用隔离数据库。"""
from uuid import uuid4
import pytest
from fastapi import HTTPException
from test_chat_participant_access import environment, project
from test_discussion_search import history


def test_chat_rows_finalize_without_previous_category_history(environment, monkeypatch):
    from routers.tasks import finalize_report
    from task_models import DailyReport, DailyReportItem
    from task_schemas import ManualDailyReportSaveRequest
    from work_report_categories import category_catalog
    import task_service

    db, (owner, member, _) = environment
    day = task_service.business_now().date()
    monkeypatch.setattr(task_service, 'derive_daily_report_items', lambda *_: [])
    monkeypatch.setattr(task_service, 'DailyReportItem', lambda **kw: DailyReportItem(id=uuid4(), **kw))

    def item(category, content):
        return dict(source_type='manual', task_type=category.split('::')[0], task_name='',
                    progress_content=content, duration_minutes=15,
                    display_metadata=dict(report_types=[category], quantity=1, quantity_unit='次'))

    for user in (owner, member):
        assert '非项目工作' not in category_catalog(db, user)['work_categories']
        db.add(DailyReport(id=uuid4(), user_id=user.id, report_date=day, status='draft'))
        db.commit()
        rows = [item('沟通与协作::系统群聊沟通', '技术/开发沟通'), item('沟通与协作', '单聊'),
                item('非项目工作', '之前已填写的技术群草稿')]
        payload = ManualDailyReportSaveRequest(items=rows, idle_minutes=0,
                                               idle_declaration_confirmed=True, dinner={'eaten': False})
        result = finalize_report(day, payload, db, user)
        assert result['status'] == 'finalized'
        assert [(r['display_metadata']['report_types'], r['progress_content']) for r in result['items']] == [
            (row['display_metadata']['report_types'], row['progress_content']) for row in rows
        ]


def test_legacy_chat_compatibility_does_not_allow_unknown_categories(environment):
    from types import SimpleNamespace
    from work_report_categories import validate_categories
    db, (user, _, _) = environment
    for types in (['非项目工作::不存在的子类'], ['其他无效一级'], ['非项目工作', '无效分类']):
        row = SimpleNamespace(source_type='manual', task_type='非项目工作', display_metadata={'report_types': types})
        with pytest.raises(ValueError, match='工作分类不存在'):
            validate_categories(db, user, [row])


def test_native_project_and_foreign_member(environment):
    from chat_project_views import work_report_context
    from models import AnnotationChatMember
    db,(owner,member,outsider)=environment
    row=project(db,owner)
    db.add(AnnotationChatMember(project_id=row.id,user_id=member.id));db.commit()
    result=work_report_context(db,member,'annotation',row.id)['project']
    assert result == dict(id=str(row.id),type='annotation',name=row.project_name,order_no=row.order_no,client_name='')
    with pytest.raises(HTTPException): work_report_context(db,outsider,'annotation',row.id)


def test_discussion_context_uses_canonical_project(history):
    from chat_project_views import work_report_context
    from technical_requirement_models import TechnicalRoom
    db,actor,_,outsider,room,_=history
    assert work_report_context(db,actor,'discussion',room)==dict(project=None)
    row=project(db,actor)
    db.add(TechnicalRoom(project_id=row.id,room_id=room,created_by=actor.id,updated_by=actor.id));db.commit()
    assert work_report_context(db,actor,'discussion',room)['project']['order_no']==row.order_no
    with pytest.raises(HTTPException): work_report_context(db,outsider,'discussion',room)


def test_report_permission_is_required(history,monkeypatch):
    from routers import chat_sessions
    db,actor,_,_,room,_=history
    monkeypatch.setattr(chat_sessions,'user_has_permission',lambda *args:False)
    with pytest.raises(HTTPException) as error: chat_sessions.conversation_work_report_context('discussion',room,db,actor)
    assert error.value.status_code==403


def test_project_detail_context_requires_membership_without_report_permission(history, monkeypatch):
    from routers import chat_sessions
    from technical_requirement_models import TechnicalRoom
    db, actor, _, outsider, room, _ = history
    monkeypatch.setattr(chat_sessions, 'user_has_permission', lambda *args: False)
    assert chat_sessions.conversation_project_context('discussion', room, db, actor) == {'project': None}
    row = project(db, actor)
    db.add(TechnicalRoom(project_id=row.id, room_id=room, created_by=actor.id, updated_by=actor.id))
    db.commit()
    context = chat_sessions.conversation_project_context('discussion', room, db, actor)['project']
    assert context['id'] == str(row.id)
    assert context['type'] == 'annotation'
    with pytest.raises(HTTPException):
        chat_sessions.conversation_project_context('discussion', room, db, outsider)
