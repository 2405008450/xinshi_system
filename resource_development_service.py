"""开拓记录保存、权限、查重、统计及日报来源。事务由 API 统一提交。"""
import re
from collections import defaultdict
from dataclasses import dataclass

from search_matching import keyword_ilike, keyword_or
from datetime import date, datetime, timedelta, timezone
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, text, cast, String, case, inspect
from sqlalchemy.orm import Session

from interpretation_models import InterpretationLanguage
from models import AppUser
from resource_models import ResourcePerson
from resource_schemas import ResourcePersonCreate
from resource_service import create_talent, normalize_phone
from resource_development_models import (
    DevelopmentAction as Action, DevelopmentAudit as Audit,
    DevelopmentCounter as Counter, DevelopmentLanguage as Language,
    DevelopmentOption as Option, DevelopmentRecord as Record,
    DevelopmentScreenshot as Screenshot, DevelopmentWork as Work,
    DevelopmentFollowUp as FollowUp,
    DevelopmentResourceContact as ResourceContact,
)
from talent_privacy import can_view_talent_contacts
from resource_development_contacts import contact_data, save_contacts, format_contact
from resource_development_custom_fields import (serialize_custom_fields, save_custom_fields, account_value_match,
                                                custom_rows, format_custom_fields, values_ready)
from permission_service import user_has_permission
from talent_wechat_accounts import lock_account_writes, merge_development_accounts, sync_development_channels
from business_time import business_now, business_iso


def previous_workday(today: date) -> date:
    result = today - timedelta(days=1)
    while result.weekday() > 4:
        result -= timedelta(days=1)
    return result


def lock_writes(db):
    # 开拓事务串行分配编号、核重与入库，锁在事务结束自动释放。
    lock_account_writes(db)


def is_admin(db, user):
    return can_view_talent_contacts(db, user)


def owns(db, user, owner_id):
    return user.id == owner_id or can_delegate(db, user)


def can_delegate(db, user):
    return is_admin(db, user) or user_has_permission(db, user.id, "resource_development:delegate")


def can_delete_record(db, user, owner_id):
    # 代录仅扩展录入、修改和必要的联系方式访问，不扩展他人记录的删除权限。
    return user.id == owner_id or is_admin(db, user)


def require_owner(db, user, owner_id):
    if not owns(db, user, owner_id):
        raise HTTPException(403, "只能维护本人名下的开拓记录，代录需要资源开拓代录权限")


def require_daily_editor(user):
    """日常维护面向所有在用登录账号，不授予代录或敏感信息访问权。"""
    if not user or not user.is_active:
        raise HTTPException(403, "请使用在用账号登录")


def protect_restricted_record(db, user, payload, row):
    """跨人员维护只接受公开字段与新增跟进，原有受限数据由服务端保留。"""
    if not row or owns(db, user, row.owner_id):
        return payload
    if payload.owner_id != row.owner_id:
        raise HTTPException(403, "无敏感信息查看权限时不能转移记录归属，请联系原开拓人员或代录人员")
    contacts = contact_data(db, row.id)
    updates = {key: getattr(row, key) for key in
               ("phone", "wechat", "xiaohongshu", "remarks", "duplicate_note", "follow_up")}
    updates.update(whatsapp=contacts["whatsapp"], custom_accounts=[], custom_fields={})
    # 已保存操作可能包含自定义敏感原文，禁止借编辑或提交脱敏文本改写历史。
    existing = {item.id: item for item in db.query(Action).filter_by(record_id=row.id)}
    from resource_development_schemas import ActionWrite
    updates["actions"] = [ActionWrite(**{key: getattr(item, key) for key in ActionWrite.model_fields})
                          for item in existing.values()]
    for entry in payload.actions:
        if entry.id not in existing:
            if entry.status not in STANDARD_PROGRESS_STATUSES:
                raise HTTPException(422, "跨人员维护请选择标准进度状态")
            updates["actions"].append(entry)
    updates["follow_ups"] = []
    for entry in payload.follow_ups:
        saved = db.get(FollowUp, entry.id)
        if saved and saved.record_id != row.id:
            raise HTTPException(409, "跟进标识冲突，请重新加载")
        if saved is None:
            updates["follow_ups"].append(entry)
    # 不调用账号与自定义内容保存器，避免全量表单清空不可见的原值。
    return payload.model_copy(update=updates)


def active_user(db, user_id):
    user = db.get(AppUser, user_id)
    if not user or not user.is_active:
        raise HTTPException(422, "请选择在用的公司人员")
    return user


def user_name(db, user_id):
    user = db.get(AppUser, user_id)
    return (user.full_name or user.username) if user else "-"


def option(db, option_id, kind):
    row = db.get(Option, option_id) if option_id else None
    if not row or row.kind != kind:
        raise HTTPException(422, "平台或交换账号无效")
    return row


def snapshot(row):
    from fastapi.encoders import jsonable_encoder
    values = {c.name: getattr(row, c.name) for c in row.__table__.columns if c.name != "content"}
    # 开拓既有无时区字段沿用 UTC+8 本地存储语义，仅补接口偏移。
    values = {key: business_iso(value) if isinstance(value, datetime) else value for key, value in values.items()}
    return jsonable_encoder(values)


def audit(db, user, row, action, before=None):
    db.flush()
    db.add(Audit(entity_id=row.id, entity_type=row.__tablename__.removeprefix("resource_development_"),
                 actor_id=user.id, action=action, before=before or {}, after=snapshot(row)))


def check_revision(row, revision):
    if row.revision != revision:
        raise HTTPException(409, "记录已被修改，请重新打开后再保存")


def allocate_greeting(db, platform, work_date):
    lock_writes(db)
    counter = db.get(Counter, (platform.id, work_date))
    if not counter:
        counter = Counter(platform_id=platform.id, work_date=work_date, value=0)
        db.add(counter)
    counter.value += 1
    db.flush()
    from business_numbering import allocate
    number=allocate(db,f'greeting:{platform.id}',f'{platform.code}-{work_date:%y%m%d}-',counter.value)
    counter.value=max(counter.value,int(number.rsplit('-',1)[1]))
    return number


def record_name_duplicates(db, user, name, skip=0, limit=20):
    """仅查开拓记录；联系方式遵循现有记录所有权，不读取人才总库。"""
    name = name.strip().lower()
    if not name:
        return {"items": [], "total": 0}
    query = db.query(Record).filter(func.lower(func.trim(Record.full_name)) == name)
    total = query.count()
    items = []
    rows = query.order_by(Record.work_date.desc(), Record.updated_at.desc(), Record.id.desc()).offset(skip).limit(limit).all()
    if not rows:
        return {"items": [], "total": total}
    names = _page_names(db, {row.owner_id for row in rows})
    options = _page_options(db, rows)
    delegate = any(row.owner_id != user.id for row in rows) and can_delegate(db, user)
    for row in rows:
        allowed = user.id == row.owner_id or delegate
        items.append({
            "id": str(row.id), "full_name": row.full_name, "greeting_no": row.greeting_no,
            "work_date": row.work_date, "owner_name": names.get(row.owner_id, "-"),
            "platform_name": options(row.platform_id, "platform").name,
            "phone": row.phone if allowed else "", "wechat": row.wechat if allowed else "",
            "contact_restricted": not allowed,
        })
    return {"items": items, "total": total}


def duplicates(db, name, phone, wechat):
    name = name.strip().casefold()
    phone = normalize_phone(phone)
    wechat = wechat.strip().casefold()
    conditions = [func.lower(func.trim(ResourcePerson.full_name)) == name]
    if wechat:
        conditions.append(func.lower(func.trim(ResourcePerson.wechat)) == wechat)
    if phone:
        if db.get_bind().dialect.name == "postgresql":
            conditions += [func.regexp_replace(col, r"\D", "", "g") == phone
                           for col in [ResourcePerson.primary_phone, ResourcePerson.secondary_phone]]
        else:
            # 测试库不支持 regexp_replace；生产库使用 SQL 匹配。
            conditions.append(ResourcePerson.primary_phone.is_not(None))
            conditions.append(ResourcePerson.secondary_phone.is_not(None))
    result = []
    from talent_duplicate_service import active_query
    candidates = db.query(ResourcePerson.id, ResourcePerson.full_name, ResourcePerson.resource_code,
                          ResourcePerson.primary_phone, ResourcePerson.secondary_phone, ResourcePerson.wechat)
    for person in active_query(db, candidates).filter(or_(*conditions)):
        matches = []
        if (person.full_name or "").strip().casefold() == name:
            matches.append("name")
        if phone and phone in {normalize_phone(person.primary_phone), normalize_phone(person.secondary_phone)}:
            matches.append("phone")
        if wechat and (person.wechat or "").strip().casefold() == wechat:
            matches.append("wechat")
        if matches:
            # 不把人才总库联系方式返回给开拓人员。
            result.append({"id": str(person.id), "full_name": person.full_name,
                           "resource_code": person.resource_code, "match_fields": matches})
    return result


PRIVATE_ENTRY_STATUSES = {"wechat": "已添加", "enterprise": "已添加", "group": "已进群", "group_large": "已进群"}
GROUP_STATUSES = {"group": {"未处理", "已拉群", "已进群", "已退群"},
                  "group_large": {"未处理", "已拉群", "已发码", "已进群", "已退群"}}


def group_action_date():
    return datetime.now(timezone(timedelta(hours=8))).date()


FRIEND_STATUS_ALIASES = {"已发请求": "一次请求", "二次添加": "二次请求", "三次添加": "三次请求"}
FRIEND_STATUSES = {"未处理", "搜不到", "一次请求", "一次请求未通过", "二次请求", "二次请求未通过",
                   "三次请求", "三次请求未通过", "已添加", "（对方）已删"}
STANDARD_PROGRESS_STATUSES = FRIEND_STATUSES | set(FRIEND_STATUS_ALIASES) | {"已邀进群", "已拉群", "已发码", "已进群", "已退群", "已沟通", "已入项"}


def progress_status(status, channel):
    if channel == "group" and status == "已邀进群":
        return "已拉群"
    return FRIEND_STATUS_ALIASES.get(status, status) if channel in {"wechat", "enterprise"} else status


def status_filter_values(values, channel):
    # 新旧查询名称均能命中同一业务状态；其他渠道不套用加微别名。
    if channel == "group":
        canonical = {progress_status(value, channel) for value in values}
        return canonical | ({"已邀进群"} if "已拉群" in canonical else set())
    if channel not in {"wechat", "enterprise"}:
        return values
    canonical = {progress_status(value, channel) for value in values}
    return canonical | {old for old, new in FRIEND_STATUS_ALIASES.items() if new in canonical}


def has_new_private_entry(actions, previous):
    """只有新确认的成功跟进才入库；沿用创建顺序判断各渠道最终状态。"""
    latest = {a.channel: a.status for a in actions}
    return any(
        a.channel in PRIVATE_ENTRY_STATUSES
        and a.status == PRIVATE_ENTRY_STATUSES[a.channel]
        and latest[a.channel] == a.status
        and previous.get(a.id) != (a.channel, a.status)
        for a in actions
    )


def sync_person(db, row, payload, languages, *, eligible, actor=None):
    if row.person_id or not eligible:
        return
    candidates = duplicates(db, row.full_name, row.phone, row.wechat)
    if payload.link_person_id:
        if str(payload.link_person_id) not in {p["id"] for p in candidates}:
            raise HTTPException(422, "关联档案必须来自本次查重候选")
        if any(set(p["match_fields"]) & {"phone", "wechat"} and p["id"] != str(payload.link_person_id) for p in candidates):
            raise HTTPException(409, "手机号或微信号同时命中其他档案，请先处理冲突")
        row.person_id = payload.link_person_id
        return
    strong = any(set(p["match_fields"]) & {"phone", "wechat"} for p in candidates)
    if strong or (candidates and not payload.duplicate_note):
        raise HTTPException(409, {"message": "发现疑似重复人才，请确认关联或处理冲突", "duplicates": candidates})
    if not payload.capabilities:
        raise HTTPException(422, "进入私域时请至少选择一个人才专业分类")
    platform = option(db, row.platform_id, "platform")
    account = option(db, row.account_id, "account") if row.account_id else None
    resource_contacts = contact_data(db, row.id)
    person_payload = ResourcePersonCreate(
        full_name=row.full_name, primary_phone=row.phone or None, wechat=row.wechat or None,
        whatsapp=resource_contacts["whatsapp"] or None,
        other_contact=resource_contacts["custom_accounts_text"] or None,
        wechat_account=account.name if account else None, registration_source=platform.name,
        remarks=row.remarks or None, dialects=[lang.label for lang in languages if lang.language_type == "dialect"],
        capabilities=[{"capability_type": cap} for cap in set(payload.capabilities) if cap != "recruitment"],
        career_profile={} if "recruitment" in payload.capabilities else None,
        language_skills=[{"language_id": lang.id, "role": "dialect_ethnic" if lang.language_type == "dialect" else "foreign", "priority": 0, "sort_order": i}
                         for i, lang in enumerate(languages)],
        annotation_language_skills=[{"source_language_id": lang.id} for lang in languages] if "annotation" in payload.capabilities else [],
    )
    person = create_talent(db, person_payload, idempotency_key=f"development:{row.id}", commit=False, actor=actor)
    row.person_id = person.id


def save_record(db, user, payload, *, historical_markers=None, defer_refresh=False):
    lock_writes(db)
    require_daily_editor(user)
    row = db.get(Record, payload.id)
    if row and payload.revision == 0:
        # 恢复旧草稿可能带回已使用的 UUID；内容不同不能当作创建重试成功。
        if row.created_by != user.id or any(
            getattr(row, key) != getattr(payload, key)
            for key in ("platform_id", "work_date", "owner_id", "full_name")
        ):
            raise HTTPException(409, {"code": "creation_id_conflict", "message": "草稿标识已被其他记录使用，请重新生成录入标识后保存；填写内容已保留"})
        return row
    restricted = row is not None and not owns(db, user, row.owner_id)
    payload = protect_restricted_record(db, user, payload, row)
    if row:
        check_revision(row, payload.revision)
        if "follow_up" in payload.model_fields_set and payload.follow_up != row.follow_up:
            raise HTTPException(422, "历史跟进原文不能修改，请新增跟进情况")
    elif payload.revision:
        raise HTTPException(404, "开拓记录已删除")
    active_user(db, payload.owner_id)
    platform = option(db, payload.platform_id, "platform")
    if payload.account_id:
        option(db, payload.account_id, "account")
    languages = db.query(InterpretationLanguage).filter(InterpretationLanguage.id.in_(payload.language_ids)).all() if payload.language_ids else []
    if len(languages) != len(payload.language_ids):
        raise HTTPException(422, "语种/方言已不存在，请重新选择")
    before = snapshot(row) if row else None
    old_person_id = row.person_id if row else None
    old_date, old_owner = (row.work_date, row.owner_id) if row else (payload.work_date, payload.owner_id)
    if not row:
        row = Record(id=payload.id, greeting_no=allocate_greeting(db, platform, payload.work_date),
                     created_by=user.id, revision=0, historical_only=historical_markers is not None,
                     historical_markers=historical_markers or {})
        db.add(row)
    for key in ["platform_id", "work_date", "owner_id", "full_name", "account_id", "phone", "wechat", "remarks", "duplicate_note"]:
        setattr(row, key, getattr(payload, key))
    # 旧页面未提交新增字段时保留原值；显式提交空字符串仍可清空。
    if "xiaohongshu" in payload.model_fields_set or before is None:
        row.xiaohongshu = payload.xiaohongshu
    if "friend_accounts" in payload.model_fields_set or before is None:
        row.friend_accounts = payload.friend_accounts
    if before is None:
        row.follow_up = payload.follow_up
    row.updated_by, row.updated_at = user.id, business_now()
    row.revision += 1
    # flush 前先填满记录的所有必填字段。
    db.flush()
    if before is not None:
        db.query(Language).filter_by(record_id=row.id).delete(synchronize_session=False)
    if not restricted:
        save_contacts(db, user, row.id, payload)
        save_custom_fields(db, user, row.id, payload)
    db.add_all([Language(record_id=row.id, language_id=lang.id) for lang in languages])
    last_follow_up_time = None
    if before is not None and payload.follow_ups:
        last_follow_up_time = db.query(func.max(FollowUp.created_at)).filter(FollowUp.record_id == row.id).scalar()
    for entry in payload.follow_ups:
        saved = db.get(FollowUp, entry.id)
        if saved:
            if saved.record_id != row.id or saved.content != entry.content:
                raise HTTPException(409, "跟进标识冲突或历史内容被修改，请重新加载")
            continue
        # 存储香港本地时间；微秒保证同次提交多条记录的先后顺序。
        created_at = datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None)
        if last_follow_up_time is not None:
            created_at = max(created_at, last_follow_up_time + timedelta(microseconds=1))
        last_follow_up_time = created_at
        follow_up = FollowUp(id=entry.id, record_id=row.id, content=entry.content,
                             operator_id=user.id, created_at=created_at)
        db.add(follow_up)
        audit(db, user, follow_up, "create")
    existing = {a.id: a for a in db.query(Action).filter_by(record_id=row.id)} if before is not None else {}
    previous_states = {a.id: (a.channel, a.status) for a in existing.values()}
    if not set(existing).issubset({a.id for a in payload.actions}):
        raise HTTPException(422, "已保存的操作历史不能删除，可修正日期、人员或状态")
    for entry in payload.actions:
        if entry.account_id:
            option(db, entry.account_id, "account")
        action = existing.get(entry.id)
        action_before = snapshot(action) if action else None
        values = {key: getattr(entry, key) for key in ["channel", "status", "action_date", "operator_id", "account_id"]}
        values["status"] = progress_status(entry.status, entry.channel)
        if action and (action.channel in GROUP_STATUSES or entry.channel in GROUP_STATUSES):
            if any(getattr(action, key) != value for key, value in values.items()
                   if key != "status") or progress_status(action.status, action.channel) != values["status"]:
                raise HTTPException(422, "已保存的群操作记录不能修改，请新增一次跟进")
        if not action and entry.channel in GROUP_STATUSES and historical_markers is None:
            if values["status"] not in GROUP_STATUSES[entry.channel]:
                raise HTTPException(422, "请选择该群类型支持的状态")
            # 群操作按实际保存人和业务时区记账，不能由客户端伪造。
            values["operator_id"], values["action_date"] = user.id, group_action_date()
        active_user(db, values["operator_id"])
        if action and action.channel == entry.channel and progress_status(action.status, action.channel) == values["status"]:
            # 展示名变化不改写历史原值，也不产生额外的操作审计。
            values["status"] = action.status
        if not action:
            if db.get(Action, entry.id):
                raise HTTPException(409, "操作标识冲突，请重新打开表单")
            action = Action(id=entry.id, record_id=row.id, created_by=user.id, created_at=business_now())
            db.add(action)
        elif all(getattr(action, key) == value for key, value in values.items()):
            # 快捷追加跟进不改写既有历史的真实修改人和时间。
            continue
        for key, value in values.items():
            setattr(action, key, value)
        action.updated_by, action.updated_at = user.id, business_now()
        audit(db, user, action, "update" if action_before else "create", action_before)
    db.flush()
    # 按录入顺序而非可修改的业务日期确定次数，历史修正不会重排其他申请。
    actions = (db.query(Action).filter_by(record_id=row.id).order_by(Action.created_at, Action.id).all()
               if payload.actions else [])
    for action in actions:
        action.request_number = 0
    for channel, field in [("wechat", "wechat_status"), ("enterprise", "enterprise_status")]:
        count, current = 0, (row.historical_markers or {}).get(channel, {}).get("status", "未处理")
        for action in [a for a in actions if a.channel == channel]:
            status = progress_status(action.status, channel)
            if status in {"一次请求", "二次请求", "三次请求"}:
                count = max(count + 1, {"二次请求": 2, "三次请求": 3}.get(status, 1))
                action.request_number = count
            else:
                action.request_number = 0
            current = action.status
        setattr(row, field, current)
    sync_person(db, row, payload, languages,
                eligible=historical_markers is None and has_new_private_entry(actions, previous_states), actor=user)
    if row.person_id:
        newly_linked = old_person_id != row.person_id
        if newly_linked:
            row.contact_state = dict(db.get(ResourcePerson, row.person_id).wechat_contact_state or {})
        if newly_linked or (before and before.get("account_id") != (str(row.account_id) if row.account_id else None)):
            merge_development_accounts(db, row, actor=user)
        elif before.get("friend_accounts", []) != row.friend_accounts:
            merge_development_accounts(db, row, actor=user)
        # 只有各渠道最后一条操作的新建/状态修正才是新结论；普通保存不重放旧历史。
        latest = {a.channel: a for a in actions if a.channel in {"wechat", "enterprise"}}
        changes = {channel: progress_status(a.status, channel) for channel, a in latest.items()
                   if previous_states.get(a.id) != (a.channel, a.status)}
        overlay = dict(row.contact_state or {})
        for channel in changes:
            overlay.pop(channel, None)
        row.contact_state = overlay
        if historical_markers is None:
            sync_development_channels(db, row, changes, actor=user)
    from workflow_extension_models import ResumeProcessing
    if not restricted and development_extension_ready(db, ResumeProcessing):
        resume = db.query(ResumeProcessing).filter_by(source_kind='每日资源开拓', source_id=row.id).with_for_update().first()
        if payload.resume_path or resume:
            if resume is None:
                resume = ResumeProcessing(source_kind='每日资源开拓', source_id=row.id, processed=False, revision=0)
                db.add(resume)
            resume.full_name = row.full_name
            if 'resume_path' in payload.model_fields_set:
                resume.resume_path = payload.resume_path
            resume.contacts = {k: v for k, v in {'primary_phone': row.phone, 'wechat': row.wechat,
                               'whatsapp': payload.whatsapp, 'other_contact': row.xiaohongshu}.items() if v}
            resume.updated_by, resume.updated_at = user.id, business_now()
            resume.revision += 1
    elif not restricted and payload.resume_path:
        raise HTTPException(503, '简历处理功能尚未初始化')
    audit(db, user, row, "update" if before else "create", before)
    db.flush()
    if not defer_refresh:
        refresh_draft(db, old_owner, old_date)
    if not defer_refresh and (row.owner_id, row.work_date) != (old_owner, old_date):
        refresh_draft(db, row.owner_id, row.work_date)
    return row


def current_contact_status(channel):
    """当前状态供查询使用；统计仍读原始业务状态。"""
    return func.coalesce(Record.contact_state[channel]["status"].as_string(), getattr(Record, f"{channel}_status"))


def development_extension_ready(db, model):
    cache = db.info.setdefault('development_extension_tables', {})
    table = model.__tablename__
    if table not in cache:
        cache[table] = inspect(db.connection()).has_table(table)
    return cache[table]


def _page_names(db, ids):
    return {uid: full_name or username for uid, full_name, username in
            db.query(AppUser.id, AppUser.full_name, AppUser.username).filter(AppUser.id.in_(ids))}


def _page_options(db, rows):
    ids = {key for row in rows for key in (row.platform_id, row.account_id) if key}
    options = {(o.id, o.kind): o for o in db.query(Option.id, Option.kind, Option.name).filter(Option.id.in_(ids))}

    def lookup(key, kind):
        if (key, kind) not in options:
            raise HTTPException(422, "平台或交换账号无效")
        return options[key, kind]
    return lookup


@dataclass(frozen=True, kw_only=True)
class _RecordRelated:
    contact: ResourceContact | None
    resume_path: str | None
    fields: list
    languages: list
    resource_code: str | None
    actions: list[Action]
    follow_up: tuple[FollowUp | None, int]


def serialize_record_page(db, user, rows, *, delegate, admin):
    """仅预取本页关联数据，权限判断和脱敏仍由单条序列化逻辑负责。"""
    if not rows:
        return []
    from workflow_extension_models import ResumeProcessing
    ids = [row.id for row in rows]
    allowed_ids = [row.id for row in rows if delegate or row.owner_id == user.id]
    contacts = {c.record_id: c for c in db.query(ResourceContact).filter(ResourceContact.record_id.in_(ids))}
    resumes = {}
    if allowed_ids and development_extension_ready(db, ResumeProcessing):
        resumes = dict(db.query(ResumeProcessing.source_id, ResumeProcessing.resume_path).filter(
            ResumeProcessing.source_kind == '每日资源开拓', ResumeProcessing.source_id.in_(allowed_ids)).all())
    custom = defaultdict(list)
    if values_ready(db):
        for value, name in custom_rows(db, ids):
            custom[value.record_id].append((value, name))
    langs = defaultdict(list)
    for lang in (db.query(Language.record_id, InterpretationLanguage.id, InterpretationLanguage.label)
                 .join(InterpretationLanguage, InterpretationLanguage.id == Language.language_id)
                 .filter(Language.record_id.in_(ids))):
        langs[lang.record_id].append(lang)
    people = {row.person_id for row in rows if row.person_id}
    codes = dict(db.query(ResourcePerson.id, ResourcePerson.resource_code)
                 .filter(ResourcePerson.id.in_(people)).all()) if people else {}
    users = {row.owner_id for row in rows}
    actions = defaultdict(list)
    for action in db.query(Action).filter(Action.record_id.in_(ids)).order_by(Action.created_at, Action.id):
        actions[action.record_id].append(action)
        users.add(action.operator_id)
    # 窗口只处理键，避免对所有历史跟进正文做排序或传输。
    ranked = db.query(
        FollowUp.id, func.count().over(partition_by=FollowUp.record_id).label('total'),
        func.row_number().over(partition_by=FollowUp.record_id,
                               order_by=(FollowUp.created_at.desc(), FollowUp.id.desc())).label('rn')
    ).filter(FollowUp.record_id.in_(ids)).subquery()
    latest = {}
    for entry, total in db.query(FollowUp, ranked.c.total).join(ranked, ranked.c.id == FollowUp.id).filter(ranked.c.rn == 1):
        latest[entry.record_id] = (entry, total)
        users.add(entry.operator_id)
    names = _page_names(db, users)
    options = _page_options(db, rows)
    items = []
    for row in rows:
        related = _RecordRelated(
            contact=contacts.get(row.id), resume_path=resumes.get(row.id), fields=custom[row.id],
            languages=langs[row.id], resource_code=codes.get(row.person_id), actions=actions[row.id],
            follow_up=latest.get(row.id, (None, 0)),
        )
        items.append(serialize_record(db, user, row, delegate=delegate, admin=admin,
                                      name_lookup=lambda uid: names.get(uid, "-"),
                                      option_lookup=options, related=related))
    return items


def serialize_record(db, user, row, detail=False, *, delegate=None, admin=None, name_lookup=None, option_lookup=None, related=None):
    allowed = user.id == row.owner_id or (can_delegate(db, user) if delegate is None else delegate)
    name_lookup = name_lookup or (lambda user_id: user_name(db, user_id))
    option_lookup = option_lookup or (lambda option_id, kind: option(db, option_id, kind))
    result = snapshot(row)
    if detail or related is None:
        result.update(contact_data(db, row.id, allowed))
        from workflow_extension_models import ResumeProcessing
        resume = db.query(ResumeProcessing).filter_by(source_kind='每日资源开拓', source_id=row.id).first() if allowed and development_extension_ready(db, ResumeProcessing) else None
        result['resume_path'] = (resume.resume_path if resume and allowed else '')
        result.update(serialize_custom_fields(db, row.id, allowed))
        langs = db.query(InterpretationLanguage).join(Language, Language.language_id == InterpretationLanguage.id).filter(Language.record_id == row.id).all()
        person = db.get(ResourcePerson, row.person_id) if row.person_id else None
        result["resource_code"] = person.resource_code if person else None
        actions = db.query(Action).filter_by(record_id=row.id).order_by(Action.created_at, Action.id).all()
    else:
        langs, actions = related.languages, related.actions
        latest, count = related.follow_up
        result.update(format_contact(related.contact, allowed))
        result.update(format_custom_fields(related.fields, allowed))
        result["resume_path"] = (related.resume_path or "") if allowed else ""
        result["resource_code"] = related.resource_code
    for key in ["wechat_status", "enterprise_status"]:
        result[key] = progress_status(result[key], key.removesuffix("_status"))
        if not allowed and result[key] not in FRIEND_STATUSES:
            result[key] = "自定义状态"
    for key in ["phone", "wechat", "xiaohongshu"]:
        if not allowed and result[key]:
            result[key] = "******"
    # 自由文本可能包含联系方式，同样按记录所有权保护。
    for key in ["remarks", "follow_up", "duplicate_note"]:
        if not allowed and result[key]:
            result[key] = "受限内容"
    can_delete = user.id == row.owner_id or (is_admin(db, user) if admin is None else admin)
    result.update(can_edit=bool(user.is_active), can_delete=can_delete, contact_restricted=not allowed,
                  owner_name=name_lookup(row.owner_id), platform_name=option_lookup(row.platform_id, "platform").name,
                  account_name=option_lookup(row.account_id, "account").name if row.account_id else "")
    result["language_ids"] = [str(lang.id) for lang in langs]
    result["language_names"] = "、".join(lang.label for lang in langs)
    # 历史导入会在此字段保留原表的自由文本标记（仅有 raw）；它们不是渠道进展。
    result["progress"] = {key: {"status": progress_status(value["status"], key) if allowed or value["status"] in STANDARD_PROGRESS_STATUSES else "自定义状态", "action_date": value.get("action_date"),
                               "operator_name": value.get("operator_name") or "原表未填写", "request_number": 0}
                          for key, value in (row.historical_markers or {}).items()
                          if isinstance(value, dict) and isinstance(value.get("status"), str) and value["status"]}
    # 只读人员也能追溯标准群状态；不暴露历史导入原文中的联系方式。
    result["historical_progress"] = {key: dict(value) for key, value in result["progress"].items() if key in GROUP_STATUSES}
    # 来源原文可能含联系方式，未授权人员只看标准进展。
    if not allowed:
        result["historical_markers"] = {}
    labels = {"wechat": "微信", "enterprise": "企微", "group": "企微小群", "group_large": "企微大群", "communication": "沟通", "project": "入项"}
    for action in actions:
        result["progress"][action.channel] = {
            "status": progress_status(action.status, action.channel) if allowed or action.status in STANDARD_PROGRESS_STATUSES else "自定义状态",
            "action_date": action.action_date.isoformat(), "operator_name": name_lookup(action.operator_id),
        }
    for channel, value in (row.contact_state or {}).items():
        if channel in {"wechat", "enterprise"}:
            status = value["status"] if allowed or value["status"] in STANDARD_PROGRESS_STATUSES else "自定义状态"
            result[f"{channel}_status"] = status
            result["progress"][channel] = {key: value.get(key) for key in ["status", "action_date", "operator_name", "source", "updated_at"]}
            result["progress"][channel]["status"] = status
            result["progress"][channel]["synchronized"] = True
    # 同步来源记录 ID 仅供审计，不在普通响应中暴露其他人员记录标识。
    result.pop("contact_state", None)
    result["friend_accounts_text"] = "、".join(row.friend_accounts or [])
    friend_latest = next((a for a in reversed(actions) if a.channel in {'wechat', 'enterprise'}), None)
    result['add_friend_follow_up'] = (f'{progress_status(friend_latest.status, friend_latest.channel)} · {friend_latest.action_date:%Y-%m-%d} · {name_lookup(friend_latest.operator_id)} · {labels[friend_latest.channel]}' if friend_latest else '')
    if friend_latest and not allowed and progress_status(friend_latest.status, friend_latest.channel) not in FRIEND_STATUSES:
        result['add_friend_follow_up'] = f'自定义状态 · {friend_latest.action_date:%Y-%m-%d} · {name_lookup(friend_latest.operator_id)} · {labels[friend_latest.channel]}'
    if detail or related is None:
        follow_ups = db.query(FollowUp).filter_by(record_id=row.id).order_by(FollowUp.created_at.desc(), FollowUp.id.desc())
        if detail:
            entries = follow_ups.all()
            latest, count = (entries[0] if entries else None), len(entries)
        else:
            latest, count = follow_ups.first(), follow_ups.order_by(None).count()

    def follow_up_result(entry):
        return {"id": str(entry.id), "content": entry.content if allowed else "受限内容",
                "operator_name": name_lookup(entry.operator_id),
                "created_at": entry.created_at.replace(tzinfo=timezone(timedelta(hours=8))).isoformat()}
    result["latest_follow_up"] = (latest.content if allowed else "受限内容") if latest else result["follow_up"]
    result["latest_follow_up_entry"] = follow_up_result(latest) if latest else None
    result["follow_up_count"] = count
    if detail:
        result["follow_ups"] = [follow_up_result(entry) for entry in entries]
        result["actions"] = [{**snapshot(a), "status": progress_status(a.status, a.channel), "operator_name": name_lookup(a.operator_id),
                              "created_by_name": name_lookup(a.created_by), "updated_by_name": name_lookup(a.updated_by)}
                             for a in actions]
        if not allowed:
            for action in result["actions"]:
                if action["status"] not in STANDARD_PROGRESS_STATUSES:
                    action["status"] = "自定义状态"
        result["audit"] = [{**snapshot(a), "actor_name": name_lookup(a.actor_id)}
                           for a in db.query(Audit).filter(Audit.entity_id.in_([row.id, *[UUID(a["id"]) for a in result["actions"]], *[UUID(a["id"]) for a in result["follow_ups"]]])).order_by(Audit.created_at)] if allowed else []
    return result


def filtered_records(db, user, start, end, keyword=None, owner_id=None, platform_id=None, account_id=None, state=None, column_filters=None):
    q = db.query(Record)
    if start is not None:
        q = q.filter(Record.work_date >= start)
    if end is not None:
        q = q.filter(Record.work_date <= end)
    for field, value in [(Record.owner_id, owner_id), (Record.platform_id, platform_id), (Record.account_id, account_id)]:
        if value:
            q = q.filter(field == value)
    if state:
        if state not in STANDARD_PROGRESS_STATUSES and not can_delegate(db, user):
            q = q.filter(Record.owner_id == user.id)
        states = status_filter_values([state], "wechat")
        q = q.filter(or_(current_contact_status("wechat").in_(states), current_contact_status("enterprise").in_(states)))
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        language_match = db.query(Language).join(InterpretationLanguage, InterpretationLanguage.id == Language.language_id).filter(Language.record_id == Record.id, keyword_ilike(InterpretationLanguage.label, pattern)).exists()
        platform_match = db.query(Option).filter(Option.id == Record.platform_id, Option.kind == "platform", keyword_ilike(Option.name, pattern)).exists()
        common = [keyword_ilike(Record.full_name, pattern), keyword_ilike(Record.greeting_no, pattern), language_match, platform_match]
        contacts = keyword_or(lambda _search_part: or_(keyword_ilike(Record.phone, _search_part), keyword_ilike(Record.wechat, _search_part), keyword_ilike(Record.xiaohongshu, _search_part),
            db.query(ResourceContact).filter(ResourceContact.record_id == Record.id, or_(keyword_ilike(ResourceContact.whatsapp, _search_part), keyword_ilike(cast(ResourceContact.custom_accounts, String), _search_part))).exists()), pattern)
        q = q.filter(or_(*common, contacts if can_delegate(db, user) else and_(Record.owner_id == user.id, contacts)))
    unrestricted = can_delegate(db, user)
    for key, value in (column_filters or {}).items():
        if not value:
            continue
        values = value if isinstance(value, list) else [value]
        pattern = f"%{values[0]}%"
        identifiers = {'platform_name': Record.platform_id, 'owner_name': Record.owner_id, 'account_name': Record.account_id}
        channels = {'wechat_status': 'wechat', 'enterprise_status': 'enterprise', 'group_status': 'group', 'group_large_status': 'group_large', 'communication_status': 'communication', 'project_status': 'project'}
        if key in identifiers:
            try:
                ids = [UUID(v) for v in values]
            except ValueError:
                raise HTTPException(422, '列筛选标识无效')
            q = q.filter(identifiers[key].in_(ids))
        elif key == 'language_names':
            try:
                ids = [UUID(v) for v in values]
            except ValueError:
                raise HTTPException(422, '语种标识无效')
            q = q.filter(db.query(Language).filter(Language.record_id == Record.id, Language.language_id.in_(ids)).exists())
        elif key in channels:
            if not unrestricted and any(v not in STANDARD_PROGRESS_STATUSES for v in values):
                q = q.filter(Record.owner_id == user.id)
            latest = db.query(Action.status).filter(Action.record_id == Record.id, Action.channel == channels[key]).order_by(Action.created_at.desc(), Action.id.desc()).limit(1).correlate(Record).scalar_subquery()
            fallback = getattr(Record, key) if key in {'wechat_status', 'enterprise_status'} else '未处理'
            if channels[key] in GROUP_STATUSES:
                fallback = func.coalesce(Record.historical_markers[channels[key]]["status"].as_string(), '未处理')
            current = current_contact_status(channels[key]) if channels[key] in {"wechat", "enterprise"} else func.coalesce(latest, fallback)
            q = q.filter(current.in_(status_filter_values(values, channels[key])))
        elif key.startswith('custom_field:'):
            from resource_development_models import DevelopmentCustomValue
            try:
                field_id = UUID(key.split(':', 1)[1])
            except ValueError:
                raise HTTPException(422, '自定义字段标识无效')
            q = q.filter(db.query(DevelopmentCustomValue).filter(DevelopmentCustomValue.record_id == Record.id, DevelopmentCustomValue.field_id == field_id, keyword_ilike(DevelopmentCustomValue.value, pattern)).exists())
            if not unrestricted:
                q = q.filter(Record.owner_id == user.id)
        elif key.startswith('custom_account:'):
            q = q.filter(account_value_match(db, key.split(':', 1)[1], pattern))
            if not unrestricted:
                q = q.filter(Record.owner_id == user.id)
        elif key in {'whatsapp', 'custom_accounts_text'}:
            field = ResourceContact.whatsapp if key == 'whatsapp' else cast(ResourceContact.custom_accounts, String)
            q = q.filter(db.query(ResourceContact).filter(ResourceContact.record_id == Record.id, keyword_ilike(field, pattern)).exists())
            if not unrestricted:
                q = q.filter(Record.owner_id == user.id)
        elif key == 'friend_accounts_text':
            q = q.filter(keyword_ilike(cast(Record.friend_accounts, String), pattern))
        elif key == 'resource_code':
            q = q.filter(db.query(ResourcePerson).filter(ResourcePerson.id == Record.person_id, keyword_ilike(ResourcePerson.resource_code, pattern)).exists())
        elif key in {'latest_follow_up', 'follow_up'}:
            latest = db.query(FollowUp.id).filter(FollowUp.record_id == Record.id).order_by(FollowUp.created_at.desc(), FollowUp.id.desc()).limit(1).correlate(Record).scalar_subquery()
            current_match = db.query(FollowUp).join(AppUser, AppUser.id == FollowUp.operator_id).filter(
                FollowUp.id == latest, keyword_or(lambda _search_part: or_(keyword_ilike(FollowUp.content, _search_part),
                    keyword_ilike(func.coalesce(func.nullif(AppUser.full_name, ''), AppUser.username), _search_part),
                    keyword_ilike(cast(FollowUp.created_at, String), _search_part),
                    keyword_ilike(func.to_char(FollowUp.created_at, 'YYYY"年"MM"月"DD"日" HH24:MI:SS'), _search_part)), pattern)).exists()
            q = q.filter(or_(current_match, and_(latest.is_(None), keyword_ilike(Record.follow_up, pattern))))
            if not unrestricted:
                q = q.filter(Record.owner_id == user.id)
        elif key in {'full_name','greeting_no','phone','wechat','xiaohongshu','work_date','follow_up','remarks','updated_at'}:
            q = q.filter(keyword_ilike(cast(getattr(Record, key), String), pattern))
            if key in {'phone','wechat','xiaohongshu','follow_up','remarks'} and not unrestricted:
                q = q.filter(Record.owner_id == user.id)
    return q


def work_page(db, user, counts, work_rows, *, delegate):
    from workflow_extension_models import DevelopmentWorkProjects, DevelopmentWorkCompletion
    names = _page_names(db, {owner for owners in counts.values() for owner in owners})
    ids = [row.id for row in work_rows.values()]
    projects, statuses = {}, {}
    if ids and development_extension_ready(db, DevelopmentWorkProjects):
        projects = {row.work_id: row.projects for row in db.query(DevelopmentWorkProjects)
                    .filter(DevelopmentWorkProjects.work_id.in_(ids))}
    if ids and development_extension_ready(db, DevelopmentWorkCompletion):
        statuses = {row.work_id: row.status for row in db.query(DevelopmentWorkCompletion)
                    .filter(DevelopmentWorkCompletion.work_id.in_(ids))}
    screenshots = defaultdict(list)
    allowed_ids = [row.id for row in work_rows.values() if delegate or row.owner_id == user.id]
    if allowed_ids:
        for shot in db.query(Screenshot.work_id, Screenshot.id, Screenshot.name).filter(Screenshot.work_id.in_(allowed_ids)):
            screenshots[shot.work_id].append({"id": str(shot.id), "name": shot.name})
    people = defaultdict(list)
    for day, owners in counts.items():
        for owner, count in owners.items():
            row = work_rows.get((day, owner))
            key = row.id if row else None
            result = snapshot(row) if row else dict(work_date=day.isoformat(), owner_id=str(owner), periods=[], deduction=0,
                                                   completed=None, explanation="", duration_minutes=0, revision=0)
            restricted = user.id != owner and not delegate
            default_status = 'unset' if not row or row.completed is None else 'complete' if row.completed else 'no'
            result.update(projects=projects.get(key, []), completion_status=statuses.get(key, default_status),
                          owner_name=names.get(owner, "-"), can_edit=bool(user.is_active), contact_restricted=restricted,
                          screenshots=screenshots.get(key, []), count=count)
            if restricted and result["explanation"]:
                result["explanation"] = "受限内容"
            people[day].append(result)
    return people


def work_result(db, user, work_date, owner_id, *, delegate=None, name_lookup=None):
    row = db.query(Work).filter_by(work_date=work_date, owner_id=owner_id).first()
    rows = {(work_date, owner_id): row} if row else {}
    if delegate is None:
        delegate = user.id == owner_id or can_delegate(db, user)
    result = work_page(db, user, {work_date: {owner_id: 0}}, rows, delegate=delegate)[work_date][0]
    result.pop("count")
    if name_lookup:
        result["owner_name"] = name_lookup(owner_id)
    return result


def _report_source_id(owner_id, work_date):
    return uuid5(NAMESPACE_URL, f"resource-development:{owner_id}:{work_date}")


def _registration_summary(db, owner_id, work_date):
    # 按已保存记录计登记数。两种微信渠道均已添加也只计一条，沿用原始跟进状态。
    added = or_(Record.wechat_status == "已添加", Record.enterprise_status == "已添加")
    registered, wechat_added = db.query(
        func.count(Record.id), func.count(Record.id).filter(added)
    ).filter_by(owner_id=owner_id, work_date=work_date).one()
    if not registered:
        return None
    return f"开拓记录登记成功 {registered} 条，其中已添加微信或企微 {wechat_added} 条"


def report_item(db, owner_id, work_date):
    summary = _registration_summary(db, owner_id, work_date)
    work = db.query(Work).filter_by(owner_id=owner_id, work_date=work_date).first()
    if not summary and not work:
        return None
    completion = "未填写" if not work or work.completed is None else ("是" if work.completed else "否")
    from workflow_extension_models import DevelopmentWorkProjects
    linked = db.get(DevelopmentWorkProjects, work.id) if work and development_extension_ready(db, DevelopmentWorkProjects) else None
    from workflow_extension_models import DevelopmentWorkCompletion
    status = db.get(DevelopmentWorkCompletion, work.id) if work and development_extension_ready(db, DevelopmentWorkCompletion) else None
    if status: completion = {'unset':'未填写','partial':'部分完成','complete':'全部完成','no':'否'}[status.status]
    projects = linked.projects if linked else []
    names = '\n'.join(p['project_name'] for p in projects)
    metadata = {"source":"resource_development", "work_date":work_date.isoformat(), "linked_projects":projects}
    if projects:
        metadata.update(order_no='\n'.join(p.get('order_no','') for p in projects),selected_project_name=names,client_name='\n'.join(p.get('client_short_name') or p.get('client_name','') for p in projects),report_types=[p['project_type'] for p in projects])
    return dict(source_type="system_event",source_id=_report_source_id(owner_id, work_date),task_type="资源开拓",task_name=(names or "资源开拓每日汇总")[:255],
                progress_content=f"是否完成：{completion}\n完成情况说明：{work.explanation if work else ''}\n{summary or '当日暂无开拓记录'}",result_content="",duration_minutes=work.duration_minutes if work else 0,display_metadata=metadata)


def _editable_report(db, report):
    from daily_report_mail_models import DailyReportMailDelivery
    return report.status == 'draft' and not db.query(DailyReportMailDelivery.id).filter_by(
        report_id=report.id, status='sent'
    ).first()


def update_legacy_report_preview(db, report, items):
    """旧草稿只在预览中重算系统统计尾行，不改原说明或草稿版本。"""
    for item in items:
        if item['source_type'] != 'system_event' or (item['display_metadata'] or {}).get('source') != 'resource_development':
            continue
        if item['source_id'] != _report_source_id(report.user_id, report.report_date):
            continue
        prefix, separator, line = (item['progress_content'] or '').rpartition('\n')
        if re.fullmatch(r'开拓记录 \d+ 条，添加成功 \d+ 条', line) and _editable_report(db, report):
            summary = _registration_summary(db, report.user_id, report.report_date)
            item['progress_content'] = prefix + separator + (summary or '当日暂无开拓记录')
        return



def refresh_draft(db, owner_id, work_date, *, create_report=False):
    from copy import deepcopy
    from fastapi.encoders import jsonable_encoder
    from task_models import DailyReport, DailyReportItem
    from editor_drafts import EditorDraft
    from chat_time import now
    # 与云端草稿写入使用同一人员锁，避免覆盖并发保存的其他任务。
    db.query(AppUser.id).filter_by(id=owner_id).with_for_update().first()
    report = db.query(DailyReport).filter_by(user_id=owner_id, report_date=work_date).with_for_update().first()
    if report and not _editable_report(db, report):
        return False
    derived = report_item(db, owner_id, work_date)
    if not report:
        if not create_report or not derived:
            return False
        stamp=now().replace(tzinfo=None)
        report=DailyReport(id=uuid4(),user_id=owner_id,report_date=work_date,status='draft',
                           generated_at=stamp,created_at=stamp,updated_at=stamp)
        db.add(report)
        db.flush()
    source_id = _report_source_id(owner_id, work_date)
    def matches(item):
        return item.source_type=='system_event' and item.source_id==source_id
    current = next((item for item in report.items if matches(item)), None)
    if not derived:
        if current:
            report.items.remove(current)
    elif current:
        derived['display_metadata']={**(current.display_metadata or {}),**derived['display_metadata']}
        for key, value in derived.items():
            setattr(current, key, value)
    else:
        current=DailyReportItem(id=uuid4(),**derived,sort_order=max((i.sort_order for i in report.items),default=-1)+1)
        report.items.append(current)
    report.updated_at=now().replace(tzinfo=None)
    db.flush()
    key=work_date.isoformat()
    cloud=db.get(EditorDraft,(owner_id,'work-report',key))
    if cloud is None:
        cloud=EditorDraft(user_id=owner_id,namespace='work-report',draft_key=key,revision=0,updated_at=now())
        db.add(cloud)
    if isinstance(cloud.payload,dict):
        payload=deepcopy(cloud.payload)
    else:
        from task_service import _serialize_report
        saved=_serialize_report(report)
        payload={name:saved.get(name) for name in ('items','unfinished_tasks','dinner','supplemental_note','idle_minutes','idle_declaration_confirmed')}
    def cloud_matches(item):
        return item.get('source_type')=='system_event' and str(item.get('source_id'))==str(source_id)
    items=payload.get('items') or []
    replacement=jsonable_encoder({name:getattr(current,name) for name in (
        'id','source_type','source_id','task_type','task_name','progress_content','result_content','duration_minutes','display_metadata','sort_order')}) if derived else None
    merged=[];inserted=False
    for item in items:
        if not cloud_matches(item):
            merged.append(item)
        elif replacement and not inserted:
            replacement['display_metadata']={**(item.get('display_metadata') or {}),**replacement['display_metadata']}
            merged.append(replacement);inserted=True
    if replacement and not inserted:
        merged.append(replacement)
    base_revision=payload.get('_resourceDevelopmentBaseRevision') if payload.get('_resourceDevelopmentRevision')==cloud.revision else cloud.revision
    payload.update(report_date=key,items=merged,_savedAt=int(now().timestamp()*1000),
                   _resourceDevelopmentBaseRevision=base_revision,_resourceDevelopmentRevision=cloud.revision+1)
    cloud.payload=jsonable_encoder(payload)
    cloud.revision+=1
    cloud.updated_at=now()
    return True


def save_work(db, user, payload):
    lock_writes(db)
    require_daily_editor(user)
    active_user(db, payload.owner_id)
    row = db.query(Work).filter_by(work_date=payload.work_date, owner_id=payload.owner_id).first()
    before = snapshot(row) if row else None
    if row:
        check_revision(row, payload.revision)
    elif payload.revision:
        raise HTTPException(409, "每日工作记录已发生变化")
    else:
        row = Work(work_date=payload.work_date, owner_id=payload.owner_id, revision=0)
        db.add(row)
    row.periods = [p.model_dump() for p in payload.periods]
    row.deduction, row.duration_minutes = payload.deduction, payload.duration_minutes
    has_completion = bool({'completion_status', 'completed'} & payload.model_fields_set)
    if has_completion:
        row.completed = {'unset': None, 'partial': False, 'complete': True, 'no': False}[payload.completion_status] if payload.completion_status else payload.completed
    if 'explanation' in payload.model_fields_set and (before is None or owns(db, user, payload.owner_id)):
        row.explanation = payload.explanation
    row.updated_by, row.revision = user.id, row.revision + 1
    audit(db, user, row, "update" if before else "create", before)
    db.flush()
    from workflow_extension_models import DevelopmentWorkProjects
    from report_project_picker import resolve
    from uuid import UUID
    projects=[];seen=set()
    for item in payload.projects:
        kind=item.get('project_type','');identity=item.get('id')
        if kind not in ('笔译项目','口译项目','标注项目','招聘项目') or not identity: raise HTTPException(422,'请选择有效的项目')
        key=(kind,str(identity))
        if key not in seen: projects.append(resolve(db,kind,UUID(str(identity))));seen.add(key)
    if 'projects' in payload.model_fields_set:
        if development_extension_ready(db, DevelopmentWorkProjects):
            link = db.get(DevelopmentWorkProjects, row.id)
            if link is None and projects:
                link = DevelopmentWorkProjects(work_id=row.id)
                db.add(link)
            if link is not None:
                link.projects = projects
        elif projects:
            raise HTTPException(503, '项目关联功能尚未初始化')
    from workflow_extension_models import DevelopmentWorkCompletion
    if has_completion:
        if development_extension_ready(db, DevelopmentWorkCompletion):
            completion = db.get(DevelopmentWorkCompletion, row.id)
            if completion is None:
                completion = DevelopmentWorkCompletion(work_id=row.id)
                db.add(completion)
            completion.status = payload.completion_status or ('unset' if payload.completed is None else 'complete' if payload.completed else 'no')
        elif payload.completion_status == 'partial':
            raise HTTPException(503, '完成状态功能尚未初始化')
    db.flush()
    row.report_draft_synced=owns(db, user, row.owner_id) and refresh_draft(db, row.owner_id, row.work_date,create_report=True)
    return row
