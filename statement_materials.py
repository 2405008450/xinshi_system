"""正式单据保存所需资料与开发环境的显示脱敏分离。只在业务生成事务中补齐。"""
from copy import deepcopy
from fastapi import HTTPException

FIELDS = ('bank_name', 'account_name', 'account_number', 'stamp_image')
VERIFIED = 'company_materials_verified'
LABELS = {'bank_name':'开户行', 'account_name':'账户名', 'account_number':'收款账号', 'stamp_image':'印章'}


def present(value):
    return isinstance(value,str) and bool(value.strip())


def hydrate(db, fields, *, special=False):
    """普通新单采用最新公司资料；特殊结算保留完整的单据专用资料。"""
    import customer_statements as source
    from statement_subjects import subject_key
    before=deepcopy(fields)
    if special and all(present(fields.get(name)) for name in FIELDS):return {}
    explicit=fields.get('subject_key')
    key=explicit if explicit in source.SUBJECTS else subject_key(fields.get('company'))
    if key is None:
        raise HTTPException(422,'无法确定收款公司，请先选择广州、深圳或上海对账单主体，再生成对账单')
    settings,company=source.statement_company_settings(db,key)
    if settings is not None:db.refresh(settings)
    configured={name:getattr(settings,name,None) if settings else None for name in FIELDS}
    if special:
        bank_fields=source.PAYMENT_ACCOUNT_FIELDS
        supplied=[name for name in bank_fields if present(fields.get(name))]
        if 0<len(supplied)<len(bank_fields) and any(fields[name]!=configured[name] for name in supplied):
            raise HTTPException(422,'本份特殊结算对账单的专用收款账户未填写完整，请补全开户行、账户名和账号，避免混用公司账户')
        values={name:fields.get(name) if present(fields.get(name)) else configured[name] for name in FIELDS}
    else:
        values=configured
    missing=[LABELS[name] for name in FIELDS if not present(values[name])]
    if missing:
        raise HTTPException(422,f'{company}的对账单资料不完整：缺少{"、".join(missing)}。请在财务设置中补全后再生成；本次未生成缺资料的对账单')
    fields.update(values,company=company,subject_key=key)
    return {name:{'before':before.get(name),'after':fields.get(name)} for name in (*FIELDS,'company','subject_key') if before.get(name)!=fields.get(name)}


def translation_boards(db,payload,board_ids):
    changes=[]
    for board in payload.get('boards',[]):
        if board['id'] not in board_ids or board.get('status')=='void':continue
        updated=hydrate(db,board['fields'],special=board.get('settlement_scope')=='special')
        board[VERIFIED]=True
        if updated:changes.append({'board_id':board['id'],'fields':updated})
    return changes


def business_boards(db,ws,board_ids):
    changes=[]
    for board in ws.get('boards',[]):
        if board['id'] not in board_ids or board.get('status')!='active':continue
        statement=board['statement']
        fields={**statement.get('settings',{}),**{name:statement.get(name) for name in ('company','subject_key','stamp_image')}}
        updated=hydrate(db,fields,special=board.get('mode')=='special')
        statement.update({name:fields[name] for name in ('company','subject_key','stamp_image')})
        statement['settings']={name:fields[name] for name in ('bank_name','account_name','account_number')}
        statement['private_settings_available']=True
        board[VERIFIED]=statement[VERIFIED]=True
        if updated:changes.append({'board_id':board['id'],'fields':updated})
    return changes


def redact_unverified(value):
    """已核验的正式单据可读取；其他开发环境资料继续脱敏。"""
    import customer_statements as source
    def visit(item):
        if isinstance(item,list):return [visit(child) for child in item]
        if not isinstance(item,dict):return item
        if item.get(VERIFIED) is True:return deepcopy(item)
        result={name:visit(child) for name,child in item.items() if name not in source.PRIVATE_STATEMENT_FIELDS and name!='personal_collection_account'}
        if 'private_settings_available' in item:
            result.update(private_settings_available=False,settings={},stamp_image=None)
        return result
    return visit(value)


def redact_business(value):
    import customer_statements as source
    return value if source.private_statement_settings_available() else redact_unverified(value)
