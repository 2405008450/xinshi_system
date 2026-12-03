"""从筛选后的完整项目集合生成客户候选，不受列表分页影响。"""
def customer_options(projects,rows=None):
    if rows is not None:
        ids={str(row.get('root_id') or row.get('id')) for row in rows}|{str(row.get('id')) for row in rows}
        projects=[project for project in projects if str(project.id) in ids]
    clients={};children={}
    for project in projects:
        child=project.sub_client
        client=project.client or (child.parent_client if child else None)
        if client:
            clients[str(client.id)]=dict(id=str(client.id),name=client.client_name or '',short_name=client.client_short_name or '',code=client.client_code or '')
        if child:
            children[str(child.id)]=dict(id=str(child.id),name=child.client_name or '',short_name=child.client_short_name or '',code=child.sub_client_code or '',parent_client_id=str(child.parent_client_id))
    key=lambda item:((item['short_name'] or item['name']).casefold(),item['id'])
    return dict(clients=sorted(clients.values(),key=key),sub_clients=sorted(children.values(),key=key))
