"""批量补齐项目列表的客户简称层级，不改变项目关联的末级客户 ID。"""
from sqlalchemy.orm import aliased

from models import Client, SubClient
from sub_client_hierarchy import SubClientHierarchy, ready


def attach_client_name_paths(db, projects):
    sub_ids = {row.sub_client_id for row in projects if row.sub_client_id}
    paths = {}
    if sub_ids:
        parent = aliased(SubClient)
        query = db.query(
            SubClient.id, Client.client_short_name, Client.client_name,
            SubClient.client_short_name, SubClient.client_name,
        ).join(Client, Client.id == SubClient.parent_client_id)
        hierarchy_ready = ready(db)
        if hierarchy_ready:
            query = query.add_columns(parent.client_short_name, parent.client_name).outerjoin(
                SubClientHierarchy, SubClientHierarchy.sub_client_id == SubClient.id,
            ).outerjoin(parent, parent.id == SubClientHierarchy.parent_sub_client_id)
        for values in query.filter(SubClient.id.in_(sub_ids)).all():
            sub_id, root_short, root_full, leaf_short, leaf_full, *upper = values
            names = [root_short or root_full]
            if upper:
                names.append(upper[0] or upper[1])
            names.append(leaf_short or leaf_full)
            paths[sub_id] = [str(name).strip() for name in names if name and str(name).strip()]
    for row in projects:
        row.client_name_path = paths.get(row.sub_client_id, [])
