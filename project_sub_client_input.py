"""各类项目录入子客户时复用客户管理档案。"""
def resolve(db, data):
    short_name = (data.get('sub_client_short_name') or '').strip()
    full_name = (data.get('sub_client_name') or '').strip()
    if data.get('sub_client_id') or not (short_name or full_name):
        return
    from crud import _resolve_or_create_project_sub_client
    data['sub_client_id'] = _resolve_or_create_project_sub_client(
        db, data.get('client_id'), short_name, full_name,
    )
