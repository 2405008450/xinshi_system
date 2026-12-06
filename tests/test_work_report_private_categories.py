from datetime import date,datetime
from uuid import uuid4
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from test_chat_participant_access import environment
from work_report_custom_categories import save_path,save_preferred,preferred,audit,ReportCustomCategory
from work_report_categories import category_catalog,validate_categories,validate_type_selection
from chat_time import BUSINESS_TIMEZONE

def test_private_four_levels_preferences_and_owner_audit(environment,monkeypatch):
    db,(zhao,person,other)=environment
    zhao.username='williamzhao';person.full_name='演示填报人';db.commit()
    monkeypatch.setattr('work_report_custom_categories.now',lambda:datetime(2026,11,30,0,50,tzinfo=BUSINESS_TIMEZONE))
    data=save_path(db,person,'行政与后勤','个人资料整理','核对内容','归档附件')
    path=data['selected_path']
    assert path=='行政与后勤::个人资料整理::核对内容::归档附件'
    assert len(db.query(ReportCustomCategory).all())==3
    assert '个人资料整理' not in category_catalog(db,other)['work_categories']['行政与后勤']
    save_preferred(db,person,[path,'开发工作']);assert preferred(db,person)==[path,'开发工作']
    assert preferred(db,other)==[]
    with pytest.raises(ValueError):save_preferred(db,other,[path])
    rows=audit(db,zhao,sender_id=person.id,date_from=date(2026,11,30),date_to=date(2026,11,30),keyword='填报人 归档')
    assert rows['total']==1 and rows['items'][0]['level']==4
    assert rows['items'][0]['created_at'].utcoffset().total_seconds()==28800
    assert audit(db,zhao,date_from=date(2026,12,1))['total']==0
    with pytest.raises(HTTPException):audit(db,other)
    for args in [('任意新一级','二级','',''),('开发工作','二级','',''),('行政与后勤','','',''),('行政与后勤','二级','','四级')]:
        with pytest.raises(ValueError):save_path(db,person,*args)

def test_historical_report_values_are_retained_without_widening_new_catalog(environment):
    from task_models import DailyReport,DailyReportItem
    db,(owner,other,_)=environment
    report=DailyReport(id=uuid4(),user_id=owner.id,report_date=date(2026,11,29),status='finalized')
    row=DailyReportItem(id=uuid4(),source_type='manual',task_type='旧自定义一级',task_name='',progress_content='原记录',duration_minutes=5,sort_order=0,display_metadata={'report_types':['旧自定义一级::旧二级'],'quantity':1,'quantity_unit':'次'})
    report.items=[row];db.add(report);db.commit()
    validate_categories(db,owner,[row]);assert row.display_metadata['report_types']==['旧自定义一级::旧二级']
    assert '旧自定义一级' not in category_catalog(db,other)['work_categories']
    with pytest.raises(ValueError):validate_categories(db,other,[row])

def test_presets_apply_ef_and_g_rules(environment):
    db,(owner,_,_)=environment
    catalog=category_catalog(db,owner)['work_categories']
    assert catalog['开发工作']==[]
    assert '收款管理' in catalog['财务工作'] and '收款跟进' not in catalog['财务工作']
    assert '任务安排' in catalog['管理工作'] and '任务交接与安排' not in catalog['管理工作']
    assert '合同签署' in catalog['人事工作::全职人员招聘::入职手续']
    assert '发帖' in catalog['项目支持与质控::社交媒体协助']
    assert '店铺运营与咨询转接' not in catalog['市场推广与运营']
    assert catalog['个人总结与思考'] == ['填写工作报告', '个人思考']
    assert '填写工作报告' not in catalog['管理工作']
    assert '查看工作报告' in catalog['管理工作']
    assert '工作报告填写' not in catalog['项目支持与质控']
    validate_type_selection(['沟通与协作::电话沟通','沟通与协作::口头沟通'])
    with pytest.raises(ValueError):validate_type_selection(['沟通与协作::电话沟通','沟通与协作::问题协调与反馈'])
    with pytest.raises(ValueError):validate_type_selection(['客户与销售::客户拓展与联系人维护::发朋友圈','客户与销售::客户拓展与联系人维护::店铺运营与咨询转接'])


def test_retired_report_categories_stay_out_of_catalog(environment):
    from work_report_categories import WorkReportCategory
    db,(owner,_,_)=environment
    db.add(WorkReportCategory(scope='*',parent='管理工作',name='填写工作报告'))
    db.add(ReportCustomCategory(user_id=owner.id,path_key='项目支持与质控::工作报告填写::旧明细'))
    db.commit()
    catalog=category_catalog(db,owner)['work_categories']
    assert '填写工作报告' not in catalog['管理工作']
    assert '工作报告填写' not in catalog['项目支持与质控']
    assert '项目支持与质控::工作报告填写' not in catalog
    for parent,name in [('管理工作','填写工作报告'),('项目支持与质控','工作报告填写')]:
        with pytest.raises(ValueError,match='个人总结与思考'):save_path(db,owner,parent,name)
    for name in ['填写工作报告','个人思考']:
        assert save_path(db,owner,'个人总结与思考',name)['selected_path']==f'个人总结与思考::{name}'
    for value in ['个人总结与思考::填写工作报告','个人总结与思考::个人思考',
                  '管理工作::填写工作报告','项目支持与质控::工作报告填写']:
        row=SimpleNamespace(source_type='manual',display_metadata={'report_types':[value]})
        validate_categories(db,owner,[row])
        assert row.display_metadata['report_types']==[value]

def test_private_migration_is_repeatable_and_preserves_existing_data():
    from sqlalchemy import create_engine,text,inspect
    from tools.apply_work_report_private_categories_migration import apply_migration
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE app_user (id CHAR(32) PRIMARY KEY)'))
        connection.execute(text('CREATE TABLE history_marker (value TEXT)'))
        connection.execute(text("INSERT INTO history_marker VALUES ('unchanged')"))
        apply_migration(connection);apply_migration(connection)
        assert {'work_report_custom_category','work_report_type_preference'}<=set(inspect(connection).get_table_names())
        assert connection.execute(text('SELECT value FROM history_marker')).scalar()=='unchanged'

def test_recruiting_platforms_follow_resource_categories_at_fifth_level(environment):
    from resource_development_models import DevelopmentOption
    from work_report_categories import valid_category_value
    from task_schemas import DailyReportItemInput
    db,(owner,_,_)=environment
    db.add_all([DevelopmentOption(kind='platform',category=category,name=name) for category,name in [('national','BOSS直聘'),('international','Proz'),('local','温州招聘网')]])
    db.commit()
    catalog=category_catalog(db,owner)['work_categories'];root='资源与渠道::人才资源开拓::招聘平台'
    assert catalog[root+'::全国性平台']==['BOSS直聘']
    assert catalog[root+'::国外平台']==['Proz']
    assert catalog[root+'::地方性平台']==['温州招聘网']
    assert 'Proz' not in catalog['资源与渠道::人才资源开拓']
    value=root+'::国外平台::Proz';assert valid_category_value(value)
    row=DailyReportItemInput(source_type='manual',task_type='资源与渠道',task_name='',progress_content='联系资源',duration_minutes=10,display_metadata={'report_types':[value],'quantity':1,'quantity_unit':'次'})
    validate_categories(db,owner,[row]);save_preferred(db,owner,[value]);assert preferred(db,owner)==[value]
    assert not valid_category_value(value+'::第六级')
    assert not valid_category_value('行政与后勤::二级::三级::四级::五级')
