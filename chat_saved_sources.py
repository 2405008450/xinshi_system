"""保存进度的来源身份；引用正文仍经当前会话权限实时读取。"""
from uuid import UUID, uuid4
from pydantic import BaseModel, Field
from sqlalchemy import String, Uuid, UniqueConstraint, inspect
from sqlalchemy.orm import mapped_column
from fastapi import HTTPException
from models import Base, AppUser

class ChatSavedSource(Base):
    __tablename__='chat_saved_source'
    __table_args__=(UniqueConstraint('target_kind','target_id','conversation_type','conversation_id','message_id',name='uq_chat_saved_source_identity'),)
    id=mapped_column(Uuid,primary_key=True,default=uuid4)
    target_kind=mapped_column(String(40),nullable=False,index=True)
    target_id=mapped_column(Uuid,nullable=False,index=True)
    conversation_type=mapped_column(String(20),nullable=False)
    conversation_id=mapped_column(Uuid,nullable=False)
    message_id=mapped_column(String(40),nullable=False)

class ChatSourceWrite(BaseModel):
    project_type:str=Field(pattern='^(annotation|translation|direct|discussion)$')
    project_id:UUID
    message_id:str=Field(min_length=1,max_length=40)

def ready(db):return inspect(db.connection()).has_table(ChatSavedSource.__tablename__)

def attach(db,kind,target_id,sources,user_id):
    if not sources:return
    if not ready(db):raise HTTPException(503,'聊天来源关联尚未初始化')
    from chat_message_interactions import scope,message_ids
    user=db.get(AppUser,user_id)
    for source in sources:
        query,model,_=scope(db,source.project_type,source.project_id,user)
        identifier=message_ids(source.project_type,[source.message_id])[0]
        row=query.filter(model.id==identifier).first()
        if not row or row.recalled_at:raise HTTPException(404,'来源消息不存在、已撤回或无权查看')
        values=dict(target_kind=kind,target_id=target_id,conversation_type=source.project_type,conversation_id=source.project_id,message_id=str(identifier))
        if not db.query(ChatSavedSource.id).filter_by(**values).first():db.add(ChatSavedSource(**values))

def source_map(db,kind,ids):
    if not ids or not ready(db):return {}
    result={}
    for row in db.query(ChatSavedSource).filter(ChatSavedSource.target_kind==kind,ChatSavedSource.target_id.in_(ids)).all():
        result.setdefault(row.target_id,[]).append(dict(projectType=row.conversation_type,projectId=str(row.conversation_id),messageId=row.message_id))
    return result
