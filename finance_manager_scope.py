"""财务主表与单据的客户经理筛选。

basis='customer'（默认）：按客户/子客户主负责关系筛选，项目登记经理保持独立。
basis='project'：按项目当前登记的客户经理筛选，只显示登记经理为所选人员的项目。
basis='either'：客户主负责人或项目登记经理任一匹配，同一项目只返回一次。
"""

def _project_basis_fields(db,user,manager_ids,only_mine):
    from models import AppUser
    from uuid import UUID
    ids={str(uid) for uid in manager_ids} if isinstance(manager_ids,list) else set()
    if only_mine and not ids:ids={str(user.id)}
    if not ids:return {}
    people=db.query(AppUser).filter(AppUser.id.in_([UUID(uid) for uid in ids])).all()
    names=sorted({str(value).strip() for person in people for value in (person.full_name,person.username) if value and str(value).strip()})
    return {'finance_manager_ids':{'value':{'ids':sorted(ids),'names':names}}}

def manager_fields(db,user,manager_ids=None,only_mine=False,client_manager=None,basis='customer',excluded_customers=''):
    fields=_manager_fields(db,user,manager_ids,only_mine,client_manager,basis)
    if excluded_customers:
        fields['finance_excluded_customers']={'value':excluded_customers}
    return fields


def _manager_fields(db,user,manager_ids,only_mine,client_manager,basis):
    from client_primary_managers import owned_scopes
    if basis in ('project','either'):
        if client_manager and not (manager_ids or only_mine):
            from models import AppUser
            from search_matching import keyword_any
            people=db.query(AppUser).filter(keyword_any([AppUser.full_name,AppUser.username],client_manager)).all()
            fields={'finance_manager_ids':{'value':{'ids':[str(person.id) for person in people],
                'names':list(dict.fromkeys([client_manager,*[name for person in people for name in (person.full_name,person.username) if name]]))}}}
        else:fields=_project_basis_fields(db,user,manager_ids,only_mine)
        if basis=='project':return fields
        scope=owned_scopes(db,user,manager_ids,only_mine,client_manager)
        if scope is None:return {}
        return {'finance_manager_either':{'value':{'scope':scope,'project':fields['finance_manager_ids']['value']}}}
    scope=owned_scopes(db,user,manager_ids,only_mine,client_manager)
    return {'finance_primary_scope':{'value':scope}} if scope is not None else {}
