"""对账单显示偏好：只改变输出，不改客户档案或项目金额。"""
from copy import deepcopy
import re


def month_label(data):
    """对外月份文案，不改变原始账期、月份关联或自定义说明。"""
    raw=str(data.get('month') or '')
    clean=re.sub(r'[（(]合并(?:账期|账单)[）)]|合并账单|未分账期','',raw).strip(' ·、')
    matches=list(re.finditer(r'(\d{4})-(0[1-9]|1[0-2])',clean))
    rest=re.sub(r'\d{4}-(?:0[1-9]|1[0-2])|第\s*\d+\s*期|[\s·、,，/]+','',clean)
    if rest:return clean
    months=sorted({match.group() for match in matches} or set(data.get('months') or []))
    if not months:return clean
    groups={}
    for value in months:
        if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',value):return clean
        year,month=value.split('-');groups.setdefault(year,[]).append(int(month))
    def compact():
        labels=[]
        for year,values in groups.items():
            consecutive=len(values)>1 and values[-1]-values[0]+1==len(values)
            text=f'{values[0]}-{values[-1]}' if consecutive else '、'.join(map(str,values))
            labels.append(f'{year}年{text}'+('月份' if len(values)>=3 else '月'))
        return '、'.join(labels)
    periods=data.get('billing_periods') or []
    if periods and any(item.get('period_number') for item in periods):
        numbers={item.get('period_number') for item in periods}
        if len(numbers)==1:return compact()+f' · 第{next(iter(numbers))}期'
        return '、'.join(month_label({'month':item['month']})+(f" · 第{item['period_number']}期" if item.get('period_number') else '') for item in periods)
    numbers=set(re.findall(r'第\s*(\d+)\s*期',clean))
    if len(numbers)==1:return compact()+f' · 第{next(iter(numbers))}期'
    if numbers:return clean
    return compact()


def display(data,client_name_mode=None,sub_client_display=None):
    result=deepcopy(data)
    from translation_certificate_rates import CLIENT
    if (result.get('module') or 'translation') == 'translation' and (result.get('client_short_name') or '').strip() == CLIENT:
        result['student_statement'] = True
    mode=client_name_mode or result.get('client_name_mode','full')
    child_mode=sub_client_display or result.get('sub_client_display','header')
    result.update(client_name_mode=mode,sub_client_display=child_mode)
    result.setdefault('client_full_name',result.get('client_name',''))
    result['client_name']='' if mode=='hidden' else (result.get('client_short_name') or result['client_full_name']) if mode=='short' else result['client_full_name']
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


def field_visible(data,key):return key not in (data.get('hidden_columns') or [])


def billing_label(data):
    from customer_statements import tax_label
    return '　'.join(filter(None,[('账单月份：'+month_label(data)) if field_visible(data,'billing_month') else '',tax_label(data) if field_visible(data,'tax_label') else '']))
