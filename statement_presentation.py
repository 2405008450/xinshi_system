"""对账单显示偏好：只改变输出，不改客户档案或项目金额。"""
from copy import deepcopy


def display(data,client_name_mode=None,sub_client_display=None):
    result=deepcopy(data)
    mode=client_name_mode or result.get('client_name_mode','full')
    child_mode=sub_client_display or result.get('sub_client_display','header')
    result.update(client_name_mode=mode,sub_client_display=child_mode)
    result.setdefault('client_full_name',result.get('client_name',''))
    result['client_name']=(result.get('client_short_name') or result['client_full_name']) if mode=='short' else result['client_full_name']
    result.setdefault('sub_client_original_name',result.get('sub_client_name'))
    result.setdefault('presentation_original',{'title':result.get('title')})
    result.update(result['presentation_original'])
    for row in result.get('rows',[]):
        row.setdefault('sub_client_original_name',row.get('sub_client_name'))
        row.setdefault('presentation_original',{key:row.get(key) for key in ('project_name','remarks','language_pair','customer_order_no','origin_client_name')})
        row.update(row['presentation_original'])
    names=list(dict.fromkeys(filter(None,[result.get('sub_client_original_name'),*[row.get('sub_client_original_name') for row in result.get('rows',[])]])))
    result['sub_client_name']='、'.join(names) if child_mode=='header' else None
    if child_mode=='hidden':
        result['sub_client_code']=None
        def remove(value):
            if not isinstance(value,str):return value
            for name in sorted(names,key=len,reverse=True):value=value.replace(name,'')
            return value.strip(' ·、|/-')
        result['title']=remove(result.get('title'))
        for row in result.get('rows',[]):
            for key in row['presentation_original']:row[key]=remove(row.get(key))
    for row in result.get('rows',[]):row['sub_client_name']=row.get('sub_client_original_name') if child_mode=='column' else None
    return result


def enrich(db,client_id,data,client_name_mode=None,sub_client_display=None):
    from models import Client
    from statement_branding import read
    from customer_statements import COMPANY_KEYS,COMPANY
    result=dict(data)
    client=db.get(Client,client_id) if db is not None else None
    result.setdefault('client_full_name',result.get('client_name') or (client.client_name if client else ''))
    result['client_short_name']=result.get('client_short_name') or (client.client_short_name if client else '')
    if db is not None and not result.get('logo_image'):result['logo_image']=read(db,COMPANY_KEYS.get(result.get('company'),COMPANY_KEYS[COMPANY]))['logo_image']
    return display(result,client_name_mode,sub_client_display)
