"""客户／子客户主负责客户经理；登记经理统计、显式调整和选定项目交接。"""
from collections import defaultdict
from uuid import UUID, uuid4
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Column, String, Integer, Uuid, DateTime, JSON, ForeignKey, UniqueConstraint, Index, CheckConstraint, case, func, select, or_, inspect
from models import Base, AppUser, Client, SubClient, TranslationProject
from annotation_models import AnnotationProject
from interpretation_models import InterpretationProject
from development_models import DevelopmentProject
from recruitment_models import RecruitmentProject
from project_client_manager import ProjectClientManagerChange
from client_project_managers import account_manager_rows, consultation_manager_rows
from annotation_progress_time import business_now, business_datetime
from database import get_db
from routers.auth import get_current_user, require_permission

MODELS={'translation':TranslationProject,'interpretation':InterpretationProject,'annotation':AnnotationProject,'recruitment':RecruitmentProject, 'development': DevelopmentProject}
TERMINAL={'ended','settled','closed','cancelled','terminated','actively_abandoned','resource_sourcing_cancelled','已结束','已结款','已取消','项目结案'}

class ClientPrimaryManagerChange(Base):
    __tablename__='client_primary_manager_change'
    __table_args__=(UniqueConstraint('owner_type','owner_id','revision',name='uq_client_primary_manager_revision'),Index('ix_client_primary_manager_owner','owner_type','owner_id','revision'),CheckConstraint("owner_type IN ('client','sub_client')",name='ck_client_primary_manager_owner'),CheckConstraint("action IN ('adjust','handover','auto')",name='ck_client_primary_manager_action'),CheckConstraint('revision > 0',name='ck_client_primary_manager_revision'))
    id=Column(Uuid,primary_key=True,default=uuid4)
    owner_type=Column(String(20),nullable=False)
    owner_id=Column(Uuid,nullable=False)
    revision=Column(Integer,nullable=False)
    action=Column(String(20),nullable=False)
    previous_manager_key=Column(String(300))
    previous_manager_name=Column(String(255))
    previous_managers=Column(JSON,nullable=False,default=list)
    new_manager_id=Column(Uuid)
    new_manager_name=Column(String(255))
    new_managers=Column(JSON,nullable=False,default=list)
    actor_id=Column(Uuid,nullable=False)
    actor_name=Column(String(255),nullable=False)
    reason=Column(String(500),nullable=False)
    projects=Column(JSON,nullable=False,default=list)
    changed_at=Column(DateTime(timezone=True),nullable=False,default=business_now)

class ClientPrimaryManagerRollupOverride(Base):
    __tablename__='client_primary_manager_rollup_override'
    client_id=Column(Uuid,ForeignKey('client.id',ondelete='CASCADE'),primary_key=True)
    excluded_keys=Column(JSON,nullable=False,default=list)
    updated_by=Column(Uuid,nullable=False)
    updated_at=Column(DateTime(timezone=True),nullable=False,default=business_now)


def ready(db):return inspect(db.connection()).has_table(ClientPrimaryManagerChange.__tablename__)

def rollup_ready(db):return inspect(db.connection()).has_table(ClientPrimaryManagerRollupOverride.__tablename__)

def owner(db,kind,uid,lock=False):
    model=Client if kind=='client' else SubClient
    query=db.query(model).filter(model.id==uid)
    row=(query.with_for_update() if lock else query).first()
    if not row:raise HTTPException(404,'客户或子客户不存在')
    return row

def project_query(db,module,client_ids=None,sub_id=None):
    model=MODELS[module];change=ProjectClientManagerChange
    query=db.query(model).outerjoin(SubClient,SubClient.id==model.sub_client_id).outerjoin(Client,Client.id==func.coalesce(model.client_id,SubClient.parent_client_id))
    parent=func.coalesce(SubClient.parent_client_id,model.client_id)
    if client_ids is not None:query=query.filter(parent.in_(client_ids))
    if sub_id:query=query.filter(model.sub_client_id==sub_id)
    if module=='translation':query=query.filter(model.annotation_migrated_at.is_(None))
    if module in ('translation','interpretation'):
        latest=select(change.id).where(change.project_type==module,change.project_id==model.id).order_by(change.revision.desc()).limit(1).correlate(model).scalar_subquery()
        query=query.outerjoin(change,change.id==latest)
        manager_id=change.new_manager_id
        # 仅用项目最新登记，不能拿历史档案姓名或联系人推测经理。
        name=change.new_manager_name
    else:
        manager_id=model.client_manager_id
        query=query.outerjoin(AppUser,AppUser.id==manager_id)
        name=func.coalesce(func.nullif(AppUser.full_name,''),AppUser.username,model.client_manager_name_snapshot) if module=='recruitment' else func.coalesce(func.nullif(AppUser.full_name,''),AppUser.username)
    return query,parent,manager_id,name

def identities(db):
    people=db.query(AppUser.id,AppUser.full_name,AppUser.username,AppUser.is_active,AppUser.is_deleted).all()
    names=defaultdict(set)
    for person in people:
        for text in (person.full_name,person.username):
            if text and text.strip():names[text.strip()].add(str(person.id))
    return people,names

def identity(uid,name,names):
    name=(name or '').strip()
    if uid:return str(uid),name or str(uid)
    matches=names.get(name,set())
    return (next(iter(matches)) if len(matches)==1 else 'name:'+name,name) if name else (None,'')

def counts(db,client_ids=None):
    from sqlalchemy import literal, union_all
    people,names=identities(db);groups=defaultdict(lambda:defaultdict(lambda:{'count':0,'modules':defaultdict(int)}));missing=defaultdict(int)
    queries=[]
    for module,model in MODELS.items():
        query,parent,manager_id,name=project_query(db,module,client_ids)
        if module=='annotation':query=query.filter(model.parent_project_id.is_(None))
        fields=(parent,model.sub_client_id,manager_id,name)
        queries.append(query.with_entities(literal(module),*fields,func.count(model.id)).group_by(*fields).statement)
    # 各类项目仍独立计数，合并返回以免每次客户经理筛选四次往返。
    for module,client,sub,uid,text,total in db.execute(union_all(*queries)):
        key,label=identity(uid,text,names)
        for scope in ([('client',str(client))] if client else [])+([('sub_client',str(sub))] if sub else []):
            if not key:missing[scope]+=total;continue
            item=groups[scope][key];item.update(key=key,id=None if key.startswith('name:') else key,name=label)
            item['count']+=total;item['modules'][module]+=total
    return groups,missing,people,names

def latest_changes(db):
    if not ready(db):return {}
    model=ClientPrimaryManagerChange
    ranked=select(model.id,func.row_number().over(partition_by=(model.owner_type,model.owner_id),order_by=model.revision.desc()).label('position')).subquery()
    return {(row.owner_type,str(row.owner_id)):row for row in db.query(model).join(ranked,model.id==ranked.c.id).filter(ranked.c.position==1)}

def state(kind,uid,groups,missing,changes):
    scope=(kind,str(uid));ranking=sorted(groups.get(scope,{}).values(),key=lambda item:(-item['count'],item['name'],item['key']))
    leaders=[item for item in ranking if item['count']==ranking[0]['count']] if ranking else []
    automatic=leaders[0] if len(leaders)==1 else None
    change=changes.get(scope)
    manual=change is not None and change.action!='auto'
    primaries=list(change.new_managers) if manual else [dict(key=item['key'],id=item['id'],name=item['name']) for item in leaders]
    return dict(owner_type=kind,owner_id=str(uid),revision=change.revision if change else 0,primary=primaries[0] if primaries else None,primaries=primaries,base_primaries=list(primaries),source='manual' if manual else 'auto',tie=not manual and len(leaders)>1,ranking=ranking,missing_projects=missing.get(scope,0),project_count=sum(item['count'] for item in ranking)+missing.get(scope,0))

def manager_defaults(db, client_ids=None):
    """仅取正式关联的公司账号。咨询与核实记录都不参与项目数量排名。"""
    defaults = {}
    for row in consultation_manager_rows(db, client_ids, active_only=True):
        manager_id = str(row.customer_service_id)
        person = dict(key=manager_id, id=manager_id, name=row.manager_name.strip())
        for kind, uid in (('client', row.parent_client_id or row.client_id), ('sub_client', row.sub_client_id)):
            if uid:
                defaults.setdefault((kind, str(uid)), ('consultation', row.consultation_code, [person]))
    for row in account_manager_rows(db, client_ids, active_only=True):
        scope = ('sub_client', str(row.sub_client_id)) if row.sub_client_id else ('client', str(row.client_id))
        source, _, managers = defaults.setdefault(scope, ('account', None, []))
        if source == 'account':
            manager_id = str(row.manager_id)
            managers.append(dict(key=manager_id, id=manager_id, name=row.manager_name.strip()))
    return defaults


def apply_manager_default(value, default):
    if not default or value['primaries'] or value['source'] == 'manual':
        return
    source, code, managers = default
    value.update(source=source, primary=managers[0], primaries=managers, base_primaries=list(managers))
    if source == 'consultation':
        value['consultation_code'] = code


def responsibility_states(db,client_ids=None):
    groups,missing,people,names=counts(db,client_ids);changes=latest_changes(db)
    defaults=manager_defaults(db,client_ids)
    query=db.query(SubClient.id, SubClient.parent_client_id, SubClient.client_short_name, SubClient.client_name)
    if client_ids is not None:query=query.filter(SubClient.parent_client_id.in_(client_ids))
    subs=query.all()
    scopes=set(groups)|set(missing)|set(changes)|set(defaults)|{('sub_client',str(child.id)) for child in subs}|{('client',str(child.parent_client_id)) for child in subs}
    if client_ids:scopes.update(('client',str(uid)) for uid in client_ids)
    values={scope:state(*scope,groups,missing,changes) for scope in scopes}
    exclusions={}
    if rollup_ready(db):
        query=db.query(ClientPrimaryManagerRollupOverride)
        if client_ids is not None:query=query.filter(ClientPrimaryManagerRollupOverride.client_id.in_(client_ids))
        exclusions={str(row.client_id):set(row.excluded_keys or []) for row in query}
    labels={str(person.id):person.full_name or person.username for person in people}
    for value in values.values():
        for person in value['primaries']:
            if person['id'] in labels:person['name']=labels[person['id']]
    for child in subs:
        child_key=('sub_client',str(child.id))
        apply_manager_default(values[child_key],defaults.get(child_key))
        parent=values[('client',str(child.parent_client_id))]
        merged={item['key']:dict(item) for item in parent['primaries']}
        for item in values[child_key]['primaries']:
            if item['key'] in exclusions.get(str(child.parent_client_id),set()):continue
            value=merged.setdefault(item['key'],dict(item));value.setdefault('sub_clients',[]).append(child.client_short_name or child.client_name or str(child.id))
        parent['primaries']=list(merged.values());parent['primary']=parent['primaries'][0] if parent['primaries'] else None
    # 母客户在子客户汇入之后再补空位，手动维护、项目排名和已有汇入名单优先。
    for scope, default in defaults.items():
        if scope[0]=='client':
            apply_manager_default(values[scope],default)
    return values,people,names

def serialize(row):
    return dict(id=str(row.id),revision=row.revision,action=row.action,previous_manager_name=row.previous_manager_name,new_manager_name=row.new_manager_name,previous_managers=row.previous_managers,new_managers=row.new_managers,actor_name=row.actor_name,reason=row.reason,projects=row.projects,changed_at=business_datetime(row.changed_at).isoformat())

def summary(db,kind,uid):
    entity=owner(db,kind,uid);client_id=entity.id if kind=='client' else entity.parent_client_id
    values,people,_=responsibility_states(db,[client_id])
    scopes=[('client',client_id)] if kind=='client' else [('sub_client',uid)]
    subs=db.query(SubClient).filter(SubClient.parent_client_id==client_id).order_by(SubClient.sub_client_code,SubClient.id).all() if kind=='client' else []
    result=values.get((kind,str(uid)),state(kind,uid,{}, {}, {}))
    result.update(storage_ready=ready(db),name=entity.client_short_name or entity.client_name,children=[{**values[('sub_client',str(child.id))],'name':child.client_short_name or child.client_name} for child in subs],people=[dict(id=str(p.id),name=p.full_name or p.username,username=p.username) for p in people if p.is_active and not p.is_deleted])
    return result

def unfinished(module,status):
    if status in TERMINAL:return False
    if module == 'development' and status == '已交付':return False
    return not(module=='translation' and status in {'sent_to_client','feedback_sent_to_client','completed','已发客户','反馈后发客户'})

def projects(db,kind,uid):
    entity=owner(db,kind,uid);client_id=entity.id if kind=='client' else entity.parent_client_id
    _,names=identities(db);items=[]
    for module,model in MODELS.items():
        query,_,manager_id,name=project_query(db,module,[client_id],uid if kind=='sub_client' else None)
        for row,person_id,text in query.add_columns(manager_id,name).order_by(model.order_no,model.id):
            key,label=identity(person_id,text,names)
            if unfinished(module,row.project_status):items.append(dict(id=str(row.id),module=module,order_no=row.order_no,project_name=row.project_name,status=row.project_status,manager_key=key,manager_name=label))
    return items

class ProjectRef(BaseModel):
    module:Literal['translation','interpretation','annotation','recruitment','development']
    id:UUID

class Change(BaseModel):
    revision:int=Field(ge=0)
    action:Literal['adjust','handover','auto']
    manager_id:UUID|None=None
    manager_ids:list[UUID]=Field(default_factory=list,max_length=50)
    source_key:str|None=Field(default=None,max_length=300)
    reason:str=Field(min_length=1,max_length=500)
    projects:list[ProjectRef]=Field(default_factory=list,max_length=5000)
    expected_primary_keys:list[str]|None=Field(default=None,max_length=500)

def save(db,kind,uid,data,user):
    if not ready(db):raise HTTPException(503,'主负责客户经理存储尚未初始化')
    entity=owner(db,kind,uid,lock=True)
    before=summary(db,kind,uid)
    if before['revision']!=data.revision:raise HTTPException(409,'主负责人已被修改，请重新加载')
    if data.expected_primary_keys is not None and set(data.expected_primary_keys)!={item['key'] for item in before['primaries']}:
        raise HTTPException(409,'客户或子客户汇入的主负责人已变化，请重新加载后调整')
    if not data.reason.strip():raise HTTPException(422,'请填写调整或交接原因')
    manager=db.get(AppUser,data.manager_id) if data.manager_id else None
    if data.action=='handover' and (not manager or not manager.is_active or manager.is_deleted):raise HTTPException(422,'请选择启用的客户经理')
    old=next((item for item in before['primaries'] if item['key']==data.source_key),None) if data.action=='handover' else before['primary']
    if data.action=='handover' and (not old or old['key']!=data.source_key):raise HTTPException(409,'原主负责人已变化或尚未确定，请重新加载')
    if data.action=='handover' and data.source_key not in {item['key'] for item in before['base_primaries']}:raise HTTPException(422,'该负责人由子客户汇入，请在对应子客户进行交接')
    if data.action=='handover' and old['id']==str(manager.id):raise HTTPException(422,'交接人和接收人不能相同')
    if data.action!='handover' and data.projects:raise HTTPException(422,'仅交接可以转交项目')
    if data.action=='adjust':
        ids=set(data.manager_ids or ([data.manager_id] if data.manager_id else []))
        targets=db.query(AppUser).filter(AppUser.id.in_(ids),AppUser.is_active.is_(True),AppUser.is_deleted.is_(False)).all()
        if not ids or len(targets)!=len(ids):raise HTTPException(422,'请选择启用的客户经理')
        new_managers=[dict(key=str(person.id),id=str(person.id),name=person.full_name or person.username) for person in sorted(targets,key=lambda row:(row.full_name or row.username,str(row.id)))]
        if kind=='client' and data.expected_primary_keys is not None:
            if not rollup_ready(db):raise HTTPException(503,'主负责人汇入调整存储尚未初始化')
            selected={str(person.id) for person in targets}
            imported={person['key'] for child in before['children'] for person in child['primaries']}
            override=db.get(ClientPrimaryManagerRollupOverride,uid)
            excluded=(set(override.excluded_keys or []) if override else set()) | (imported-selected)
            excluded-=selected
            if override is None:
                override=ClientPrimaryManagerRollupOverride(client_id=uid)
                db.add(override)
            override.excluded_keys=sorted(excluded)
            override.updated_by=user.id;override.updated_at=business_now()
    elif data.action=='handover':
        new_managers=[dict(key=item['key'],id=item['id'],name=item['name']) for item in before['base_primaries'] if item['key']!=data.source_key]
        if str(manager.id) not in {item['key'] for item in new_managers}:new_managers.append(dict(key=str(manager.id),id=str(manager.id),name=manager.full_name or manager.username))
    else:
        new_managers=[]
        if kind=='client' and rollup_ready(db):
            override=db.get(ClientPrimaryManagerRollupOverride,uid)
            if override:db.delete(override)
    requested={(item.module,str(item.id)) for item in data.projects}
    allowed={(item['module'],item['id']):item for item in projects(db,kind,uid)} if requested else {}
    snapshots=[]
    for module,project_id in sorted(requested):
        model=MODELS[module];project=db.query(model).filter(model.id==UUID(project_id)).with_for_update().first()
        if not project:raise HTTPException(409,'所选项目已不存在，请重新选择')
    # 锁定全部所选项目后重新读取，阻止旧页面转交已结案或经理已变化的项目。
    if requested:allowed={(item['module'],item['id']):item for item in projects(db,kind,uid)}
    for key in sorted(requested):
        item=allowed.get(key)
        if not item or item['manager_key']!=data.source_key:raise HTTPException(409,'所选项目已结束、归属不符或客户经理已变化，请重新选择')
    for key in sorted(requested):
        item=allowed[key]
        module,project_id=key;project=db.get(MODELS[module],UUID(project_id))
        if module=='development':
            from project_client_manager import apply
            apply(db,module,project,manager.id,data.reason.strip(),user.id)
            project.revision += 1
        elif module=='annotation':
            from annotation_manager_change_service import record_annotation_manager_change
            log=record_annotation_manager_change(db,project=project,manager_role='client_manager',previous_manager_id=project.client_manager_id,new_manager_id=manager.id,change_mode='direct_transfer',actor_user_id=user.id,reason=data.reason.strip())
            if log is not None and log.id is None:log.id=uuid4()
            project.client_manager_id=manager.id
        else:
            from project_client_manager import apply
            apply(db,module,project,manager.id,data.reason.strip(),user.id)
        if hasattr(project,'updated_at'):project.updated_at=business_now() if module=='development' else business_now().replace(tzinfo=None)
        snapshots.append(item)
    record=ClientPrimaryManagerChange(owner_type=kind,owner_id=uid,revision=data.revision+1,action=data.action,previous_manager_key=old['key'] if old else None,previous_manager_name=old['name'] if old else None,previous_managers=before['primaries'],new_managers=new_managers,new_manager_id=UUID(new_managers[0]['id']) if new_managers and new_managers[0]['id'] else None,new_manager_name=new_managers[0]['name'] if new_managers else None,actor_id=user.id,actor_name=user.full_name or user.username,reason=data.reason.strip(),projects=snapshots,changed_at=business_now())
    db.add(record);db.flush()
    db.info.pop('client_primary_manager_ownership',None)
    db.info.pop('finance_manager_display',None)
    return summary(db,kind,uid)

def owned_scopes(db,user,manager_ids=None,only_mine=False,client_manager=None):
    ids={str(uid) for uid in manager_ids} if isinstance(manager_ids,list) else set()
    if only_mine and not ids:ids={str(user.id)}
    if not ids and not (client_manager or '').strip():return None
    if 'client_primary_manager_ownership' not in db.info:
        db.info['client_primary_manager_ownership']=responsibility_states(db)[0]
    values=db.info['client_primary_manager_ownership']
    from search_matching import matches_keywords
    def matches(person):return person['key'] in ids if ids else matches_keywords(person['name'],client_manager.strip())
    return {kind:[uid for (scope,uid),value in values.items() if scope==kind and any(matches(person) for person in value['primaries'])] for kind in ('client','sub_client')}

def scope_condition(model,scope):
    children=select(SubClient.id).where(SubClient.parent_client_id.in_([UUID(uid) for uid in scope['client']]))
    return or_(model.client_id.in_([UUID(uid) for uid in scope['client']]),model.sub_client_id.in_(children),model.sub_client_id.in_([UUID(uid) for uid in scope['sub_client']]))

def project_manager_condition(db,model,user,manager_ids=None,only_mine=False,client_manager=None):
    ids=list(manager_ids) if isinstance(manager_ids,list) else []
    if only_mine and not ids:ids=[user.id]
    if ids:
        if hasattr(model,'client_manager_id'):return model.client_manager_id.in_(ids)
        from project_client_manager import manager_ids_expression
        return manager_ids_expression('translation' if model is TranslationProject else 'interpretation',model.id,ids)
    if not (client_manager or '').strip():return None
    from search_matching import keyword_any
    if hasattr(model,'client_manager_id'):
        from models import AppUser
        people=select(AppUser.id).where(keyword_any([AppUser.full_name,AppUser.username],client_manager))
        return model.client_manager_id.in_(people)
    from project_client_manager import manager_name_expression
    return keyword_any([manager_name_expression('translation' if model is TranslationProject else 'interpretation',model.id)],client_manager)


def financial_query(db,query,model,user,manager_ids=None,only_mine=False,client_manager=None,manager_basis='customer',excluded_customers=''):
    from finance_customer_exclusion import exclude_customers
    query=exclude_customers(query,model,excluded_customers)
    registered=project_manager_condition(db,model,user,manager_ids,only_mine,client_manager) if manager_basis in ('project','either') else None
    if manager_basis=='project':return query.filter(registered) if registered is not None else query
    scope=owned_scopes(db,user,manager_ids,only_mine,client_manager)
    if scope is None:return query
    condition=scope_condition(model,scope)
    if manager_basis=='either' and registered is not None:condition=or_(condition,registered)
    return query.filter(condition)


def attach_finance_manager_roles(db,rows):
    """批量附加客户主负责人；项目登记经理仍保留原字段。"""
    if not rows:return rows
    missing_subs=set();client_ids=set()
    def collect(items):
        for item in items:
            if item.get('client_id'):client_ids.add(str(item['client_id']))
            if not item.get('client_id') and item.get('sub_client_id'):missing_subs.add(UUID(str(item['sub_client_id'])))
            collect(item.get('children') or [])
    collect(rows)
    parents={str(uid):str(parent) for uid,parent in db.query(SubClient.id,SubClient.parent_client_id).filter(SubClient.id.in_(missing_subs)).all()} if missing_subs else {}
    client_ids.update(parents.values())
    states=db.info.get('client_primary_manager_ownership')
    if states is None:
        cache=db.info.setdefault('finance_manager_display',{'clients':set(),'states':{}})
        pending=client_ids-cache['clients']
        if pending:
            cache['states'].update(responsibility_states(db,[UUID(uid) for uid in pending])[0])
            cache['clients'].update(pending)
        states=cache['states']
    def visit(items,parent_id=None):
        for item in items:
            uid=item.get('client_id') or parents.get(str(item.get('sub_client_id'))) or parent_id
            names=list(dict.fromkeys(person['name'] for person in states.get(('client',str(uid)),{}).get('primaries',[]) if person.get('name')))
            item['client_primary_manager_names']=names
            registered=item.get('client_manager_name') or item.get('client_manager') or ''
            item['manager_roles']='\n'.join(filter(None,['客户经理：'+'、'.join(names) if names else '', '项目登记经理：'+registered if registered else '']))
            visit(item.get('children') or [],uid)
    visit(rows)
    return rows


router=APIRouter(prefix='/primary-managers',tags=['client_primary_managers'])
Kind=Literal['client','sub_client']

@router.get('/{kind}/{uid}',dependencies=[Depends(require_permission('projects:read'))])
def read(kind:Kind,uid:UUID,db=Depends(get_db)):return summary(db,kind,uid)

@router.get('/{kind}/{uid}/projects',dependencies=[Depends(require_permission('projects:read'))])
def read_projects(kind:Kind,uid:UUID,db=Depends(get_db)):return {'items':projects(db,kind,uid)}

@router.get('/{kind}/{uid}/history',dependencies=[Depends(require_permission('projects:read'))])
def history(kind:Kind,uid:UUID,skip:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),db=Depends(get_db)):
    owner(db,kind,uid)
    if not ready(db):return {'items':[],'total':0}
    query=db.query(ClientPrimaryManagerChange).filter_by(owner_type=kind,owner_id=uid)
    return {'items':[serialize(row) for row in query.order_by(ClientPrimaryManagerChange.revision.desc()).offset(skip).limit(limit)],'total':query.count()}

@router.post('/{kind}/{uid}',dependencies=[Depends(require_permission('clients:write'))])
def write(kind:Kind,uid:UUID,data:Change,db=Depends(get_db),user=Depends(get_current_user)):
    from permission_service import user_has_permission
    if data.projects and not user_has_permission(db,user.id,'projects:write'):raise HTTPException(403,'转交项目需要项目编辑权限')
    try:
        value=save(db,kind,uid,data,user);db.commit();return value
    except Exception:db.rollback();raise
