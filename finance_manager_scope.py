"""财务主表与单据按客户主负责关系筛选，项目登记经理保持独立。"""

def manager_fields(db,user,manager_ids=None,only_mine=False,client_manager=None):
    from client_primary_managers import owned_scopes
    scope=owned_scopes(db,user,manager_ids,only_mine,client_manager)
    return {'finance_primary_scope':{'value':scope}} if scope is not None else {}
