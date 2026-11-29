"""三级分类及项目必填继承；只使用隔离 SQLite。"""
from uuid import uuid4
import pytest
from pydantic import ValidationError
from task_schemas import DailyReportItemInput,UnfinishedDailyReportTask
from work_report_categories import add_tertiary_category,category_catalog,valid_category_value,validate_categories,WorkReportTertiaryCategory
from test_chat_participant_access import environment


def test_tertiary_catalog_shared_idempotent_existing_second_required(environment):
    db,(owner,person,_)=environment
    data=add_tertiary_category(db,person,'非项目工作','行政工作','资料归档')
    assert data['work_categories']['非项目工作::行政工作']==['资料归档']
    assert category_catalog(db,owner)['work_categories']['非项目工作::行政工作']==['资料归档']
    add_tertiary_category(db,owner,'非项目工作','行政工作','资料归档')
    assert db.query(WorkReportTertiaryCategory).count()==1
    for parent,secondary,name in [('不存在','行政工作','记录'),('非项目工作','不存在','记录'),('非项目工作','行政工作','非法::四级')]:
        with pytest.raises(ValueError):add_tertiary_category(db,person,parent,secondary,name)
    assert valid_category_value('非项目工作::行政工作::资料归档')
    assert not valid_category_value('非项目工作::行政工作::资料归档::第四级')
    item=DailyReportItemInput(source_type='manual',task_type='非项目工作',task_name='',progress_content='整理资料',duration_minutes=5,display_metadata={'report_types':['非项目工作::行政工作::资料归档'],'quantity':1,'quantity_unit':'次'})
    validate_categories(db,person,[item])
    item.display_metadata['report_types']=['非项目工作::行政工作::未创建']
    with pytest.raises(ValueError):validate_categories(db,person,[item])


@pytest.mark.parametrize('project',['笔译项目','标注项目','口译项目','招聘项目'])
def test_tertiary_project_keeps_identity_required(project):
    value=f'项目工作::{project}::复核'
    common={'source_type':'manual','task_type':'项目工作','task_name':'','progress_content':'复核资料','duration_minutes':5,'display_metadata':{'report_types':[value],'quantity':1,'quantity_unit':'次'}}
    with pytest.raises(ValidationError,match='订单号'):DailyReportItemInput(**common)
    common['task_name']='演示项目';common['display_metadata']['order_no']='DEMO-001'
    assert DailyReportItemInput(**common).display_metadata['report_types']==[value]
    with pytest.raises(ValidationError,match='订单号'):UnfinishedDailyReportTask(task_type='项目工作',progress_content='复核',display_metadata={'report_types':[value],'estimated_duration':'10分钟内'})


def test_tertiary_does_not_need_project_creation_permission(environment):
    db,(_,person,_)=environment
    result=add_tertiary_category(db,person,'项目工作','笔译项目','资料复核')
    assert result['work_categories']['项目工作::笔译项目']==['资料复核']
    assert '笔译项目' in result['work_categories']['项目工作']


def test_only_new_table_created_by_repeatable_migration(environment):
    from sqlalchemy import inspect
    from tools.apply_work_report_tertiary_migration import apply_migration
    db,_=environment
    WorkReportTertiaryCategory.__table__.drop(db.connection())
    before=set(inspect(db.connection()).get_table_names())
    apply_migration(db.connection());apply_migration(db.connection())
    assert set(inspect(db.connection()).get_table_names())-before=={'work_report_tertiary_category'}
