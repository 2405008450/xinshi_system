from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.dialects import postgresql

from tests.test_chat_participant_access import environment
from translation_research import has_non_chinese_english_direction as non_zh_en, research_project_condition, TranslationProjectResearch, router


@pytest.mark.parametrize('text,expected',[
    ('中文（简体）→英语（美国）',False),('英语（英国）→中文（繁体·香港）',False),
    ('中→英',False),('美英->简中',False),('zh-CN→en-GB',False),('简中→美英；英英→繁中',False),
    ('中文（简体）→法语',True),('英语（美国）→保加利亚语',True),('韩语→中文',True),
    ('法语→英语（美国）',True),('中文→英语；中文→法语',True),('中非语→英语',True),
    ('校对',False),('',False),(None,False),('英语→',False),
])
def test_direction_scope(text,expected):
    assert non_zh_en(text) is expected


def test_research_filter_runs_before_count_and_pagination_and_includes_children(environment):
    import crud
    from models import TranslationProject, TranslationSubOrder
    from routers.translation_projects import _field_filters
    db,_=environment
    db.connection().connection.driver_connection.create_function('translation_non_zh_en',1,non_zh_en)
    values=['中文→英语','英语→中文','中文→法语','英语→法语','中文→英语；法语→中文','',None]
    rows=[TranslationProject(id=uuid4(),order_no=f'TP-RESEARCH-{i}',language_pair=value,project_name='研究测试') for i,value in enumerate(values)]
    db.add_all(rows);db.flush()
    db.add(TranslationSubOrder(id=uuid4(),parent_project_id=rows[-1].id,sub_order_no='TP-RESEARCH-CHILD.001',sub_project_name='子单',language_pair='中文→德语'))
    db.commit()
    filters=_field_filters('{"non_zh_en_research":{"op":"eq","value":true}}')
    query=crud._apply_translation_project_filters(db.query(TranslationProject),field_filters=filters)
    assert {row.id for row in query}=={rows[i].id for i in [2,3,4,6]}
    assert query.count()==4 and len(query.limit(2).all())==2
    assert crud._apply_translation_project_filters(query,field_filters={'language_pair':{'op':'contains','value':'法语'}}).count()==3
    sql=str(select(TranslationProject.id).where(research_project_condition(type('Db',(),{'get_bind':lambda _:type('Bind',(),{'dialect':postgresql.dialect()})()})())).compile(dialect=postgresql.dialect()))
    assert 'regexp_split_to_table' in sql and 'AS research_pair(value)' in sql


def test_analysis_permissions_validation_persistence_and_conflict(environment):
    from database import get_db
    from routers.auth import get_current_user
    from models import TranslationProject, UserRole, RolePermission
    db,(owner,*_)=environment
    project=TranslationProject(id=uuid4(),order_no='TP-RESEARCH-SAVE',project_name='测试')
    db.add(project);db.commit()
    app=FastAPI();app.include_router(router)
    app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[get_current_user]=lambda:owner
    path=f'/projects/translation/{project.id}/research'
    with TestClient(app) as client:
        assert client.get(path).json()['revision']==0
        assert client.put(path,json=dict(rating=8,analysis='测试',revision=0)).status_code==403
        role=db.query(UserRole).filter_by(user_id=owner.id).first()
        db.add(RolePermission(id=uuid4(),role_id=role.role_id,permission_code='projects:write'));db.commit()
        for score in [0,11,1.5,'8']:
            assert client.put(path,json=dict(rating=score,analysis='测试',revision=0)).status_code==422
        first=client.put(path,json=dict(rating=8,analysis='项目分析\n改进建议',revision=0))
        assert first.status_code==200 and first.json()['updated_at'].endswith('+08:00')
        assert client.get(path).json()['analysis']=='项目分析\n改进建议'
        assert client.put(path,json=dict(rating=2,analysis='旧版本覆盖',revision=0)).status_code==409
        assert client.put(path,json=dict(rating=10,analysis='修改',revision=1)).json()['revision']==2
        assert client.get(f'/projects/translation/{uuid4()}/research').status_code==404
    assert db.get(TranslationProjectResearch,project.id).rating==10


def test_migration_only_creates_research_table_and_is_repeatable():
    from tools.apply_translation_research_migration import apply_migration
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        apply_migration(connection);apply_migration(connection)
        assert inspect(connection).get_table_names()==['translation_project_research']
    engine.dispose()


def test_suborder_analysis_is_independent_and_uses_child_permissions(environment):
    from database import get_db
    from routers.auth import get_current_user
    from models import TranslationProject, TranslationSubOrder, UserRole, RolePermission
    from annotation_progress_time import business_now
    db,(owner,*_)=environment
    parent=TranslationProject(id=uuid4(),order_no='TP-RESEARCH-PARENT',project_name='母订单')
    db.add(parent);db.flush()
    children=[TranslationSubOrder(id=uuid4(),parent_project_id=parent.id,sub_order_no=f'TP-RESEARCH-PARENT.{i+1:03}',sub_project_name='子订单') for i in range(2)]
    db.add_all(children);db.commit()
    app=FastAPI();app.include_router(router)
    app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[get_current_user]=lambda:owner
    root_path=f'/projects/translation/{parent.id}/research'
    child_paths=[f'/projects/translation/sub-orders/{child.id}/research' for child in children]
    with TestClient(app) as client:
        assert client.get(child_paths[0]).json()['revision']==0
        assert client.put(child_paths[0],json=dict(rating=9,analysis='子单分析',revision=0)).status_code==403
        role=db.query(UserRole).filter_by(user_id=owner.id).first()
        db.add(RolePermission(id=uuid4(),role_id=role.role_id,permission_code='projects:write'));db.commit()
        assert client.put(root_path,json=dict(rating=7,analysis='母单分析',revision=0)).status_code==200
        assert client.put(child_paths[0],json=dict(rating=9,analysis='子单分析',revision=0)).status_code==200
        assert client.get(root_path).json()['analysis']=='母单分析'
        assert client.get(child_paths[0]).json()['analysis']=='子单分析'
        assert client.get(child_paths[1]).json()['revision']==0
        assert client.put(child_paths[0],json=dict(rating=2,analysis='旧版本',revision=0)).status_code==409
        assert client.get(f'/projects/translation/sub-orders/{uuid4()}/research').status_code==404
        parent.annotation_migrated_at=business_now();db.commit()
        assert client.get(child_paths[0]).status_code==404
