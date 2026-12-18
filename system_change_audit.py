"""统一业务写入审计：与修改同事务记录前后内容、账号快照和UTC+8时间。"""
import re
import math
from datetime import date,datetime
from decimal import Decimal
from uuid import UUID,uuid4
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import Uuid,String,Text,JSON,DateTime,Index,event,inspect,select,and_,or_,cast
from sqlalchemy.engine import Engine
from sqlalchemy.sql.dml import Insert,Update,Delete
from sqlalchemy.orm import mapped_column
from sqlalchemy.orm import Session
from models import Base
from chat_time import now,api_time

class SystemChangeAudit(Base):
    __tablename__='system_change_audit'
    id=mapped_column(Uuid,primary_key=True,default=uuid4)
    resource=mapped_column(String(120),nullable=False)
    record_key=mapped_column(Text,nullable=False)
    operation=mapped_column(String(10),nullable=False)
    actor_id=mapped_column(Uuid,nullable=True)
    actor_name=mapped_column(String(255),nullable=False)
    before=mapped_column(JSON,nullable=True)
    after=mapped_column(JSON,nullable=True)
    changed_fields=mapped_column(JSON,nullable=False,default=list)
    occurred_at=mapped_column(DateTime(timezone=True),nullable=False,default=now)
    __table_args__=(Index('ix_system_change_resource_time','resource','occurred_at'),Index('ix_system_change_actor_time','actor_id','occurred_at'))

SENSITIVE=re.compile(r'password|passwd|secret|token|private_key|smtp_password|credential',re.I)
IGNORED={
    'system_change_audit','editor_screenshot_blob','editor_screenshot_grant','chat_presence',
    'app_revoked_token','app_refresh_token',
    # 聊天消息/已读游标/通知及临时投递队列属于高频通道数据，本身自带时间戳与状态字段，不进入系统变更审计。
    'app_notification','chat_mention_notification_target',
    'chat_discussion_message','chat_discussion_message_format','chat_discussion_mention',
    'chat_discussion_message_action','chat_discussion_member','chat_discussion_delivery',
    'chat_project_message','chat_project_mention','chat_project_member_pref',
    'chat_direct_member','annotation_chat_member',
}

def clean(value,key=''):
    if SENSITIVE.search(key):return '（敏感内容已隐藏）'
    if isinstance(value,dict):return {str(k):clean(v,str(k)) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [clean(v) for v in value]
    if isinstance(value,(bytes,bytearray,memoryview)):return f'（附件内容 {len(value)} 字节）'
    if isinstance(value,datetime):return api_time(value).isoformat() if value.tzinfo else value.isoformat()
    if isinstance(value,(date,UUID,Decimal)):return str(value)
    if isinstance(value,float) and not math.isfinite(value):return '（非有限数值）'
    return value if value is None or isinstance(value,(str,int,float,bool)) else str(value)

def bind_actor(db,user,request=None):
    actor={'id':user.id,'name':user.full_name or user.username}
    db.info['change_audit_actor']=actor
    db.connection().info['change_audit_actor']=actor

@event.listens_for(Session,'after_begin')
def carry_actor(session,transaction,connection):
    if session.info.get('change_audit_actor'):connection.info['change_audit_actor']=session.info['change_audit_actor']

def _parameters(multiparams,params):return list(multiparams) if multiparams else [params or {}]

def _insert_parameters(statement,parameters):
    multi=getattr(statement,'_multi_values',())
    if multi:return [{getattr(key,'name',str(key)):getattr(value,'value',value) for key,value in values.items()} for group in multi for values in group]
    return parameters

def _snapshots(conn, table, columns, values):
    """同一批单主键快照分块读取；复合键保持逐组精确匹配。"""
    if len(columns) == 1 and len(values) > 1:
        column = columns[0]
        for offset in range(0, len(values), 500):
            ids = [row[column.name] for row in values[offset:offset+500]]
            result = conn.execute(select(table).where(column.in_(ids)))
            yield from (dict(row) for row in result.mappings())
    else:
        for row in values:
            query = select(table).where(and_(*(col == row[col.name] for col in columns)))
            yield from (dict(item) for item in conn.execute(query).mappings())


@event.listens_for(Engine,'before_execute')
def capture_before(conn,statement,multiparams,params,execution_options):
    if conn.info.get('_change_audit_internal') or not isinstance(statement,(Insert,Update,Delete)):return
    table=statement.table
    actor=conn.info.get('change_audit_actor')
    if table.name in IGNORED:return
    if not actor:
        if conn.dialect.name!='postgresql':return
        conn.info['_change_audit_internal']=True
        try:available=conn.info.get('_change_audit_ready') or inspect(conn).has_table(SystemChangeAudit.__tablename__)
        finally:conn.info['_change_audit_internal']=False
        if not available:return
        actor={'id':None,'name':'系统任务（无交互账号）'}
    conn.info['_change_audit_internal']=True
    try:
        # 不缓存“表不存在”，显式初始化后无需清理连接池。
        if not conn.info.get('_change_audit_ready'):
            if not inspect(conn).has_table(SystemChangeAudit.__tablename__):raise HTTPException(503,'修改记录表尚未初始化，本次修改未保存')
            conn.info['_change_audit_ready']=True
        previous=[]
        if isinstance(statement,Insert):
            clause=getattr(statement,'_post_values_clause',None)
            target=list(getattr(clause,'inferred_target_elements',()) or ())
            if not target:
                constraint=getattr(clause,'constraint_target',None)
                matched=next((item for item in table.constraints if item.name==constraint),None) if constraint else None
                target=list(matched.columns) if matched is not None else list(table.primary_key.columns)
            names=[getattr(column,'name',str(column)) for column in target]
            bound={getattr(key,'name',str(key)):getattr(value,'value',value) for key,value in (getattr(statement,'_values',None) or {}).items()}
            candidates = []
            for parameters in _insert_parameters(statement,_parameters(multiparams,params)):
                values={**bound,**parameters}
                if names and all(values.get(name) is not None and name in table.c for name in names):
                    candidates.append(values)
            if candidates:
                previous.extend(_snapshots(conn, table, [table.c[name] for name in names], candidates))
        else:
            criteria=list(getattr(statement,'_where_criteria',()))
            for values in _parameters(multiparams,params):
                query=select(table).where(*criteria)
                previous.extend(dict(row) for row in conn.execute(query,values).mappings())
        conn.info.setdefault('_change_audit_pending',[]).append((statement,actor,previous))
    finally:conn.info['_change_audit_internal']=False

@event.listens_for(Engine,'after_execute')
def capture_after(conn,statement,multiparams,params,execution_options,result):
    if conn.info.get('_change_audit_internal') or not isinstance(statement,(Insert,Update,Delete)) or statement.table.name in IGNORED:return
    pending=conn.info.get('_change_audit_pending',[])
    if not pending or pending[-1][0] is not statement:return
    _,actor,previous=pending.pop();table=statement.table
    conn.info['_change_audit_internal']=True
    try:
        operation='create' if isinstance(statement,Insert) else 'delete' if isinstance(statement,Delete) else 'update'
        if isinstance(statement,Insert) and result.rowcount==0:return
        keys=list(table.primary_key.columns)
        following=[]
        parameters=list(getattr(getattr(result,'context',None),'compiled_parameters',[]) or _parameters(multiparams,params))
        if isinstance(statement,Insert):parameters=_insert_parameters(statement,parameters)
        candidates=previous if previous else parameters
        if isinstance(statement,Insert):
            try:
                primary_rows=result.inserted_primary_key_rows
                parameters=[{**values,**{key.name:value for key,value in zip(keys,primary_rows[index]) if value is not None}} for index,values in enumerate(parameters)]
            except Exception:pass
            candidates=[*previous,*parameters]
        if not isinstance(statement,Delete):
            identified = []
            for values in candidates:
                if keys and all(values.get(key.name) is not None for key in keys):
                    identified.append(values)
                elif isinstance(statement,Insert):following.append(dict(values))
            following.extend(_snapshots(conn, table, keys, identified))
        audits = []
        def identity(value):return str(clean({key.name:value.get(key.name) for key in keys}))
        old={identity(value):value for value in previous};new={identity(value):value for value in following}
        for identity_key in old.keys()|new.keys():
            before=clean(old.get(identity_key));after=clean(new.get(identity_key))
            if old.get(identity_key)==new.get(identity_key):continue
            fields=[key for key in (old.get(identity_key) or {}).keys()|(new.get(identity_key) or {}).keys() if (old.get(identity_key) or {}).get(key)!=(new.get(identity_key) or {}).get(key)]
            row_operation='update' if before is not None and after is not None else operation
            audits.append(dict(id=uuid4(),resource=table.name,record_key=identity_key,operation=row_operation,actor_id=actor['id'],actor_name=actor['name'],before=before,after=after,changed_fields=fields,occurred_at=now()))
        if audits:
            conn.execute(SystemChangeAudit.__table__.insert(), audits)
    finally:conn.info['_change_audit_internal']=False

@event.listens_for(Engine,'rollback')
def clear_pending(conn):conn.info.pop('_change_audit_pending',None)

@event.listens_for(Engine,'checkin')
def clear_actor(dbapi_connection,record):
    record.info.pop('change_audit_actor',None);record.info.pop('_change_audit_pending',None)

from database import get_db
from routers.auth import get_current_user
router=APIRouter(prefix='/change-history',tags=['修改记录'])

@router.get('')
def listing(keyword:str='',resource:str='',page:int=Query(1,ge=1),limit:int=Query(20,ge=1,le=50),db=Depends(get_db),user=Depends(get_current_user)):
    from routers.auth import SUPER_ROLE_NAMES,get_user_roles_with_role_names
    from search_matching import keyword_any
    from client_contact_privacy import can_view_client_contacts
    if not inspect(db.connection()).has_table(SystemChangeAudit.__tablename__):return {'items':[],'total':0,'resources':[],'ready':False}
    query=db.query(SystemChangeAudit)
    admin=not SUPER_ROLE_NAMES.isdisjoint(set(get_user_roles_with_role_names(db,user.id)))
    if not admin:query=query.filter(SystemChangeAudit.actor_id==user.id)
    resources=[name for name, in query.with_entities(SystemChangeAudit.resource).distinct().order_by(SystemChangeAudit.resource)]
    if resource:query=query.filter(SystemChangeAudit.resource==resource)
    contacts=can_view_client_contacts(db,user)
    search_columns=[SystemChangeAudit.resource,SystemChangeAudit.record_key,SystemChangeAudit.actor_name]
    if contacts:search_columns.extend([cast(SystemChangeAudit.before,Text),cast(SystemChangeAudit.after,Text)])
    query=query.filter(keyword_any(search_columns,keyword))
    total=query.count();rows=query.order_by(SystemChangeAudit.occurred_at.desc(),SystemChangeAudit.id.desc()).offset((page-1)*limit).limit(limit).all()
    def visible(value,key=''):
        if not contacts and re.search(r'contact|phone|email|mobile|weixin|wechat',key,re.I):return '（无联系方式查看权限）'
        if isinstance(value,dict):return {k:visible(v,k) for k,v in value.items()}
        if isinstance(value,list):return [visible(v) for v in value]
        return value
    def record_label(row):
        if not contacts and 'contact' in row.resource:return '联系人资料（权限受限）'
        value=row.after or row.before or {}
        return ' · '.join(str(value[key]) for key in ('order_no','sub_order_no','consultation_code','client_short_name','project_name','title','full_name','name') if value.get(key)) or row.record_key
    return api_time({'ready':True,'content_search_available':contacts,'total':total,'resources':resources,'items':[{'id':row.id,'resource':row.resource,'record_key':row.record_key,'record_label':record_label(row),'operation':row.operation,'actor_name':row.actor_name,'occurred_at':row.occurred_at,'changed_fields':row.changed_fields,'before':visible(row.before,'contact' if 'contact' in row.resource else ''),'after':visible(row.after,'contact' if 'contact' in row.resource else '')} for row in rows]})
