"""个人二至四级分类、常用类型及赵震锋专用新增记录查询。"""
from datetime import datetime,timedelta
from uuid import uuid4
from sqlalchemy import DateTime,ForeignKey,JSON,String,UniqueConstraint,Uuid,inspect
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column
from fastapi import HTTPException
from models import Base,AppUser
from chat_time import now,api_time,BUSINESS_TIMEZONE

class ReportCustomCategory(Base):
    __tablename__='work_report_custom_category'
    __table_args__=(UniqueConstraint('user_id','path_key',name='uq_report_custom_user_path'),)
    id=mapped_column(Uuid,primary_key=True,default=uuid4)
    user_id=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=False,index=True)
    path_key=mapped_column(String(300),nullable=False)
    created_at=mapped_column(DateTime(timezone=True),nullable=False,default=now,index=True)

class ReportTypePreference(Base):
    __tablename__='work_report_type_preference'
    user_id=mapped_column(Uuid,ForeignKey('app_user.id'),primary_key=True)
    paths=mapped_column(JSON().with_variant(JSONB(),'postgresql'),nullable=False,default=list)

def ready(db):
    return inspect(db.connection()).has_table(ReportCustomCategory.__tablename__)

def audit_allowed(user):
    return bool(user and user.is_active and not user.is_deleted and user.username=='williamzhao')

def save_path(db,user,parent,secondary,tertiary='',quaternary=''):
    from work_report_categories import DEFAULT_CATEGORIES,PRESET_CATEGORIES,valid_category_name,can_add_project_category,category_catalog,retired_report_type
    parts=[parent.strip(),secondary.strip()]
    if tertiary.strip():parts.append(tertiary.strip())
    if quaternary.strip():
        if len(parts)<3:raise ValueError('填写四级前请先填写三级分类')
        parts.append(quaternary.strip())
    if parent not in DEFAULT_CATEGORIES or '::' in parent:raise ValueError('一级只能从系统预设下拉选择')
    if parent=='开发工作':raise ValueError('开发工作暂不设二级，请直接选择开发工作')
    if retired_report_type('::'.join(parts)):raise ValueError('该分类已调整，请选择个人总结与思考下的填写工作报告')
    if not all(valid_category_name(part,20 if index==0 else 80) for index,part in enumerate(parts)):raise ValueError('二级必填，三级和四级可选，名称最多80字')
    if parent=='项目工作' and secondary not in DEFAULT_CATEGORIES['项目工作'] and not can_add_project_category(db,user):raise PermissionError('只有超级管理员可以新增项目工作下的项目类型')
    if not ready(db):raise ValueError('个人分类存储尚未初始化')
    from sqlalchemy.exc import IntegrityError
    for length in range(2,len(parts)+1):
        key='::'.join(parts[:length])
        if parts[length-1] in PRESET_CATEGORIES.get('::'.join(parts[:length-1]),[]):continue
        if db.query(ReportCustomCategory.id).filter_by(user_id=user.id,path_key=key).first():continue
        with db.begin_nested():
            try:db.add(ReportCustomCategory(user_id=user.id,path_key=key,created_at=now()));db.flush()
            except IntegrityError:raise ValueError('相同分类正在保存，请重试')
    db.commit()
    selected_path='::'.join(parts)
    recorded=db.query(ReportCustomCategory).filter_by(user_id=user.id,path_key=selected_path).first()
    return {**category_catalog(db,user),'selected_path':selected_path,'created_at':api_time(recorded.created_at) if recorded else None}

def preferred(db,user):
    if not inspect(db.connection()).has_table(ReportTypePreference.__tablename__):return []
    row=db.get(ReportTypePreference,user.id)
    return row.paths if row else []

def save_preferred(db,user,paths):
    from work_report_categories import category_catalog,valid_category_value
    catalog=category_catalog(db,user)['work_categories']
    def available(path):
        if not valid_category_value(path):return False
        if '::' not in path:return path in catalog or path in catalog.get('项目工作',[])
        parent,name=path.rsplit('::',1);return name in catalog.get(parent,[])
    values=list(dict.fromkeys(paths))
    if len(values)>500 or not all(available(path) for path in values):raise ValueError('常用类型包含失效或无权使用的分类，请刷新后重新选择')
    if not inspect(db.connection()).has_table(ReportTypePreference.__tablename__):raise ValueError('常用类型存储尚未初始化')
    row=db.get(ReportTypePreference,user.id)
    if row:row.paths=values
    else:db.add(ReportTypePreference(user_id=user.id,paths=values))
    db.commit();return {'paths':values}

def audit(db,user,sender_id=None,date_from=None,date_to=None,keyword='',page=1,page_size=20):
    if not audit_allowed(user):raise HTTPException(403,'仅赵震锋可查询所有人的自定义分类新增记录')
    if date_from and date_to and date_from>date_to:raise HTTPException(422,'开始日期不能晚于结束日期')
    if not ready(db):raise HTTPException(503,'个人分类存储尚未初始化')
    from search_matching import keyword_any
    query=db.query(ReportCustomCategory,AppUser).join(AppUser,AppUser.id==ReportCustomCategory.user_id)
    if sender_id:query=query.filter(AppUser.id==sender_id)
    if date_from:query=query.filter(ReportCustomCategory.created_at>=datetime.combine(date_from,datetime.min.time(),BUSINESS_TIMEZONE))
    if date_to:query=query.filter(ReportCustomCategory.created_at<datetime.combine(date_to+timedelta(days=1),datetime.min.time(),BUSINESS_TIMEZONE))
    query=query.filter(keyword_any([AppUser.username,AppUser.full_name,ReportCustomCategory.path_key],keyword))
    total_new=query.count()
    from work_report_categories import WorkReportCategory,ROOT_CATEGORY_PARENT,LAYOUT_PRESET_PARENT
    from search_matching import matches_keywords
    people={str(p.id):p for p in db.query(AppUser).all()}
    legacy=[]
    if not date_from and not date_to and inspect(db.connection()).has_table(WorkReportCategory.__tablename__):
        for item in db.query(WorkReportCategory).order_by(WorkReportCategory.scope,WorkReportCategory.parent,WorkReportCategory.name):
            person=people.get(item.scope)
            if not person or item.parent==LAYOUT_PRESET_PARENT or sender_id and person.id!=sender_id:continue
            path=item.name if item.parent==ROOT_CATEGORY_PARENT else item.parent+' / '+item.name
            if not matches_keywords(f'{person.username} {person.full_name or ""} {path}',keyword):continue
            legacy.append({'id':item.id,'user_id':person.id,'name':person.full_name or person.username,'path':path,'level':1 if item.parent==ROOT_CATEGORY_PARENT else 2,'created_at':None})
    from department_service import alias_map
    from heapq import merge
    from itertools import islice
    from work_report_ordering import person_order
    aliases=alias_map(db)
    def department(person):
        raw=(person.department or '').strip()
        return aliases.get(raw,raw) or '未分配部门'
    def order(item):
        person=people[str(item['user_id'])]
        return (department(person),person.full_name or person.username,person.username,str(person.id),
                item['created_at'] is None,-item['created_at'].timestamp() if item['created_at'] else 0,str(item['id']))
    for item in legacy:item['department_name']=department(people[str(item['user_id'])])
    rows=query.order_by(*person_order(db),ReportCustomCategory.created_at.desc(),ReportCustomCategory.id)
    new_items=({'id':r.id,'user_id':p.id,'name':p.full_name or p.username,'department_name':department(p),'path':r.path_key.replace('::',' / '),'level':len(r.path_key.split('::')),'created_at':api_time(r.created_at)} for r,p in rows)
    offset=(page-1)*page_size
    items=list(islice(merge(new_items,sorted(legacy,key=order),key=order),offset,offset+page_size))
    creators={row.user_id for row in db.query(ReportCustomCategory.user_id).distinct()}|{item['user_id'] for item in legacy}
    return {'total':total_new+len(legacy),'items':items,'people':[{'id':p.id,'name':p.full_name or p.username} for p in people.values() if p.id in creators],
            'basis':'新分类按UTC+8记录创建人和日期。旧个人分类保留原样，创建时间未知时显示未记录；筛选日期时不包含时间未知的历史记录。原共享三级未保存创建人，不伪造归属。历史报告不改写。'}
