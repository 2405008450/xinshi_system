"""共用业务选项：服务端持久化、停用保留历史、按业务权限管理。"""
import unicodedata
from uuid import UUID,uuid4,uuid5,NAMESPACE_URL
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import BaseModel,Field,field_validator
from sqlalchemy import Column,Uuid,String,Boolean,Integer,DateTime,ForeignKey,UniqueConstraint,Index,inspect
from sqlalchemy.exc import IntegrityError
from models import Base
from database import get_db
from routers.auth import get_current_user
from permission_service import user_has_permission
from chat_time import now,api_time

Kind=Literal['payment_account','consultation_failure_reason']
LUU_BANKS=('LUU中行','LUU招行')
DEFAULTS={
 'payment_account':['广州公司公账','深圳公司公账','上海公司公账','赵震锋招行','赵震锋工行','赵震锋农行','赵震锋中行',*LUU_BANKS,'LULU微信','店铺公司微信','公司（赵震锋）支付宝','现金'],
 'consultation_failure_reason':['价格高','反应慢','处理速度不符合客户要求','无法满足客户要求','自动放弃','已找其他公司','对信实不满意','一次跟进客户未回应','多次跟进客户未回应','自定义添加'],
}
READ={'payment_account':('projects:read','projects:write','finance:read','finance:write'),'consultation_failure_reason':('consultations:read','consultations:write','clients:read','clients:write')}
WRITE={'payment_account':('projects:write','finance:write'),'consultation_failure_reason':('consultations:write','clients:write')}
MANAGE={'payment_account':('finance:write',),'consultation_failure_reason':('consultations:write','clients:write')}

class BusinessOption(Base):
    __tablename__='business_option'
    id=Column(Uuid,primary_key=True,default=uuid4)
    kind=Column(String(40),nullable=False)
    name=Column(String(100),nullable=False)
    normalized_name=Column(String(400),nullable=False)
    active=Column(Boolean,nullable=False,default=True)
    builtin=Column(Boolean,nullable=False,default=False)
    revision=Column(Integer,nullable=False,default=1)
    created_by=Column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    creator_name=Column(String(255),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,default=now)
    updated_at=Column(DateTime(timezone=True),nullable=False,default=now)
    __table_args__=(UniqueConstraint('kind','normalized_name',name='uq_business_option_kind_name'),Index('ix_business_option_kind_active','kind','active'))

class BusinessOptionEvent(Base):
    __tablename__='business_option_event'
    id=Column(Uuid,primary_key=True,default=uuid4)
    option_id=Column(Uuid,ForeignKey('business_option.id',ondelete='RESTRICT'),nullable=False,index=True)
    action=Column(String(20),nullable=False)
    actor_id=Column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    actor_name=Column(String(255),nullable=False)
    operated_at=Column(DateTime(timezone=True),nullable=False,default=now)

def normalize(value):return ' '.join(unicodedata.normalize('NFKC',value).split()).casefold()
def builtin_id(kind,key):return uuid5(NAMESPACE_URL,'xinshi:business-option:'+kind+':'+key)
def permitted(db,user,permissions):return any(user_has_permission(db,user.id,code) for code in permissions)
def require(db,user,kind,permissions):
    if not user.is_active or user.is_deleted or not permitted(db,user,permissions[kind]):raise HTTPException(403,'没有维护该业务选项的权限')
def ready(db):
    if not all(inspect(db.connection()).has_table(model.__tablename__) for model in (BusinessOption,BusinessOptionEvent)):raise HTTPException(503,'共用业务选项尚未初始化，请联系管理员')
def serialize(row):return dict(id=str(row.id),name=row.name,active=row.active,builtin=row.builtin,revision=row.revision,created_by=str(row.created_by) if row.created_by else None,creator_name=row.creator_name,created_at=api_time(row.created_at),updated_at=api_time(row.updated_at))
def event(db,row,user,action):db.add(BusinessOptionEvent(option_id=row.id,action=action,actor_id=user.id,actor_name=user.full_name or user.username))

def seed_defaults(connection):
    """只初始化新建字典表的预置选项；可重复执行，不改既有选项状态。"""
    from sqlalchemy import select
    for kind,names in DEFAULTS.items():
        for name in names:
            key=normalize(name)
            if connection.execute(select(BusinessOption.id).where(BusinessOption.kind==kind,BusinessOption.normalized_name==key)).first():continue
            connection.execute(BusinessOption.__table__.insert().values(id=builtin_id(kind,key),kind=kind,name=name,normalized_name=key,active=True,builtin=True,revision=1,creator_name='系统预置',created_at=now(),updated_at=now()))

class Add(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    @field_validator('name')
    @classmethod
    def valid(cls,value):
        value=value.strip()
        if not value or any(ord(char)<32 for char in value) or value=='__add_payment_account__':raise ValueError('请填写有效的选项名称')
        return value
class Import(BaseModel):
    names:list[Add]=Field(min_length=1,max_length=200)
class Change(BaseModel):
    revision:int=Field(ge=1)
    active:bool

def add_one(db,user,kind,name,action='create'):
    if kind=='payment_account' and len(name)>50:raise HTTPException(422,'账户名称最多50字')
    key=normalize(name)
    row=db.query(BusinessOption).filter_by(kind=kind,normalized_name=key).first()
    if row:return row,False
    try:
        with db.begin_nested():
            row=BusinessOption(kind=kind,name=name,normalized_name=key,creator_name=user.full_name or user.username,created_by=user.id)
            db.add(row);db.flush();event(db,row,user,action)
        return row,True
    except IntegrityError:
        row=db.query(BusinessOption).filter_by(kind=kind,normalized_name=key).one()
        return row,False

router=APIRouter(prefix='/business-options',tags=['共用业务选项'])

@router.get('/{kind}')
def listing(kind:Kind,include_inactive:bool=False,db=Depends(get_db),user=Depends(get_current_user)):
    require(db,user,kind,READ);ready(db)
    can_manage=permitted(db,user,MANAGE[kind]);query=db.query(BusinessOption).filter_by(kind=kind)
    if include_inactive and not can_manage:raise HTTPException(403,'无权查看停用选项管理')
    # 既有环境的下拉按名称保存付款。仅补未初始化的银行选项，保留管理员的停用状态，
    # 不在读取时写库，也不向管理列表提供不存在的记录。
    banks={normalize(name):name for name in LUU_BANKS} if kind=='payment_account' and not include_inactive else {}
    if banks:
        query=query.filter(BusinessOption.active.is_(True) | BusinessOption.normalized_name.in_(tuple(banks)))
    elif not include_inactive:
        query=query.filter_by(active=True)
    rows=query.order_by(BusinessOption.created_at,BusinessOption.id).all()
    items=[]
    for row in rows:
        name=banks.pop(row.normalized_name,row.name)
        if include_inactive or row.active:
            items.append(dict(serialize(row),name=name))
    for key,name in banks.items():
        items.append(serialize(BusinessOption(id=builtin_id(kind,key),name=name,active=True,builtin=True,
                                             revision=0,creator_name='系统预置')))
    return {'items':items,'can_add':permitted(db,user,WRITE[kind]),'can_manage':can_manage}

@router.post('/{kind}')
def create(kind:Kind,data:Add,db=Depends(get_db),user=Depends(get_current_user)):
    require(db,user,kind,WRITE);ready(db);row,created=add_one(db,user,kind,data.name)
    if not row.active:raise HTTPException(409,'该选项已停用，请由有管理权限的人员恢复；不会自动启用')
    db.commit();db.refresh(row);return serialize(row)

@router.post('/{kind}/import')
def import_local(kind:Kind,data:Import,db=Depends(get_db),user=Depends(get_current_user)):
    require(db,user,kind,WRITE);ready(db);imported=retained=inactive=0
    for item in data.names:
        row,created=add_one(db,user,kind,item.name,'import')
        if not row.active:inactive+=1
        elif created:imported+=1
        else:retained+=1
    db.commit();return {'imported':imported,'retained':retained,'inactive':inactive}

@router.patch('/{kind}/{option_id}')
def change(kind:Kind,option_id:UUID,data:Change,db=Depends(get_db),user=Depends(get_current_user)):
    require(db,user,kind,MANAGE);ready(db)
    row=db.query(BusinessOption).filter_by(id=option_id,kind=kind).with_for_update().first()
    if not row:raise HTTPException(404,'选项不存在')
    if row.revision!=data.revision:raise HTTPException(409,'选项已被其他人修改，请刷新重试')
    if row.active!=data.active:row.active=data.active;row.revision+=1;row.updated_at=now();event(db,row,user,'enable' if data.active else 'disable')
    db.commit();db.refresh(row);return serialize(row)

@router.get('/{kind}/{option_id}/history')
def history(kind:Kind,option_id:UUID,db=Depends(get_db),user=Depends(get_current_user)):
    require(db,user,kind,MANAGE);ready(db)
    if not db.query(BusinessOption).filter_by(id=option_id,kind=kind).first():raise HTTPException(404,'选项不存在')
    rows=db.query(BusinessOptionEvent).filter_by(option_id=option_id).order_by(BusinessOptionEvent.operated_at.desc()).all()
    return {'items':[dict(id=str(row.id),action=row.action,actor_name=row.actor_name,operated_at=api_time(row.operated_at)) for row in rows]}
