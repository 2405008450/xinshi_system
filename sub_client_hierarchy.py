"""母客户仍归 client 管理，附表只记录第二级与第一级的直接关系。"""
import re

from fastapi import HTTPException
from sqlalchemy import CheckConstraint, Column, ForeignKey, Uuid, inspect

from models import Base, SubClient


class SubClientHierarchy(Base):
    __tablename__ = 'sub_client_hierarchy'
    __table_args__ = (
        CheckConstraint('sub_client_id <> parent_sub_client_id', name='ck_sub_client_different_parent'),
    )
    sub_client_id = Column(Uuid, ForeignKey('sub_client.id', ondelete='CASCADE'), primary_key=True)
    parent_sub_client_id = Column(
        Uuid, ForeignKey('sub_client.id', ondelete='NO ACTION', deferrable=True, initially='DEFERRED'),
        nullable=False, index=True,
    )


def ready(db):
    key = 'sub_client_hierarchy_ready'
    if key not in db.info:
        db.info[key] = inspect(db.connection()).has_table(SubClientHierarchy.__tablename__)
    return db.info[key]


def parent_id_for(db, sub_id):
    if not sub_id or not ready(db):
        return None
    return db.query(SubClientHierarchy.parent_sub_client_id).filter_by(sub_client_id=sub_id).scalar()


def attach_hierarchy(db, rows):
    by_id = {row.id: row for row in rows}
    for row in by_id.values():
        row.parent_sub_client_id = None
    if by_id and ready(db):
        for child, parent in db.query(SubClientHierarchy.sub_client_id, SubClientHierarchy.parent_sub_client_id).filter(
                SubClientHierarchy.sub_client_id.in_(by_id)):
            by_id[child].parent_sub_client_id = parent


def has_children(db, sub_id):
    return ready(db) and db.query(SubClientHierarchy.sub_client_id).filter_by(
        parent_sub_client_id=sub_id).first() is not None


def get_first_level_parent(db, parent_sub_client_id, *, root_id=None, lock=False):
    query = db.query(SubClient).filter_by(id=parent_sub_client_id)
    if lock:
        query = query.with_for_update().populate_existing()
    parent = query.first()
    if not parent:
        raise HTTPException(404, '上级子客户不存在，请刷新客户资料')
    if root_id is not None and parent.parent_client_id != root_id:
        raise HTTPException(422, '上级子客户不属于当前母客户')
    if parent_id_for(db, parent.id):
        raise HTTPException(422, '只支持在一级子客户下添加二级子客户')
    if len(parent.sub_client_code) > 56:
        raise HTTPException(422, '上级编号过长，请先将一级子客户编号缩短至 56 个字符以内')
    return parent


def validate_child_number(db, parent, code):
    prefix = parent.sub_client_code + '.'
    if not code.startswith(prefix) or not re.fullmatch(r'[0-9]{3,}', code[len(prefix):]) or len(code) > 60:
        raise HTTPException(422, '二级子客户编号与上级不符，请重新取号')
    if db.query(SubClient.id).filter_by(sub_client_code=code).first():
        raise HTTPException(409, '子客户编号已使用，请重新取号')


def add_link(db, child, parent_id):
    if not ready(db):
        raise HTTPException(503, '二级子客户功能尚未初始化，未保存本次修改')
    db.add(SubClientHierarchy(sub_client_id=child.id, parent_sub_client_id=parent_id))
    db.flush()
