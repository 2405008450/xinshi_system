"""@所有人仅展开当前会话的有效成员；不隐式扩大访问范围。"""
from fastapi import HTTPException
from models import AppUser, ChatDirectMember
from chat_access_service import member_ids


def member_departments(db, members):
    """候选菜单与发送时共用主部门、历史别名和兼任部门，只查询本会话人员。"""
    if not members:
        return {}
    from department_service import alias_map
    from department_models import Department, DepartmentMember
    from organization_service import ready
    aliases = alias_map(db)
    groups = {}
    for uid, primary in db.query(AppUser.id, AppUser.department).filter(
        AppUser.id.in_(members), AppUser.is_active.is_(True), AppUser.is_deleted.is_not(True)
    ):
        name = (primary or '').strip()
        groups[uid] = {aliases.get(name, name)} if name else set()
    if groups and ready(db):
        for uid, name in db.query(DepartmentMember.user_id, Department.name).join(
            Department, Department.id == DepartmentMember.department_id
        ).filter(DepartmentMember.user_id.in_(groups.keys())):
            groups[uid].add(name)
    return {uid: sorted(names) for uid, names in groups.items() if names}


def department_metadata(departments, explicit):
    # 撤回再编辑时保留原选择，不能把部门展开后的名单当作个人邀请。
    if not departments:
        return {}
    return {'mention_departments': sorted(set(departments)),
            'explicit_mention_ids': sorted({str(uid) for uid in explicit})}


def department_recipients(db, members, sender, departments):
    if not departments:
        return set()
    selected = set(departments)
    return {uid for uid, names in member_departments(db, members - {sender.id}).items()
            if selected.intersection(names)}


def resolve_mentions(db, kind, conversation_id, sender, explicit=(), mention_all=False, mention_managers=False, mention_departments=()):
    requested = set(explicit or ()) - {sender.id}
    if not requested and not mention_all and not mention_managers and not mention_departments:
        return []
    if kind == 'direct':
        members = {uid for uid, in db.query(ChatDirectMember.user_id).filter_by(conversation_id=conversation_id)}
    elif mention_departments:
        # 不能用旧的成员缓存将已退群的部门人员重新邀请入群。
        from chat_access_service import MEMBERS
        model, column = MEMBERS[kind]
        members = {uid for uid, in db.query(model.user_id).filter(column == conversation_id)}
    else:
        members = member_ids(db, kind, conversation_id)
    if kind == 'direct' and not requested.issubset(members):
        raise HTTPException(422, '只能提及当前会话成员')
    if mention_managers:
        requested |= (manager_role_user_ids(db) & members) - {sender.id}
    requested |= department_recipients(db, members, sender, mention_departments)
    if mention_all:
        requested |= members - {sender.id}
    if kind in ('annotation','translation'):
        from annotation_chat_service import project_chat_eligible_ids
        active_ids = project_chat_eligible_ids(db, requested, allow_annotation_department=True)
    else:
        active_ids = {uid for uid, in db.query(AppUser.id).filter(
            AppUser.id.in_(requested), AppUser.is_active.is_(True),
        )} if requested else set()
    if not (set(explicit or ()) - {sender.id}).issubset(active_ids):
        raise HTTPException(422, '被提及用户不存在或已停用')
    return sorted(active_ids, key=str)


def manager_role_user_ids(db):
    """客户经理职责沿用客户专员人员池；只选择启用且未删除的账号。"""
    from models import Role,UserRole
    return {uid for uid, in db.query(AppUser.id).join(UserRole,UserRole.user_id==AppUser.id).join(Role,Role.id==UserRole.role_id).filter(
        Role.role_name.in_(['项目经理','客户经理','客户专员']),AppUser.is_active.is_(True),AppUser.is_deleted.is_not(True)).distinct()}
