"""各类项目录入子客户时复用客户管理档案。"""


def resolve_translation(db, data, form, previous=None):
    """笔译表单的简称和全称是只写字段，不传给项目 ORM。"""
    second = data.pop('second_sub_client_short_name', None)
    if not (second or form.sub_client_short_name or form.sub_client_name):
        return
    selected = {
        'client_id': data.get('client_id', getattr(previous, 'client_id', None)),
        'sub_client_id': data.get('sub_client_id'),
        'sub_client_short_name': form.sub_client_short_name,
        'sub_client_name': form.sub_client_name,
        'second_sub_client_short_name': second,
    }
    if second and 'sub_client_id' not in data and not (form.sub_client_short_name or form.sub_client_name):
        selected['sub_client_id'] = getattr(previous, 'sub_client_id', None)
    resolve(db, selected)
    if selected['sub_client_id']:
        data['sub_client_id'] = selected['sub_client_id']


def resolve(db, data):
    from crud import _resolve_or_create_project_sub_client
    from models import Client, SubClient
    from sub_client_hierarchy import get_first_level_parent, parent_id_for

    short_name = (data.get('sub_client_short_name') or '').strip()
    full_name = (data.get('sub_client_name') or '').strip()
    second = (data.pop('second_sub_client_short_name', None) or '').strip()
    root_id = data.get('client_id')
    if not data.get('sub_client_id') and (short_name or full_name):
        data['sub_client_id'] = _resolve_or_create_project_sub_client(db, root_id, short_name, full_name)
    if not second:
        return
    if not root_id or not data.get('sub_client_id'):
        raise ValueError('请先选择母客户并选择或填写一级子客户')
    # 与新建一级采用相同的锁顺序，避免并发登记同名的二级档案。
    if not db.query(Client.id).filter_by(id=root_id).with_for_update().first():
        raise ValueError('所选母客户不存在')
    selected_id = data['sub_client_id']
    if parent_id_for(db, selected_id):
        saved = db.query(SubClient).filter_by(id=selected_id, parent_client_id=root_id).first()
        if not saved or saved.client_short_name.strip() != second:
            raise ValueError('二级子客户资料已变化，请重新选择')
        return
    upper = get_first_level_parent(db, selected_id, root_id=root_id, lock=True)
    data['sub_client_id'] = _resolve_or_create_project_sub_client(
        db, root_id, second, upper=upper,
    )
