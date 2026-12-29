"""四类项目按客户记录追加式追款跟进，保留跟进人与录入人。"""
from uuid import UUID,uuid4
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import AwareDatetime,BaseModel,Field,field_validator
from sqlalchemy import Column,Uuid,ForeignKey,String,Text,DateTime,Index,func,inspect
from sqlalchemy.exc import IntegrityError
from models import Base,Client,AppUser
from database import get_db
from routers.auth import get_current_user,require_any_permission
from chat_time import now,api_time
from annotation_progress_time import business_datetime

Module=Literal['all','translation','interpretation','annotation','recruitment','development']
class FinanceCollectionFollowup(Base):
    __tablename__='finance_collection_followup'
    id=Column(Uuid,primary_key=True,default=uuid4)
    request_id=Column(Uuid,nullable=False,unique=True)
    module=Column(String(24),nullable=False)
    client_id=Column(Uuid,ForeignKey('client.id',ondelete='CASCADE'),nullable=False)
    person_id=Column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    person_name=Column(String(255),nullable=False)
    occurred_at=Column(DateTime(timezone=True),nullable=False)
    content=Column(Text,nullable=False)
    actor_id=Column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    actor_name=Column(String(255),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,default=now)
    __table_args__=(Index('ix_collection_followup_client_time','module','client_id','occurred_at'),Index('ix_collection_followup_person','module','person_id'))

class FollowupWrite(BaseModel):
    request_id:UUID
    module:Module
    person_id:UUID
    occurred_at:AwareDatetime
    content:str=Field(min_length=1,max_length=10000)
    @field_validator('content')
    @classmethod
    def trim_content(cls,value):
        if not value.strip():raise ValueError('请填写跟进情况')
        return value.strip()

router=APIRouter(prefix='/finance-collection-followups',tags=['财务追款跟进'],dependencies=[Depends(require_any_permission('projects:read','projects:write','finance:read','finance:write'))])
def ready(db):
    if not inspect(db.connection()).has_table(FinanceCollectionFollowup.__tablename__):raise HTTPException(503,'财务跟进记录存储尚未初始化')
def serialize(row):return dict(id=str(row.id),client_id=str(row.client_id),module=row.module,person_id=str(row.person_id) if row.person_id else None,person_name=row.person_name,occurred_at=api_time(row.occurred_at),content=row.content,actor_name=row.actor_name,created_at=api_time(row.created_at))

@router.get('/clients')
def clients(module:Module,only_mine:bool=False,manager_ids:list[UUID]|None=Query(None),client_manager:str='',excluded_customers:str='',manager_basis:Literal['customer','project','either']='customer',client_id:UUID|None=None,skip:int=Query(0,ge=0),limit:int=Query(1000,ge=1,le=1000),db=Depends(get_db),user=Depends(get_current_user)):
    from models import TranslationProject,SubClient
    from finance_manager_scope import manager_fields
    from sqlalchemy import func
    fields=manager_fields(db,user,manager_ids,only_mine,client_manager,manager_basis,excluded_customers=excluded_customers)
    ids=[]
    for module in (['translation','interpretation','annotation','recruitment','development'] if module=='all' else [module]):
        if module=='translation':
            import crud
            model=TranslationProject
            projects=db.query(model).outerjoin(Client,model.client_id==Client.id).outerjoin(SubClient,model.sub_client_id==SubClient.id).filter(model.annotation_migrated_at.is_(None))
            projects=crud._apply_translation_project_filters(projects,field_filters=fields)
        else:
            from translation_revenue import other_project_query
            model,projects=other_project_query(db,module,None,fields,None)
            if projects is None:continue
        ids.append(projects.with_entities(func.coalesce(model.client_id,SubClient.parent_client_id)).distinct())
    if not ids:return {'items':[],'total':0}
    ids=ids[0].union(*ids[1:]) if len(ids)>1 else ids[0]
    query=db.query(Client).filter(Client.id.in_(ids))
    if client_id:query=query.filter(Client.id==client_id)
    total=query.count()
    return {'items':[dict(id=str(row.id),name=row.client_name,short_name=row.client_short_name,code=row.client_code) for row in query.order_by(Client.client_name,Client.id).offset(skip).limit(limit)],'total':total}

@router.get('/summary')
def summary(module:Module,client_ids:list[UUID]=Query(...,min_length=1,max_length=500),person_id:UUID|None=None,db=Depends(get_db)):
    ready(db);model=FinanceCollectionFollowup
    query=db.query(model.client_id,model.person_id,model.person_name,func.count(model.id),func.max(model.occurred_at)).filter(model.client_id.in_(client_ids))
    if module!="all":query=query.filter(model.module==module)
    if person_id:query=query.filter(model.person_id==person_id)
    clients={str(uid):dict(client_id=str(uid),count=0,people=[]) for uid in client_ids}
    people={};client_people={str(uid):{} for uid in client_ids}
    for client_id,uid,name,count,last_at in query.group_by(model.client_id,model.person_id,model.person_name):
        group=clients[str(client_id)];group['count']+=count
        key=str(uid) if uid else name
        previous=client_people[str(client_id)].get(key)
        if previous:
            previous['count']+=count
            if api_time(last_at)>previous['last_at']:previous.update(person_name=name,last_at=api_time(last_at))
        else:client_people[str(client_id)][key]=dict(person_id=str(uid) if uid else None,person_name=name,count=count,last_at=api_time(last_at))
        person=people.setdefault(str(uid) if uid else name,dict(person_id=str(uid) if uid else None,person_name=name,count=0));person['count']+=count
    for key,group in clients.items():group['people']=list(client_people[key].values())
    return {'items':list(clients.values()),'people':list(people.values())}

@router.get('/{client_id}')
def listing(client_id:UUID,module:Module,person_id:UUID|None=None,skip:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),db=Depends(get_db)):
    ready(db)
    if not db.get(Client,client_id):raise HTTPException(404,'客户不存在')
    query=db.query(FinanceCollectionFollowup).filter_by(client_id=client_id)
    if module!="all":query=query.filter_by(module=module)
    if person_id:query=query.filter_by(person_id=person_id)
    total=query.count();rows=query.order_by(FinanceCollectionFollowup.occurred_at.desc(),FinanceCollectionFollowup.id.desc()).offset(skip).limit(limit).all()
    return {'items':[serialize(row) for row in rows],'total':total}

@router.post('/{client_id}',dependencies=[Depends(require_any_permission('projects:write','finance:write'))])
def append(client_id:UUID,data:FollowupWrite,db=Depends(get_db),user=Depends(get_current_user)):
    ready(db)
    if not db.get(Client,client_id):raise HTTPException(404,'客户不存在')
    person=db.get(AppUser,data.person_id)
    if not person or not person.is_active or person.is_deleted:raise HTTPException(422,'请选择有效的跟进人')
    def existing():
        row=db.query(FinanceCollectionFollowup).filter_by(request_id=data.request_id).first()
        if row and (row.client_id!=client_id or row.module!=data.module or row.person_id!=data.person_id or row.content!=data.content or business_datetime(row.occurred_at)!=business_datetime(data.occurred_at)):raise HTTPException(409,'该提交标识已用于其他跟进记录，请重新核对')
        return row
    row=existing()
    if row:return serialize(row)
    row=FinanceCollectionFollowup(request_id=data.request_id,module=data.module,client_id=client_id,person_id=person.id,person_name=person.full_name or person.username,occurred_at=business_datetime(data.occurred_at),content=data.content,actor_id=user.id,actor_name=user.full_name or user.username)
    db.add(row)
    try:db.commit()
    except IntegrityError:
        db.rollback();row=existing()
        if row:return serialize(row)
        raise HTTPException(409,'跟进记录保存冲突，请重试')
    db.refresh(row);return serialize(row)
