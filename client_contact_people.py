"""客户与子客户的多联系人名录，供项目选择并同步新增姓名。"""
from uuid import UUID, uuid4
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, Uuid, inspect, or_
from sqlalchemy.orm import Session
from sqlalchemy import Text
from models import Base, Client, SubClient
from annotation_progress_time import business_now


def primary_contact_summary(value):
    """兼容长度为 100 的主联系方式字段，完整内容留在联系人详情。"""
    return ((value or '').splitlines() or [''])[0][:100]


class ClientContactPerson(Base):
    __tablename__ = 'client_contact_person'
    __table_args__ = (
        CheckConstraint('(client_id IS NOT NULL AND sub_client_id IS NULL) OR (client_id IS NULL AND sub_client_id IS NOT NULL)', name='ck_client_contact_person_owner'),
        UniqueConstraint('client_id','normalized_name',name='uq_client_contact_person_client_name'),
        UniqueConstraint('sub_client_id','normalized_name',name='uq_client_contact_person_sub_name'),
    )
    id = Column(Uuid, primary_key=True, default=uuid4)
    client_id = Column(Uuid, ForeignKey('client.id', ondelete='CASCADE'), index=True)
    sub_client_id = Column(Uuid, ForeignKey('sub_client.id', ondelete='CASCADE'), index=True)
    contact_name = Column(String(100), nullable=False)
    normalized_name = Column(String(100), nullable=False)
    position = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=business_now, onupdate=business_now)


class ClientContactPersonDetail(Base):
    __tablename__ = 'client_contact_person_detail'
    person_id = Column(Uuid, ForeignKey('client_contact_person.id', ondelete='CASCADE'), primary_key=True)
    contact_method = Column(Text, nullable=False, default='')
    description = Column(Text, nullable=False, default='')


class ClientContactPersonJobTitle(Base):
    __tablename__ = 'client_contact_person_job_title'
    person_id = Column(Uuid, ForeignKey('client_contact_person.id', ondelete='CASCADE'), primary_key=True)
    job_title = Column(String(100), nullable=False)


class ClientContactPersonAffiliation(Base):
    __tablename__ = 'client_contact_person_affiliation'
    person_id = Column(Uuid, ForeignKey('client_contact_person.id', ondelete='CASCADE'), primary_key=True)
    department = Column(String(100), nullable=False, default='')
    company = Column(String(200), nullable=False, default='')


class ClientContactPersonCompanyWechat(Base):
    __tablename__ = 'client_contact_person_company_wechat'
    person_id = Column(Uuid, ForeignKey('client_contact_person.id', ondelete='CASCADE'), primary_key=True)
    company_wechat = Column(String(200), nullable=False, default='')


def load_company_wechats(db, people):
    if not people or not inspect(db.connection()).has_table(ClientContactPersonCompanyWechat.__tablename__):
        return {}
    table = ClientContactPersonCompanyWechat
    return dict(db.query(table.person_id, table.company_wechat).filter(table.person_id.in_([p.id for p in people])).all())


def load_affiliations(db, people):
    if not people or not inspect(db.connection()).has_table(ClientContactPersonAffiliation.__tablename__):
        return {}
    return {row.person_id: row for row in db.query(ClientContactPersonAffiliation).filter(
        ClientContactPersonAffiliation.person_id.in_([person.id for person in people])).all()}


def load_job_titles(db, people):
    if not people or not inspect(db.connection()).has_table(ClientContactPersonJobTitle.__tablename__):
        return {}
    table = ClientContactPersonJobTitle
    return dict(db.query(table.person_id, table.job_title).filter(table.person_id.in_([p.id for p in people])).all())


def attach_details(db, owner, people=None, details=None, job_titles=None, affiliations=None, company_wechats=None):
    people = people if people is not None else [row for row in owner_rows(db,owner) if row.is_active]
    if details is None:
        details = {}
        if people and inspect(db.connection()).has_table(ClientContactPersonDetail.__tablename__):
            details = {row.person_id:row for row in db.query(ClientContactPersonDetail).filter(ClientContactPersonDetail.person_id.in_([p.id for p in people])).all()}
    owner.contact_people = [dict(name=p.contact_name,contact_method=details[p.id].contact_method if p.id in details else (owner.manager_contact or '') if index==0 else '',description=details[p.id].description if p.id in details else '') for index,p in enumerate(people)]
    if job_titles is None:
        job_titles = load_job_titles(db, people)
    for person, entry in zip(people, owner.contact_people):
        if person.id in job_titles:
            entry['job_title'] = job_titles[person.id]
    if affiliations is None:
        affiliations = load_affiliations(db, people)
    for person, entry in zip(people, owner.contact_people):
        if person.id in affiliations:
            row = affiliations[person.id]
            entry.update(department=row.department, company=row.company)
    if company_wechats is None:
        company_wechats = load_company_wechats(db, people)
    for person, entry in zip(people, owner.contact_people):
        if person.id in company_wechats:
            entry['company_wechat'] = company_wechats[person.id]
    if not people:
        owner.contact_people = [dict(name=name,contact_method=(owner.manager_contact or '') if index==0 else '',description='') for index,name in enumerate(owner.contact_names)]


def replace_details(db, owner, people, *, system_transfer=False):
    # 转换时联系方式从服务端原档案迁入。普通表单仍不可覆盖被隐藏的字段。
    write_methods = system_transfer or db.info.get('client_contacts_visible',True)
    if not inspect(db.connection()).has_table(ClientContactPersonDetail.__tablename__):raise ValueError('客户联系人详情表尚未初始化')
    names=[p.name.strip() for p in people]
    if len({name.casefold() for name in names})!=len(names):raise ValueError('同一客户的联系人姓名不能重复')
    has_job_titles = any(value.job_title is not None for value in people) and inspect(
        db.connection(),
    ).has_table(ClientContactPersonJobTitle.__tablename__)
    if not has_job_titles and any((value.job_title or '').strip() for value in people):
        raise ValueError('客户联系人职位表尚未初始化')
    has_affiliations = inspect(db.connection()).has_table(ClientContactPersonAffiliation.__tablename__)
    if not has_affiliations and any((value.department or '').strip() or (value.company or '').strip() for value in people):
        raise ValueError('客户联系人部门与公司表尚未初始化')
    has_company_wechat = inspect(db.connection()).has_table(ClientContactPersonCompanyWechat.__tablename__)
    if not has_company_wechat and any((value.company_wechat or '').strip() for value in people):
        raise ValueError('客户联系人所在微信表尚未初始化')
    replace(db,owner,names);db.flush()
    existing={p.normalized_name:p for p in owner_rows(db,owner)}
    details={}
    for value in people:
        person=existing[value.name.strip().casefold()]
        detail=db.get(ClientContactPersonDetail,person.id)
        if detail is None:detail=ClientContactPersonDetail(person_id=person.id,contact_method='',description='');db.add(detail)
        details[person.id]=detail
        if write_methods:detail.contact_method=value.contact_method or ''
        detail.description=value.description or ''
        if has_company_wechat and value.company_wechat is not None and write_methods:
            stored_wechat = db.get(ClientContactPersonCompanyWechat, person.id)
            if stored_wechat is None:
                stored_wechat = ClientContactPersonCompanyWechat(person_id=person.id)
                db.add(stored_wechat)
            stored_wechat.company_wechat = value.company_wechat.strip()
        if has_affiliations and (value.department is not None or value.company is not None):
            affiliation = db.get(ClientContactPersonAffiliation, person.id)
            if affiliation is None:
                affiliation = ClientContactPersonAffiliation(person_id=person.id)
                db.add(affiliation)
            for field in ('department', 'company'):
                if getattr(value, field) is not None:
                    setattr(affiliation, field, getattr(value, field).strip())
        if has_job_titles and value.job_title is not None:
            title = value.job_title.strip()
            stored = db.get(ClientContactPersonJobTitle, person.id)
            if title and stored:
                stored.job_title = title
            elif title:
                db.add(ClientContactPersonJobTitle(person_id=person.id, job_title=title))
            elif stored:
                db.delete(stored)
    first=existing[names[0].casefold()]
    # 新详情尚未落库时直接使用本次创建的对象，兼容生产会话关闭 autoflush。
    if write_methods:
        owner.manager_contact=primary_contact_summary(details[first.id].contact_method)


def ready(db):
    if 'client_contact_people_ready' not in db.info:
        db.info['client_contact_people_ready'] = inspect(db.connection()).has_table(ClientContactPerson.__tablename__)
    return db.info['client_contact_people_ready']


def normalize_names(names):
    result=[];seen=set()
    if len(names or [])>100: raise ValueError('每个客户最多维护100位联系人')
    for raw in names or []:
        name=str(raw or '').strip()
        if not name: raise ValueError('请填写每位客户联系人的姓名')
        if len(name)>100: raise ValueError('客户联系人姓名不能超过100个字符')
        key=name.casefold()
        if key not in seen:result.append(name);seen.add(key)
    return result


def owner_rows(db, owner):
    column=ClientContactPerson.sub_client_id if isinstance(owner,SubClient) else ClientContactPerson.client_id
    return db.query(ClientContactPerson).filter(column==owner.id).order_by(ClientContactPerson.position,ClientContactPerson.id).all()


def names_for(db, owner):
    rows=[row.contact_name for row in owner_rows(db,owner) if row.is_active] if ready(db) else []
    if rows:return rows
    legacy=str(owner.client_manager or '').strip()
    return [legacy] if legacy else []


def attach(db, clients=(), sub_clients=()):
    owners=[*clients,*sub_clients]
    for client in clients:owners.extend(client.sub_clients or [])
    unique={('sub' if isinstance(owner,SubClient) else 'client',owner.id):owner for owner in owners}
    records={};people_by_owner={};details={};job_titles={};affiliations={};company_wechats={}
    if unique and ready(db):
        client_ids=[key[1] for key in unique if key[0]=='client'];sub_ids=[key[1] for key in unique if key[0]=='sub']
        rows=db.query(ClientContactPerson).filter(ClientContactPerson.is_active.is_(True),or_(ClientContactPerson.client_id.in_(client_ids),ClientContactPerson.sub_client_id.in_(sub_ids))).order_by(ClientContactPerson.position,ClientContactPerson.id).all()
        for row in rows:
            key=('sub',row.sub_client_id) if row.sub_client_id else ('client',row.client_id)
            records.setdefault(key,[]).append(row.contact_name)
            people_by_owner.setdefault(key,[]).append(row)
        if rows and inspect(db.connection()).has_table(ClientContactPersonDetail.__tablename__):
            details={row.person_id:row for row in db.query(ClientContactPersonDetail).filter(ClientContactPersonDetail.person_id.in_([p.id for p in rows])).all()}
        job_titles = load_job_titles(db, rows)
        affiliations = load_affiliations(db, rows)
        company_wechats = load_company_wechats(db, rows)
    for key,owner in unique.items():
        owner.contact_names=records.get(key) or ([owner.client_manager] if owner.client_manager else [])
        attach_details(db,owner,people_by_owner.get(key,[]),details,job_titles,affiliations,company_wechats)


def replace(db, owner, names):
    names=normalize_names(names)
    if not names:raise ValueError('请至少填写一位客户联系人')
    if not ready(db):raise ValueError('客户联系人名录表尚未初始化')
    db.query(type(owner).id).filter(type(owner).id==owner.id).with_for_update().first()
    existing={row.normalized_name:row for row in owner_rows(db,owner)}
    active={name.casefold() for name in names}
    for row in existing.values():row.is_active=row.normalized_name in active
    for position,name in enumerate(names):
        key=name.casefold();row=existing.get(key)
        if not row:
            row=ClientContactPerson(client_id=None if isinstance(owner,SubClient) else owner.id,sub_client_id=owner.id if isinstance(owner,SubClient) else None,normalized_name=key)
            db.add(row)
        row.contact_name=name;row.position=position;row.is_active=True;row.updated_at=business_now()
    owner.client_manager=names[0]
    owner.contact_names=names
    owner.updated_at=business_now().replace(tzinfo=None)
    db.flush()


def ensure(db, owner, name, *, reactivate=True):
    name=normalize_names([name])[0]
    if not ready(db):raise ValueError('客户联系人名录表尚未初始化')
    db.query(type(owner).id).filter(type(owner).id==owner.id).with_for_update().first()
    rows=owner_rows(db,owner)
    found=next((row for row in rows if row.normalized_name==name.casefold()),None)
    if found and (found.is_active or not reactivate):return
    names=[row.contact_name for row in rows if row.is_active]
    legacy=str(owner.client_manager or '').strip()
    if legacy and legacy.casefold() not in {item.casefold() for item in names}:names.insert(0,legacy)
    replace(db,owner,[*names,name])
