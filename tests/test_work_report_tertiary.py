"""三级分类及项目必填继承；只使用隔离 SQLite。"""
from uuid import uuid4
import pytest
from pydantic import ValidationError
from task_schemas import DailyReportItemInput,UnfinishedDailyReportTask
from work_report_categories import add_tertiary_category,category_catalog,valid_category_value,validate_categories,WorkReportTertiaryCategory
from test_chat_participant_access import environment


def test_tertiary_catalog_private_idempotent_and_fourth_level_supported(environment):
    from work_report_custom_categories import ReportCustomCategory
    db,(owner,person,_)=environment
    data=add_tertiary_category(db,person,'财务工作','付款办理','资料归档')
    assert '资料归档' in data['work_categories']['财务工作::付款办理']
    assert '资料归档' not in category_catalog(db,owner)['work_categories']['财务工作::付款办理']
    add_tertiary_category(db,person,'财务工作','付款办理','资料归档')
    assert db.query(ReportCustomCategory).count()==1
    for parent,secondary,name in [('不存在','付款办理','记录'),('财务工作','','记录'),('财务工作','付款办理','非法::四级')]:
        with pytest.raises(ValueError):add_tertiary_category(db,person,parent,secondary,name)
    assert valid_category_value('财务工作::付款办理::资料归档::第四级')
    assert not valid_category_value('财务工作::付款办理::资料归档::第四级::第五级')
    item=DailyReportItemInput(source_type='manual',task_type='财务工作',task_name='',progress_content='整理资料',duration_minutes=5,display_metadata={'report_types':['财务工作::付款办理::资料归档'],'quantity':1,'quantity_unit':'次'})
    validate_categories(db,person,[item])
    item.display_metadata['report_types']=['财务工作::付款办理::未创建']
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
