"""资源开拓 API；联系方式、截图和写入权限均由服务端控制。"""
from datetime import date
from collections import defaultdict
import json
from io import BytesIO
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from business_time import business_now
from database import get_db
from interpretation_models import InterpretationLanguage
from models import AppUser
from routers.auth import get_current_user, require_any_permission
from resource_development_models import DevelopmentAction as Action, DevelopmentOption as Option, DevelopmentRecord as Record, DevelopmentScreenshot as Screenshot, DevelopmentWork as Work
from resource_development_schemas import CustomFieldWrite, GroupActionWrite, LanguageWrite, OptionWrite, RecordWrite, WorkWrite
from resource_development_custom_fields import account_columns
from resource_development_service import active_user, audit, check_revision, duplicates, filtered_records, is_admin, lock_writes, option, owns, previous_workday, refresh_draft, require_owner, save_record, save_work, serialize_record, snapshot, serialize_record_page, work_page, work_result, require_daily_editor, protect_restricted_record
from permission_service import user_has_permission
from resource_development_service import can_delegate, can_delete_record
from routers.resource_arrangements import router as arrangement_router
from routers.resource_channels import router as channel_router
from resource_channel_schemas import ChannelWrite
from resource_channel_service import arrangement_platforms, save_channel, save_description
from resource_development_import_preview import preview_workbook


router = APIRouter(prefix="/resource-development", tags=["resource_development"],
                   dependencies=[Depends(get_current_user)])
write = Depends(require_any_permission("talents:write", "translators:write", "resource_development:delegate"))
router.include_router(arrangement_router)
router.include_router(channel_router)


@router.post("/import-preview", dependencies=[write])
async def import_preview(file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not can_delegate(db, user):
        raise HTTPException(403, "仅资源开拓代录人员可预览批量导入")
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(422, "请选择 .xlsx 文件")
    content = await file.read(10 * 1024 * 1024 + 1)
    return preview_workbook(content, db)


@router.get("/options")
def options(db: Session = Depends(get_db), user=Depends(get_current_user)):
    # 品牌分组仅用于渠道总览，原 platform 账号仍作为每日安排和开拓记录的引用对象。
    return {"options": [snapshot(o) for o in db.query(Option).filter(Option.kind != "channel_group").order_by(Option.kind, Option.category, Option.name)],
            "arrangement_platforms": arrangement_platforms(db),
            "users": [{"id": str(u.id), "name": u.full_name or u.username} for u in db.query(AppUser).filter(AppUser.is_active.is_(True)).order_by(AppUser.full_name)],
            "languages": [{"id": str(l.id), "label": l.label, "language_type": l.language_type} for l in db.query(InterpretationLanguage).filter(InterpretationLanguage.is_active.is_(True)).order_by(InterpretationLanguage.label)],
            "user_id": str(user.id), "is_admin": is_admin(db, user),
            "custom_account_fields": account_columns(db),
            "can_delegate": can_delegate(db, user),
            "can_write": bool(user.is_active),
            "can_configure": can_delegate(db, user) or user_has_permission(db, user.id, "talents:write") or user_has_permission(db, user.id, "translators:write"),
            "default_date": business_now().date().isoformat()}


@router.post("/options", dependencies=[write])
def create_option(payload: OptionWrite, db: Session = Depends(get_db), user=Depends(get_current_user)):
    lock_writes(db)
    if payload.kind == "platform" and not payload.category:
        raise HTTPException(422, "请选择平台分类")
    if payload.kind == "platform":
        result = save_channel(db, user, ChannelWrite(name=payload.name, category=payload.category, description=payload.description))
        db.commit()
        return result
    existing = db.query(Option).filter(Option.kind == payload.kind, func.lower(Option.name) == payload.name.lower()).first()
    if existing:
        return snapshot(existing)
    row = Option(id=uuid4(), kind=payload.kind, name=payload.name, category=payload.category,
                 description=payload.description, revision=1)
    if payload.kind == "platform":
        row.code = "P" + row.id.hex[:12].upper()
    db.add(row)
    audit(db, user, row, "create")
    db.commit()
    return snapshot(row)


@router.put("/options/{option_id}", dependencies=[write])
def update_option(option_id: UUID, payload: OptionWrite, db: Session = Depends(get_db), user=Depends(get_current_user)):
    lock_writes(db)
    row = db.get(Option, option_id)
    if not row:
        raise HTTPException(404, "平台不存在")
    check_revision(row, payload.revision)
    if payload.name != row.name or payload.kind != row.kind or payload.category != row.category:
        raise HTTPException(422, "此入口只修改平台说明")
    if row.kind == "platform":
        result = save_description(db, user, row.id, payload.description, payload.revision)
        db.commit()
        return result
    before = snapshot(row)
    row.description, row.revision = payload.description, row.revision + 1
    audit(db, user, row, "update", before)
    db.commit()
    return snapshot(row)


@router.post("/languages", dependencies=[write])
def create_language(payload: LanguageWrite, db: Session = Depends(get_db), user=Depends(get_current_user)):
    lock_writes(db)
    row = db.query(InterpretationLanguage).filter(func.lower(InterpretationLanguage.label) == payload.label.lower()).first()
    if row and (not row.is_active or row.language_type != payload.language_type):
        raise HTTPException(409, "已有同名语种，请使用字典中现有类型或联系管理员")
    if not row:
        row = InterpretationLanguage(id=uuid4(), label=payload.label, language_type=payload.language_type,
                                     is_custom=True, is_active=True, created_by=user.id)
        db.add(row)
        db.commit()
    return {"id": str(row.id), "label": row.label, "language_type": row.language_type}


@router.post('/custom-fields', dependencies=[write])
def create_custom_field(payload: CustomFieldWrite, db: Session = Depends(get_db), user=Depends(get_current_user)):
    lock_writes(db)
    row = db.query(Option).filter(Option.kind == 'custom_field', func.lower(Option.name) == payload.name.lower()).first()
    if row is None:
        if db.query(Option).filter(Option.kind == 'custom_field').count() >= 100:
            raise HTTPException(422, '最多可定义100个自定义字段')
        row = Option(id=uuid4(), kind='custom_field', name=payload.name, category='', description='', revision=1)
        db.add(row); audit(db, user, row, 'create'); db.commit()
    return {'id': str(row.id), 'name': row.name, 'kind': row.kind}


def filters(start: date | None = None, end: date | None = None, keyword: str | None = Query(None, max_length=255),
            owner_id: UUID | None = None, platform_id: UUID | None = None, account_id: UUID | None = None,
            state: str | None = Query(None, max_length=100), column_filters: str | None = Query(None, max_length=12000)):
    if start is not None and end is not None and start > end:
        raise HTTPException(422, "开始日期不能晚于结束日期")
    try:
        columns = json.loads(column_filters) if column_filters else {}
        allowed = {'platform_name','full_name','language_names','owner_name','account_name','friend_accounts_text','wechat_status','enterprise_status','group_status','group_large_status','communication_status','project_status','latest_follow_up','greeting_no','phone','wechat','xiaohongshu','whatsapp','custom_accounts_text','resource_code','work_date','follow_up','remarks','updated_at'}
        if not isinstance(columns, dict) or any(not isinstance(key, str) or (key not in allowed and not key.startswith(('custom_field:', 'custom_account:'))) for key in columns):
            raise ValueError()
        for value in columns.values():
            values = value if isinstance(value, list) else [value]
            if len(values) > 100 or any(not isinstance(v, str) or len(v) > 255 for v in values):
                raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(422, '列筛选参数无效')
    return dict(start=start, end=end, keyword=keyword, owner_id=owner_id, platform_id=platform_id, account_id=account_id, state=state, column_filters=columns)


@router.get("/days")
def days(params=Depends(filters), skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=50),
         db: Session = Depends(get_db), user=Depends(get_current_user)):
    q = filtered_records(db, user, **params)
    dates = q.with_entities(Record.work_date.label("work_date"))
    # 默认只列有开拓记录的日期，避免最新工时日期没有记录；指定日期后仍可回查仅有工时的日期。
    include_work = not any(params[k] for k in ["keyword", "platform_id", "account_id", "state"]) and not params.get('column_filters')
    works = db.query(Work)
    if params["start"] is not None:
        works = works.filter(Work.work_date >= params["start"])
    if params["end"] is not None:
        works = works.filter(Work.work_date <= params["end"])
    if params["owner_id"]:
        works = works.filter_by(owner_id=params["owner_id"])
    if include_work and (params["start"] is not None or params["end"] is not None):
        dates = dates.union(works.with_entities(Work.work_date.label("work_date")))
    dates = dates.distinct().order_by(None).subquery()
    total = db.query(func.count()).select_from(dates).scalar()
    selected = db.query(dates.c.work_date).order_by(dates.c.work_date.desc()).offset(skip).limit(limit).all()
    days_on_page = [day for day, in selected]
    if not days_on_page:
        return {"items": [], "total": total}
    counts = defaultdict(dict)
    grouped = (q.filter(Record.work_date.in_(days_on_page))
               .with_entities(Record.work_date, Record.owner_id, func.count(Record.id))
               .group_by(Record.work_date, Record.owner_id))
    for day, owner, count in grouped:
        counts[day][owner] = count
    work_rows = {}
    for work in works.filter(Work.work_date.in_(days_on_page)):
        if include_work or work.owner_id in counts[work.work_date]:
            work_rows[work.work_date, work.owner_id] = work
            counts[work.work_date].setdefault(work.owner_id, 0)
    people = work_page(db, user, counts, work_rows, delegate=can_delegate(db, user))
    result = [{"date": day, "count": sum(counts[day].values()), "people": people[day]}
              for day in days_on_page]
    return {"items": result, "total": total}


@router.get("/records")
def records(params=Depends(filters), skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
            db: Session = Depends(get_db), user=Depends(get_current_user)):
    q = filtered_records(db, user, **params)
    delegate, admin = can_delegate(db, user), is_admin(db, user)
    rows = q.order_by(Record.work_date.desc(), Record.updated_at.desc(), Record.id.desc()).offset(skip).limit(limit).all()
    return {"items": serialize_record_page(db, user, rows, delegate=delegate, admin=admin),
            "total": q.count()}


@router.get("/record-duplicates")
def check_record_name_duplicates(full_name: str = Query(..., min_length=1, max_length=255),
                                 skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
                                 db: Session = Depends(get_db), user=Depends(get_current_user)):
    from resource_development_service import record_name_duplicates
    return record_name_duplicates(db, user, full_name, skip, limit)


@router.post("/duplicates")
def check_duplicates(payload: RecordWrite, db: Session = Depends(get_db), user=Depends(get_current_user)):
    require_daily_editor(user)
    row = db.get(Record, payload.id)
    payload = protect_restricted_record(db, user, payload, row)
    # 查重结果只含档案名称、编号和匹配字段，不返回任何联系方式。
    return {"items": duplicates(db, payload.full_name, payload.phone, payload.wechat)}


@router.post("/records")
def write_record(payload: RecordWrite, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = save_record(db, user, payload)
    db.commit()
    return serialize_record(db, user, row, True)


@router.get("/records/{record_id}")
def read_record(record_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = db.get(Record, record_id)
    if not row:
        raise HTTPException(404, "开拓记录不存在")
    return serialize_record(db, user, row, True)


@router.post("/records/{record_id}/group-actions")
def write_group_action(record_id: UUID, payload: GroupActionWrite, db: Session = Depends(get_db), user=Depends(get_current_user)):
    from resource_development_service import GROUP_STATUSES, group_action_date, progress_status
    from resource_development_models import DevelopmentLanguage
    lock_writes(db)
    row = db.get(Record, record_id)
    if not row:
        raise HTTPException(404, "开拓记录不存在")
    require_daily_editor(user)
    if payload.status not in GROUP_STATUSES[payload.channel]:
        raise HTTPException(422, "请选择该群类型支持的状态")
    existing = db.get(Action, payload.id)
    if existing:
        if (existing.record_id, existing.channel, progress_status(existing.status, existing.channel), existing.created_by) != (row.id, payload.channel, payload.status, user.id):
            raise HTTPException(409, "操作标识冲突，请重新打开后再保存")
        return serialize_record(db, user, row, True)
    check_revision(row, payload.revision)
    if payload.status == "已进群" and not row.person_id:
        raise HTTPException(422, {"code": "enrollment_required", "message": "请补齐专业分类并核对重复人才后保存"})
    data = {key: getattr(row, key) for key in RecordWrite.model_fields if hasattr(row, key)}
    data["language_ids"] = [item.language_id for item in db.query(DevelopmentLanguage).filter_by(record_id=row.id)]
    keys = ["id", "channel", "status", "action_date", "operator_id", "account_id"]
    data["actions"] = [{key: getattr(action, key) for key in keys} for action in db.query(Action).filter_by(record_id=row.id).order_by(Action.created_at, Action.id)]
    data["actions"].append(dict(id=payload.id, channel=payload.channel, status=payload.status,
                                action_date=group_action_date(), operator_id=user.id, account_id=row.account_id))
    row = save_record(db, user, RecordWrite(**data))
    db.commit()
    return serialize_record(db, user, row, True)


@router.delete("/records/{record_id}", dependencies=[write])
def delete_record(record_id: UUID, revision: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    lock_writes(db)
    row = db.get(Record, record_id)
    if not row:
        raise HTTPException(404, "开拓记录不存在")
    if not can_delete_record(db, user, row.owner_id):
        raise HTTPException(403, "代录权限不包含删除他人记录")
    check_revision(row, revision)
    owner, day = row.owner_id, row.work_date
    audit(db, user, row, "delete", snapshot(row))
    db.delete(row)
    db.flush()
    refresh_draft(db, owner, day)
    db.commit()
    return {"ok": True}


@router.get("/work")
def read_work(work_date: date, owner_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return work_result(db, user, work_date, owner_id)


@router.put("/work")
def write_work(payload: WorkWrite, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = save_work(db, user, payload)
    db.commit()
    result=work_result(db, user, row.work_date, row.owner_id)
    result['report_draft_synced']=row.report_draft_synced
    if row.report_draft_synced:
        from task_models import DailyReport
        from consultation_work_report import publish_report_update
        report=db.query(DailyReport).filter_by(user_id=row.owner_id,report_date=row.work_date).one()
        try:publish_report_update(db,report)
        except Exception:
            import logging
            logging.getLogger(__name__).exception('资源开拓工作报告草稿已保存，实时通知暂未完成')
    return result


def screenshot_work(db, user, work_id):
    row = db.get(Work, work_id)
    if not row:
        raise HTTPException(404, "请先保存每日工作")
    require_owner(db, user, row.owner_id)
    return row


@router.post("/work/{work_id}/screenshots", dependencies=[write])
def upload_screenshot(work_id: UUID, file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(get_current_user)):
    screenshot_work(db, user, work_id)
    content = file.file.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(422, "截图不能超过5MB")
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(BytesIO(content)) as img:
            content_type = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}.get(img.format)
            if not content_type or img.width * img.height > 25000000:
                raise ValueError("图片格式或尺寸不支持")
            img.verify()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "请上传有效的 PNG、JPEG 或 WebP 截图")
    row = Screenshot(work_id=work_id, name=(file.filename or "截图")[:255], content_type=content_type,
                     content=content, created_by=user.id)
    db.add(row)
    audit(db, user, row, "create")
    db.commit()
    return {"id": str(row.id), "name": row.name}


@router.get("/screenshots/{screenshot_id}")
def read_screenshot(screenshot_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = db.get(Screenshot, screenshot_id)
    if not row:
        raise HTTPException(404, "截图不存在")
    screenshot_work(db, user, row.work_id)
    return Response(row.content, media_type=row.content_type, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.delete("/screenshots/{screenshot_id}", dependencies=[write])
def delete_screenshot(screenshot_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = db.get(Screenshot, screenshot_id)
    if not row:
        raise HTTPException(404, "截图不存在")
    screenshot_work(db, user, row.work_id)
    audit(db, user, row, "delete", snapshot(row))
    db.delete(row)
    db.commit()
    return {"ok": True}

# 群聊统计仅继承模块访问范围，写入权限在服务端单独检查。
from routers.resource_friend_daily import router as friend_daily_router
router.include_router(friend_daily_router)
