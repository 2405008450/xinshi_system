"""收款账户分组资料；公司账户沿用既有主体资料，个人账户独立持久化。"""
from uuid import UUID
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Response
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy import Column,Uuid,String,Integer,Text,JSON,DateTime,ForeignKey,inspect
from sqlalchemy.exc import IntegrityError
from models import Base
from database import get_db
from routers.auth import require_any_permission
from chat_time import now,api_time
import customer_statements as statements
import business_options as options
from invoice_parties import SUBJECTS,SubjectKey

AccountType=Literal['bank','wallet']
COMPANY_OPTIONS={'广州公司公账','深圳公司公账','上海公司公账','现金'}
REMOVED_ACCOUNT_OPTIONS={'公司淘宝店铺','淘宝店铺','淘宝店铺支付下单','赵震锋招商'}
PRESET_TYPES={'赵震锋招行':'bank','赵震锋工行':'bank','赵震锋农行':'bank','赵震锋中行':'bank',**dict.fromkeys(options.LUU_BANKS,'bank'),'LULU微信':'wallet','店铺公司微信':'wallet','公司（赵震锋）支付宝':'wallet'}
manage=require_any_permission('clients:write','finance:write')
router=APIRouter(prefix='/finance/collection-accounts',tags=['收款账户管理'])
read_choices=require_any_permission('projects:read','projects:write','finance:read','finance:write')


class PaymentAccountProfile(Base):
    __tablename__='finance_payment_account_profile'
    option_id=Column(Uuid,ForeignKey('business_option.id',ondelete='RESTRICT'),primary_key=True)
    account_type=Column(String(10),nullable=False)
    bank_name=Column(String(255),nullable=False,default='')
    account_name=Column(String(255),nullable=False,default='')
    account_number=Column(String(100),nullable=False,default='')
    notes=Column(Text,nullable=False,default='')
    attachments=Column(JSON,nullable=False,default=list)
    revision=Column(Integer,nullable=False,default=1)
    updated_by=Column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    updated_at=Column(DateTime(timezone=True),nullable=False,default=now)


class PersonalWrite(statements.CollectionAccountWrite):
    account_type:AccountType


class PersonalCreate(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1,max_length=50)
    account_type:AccountType
    @field_validator('name')
    @classmethod
    def valid_name(cls,value):return options.Add(name=value).name


def ready(db):
    options.ready(db)
    if not inspect(db.connection()).has_table(PaymentAccountProfile.__tablename__):raise HTTPException(503,'个人账户资料表尚未初始化')


def clean_attachments(data):
    import base64
    result=[];size=0
    for item in data.attachments:
        name=item.name.replace('\\','/').rsplit('/',1)[-1].strip()
        try:raw=base64.b64decode(item.content,validate=True)
        except ValueError as exc:raise HTTPException(422,'附件数据无效') from exc
        if not name or not raw or any(ord(char)<32 for char in name):raise HTTPException(422,'附件名称或内容无效')
        size+=len(raw)
        if size>statements.COLLECTION_ACCOUNT_LIMIT:raise HTTPException(422,'附件合计不得超过8MB')
        result.append(dict(name=name,content=item.content))
    return result


def personal_option(db,option_id,lock=False):
    query=db.query(options.BusinessOption).filter_by(id=option_id,kind='payment_account')
    row=(query.with_for_update().populate_existing() if lock else query).first()
    if not row or row.name in COMPANY_OPTIONS:raise HTTPException(404,'个人账户不存在')
    return row


@router.get('')
def overview(response:Response,db=Depends(get_db),user=Depends(manage)):
    ready(db);response.headers['Cache-Control']='no-store'
    rows=db.query(options.BusinessOption,PaymentAccountProfile.account_type).outerjoin(PaymentAccountProfile,PaymentAccountProfile.option_id==options.BusinessOption.id).filter(options.BusinessOption.kind=='payment_account').order_by(options.BusinessOption.created_at,options.BusinessOption.id).all()
    return dict(companies=[dict(subject_key=key,name=value[1]) for key,value in SUBJECTS.items()],personal=[dict(id=str(row.id),name=row.name,active=row.active,revision=row.revision,account_type=kind or PRESET_TYPES.get(row.name)) for row,kind in rows if row.name not in COMPANY_OPTIONS|REMOVED_ACCOUNT_OPTIONS],editable_environment=statements.private_statement_settings_available())


@router.get('/companies/{subject_key}')
def company_read(subject_key:SubjectKey,response:Response,db=Depends(get_db),user=Depends(manage)):
    statements.require_collection_account(db);response.headers['Cache-Control']='no-store'
    account,company=statements.statement_company_settings(db,subject_key)
    materials=db.get(statements.CollectionAccountMaterials,account.key) if account else None
    return dict(subject_key=subject_key,company=company,**statements.collection_account_value(account,materials))


@router.get('/statement-options')
def statement_options(response:Response,db=Depends(get_db),user=Depends(read_choices),include_companies:bool=False):
    from statement_collection_accounts import wallet_image
    ready(db);response.headers['Cache-Control']='no-store'
    rows=db.query(options.BusinessOption,PaymentAccountProfile).outerjoin(PaymentAccountProfile,PaymentAccountProfile.option_id==options.BusinessOption.id).filter(options.BusinessOption.kind=='payment_account',options.BusinessOption.active.is_(True)).order_by(options.BusinessOption.created_at,options.BusinessOption.id).all()
    items=[]
    if include_companies:
        for key,(_,name) in SUBJECTS.items():
            account,_=statements.statement_company_settings(db,key)
            available=statements.private_statement_settings_available() and bool(account and all(str(getattr(account,field) or '').strip() for field in statements.PAYMENT_ACCOUNT_FIELDS))
            items.append(dict(id='company:'+key,name=name,account_type='company',available=available))
    for option,profile in rows:
        if option.name in COMPANY_OPTIONS|REMOVED_ACCOUNT_OPTIONS:continue
        kind=profile.account_type if profile else PRESET_TYPES.get(option.name)
        available=bool(profile and (all(str(getattr(profile,field) or '').strip() for field in statements.PAYMENT_ACCOUNT_FIELDS) if kind=='bank' else wallet_image(profile)))
        items.append(dict(id=str(option.id),name=option.name,account_type=kind,available=available))
    items.append(dict(id='cash',name='现金',account_type='cash',available=True))
    return dict(items=items)


@router.put('/companies/{subject_key}')
def company_save(subject_key:SubjectKey,data:statements.CollectionAccountWrite,response:Response,db=Depends(get_db),user=Depends(manage)):
    statements.require_collection_account(db);attachments=clean_attachments(data)
    # 与原公司主体设置使用同一行及同一版本，保留已有印章和其他主体资料。
    _,default_company=statements.statement_company_settings(db)
    key='company' if SUBJECTS[subject_key][1]==default_company else subject_key
    try:
        account=db.query(statements.CustomerStatementSettings).filter_by(key=key).with_for_update().populate_existing().first()
        if data.revision!=(account.revision if account else 0):raise HTTPException(409,'公司账户资料已更新，请重新加载后编辑')
        if account is None:account=statements.CustomerStatementSettings(key=key,revision=0);db.add(account)
        for field in statements.PAYMENT_ACCOUNT_FIELDS:setattr(account,field,getattr(data,field).strip())
        account.revision+=1;account.updated_by=user.id;account.updated_at=now();db.flush()
        materials=db.get(statements.CollectionAccountMaterials,key)
        if materials is None:materials=statements.CollectionAccountMaterials(key=key);db.add(materials)
        materials.notes=data.notes.strip();materials.attachments=attachments;db.commit()
        return company_read(subject_key,response,db,user)
    except IntegrityError:
        db.rollback();raise HTTPException(409,'公司账户资料已更新，请重新加载后编辑')
    except Exception:db.rollback();raise


@router.post('/personal')
def personal_create(data:PersonalCreate,db=Depends(get_db),user=Depends(manage)):
    statements.require_private_statement_settings();ready(db)
    name=options.Add(name=data.name).name
    if name in COMPANY_OPTIONS:raise HTTPException(422,'公司账户请在公司账户信息维护，现金无需新增账户资料')
    try:
        row,created=options.add_one(db,user,'payment_account',name)
        if not created:raise HTTPException(409,'该名称已存在，请展开已有账户；停用账户需先恢复')
        profile=PaymentAccountProfile(option_id=row.id,account_type=data.account_type,updated_by=user.id)
        db.add(profile);db.commit()
        return dict(id=str(row.id),name=row.name,active=row.active,revision=row.revision,account_type=profile.account_type)
    except IntegrityError:db.rollback();raise HTTPException(409,'该账户已由其他人新增，请刷新')
    except Exception:db.rollback();raise


@router.get('/personal/{option_id}')
def personal_read(option_id:UUID,response:Response,db=Depends(get_db),user=Depends(manage)):
    statements.require_private_statement_settings();ready(db);response.headers['Cache-Control']='no-store'
    option=personal_option(db,option_id);row=db.get(PaymentAccountProfile,option_id)
    return dict(id=str(option_id),name=option.name,active=option.active,account_type=row.account_type if row else PRESET_TYPES.get(option.name),revision=row.revision if row else 0,
        **{field:getattr(row,field) if row else '' for field in (*statements.PAYMENT_ACCOUNT_FIELDS,'notes')},attachments=row.attachments if row else [],updated_at=api_time(row.updated_at) if row else None)


@router.put('/personal/{option_id}')
def personal_save(option_id:UUID,data:PersonalWrite,response:Response,db=Depends(get_db),user=Depends(manage)):
    statements.require_private_statement_settings();ready(db);attachments=clean_attachments(data)
    try:
        option=personal_option(db,option_id,lock=True)
        if not option.active:raise HTTPException(409,'该账户已停用，恢复后才能修改资料')
        row=db.query(PaymentAccountProfile).filter_by(option_id=option_id).with_for_update().populate_existing().first()
        if data.revision!=(row.revision if row else 0):raise HTTPException(409,'个人账户资料已更新，请重新加载后编辑')
        expected=row.account_type if row else PRESET_TYPES.get(option.name)
        if expected and data.account_type!=expected:raise HTTPException(422,'已确定的账户形式不能更改，请新增另一账户')
        if data.account_type=='wallet' and any(getattr(data,field).strip() for field in statements.PAYMENT_ACCOUNT_FIELDS):raise HTTPException(422,'微信／支付宝账户请在截图、附件与备注中填写资料')
        if row is None:row=PaymentAccountProfile(option_id=option_id,account_type=data.account_type,revision=0);db.add(row)
        for field in (*statements.PAYMENT_ACCOUNT_FIELDS,'notes'):setattr(row,field,getattr(data,field).strip())
        row.attachments=attachments;row.revision+=1;row.updated_by=user.id;row.updated_at=now();db.commit()
        return personal_read(option_id,response,db,user)
    except IntegrityError:db.rollback();raise HTTPException(409,'个人账户资料已更新，请重新加载后编辑')
    except Exception:db.rollback();raise
