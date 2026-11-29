"""工作报告分类：分类及二级内容共享可选，排版固定任务仍按用户隔离。"""
from uuid import uuid4

from sqlalchemy import String, UniqueConstraint, Uuid, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from models import Base
from permission_registry import ALL_PERMISSION
from permission_service import get_user_permission_codes

DEFAULT_CATEGORIES = {
    '项目工作': ['笔译项目', '口译项目', '招聘项目', '标注项目', '配音项目', '字幕项目', '公证项目', '认证项目', '新咨询对接', '开发任务', '其他项目'],
    '非项目工作': ['接待客户', '研究工作', '技术支持', '行政工作', '人事工作', '词汇整理'],
    '财务工作': ['客户对账', '资源对账', '供应商对账', '其他对账'],
    '外勤工作': ['拜访客户', '口译现场', '投标', '陪标', '行政类', '银行类', '供应商走访', '项目现场服务', '招聘外勤', '展会与会议', '文件与物资交接'],
    '管理工作': ['查看工作报告', '填写工作报告', '分析数据'],
    '开发工作': [],
    '会议': ['项目会议', '管理会议', '部门会议', '客户会议', '开发会议', '其他会议'],
    '培训工作': ['培训会议', 'AI知识培训', '客户部培训', '标注项目培训', '笔译项目培训', '口译项目培训', '招聘项目培训', '资源开拓培训', 'HR工作培训', '排版培训', '专检培训'],
}


LAYOUT_TASK_PRESETS = ['专检', '排版', '稽查']
ROOT_CATEGORY_PARENT = '__work_groups__'
LAYOUT_PRESET_PARENT = '__layout_tasks__'


def valid_category_name(value, limit=80):
    return isinstance(value,str) and bool(value.strip()) and len(value)<=limit and not value.startswith('__') and '::' not in value and not any(token in value.lower() for token in ['screenshot://','data:image/','<img'])


def valid_category_value(value):
    if not isinstance(value,str):return False
    if value in DEFAULT_CATEGORIES or value in DEFAULT_CATEGORIES['项目工作']:return True
    parts=value.split('::')
    return 1<=len(parts)<=3 and valid_category_name(parts[0],20) and all(valid_category_name(part) for part in parts[1:])


def project_category(value):
    return str(value).removeprefix('项目工作::').split('::')[0]



class WorkReportCategory(Base):
    __tablename__ = 'work_report_category'
    __table_args__ = (UniqueConstraint('scope', 'parent', 'name', name='uq_work_report_category'),)
    id: Mapped[object] = mapped_column(Uuid, primary_key=True, default=uuid4)
    scope: Mapped[str] = mapped_column(String(36), nullable=False)
    parent: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)


class WorkReportTertiaryCategory(Base):
    __tablename__='work_report_tertiary_category'
    __table_args__=(UniqueConstraint('parent','secondary','name',name='uq_work_report_tertiary_path'),)
    id=mapped_column(Uuid,primary_key=True,default=uuid4)
    parent=mapped_column(String(20),nullable=False)
    secondary=mapped_column(String(80),nullable=False)
    name=mapped_column(String(80),nullable=False)


def add_tertiary_category(db,user,parent,secondary,name):
    parent,secondary,name=parent.strip(),secondary.strip(),name.strip()
    catalog=category_catalog(db,user)
    if not valid_category_name(parent,20) or not valid_category_name(secondary) or not valid_category_name(name):raise ValueError('请填写有效的一级、二级及三级分类名称')
    if parent not in catalog['work_categories'] or secondary not in catalog['work_categories'][parent]:raise ValueError('请先选择已有的一级及二级分类')
    if not catalog['tertiary_category_storage_ready']:raise ValueError('三级分类存储尚未初始化')
    if name in catalog['work_categories'].get(f'{parent}::{secondary}',[]):return catalog
    db.add(WorkReportTertiaryCategory(parent=parent,secondary=secondary,name=name))
    try:db.commit()
    except IntegrityError:
        db.rollback()
        if name not in category_catalog(db,user)['work_categories'].get(f'{parent}::{secondary}',[]):raise
    return category_catalog(db,user)


def can_add_project_category(db, user):
    return ALL_PERMISSION in get_user_permission_codes(db, user.id)


def category_catalog(db, user):
    groups = {parent: list(names) for parent, names in DEFAULT_CATEGORIES.items()}
    presets=list(LAYOUT_TASK_PRESETS)
    ready = inspect(db.connection()).has_table(WorkReportCategory.__tablename__)
    if ready:
        rows = db.query(WorkReportCategory).order_by(WorkReportCategory.name, WorkReportCategory.id).all()
        for row in rows:
            if row.parent==ROOT_CATEGORY_PARENT:groups.setdefault(row.name,[])
        for row in rows:
            if row.parent in ('管理工作','非项目工作') and row.name=='开发工作':continue
            if row.parent in groups and row.name not in groups[row.parent]:
                groups[row.parent].append(row.name)
            if row.parent==LAYOUT_PRESET_PARENT and row.scope in ('*',str(user.id)) and row.name not in presets:presets.append(row.name)
    tertiary_ready=inspect(db.connection()).has_table(WorkReportTertiaryCategory.__tablename__)
    if tertiary_ready:
        for row in db.query(WorkReportTertiaryCategory).order_by(WorkReportTertiaryCategory.name).all():
            if row.parent in groups and row.secondary in groups[row.parent]:groups.setdefault(f'{row.parent}::{row.secondary}',[]).append(row.name)
    return {'tertiary_category_storage_ready':tertiary_ready,'work_categories': groups, 'layout_task_presets':presets, 'can_add_project_category': can_add_project_category(db, user), 'category_storage_ready': ready}


def add_category(db, user, parent, name):
    name = name.strip()
    catalog = category_catalog(db, user)
    if parent in ('管理工作','非项目工作') and name=='开发工作':raise ValueError('开发工作已调整为一级分类，请直接选择开发工作')
    if '::' in parent or parent not in catalog['work_categories'] or not valid_category_name(name):
        raise ValueError('请填写有效的二级分类名称（最多80字）')
    if parent == '项目工作' and not can_add_project_category(db, user):
        raise PermissionError('只有超级管理员可以新增项目工作分类')
    if name in catalog['work_categories'][parent]:
        return catalog
    if not catalog['category_storage_ready']:
        raise ValueError('工作分类存储尚未初始化，请联系管理员执行分类迁移')
    db.add(WorkReportCategory(scope='*' if parent == '项目工作' else str(user.id), parent=parent, name=name))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if name not in category_catalog(db, user)['work_categories'][parent]:
            raise
    return category_catalog(db, user)


def add_category_group(db,user,name,content):
    name,content=name.strip(),content.strip()
    if not valid_category_name(name,20) or content and not valid_category_name(content):raise ValueError('请填写一级分类名称（最多20字），二级分类名称可留空（最多80字）')
    catalog=category_catalog(db,user)
    if name in DEFAULT_CATEGORIES:raise ValueError('该分类已存在，请在原分类下添加内容')
    if not catalog['category_storage_ready']:raise ValueError('工作分类存储尚未初始化')
    existing=db.query(WorkReportCategory).filter_by(scope=str(user.id)).all()
    keys={(row.parent,row.name) for row in existing}
    for parent,value in [(ROOT_CATEGORY_PARENT,name)]+([(name,content)] if content else []):
        if (parent,value) not in keys:db.add(WorkReportCategory(scope=str(user.id),parent=parent,name=value))
    try:db.commit()
    except IntegrityError:
        db.rollback()
        current=category_catalog(db,user)['work_categories']
        if name not in current or content and content not in current[name]:raise
    return category_catalog(db,user)


def add_layout_task_preset(db,user,name):
    from organization_service import department_condition
    from models import AppUser
    if not db.query(AppUser.id).filter(AppUser.id==user.id,department_condition(db,['排版部'])).first():raise PermissionError('仅排版部人员可以添加排版固定任务')
    name=name.strip()
    if not valid_category_name(name):raise ValueError('请填写有效的固定任务（最多80字）')
    catalog=category_catalog(db,user)
    if name in catalog['layout_task_presets']:return catalog
    if not catalog['category_storage_ready']:raise ValueError('固定任务存储尚未初始化')
    db.add(WorkReportCategory(scope=str(user.id),parent=LAYOUT_PRESET_PARENT,name=name))
    try:db.commit()
    except IntegrityError:
        db.rollback()
        if name not in category_catalog(db,user)['layout_task_presets']:raise
    return category_catalog(db,user)


def validate_categories(db, user, items):
    catalog = category_catalog(db, user)['work_categories']
    for item in items or []:
        if item.source_type == 'system_event':
            continue
        for value in (item.display_metadata or {}).get('report_types', []):
            if value in ('管理工作::开发工作','非项目工作::开发工作'):continue
            if '::' not in value and value not in catalog and value not in catalog['项目工作']:raise ValueError('工作分类不存在，请重新选择')
            if '::' in value:
                parts=value.split('::')
                parent, name = '::'.join(parts[:-1]),parts[-1]
                if name not in catalog.get(parent, []):
                    raise ValueError('工作分类不存在或无权使用，请重新选择')
        custom = (item.display_metadata or {}).get('custom_project_type')
        if custom and not can_add_project_category(db, user):
            # 历史自定义项目可原样保留，普通用户不能借旧字段新增分类。
            from task_models import DailyReport, DailyReportItem
            metadata_rows = db.query(DailyReportItem.display_metadata).join(DailyReport).filter(DailyReport.user_id == user.id).all()
            if not any((metadata or {}).get('custom_project_type') == custom for metadata, in metadata_rows):
                raise PermissionError('只有超级管理员可以新增项目工作分类')
