"""主客户查重。名称相同须明确确认，近似名称、同名联系人仅作线索。"""
import hashlib
import hmac
import json
import re
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import and_, false, func, literal, or_, select, text

from client_contact_people import ClientContactPerson, ready as contacts_ready
from models import Client
from search_matching import keyword_contains, search_terms


def _key(name):
    return "".join((name or "").lower().split())


def _db_key(column, postgres):
    if postgres:
        return func.lower(func.regexp_replace(column, "[[:space:]　 ]+", "", "g"))
    # SQLite 回归库无 regexp_replace。
    for space in (" ", "\t", "\r", "\n", "\u3000", "\xa0"):
        column = func.replace(column, space, "")
    return func.lower(column)


def parse_contacts(values):
    if len(values) == 1 and values[0].lstrip().startswith("["):
        try:
            values = json.loads(values[0])
        except ValueError as exc:
            raise HTTPException(422, "联系人列表无效") from exc
    if not isinstance(values, list) or len(values) > 100 or any(
        not isinstance(name, str) or len(name) > 100 or "\x00" in name for name in values
    ):
        raise HTTPException(422, "请核对联系人列表和姓名长度")
    return values


def _similar(columns, names, postgres):
    position = func.strpos if postgres else func.instr
    conditions = []
    for name in names:
        key = _key(name)
        if len(key) < 2:
            continue
        for column in columns:
            # 双向包含，录入较长全称时也能找到原先只登记了部分名称的客户。
            conditions.extend([
                position(column, key) > 0,
                and_(func.length(column) >= 2, position(literal(key), column) > 0),
            ])
            if len(search_terms(name)) > 1:
                conditions.append(keyword_contains(column, name))
            # 中文简称可能省略地域与中间字。保留至少三个字，前两个字连续匹配。
            # 例如「广东女企协」可找到「女企业家协会」。通配模式只来自汉字。
            if re.fullmatch(r"[\u3400-\u9fff]{3,8}", key) and not key.endswith(("公司", "集团")):
                part = key[min(len(key)-3, 2):]
                conditions.append(column.like("%" + part[:2] + "%" + "%".join(part[2:]) + "%"))
    return or_(false(), *conditions)


def _contacts(db, ids):
    result = defaultdict(list)
    if ids and contacts_ready(db):
        rows = db.query(ClientContactPerson.client_id, ClientContactPerson.contact_name).filter(
            ClientContactPerson.client_id.in_(ids), ClientContactPerson.is_active.is_(True),
        ).order_by(ClientContactPerson.position, ClientContactPerson.id)
        for owner, name in rows:
            result[owner].append(name)
    return result


def _signature(actor_id, exclude_id, keys, items):
    from routers.auth import SECRET_KEY
    # 确认仅对这次姓名组合、操作人、被编辑客户及实际重名档案集合有效。
    matches = sorted((item["id"], item["client_name"], item["client_short_name"])
                     for item in items if item["exact"])
    if not matches:
        return None
    payload = json.dumps([str(actor_id), str(exclude_id), keys, matches]).encode()
    return hmac.new(SECRET_KEY.encode(), b"client-duplicate:v1:" + payload, hashlib.sha256).hexdigest()


def check(db, actor_id, client_name, client_short_name, *, exclude_id=None, contact_names=(), exact_only=False):
    full, short = _key(client_name), _key(client_short_name)
    keys = {key for key in (full, short) if key}
    people = {_key(name) for name in contact_names if _key(name)}
    empty = dict(items=[], total=0, exact_count=0, confirmation=None)
    if not keys and not people:
        return empty
    postgres = db.get_bind().dialect.name == "postgresql"
    source = select(
        Client.id, Client.client_code, Client.client_name, Client.client_short_name, Client.client_manager,
        _db_key(Client.client_name, postgres).label("full_key"),
        _db_key(Client.client_short_name, postgres).label("short_key"),
    )
    if exclude_id:
        source = source.where(Client.id != exclude_id)
    if exact_only:
        source = source.where(or_(_db_key(Client.client_name, postgres).in_(keys),
                                  _db_key(Client.client_short_name, postgres).in_(keys)))
        rows = db.execute(source).all()
    else:
        clients = source.cte("clients_to_check").prefix_with("MATERIALIZED", dialect="postgresql")
        columns = (clients.c.full_key, clients.c.short_key)
        exact = or_(*(column.in_(keys) for column in columns))
        similar = _similar(columns, (client_name, client_short_name), postgres)
        contact = false()
        if people:
            contact = _db_key(clients.c.client_manager, postgres).in_(people)
            if contacts_ready(db):
                active = select(ClientContactPerson.client_id).where(
                    ClientContactPerson.client_id.is_not(None), ClientContactPerson.is_active.is_(True),
                )
                # 与档案展示保持一致，仅在没有在用联系人时回退到旧主联系人字段。
                contact = or_(and_(contact, clients.c.id.not_in(active)), clients.c.id.in_(
                    active.where(_db_key(ClientContactPerson.contact_name, postgres).in_(people))))
        # 所有重名项必须可见。联系人和近似名称只补足前 20 条候选。
        results = select(
            clients, exact.label("exact"), func.count().over().label("total"),
            func.row_number().over(order_by=(
                exact.desc(), contact.desc().nullslast(), clients.c.client_code, clients.c.id,
            )).label("rank"),
        ).where(or_(exact, similar, contact)).subquery()
        rows = db.execute(select(results).where(or_(results.c.exact, results.c.rank <= 20))
                          .order_by(results.c.rank)).all()
    if not rows:
        return empty
    linked = _contacts(db, [row.id for row in rows])
    items = []
    for row in rows:
        contacts = linked.get(row.id) or ([row.client_manager] if row.client_manager else [])
        reasons = []
        if full and full == row.full_key:
            reasons.append("客户全称相同")
        if short and short == row.short_key:
            reasons.append("客户简称相同")
        if not reasons:
            if short and short == row.full_key:
                reasons.append("填写的简称与已有全称相同")
            if full and full == row.short_key:
                reasons.append("填写的全称与已有简称相同")
        exact_match = bool(reasons)
        if people.intersection(_key(name) for name in contacts):
            reasons.append("客户联系人同名")
        items.append(dict(id=str(row.id), client_code=row.client_code, client_name=row.client_name,
                          client_short_name=row.client_short_name, contact_names=contacts, exact=exact_match,
                          reasons=reasons or ["客户名称相似"]))
    return dict(items=items, total=len(items) if exact_only else rows[0].total,
                exact_count=sum(item["exact"] for item in items),
                confirmation=_signature(actor_id, exclude_id, (full, short), items))


def lock_names(db, full, short):
    # 同一名称可落在全称或简称。先按统一顺序加事务锁，再独立查询，覆盖并发新增与改名。
    if db.get_bind().dialect.name == "postgresql":
        for name in sorted({_key(full), _key(short)} - {""}):
            db.execute(text("SELECT pg_advisory_xact_lock(26121801, hashtext(:name))"), {"name": name})


def require_confirmation(db, actor_id, full, short, confirmation, *, exclude_id=None):
    result = check(db, actor_id, full, short, exclude_id=exclude_id, exact_only=True)
    expected = result["confirmation"]
    if expected and not hmac.compare_digest(expected.encode(), (confirmation or "").encode()):
        raise HTTPException(409, dict(code="client_duplicate", message="存在重名客户，请核对已有档案后确认是否继续。", **result))
