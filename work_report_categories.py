"""工作报告预设分类、个人二至四级分类与历史路径兼容。"""
from uuid import uuid4

from sqlalchemy import String, UniqueConstraint, Uuid, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from models import Base
from permission_registry import ALL_PERMISSION
from permission_service import get_user_permission_codes

import json
from pathlib import Path
from work_report_custom_categories import ReportCustomCategory,ReportTypePreference
PRESET_CATEGORIES=json.loads((Path(__file__).parent/'frontend/src/data/workReportPresets.json').read_text(encoding='utf-8'))
PLATFORM_CATEGORIES=json.loads((Path(__file__).parent/'frontend/src/data/resourcePlatformCategories.json').read_text(encoding='utf-8'))
DEFAULT_CATEGORIES={key:value for key,value in PRESET_CATEGORIES.items() if '::' not in key}
RETIRED_REPORT_TYPES = {'管理工作::填写工作报告', '项目支持与质控::工作报告填写'}


def retired_report_type(value):
    return any(value == path or value.startswith(path + '::') for path in RETIRED_REPORT_TYPES)


LEGACY_PRESET_CATEGORIES = {
    '非项目工作': ['接待客户', '研究工作', '开发工作', '技术支持', '行政工作', '人事工作', '词汇整理'],
    '财务工作': ['客户对账', '资源对账', '供应商对账', '其他对账'],
    '外勤工作': ['拜访客户', '口译现场', '投标', '陪标', '行政类', '银行类', '供应商走访', '项目现场服务', '招聘外勤', '展会与会议', '文件与物资交接'],
    '管理工作': ['查看工作报告', '分析数据', '开发工作', '填写工作报告'],
    '项目支持与质控': ['工作报告填写'],
    '会议': ['项目会议', '管理会议', '部门会议', '客户会议', '开发会议', '其他会议'],
    '培训工作': ['培训会议', 'AI知识培训', '客户部培训', '标注项目培训', '笔译项目培训', '口译项目培训', '招聘项目培训', '资源开拓培训', 'HR工作培训', '排版培训', '专检培训'],
}

LAYOUT_TASK_PRESETS = ['专检', '排版', '稽查']
ROOT_CATEGORY_PARENT = '__work_groups__'
LAYOUT_PRESET_PARENT = '__layout_tasks__'
PREFERRED_TYPE_PARENT = '__favorite_types__'


def catalog_type_values(groups):
    values = set()
    for parent, names in groups.items():
        for name in names:
            if parent == '项目工作' and name in DEFAULT_CATEGORIES['项目工作']:
                values.add(name)
            else:
                values.add(f'{parent}::{name}')
    return values


def normalize_report_type_value(groups, value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or text.endswith('::__custom__') or text == '其他项目':
        return None
    allowed = catalog_type_values(groups)
    return text if text in allowed else None


def valid_category_name(value, limit=80):
    return isinstance(value,str) and bool(value.strip()) and len(value)<=limit and not value.startswith('__') and '::' not in value and not any(token in value.lower() for token in ['screenshot://','data:image/','<img'])


def valid_category_value(value):
    if not isinstance(value,str):return False
    if value in DEFAULT_CATEGORIES or value in DEFAULT_CATEGORIES['项目工作']:return True
    parts=value.split('::')
    allowed_depth=1<=len(parts)<=4 or len(parts)==5 and parts[:3]==['资源与渠道','人才资源开拓','招聘平台']
    return allowed_depth and valid_category_name(parts[0],20) and all(valid_category_name(part,100) for part in parts[1:])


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
    from work_report_custom_categories import save_path
    return save_path(db,user,parent,secondary,name)


def can_add_project_category(db, user):
    return ALL_PERMISSION in get_user_permission_codes(db, user.id)


def category_catalog(db, user):
    groups={parent:list(names) for parent,names in PRESET_CATEGORIES.items()}
    inspector=inspect(db.connection())
    presets=list(LAYOUT_TASK_PRESETS)
    custom_layout_presets=[]
    legacy_ready=inspector.has_table(WorkReportCategory.__tablename__)
    legacy_preferences=[]
    if legacy_ready:
        rows = (
            db.query(WorkReportCategory)
            .filter(WorkReportCategory.scope.in_(('*',str(user.id))))
            .order_by(WorkReportCategory.name, WorkReportCategory.id)
            .all()
        )
        for row in rows:
            if row.scope == str(user.id) and row.parent == ROOT_CATEGORY_PARENT:
                groups.setdefault(row.name, [])
        for row in rows:
            if row.scope == str(user.id) and row.parent == PREFERRED_TYPE_PARENT:
                legacy_preferences.append(row.name)
            if row.parent==LAYOUT_PRESET_PARENT and row.name not in presets:presets.append(row.name)
            if row.parent==LAYOUT_PRESET_PARENT and row.scope==str(user.id):custom_layout_presets.append(row.name)
            if row.parent in groups and row.parent!='开发工作' and not (row.parent=='管理工作' and row.name=='开发工作') and row.name not in groups[row.parent]:groups[row.parent].append(row.name)
    custom_ready=inspector.has_table(ReportCustomCategory.__tablename__)
    if custom_ready:
        for row in db.query(ReportCustomCategory).filter_by(user_id=user.id).order_by(ReportCustomCategory.path_key).all():
            parts=row.path_key.split('::')
            if parts[0] not in DEFAULT_CATEGORIES or parts[0]=='开发工作':continue
            for length in range(2,len(parts)+1):
                parent,name='::'.join(parts[:length-1]),parts[length-1]
                if name not in groups.setdefault(parent,[]):groups[parent].append(name)
    # 平台按资源开拓的分类进入第五级；只读取平台目录，不改写历史类型路径。
    from resource_development_models import DevelopmentOption
    if inspector.has_table(DevelopmentOption.__tablename__):
        labels={item['value']:item['label'] for item in PLATFORM_CATEGORIES}
        platform_root='资源与渠道::人才资源开拓::招聘平台'
        for row in db.query(DevelopmentOption).filter_by(kind='platform').order_by(DevelopmentOption.name).all():
            label=row.name.strip()
            if not valid_category_name(label,100):continue
            category=labels.get(row.category,'未分类平台')
            if category not in groups[platform_root]:groups[platform_root].append(category)
            bucket=groups.setdefault(platform_root+'::'+category,[])
            if label not in bucket:bucket.append(label)
    # 历史个人/公共分类不能重新带回已撤下的选项；已保存报告仍按原路径兼容。
    groups = {parent: [name for name in names if not retired_report_type(f'{parent}::{name}')]
              for parent, names in groups.items() if not retired_report_type(parent)}
    from work_report_custom_categories import audit_allowed
    preferences = None
    if inspector.has_table(ReportTypePreference.__tablename__):
        preferences = db.get(ReportTypePreference, user.id)
    allowed = catalog_type_values(groups)
    legacy_preferences = [value for value in legacy_preferences if value in allowed]
    common_types = preferences.paths if preferences is not None else legacy_preferences
    return {'work_categories':groups,'preset_category_roots':list(DEFAULT_CATEGORIES),'common_types':common_types,'preferred_report_types':legacy_preferences,'can_audit_categories':audit_allowed(user),'layout_task_presets':presets,'layout_custom_task_presets':custom_layout_presets,'can_add_project_category':can_add_project_category(db,user),'category_storage_ready':custom_ready,'tertiary_category_storage_ready':custom_ready}


def add_category(db,user,parent,name):
    from work_report_custom_categories import save_path
    return save_path(db,user,parent,name)


def add_category_group(db,user,name,content):
    raise ValueError('一级不能自定义，请从预设一级下拉选择，再新增二至四级分类')


def require_layout_task_access(db,user):
    from organization_service import department_condition
    from models import AppUser
    if not db.query(AppUser.id).filter(AppUser.id==user.id,department_condition(db,['排版部'])).first():raise PermissionError('仅排版部人员可以管理排版固定任务')


def add_layout_task_preset(db,user,name):
    require_layout_task_access(db,user)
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


def change_layout_task_preset(db,user,old_name,name=None):
    """只修改个人选项库，不替换任何工作报告的已填写内容。name=None表示删除。"""
    require_layout_task_access(db,user)
    if not inspect(db.connection()).has_table(WorkReportCategory.__tablename__):raise ValueError('固定任务存储尚未初始化')
    row=db.query(WorkReportCategory).filter_by(scope=str(user.id),parent=LAYOUT_PRESET_PARENT,name=old_name).with_for_update().first()
    if not row:raise PermissionError('仅可修改或删除本人新增的固定任务选项')
    if name is None:
        db.delete(row)
    else:
        name=name.strip()
        if not valid_category_name(name):raise ValueError('请填写有效的固定任务（最多80字）')
        if name==row.name:return category_catalog(db,user)
        if name in category_catalog(db,user)['layout_task_presets']:raise ValueError('该固定选项已存在，请使用其他名称')
        row.name=name
    try:db.commit()
    except IntegrityError:
        db.rollback()
        raise ValueError('选项已发生变化，请刷新后重试') from None
    return category_catalog(db,user)


def save_preferred_types(db, user, types):
    catalog = category_catalog(db, user)
    if not inspect(db.connection()).has_table(WorkReportCategory.__tablename__):
        raise ValueError('工作分类存储尚未初始化')
    groups = catalog['work_categories']
    cleaned = []
    for raw in types or []:
        value = normalize_report_type_value(groups, raw)
        if value and len(value) <= 80 and value not in cleaned:
            cleaned.append(value)
    scope = str(user.id)
    db.query(WorkReportCategory).filter_by(scope=scope, parent=PREFERRED_TYPE_PARENT).delete(synchronize_session=False)
    for value in cleaned:
        db.add(WorkReportCategory(scope=scope, parent=PREFERRED_TYPE_PARENT, name=value))
    db.commit()
    return category_catalog(db, user)


def frequent_report_types(groups, metadata_rows, limit=15):
    counts = {}
    recency = {}
    for index, metadata in enumerate(metadata_rows):
        if not isinstance(metadata, dict):
            continue
        for raw in metadata.get('report_types') or []:
            value = normalize_report_type_value(groups, raw)
            if not value:
                continue
            counts[value] = counts.get(value, 0) + 1
            if value not in recency:
                recency[value] = index
    ordered = sorted(counts.keys(), key=lambda value: (-counts[value], recency[value]))
    return ordered[:limit]


def _historical_report_types(db, user):
    from task_models import DailyReport, DailyReportItem
    used = set()
    for metadata, in db.query(DailyReportItem.display_metadata).join(DailyReport).filter(DailyReport.user_id == user.id).all():
        for value in (metadata or {}).get('report_types') or []:
            if isinstance(value, str):
                used.add(value)
    inspector = inspect(db.connection())
    if inspector.has_table('editor_draft') and inspector.has_table(WorkReportCategory.__tablename__):
        legacy_paths = {
            f'{parent}::{name}'
            for parent, name in db.query(WorkReportCategory.parent, WorkReportCategory.name)
            if parent not in (ROOT_CATEGORY_PARENT, LAYOUT_PRESET_PARENT, PREFERRED_TYPE_PARENT)
        }
        from editor_drafts import EditorDraft
        for payload, in db.query(EditorDraft.payload).filter_by(user_id=user.id, namespace='work-report').all():
            if not isinstance(payload, dict):
                continue
            for item in payload.get('items') or []:
                if not isinstance(item, dict):
                    continue
                for value in (item.get('display_metadata') or {}).get('report_types') or []:
                    if isinstance(value, str) and value in legacy_paths:
                        used.add(value)
    from work_report_unfinished import DailyReportUnfinished, ready
    if ready(db):
        results = db.query(DailyReportUnfinished.tasks).join(
            DailyReport, DailyReport.id == DailyReportUnfinished.report_id
        ).filter(DailyReport.user_id == user.id)
        for tasks, in results:
            used.update(
                value for task in tasks
                for value in (task.get('display_metadata') or {}).get('report_types', [])
            )
    return used


def validate_type_selection(values):
    paths=[value.split('::') for value in values]
    channels=['邮件查看/回复','钉钉/企微/微信沟通','系统群聊沟通','电话沟通','口头沟通']
    comm=[path for path in paths if path[0]=='沟通与协作']
    if len({p[1] if len(p)>1 else '' for p in comm})>1 and any(len(p)<2 or p[1] not in channels for p in comm):raise ValueError('沟通与协作仅五种通用沟通二级可多选，其他沟通任务请另行填写')
    client=[p for p in paths if len(p)>2 and p[:2]==['客户与销售','客户拓展与联系人维护']]
    if any(p[2]=='店铺运营与咨询转接' for p in client) and any(p[2]!='店铺运营与咨询转接' for p in client):raise ValueError('店铺运营与咨询转接须单独选择')


def validate_categories(db, user, items):
    catalog = category_catalog(db, user)['work_categories']
    historical=None
    def was_used(value):
        nonlocal historical
        if historical is None:
            historical = _historical_report_types(db, user)
        return value in historical
    for item in items or []:
        if item.source_type == 'system_event':
            continue
        types = (item.display_metadata or {}).get('report_types', [])
        validate_type_selection(types)
        # 旧会话自动带入的草稿只保存了这个一级类型，没有来源标记。原样兼容，
        # 不将其加回新分类目录，也不放宽其他一级、子分类或自定义项目的校验。
        legacy_chat_row = (item.source_type == 'manual' and types == ['非项目工作']
                           and getattr(item, 'task_type', None) == '非项目工作')
        for value in types:
            if legacy_chat_row:
                continue
            if '::' not in value and value not in catalog and value not in catalog['项目工作'] and not was_used(value):raise ValueError('工作分类不存在，请重新选择')
            if '::' in value:
                parts=value.split('::')
                parent, name = '::'.join(parts[:-1]),parts[-1]
                if name not in catalog.get(parent, []) and name not in LEGACY_PRESET_CATEGORIES.get(parent, []) and not was_used(value):
                    raise ValueError('工作分类不存在或无权使用，请重新选择')
        custom = (item.display_metadata or {}).get('custom_project_type')
        if custom and not can_add_project_category(db, user):
            # 历史自定义项目可原样保留，普通用户不能借旧字段新增分类。
            from task_models import DailyReport, DailyReportItem
            metadata_rows = db.query(DailyReportItem.display_metadata).join(DailyReport).filter(DailyReport.user_id == user.id).all()
            if not any((metadata or {}).get('custom_project_type') == custom for metadata, in metadata_rows):
                raise PermissionError('只有超级管理员可以新增项目工作分类')
