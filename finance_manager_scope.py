"""财务主表与单据的客户经理筛选。

basis='customer'（默认）：按客户/子客户主负责关系筛选，项目登记经理保持独立。
basis='project'：按项目当前登记的客户经理筛选，只显示登记经理为所选人员的项目。
"""

def _project_basis_fields(db,user,manager_ids,only_mine):
    from models import AppUser
    ids={str(uid) for uid in manager_ids} if isinstance(manager_ids,list) else set()
    if only_mine and not ids:ids={str(user.id)}
    if not ids:return {}
    people=db.query(AppUser).filter(AppUser.id.in_(list(ids))).all()
    names=sorted({str(value).strip() for person in people for value in (person.full_name,person.username) if value and str(value).strip()})
    return {'finance_manager_ids':{'value':{'ids':sorted(ids),'names':names}}}

def manager_fields(db,user,manager_ids=None,only_mine=False,client_manager=None,basis='customer'):
    if basis=='project' and client_manager and not (manager_ids or only_mine):
        return {'finance_manager_ids':{'value':{'ids':[],'names':[client_manager]}}}
    if basis=='project' and (manager_ids or only_mine):
        return _project_basis_fields(db,user,manager_ids,only_mine)
    from client_primary_managers import owned_scopes
    scope=owned_scopes(db,user,manager_ids,only_mine,client_manager)
    return {'finance_primary_scope':{'value':scope}} if scope is not None else {}
