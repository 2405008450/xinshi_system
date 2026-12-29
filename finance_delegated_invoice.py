"""发票总窗口的代开发票项目，角色/部门限制不接受管理员身份绕过。"""
from department_utils import ADMIN_DEPARTMENT_NAMES
from decimal import Decimal
from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Column, Uuid, String, Text, Numeric, Integer, DateTime, JSON, Index, ForeignKey, inspect, update
from sqlalchemy.exc import IntegrityError
from models import Base, AppUser
from database import get_db
from routers.auth import get_current_user
from chat_time import now, api_time

Module = Literal['translation','interpretation','annotation','recruitment','development']

class DelegatedInvoice(Base):
    __tablename__ = 'finance_delegated_invoice'
    id = Column(Uuid, primary_key=True)
    module = Column(String(24), nullable=False)
    buyer = Column(JSON, nullable=False)
    amount = Column(Numeric(18,2), nullable=False)
    currency = Column(String(3), nullable=False)
    service = Column(String(500), nullable=False)
    invoice_notes = Column(Text, nullable=False)
    delegation_notes = Column(Text, nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    actor_id = Column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    actor_name = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
    history = Column(JSON, nullable=False)
    __table_args__ = (Index('ix_delegated_invoice_module_time','module','updated_at'),)

def allowed(db, user):
    if not user or not user.is_active or user.is_deleted:
        return False
    from crud import get_user_roles_with_role_names
    if set(get_user_roles_with_role_names(db,user.id)) & {'客户专员','销售专员','销售'}:
        return True
    from organization_service import department_condition
    return bool(db.query(AppUser.id).filter(AppUser.id==user.id,department_condition(db,ADMIN_DEPARTMENT_NAMES)).first())

def authorize(db=Depends(get_db), user=Depends(get_current_user)):
    if not allowed(db,user):
        raise HTTPException(403,'仅客户专员、销售专员和行政与财务部可查看或维护代开发票')
    return user

def ready(db):
    if not inspect(db.connection()).has_table(DelegatedInvoice.__tablename__):
        raise HTTPException(503,'代开发票存储尚未初始化')

class Buyer(BaseModel):
    name: str = Field(min_length=1,max_length=255)
    tax_number: str = Field(default='',max_length=100)
    address: str = Field(default='',max_length=500)
    phone: str = Field(default='',max_length=100)
    bank: str = Field(default='',max_length=255)
    account: str = Field(default='',max_length=100)
    email: str = Field(default='',max_length=255)
    @field_validator('name')
    @classmethod
    def name_required(cls,value):
        if not value.strip(): raise ValueError('请填写对方发票抬头')
        return value.strip()

class InvoiceWrite(BaseModel):
    id: UUID
    module: Module
    revision: int = Field(default=0,ge=0)
    buyer: Buyer
    amount: Decimal = Field(gt=0,max_digits=18,decimal_places=2)
    currency: str = Field(pattern=r'^[A-Z]{3}$')
    service: str = Field(min_length=1,max_length=500)
    invoice_notes: str = Field(default='',max_length=10000)
    delegation_notes: str = Field(default='',max_length=10000)
    @field_validator('service')
    @classmethod
    def service_required(cls,value):
        if not value.strip(): raise ValueError('请填写服务项目')
        return value.strip()

def serialize(row):
    return dict(id=str(row.id),module=row.module,buyer=row.buyer,amount=str(row.amount),currency=row.currency,service=row.service,invoice_notes=row.invoice_notes,delegation_notes=row.delegation_notes,revision=row.revision,actor_name=row.actor_name,created_at=api_time(row.created_at),updated_at=api_time(row.updated_at),history=row.history)

router=APIRouter(prefix='/finance-delegated-invoices',tags=['代开发票'])

@router.get('/capability')
def capability(db=Depends(get_db),user=Depends(get_current_user)):
    return {'allowed':allowed(db,user)}

@router.get('')
def listing(module:Module,keyword:str='',skip:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),db=Depends(get_db),user=Depends(authorize)):
    ready(db)
    query=db.query(DelegatedInvoice).filter_by(module=module)
    from search_matching import keyword_any
    fields=[*(DelegatedInvoice.buyer[key].as_string() for key in Buyer.model_fields),DelegatedInvoice.service,DelegatedInvoice.invoice_notes,DelegatedInvoice.delegation_notes,DelegatedInvoice.actor_name]
    query=query.filter(keyword_any(fields,keyword))
    total=query.count()
    rows=query.order_by(DelegatedInvoice.updated_at.desc(),DelegatedInvoice.id).offset(skip).limit(limit).all()
    return {'items':[serialize(row) for row in rows],'total':total}

@router.post('')
def save(data:InvoiceWrite,db=Depends(get_db),user=Depends(authorize)):
    ready(db)
    model=DelegatedInvoice
    row=db.get(model,data.id)
    values=data.model_dump(exclude={'id','revision'},mode='json')
    actor=user.full_name or user.username
    stamp=now()
    event={**values,'actor_name':actor,'operated_at':api_time(stamp).isoformat()}
    if row:
        if row.module!=data.module: raise HTTPException(409,'代开发票所属项目类型不一致')
        if data.revision==0:
            if all(str(getattr(row,key))==str(value) for key,value in values.items() if key!='amount') and row.amount==data.amount:
                return serialize(row)
            raise HTTPException(409,'该新增标识已经使用，请重新打开新增窗口')
        result=db.execute(update(model).where(model.id==data.id,model.revision==data.revision).values(**{**values,'amount':data.amount},revision=data.revision+1,actor_id=user.id,actor_name=actor,updated_at=stamp,history=[*(row.history or []),event]))
        if result.rowcount!=1: db.rollback(); raise HTTPException(409,'记录已被他人修改，请重新加载后再编辑')
    else:
        if data.revision: raise HTTPException(404,'代开发票项目不存在')
        row=model(id=data.id,**{**values,'amount':data.amount},revision=1,actor_id=user.id,actor_name=actor,created_at=stamp,updated_at=stamp,history=[event])
        db.add(row)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,'记录已提交，请重新查询核对')
    db.expire_all()
    return serialize(db.get(model,data.id))
