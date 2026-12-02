from uuid import uuid4
from sqlalchemy import update,delete,insert
from tests.test_chat_participant_access import environment
from models import AppUser
from system_change_audit import SystemChangeAudit,bind_actor,clean

def test_orm_bulk_and_core_changes_capture_before_after_actor_and_transactions(environment):
 db,(actor,person,other)=environment
 bind_actor(db,actor)
 before=person.full_name
 person.full_name='改名一';db.commit()
 first=db.query(SystemChangeAudit).filter_by(resource='app_user').one()
 assert first.before['full_name']==before and first.after['full_name']=='改名一'
 assert first.actor_id==actor.id and first.actor_name==actor.full_name
 db.query(AppUser).filter_by(id=person.id).update({'full_name':'批量改名'});db.commit()
 assert db.query(SystemChangeAudit).filter_by(resource='app_user').count()==2
 db.execute(update(AppUser).where(AppUser.id==person.id).values(full_name='Core改名'));db.commit()
 assert db.query(SystemChangeAudit).filter_by(resource='app_user').count()==3
 person.full_name='应回滚';db.flush();db.rollback()
 assert db.query(SystemChangeAudit).filter_by(resource='app_user').count()==3
 uid=uuid4();db.execute(insert(AppUser).values(id=uid,username='audit-test',full_name='审计新增',password_hash='DO-NOT-LOG',is_active=True));db.commit()
 created=db.query(SystemChangeAudit).filter_by(operation='create',resource='app_user').one()
 assert created.after['id']==str(uid) and created.after['password_hash']=='（敏感内容已隐藏）'
 db.execute(delete(AppUser).where(AppUser.id==uid));db.commit()
 removed=db.query(SystemChangeAudit).filter_by(operation='delete',resource='app_user').one()
 assert removed.before['full_name']=='审计新增' and removed.after is None

def test_nested_credentials_hidden_and_sensitive_change_still_recorded(environment):
 db,(actor,person,_)=environment;bind_actor(db,actor)
 person.password_hash='new secret';db.commit()
 row=db.query(SystemChangeAudit).filter_by(resource='app_user').one()
 assert 'password_hash' in row.changed_fields
 assert row.before['password_hash']==row.after['password_hash']=='（敏感内容已隐藏）'
 assert clean({'payload':{'token':'secret','name':'正常'}})=={'payload':{'token':'（敏感内容已隐藏）','name':'正常'}}


def test_server_generated_primary_key_is_in_create_snapshot(environment):
 from sqlalchemy import Table,Column,String,MetaData,text
 db,(actor,_,_)=environment
 table=Table('audit_server_id_probe',MetaData(),Column('id',String,primary_key=True,server_default=text("'generated-id'")),Column('label',String))
 table.create(db.connection());bind_actor(db,actor)
 db.execute(table.insert().values(label='自动生成编号'));db.commit()
 audit=db.query(SystemChangeAudit).filter_by(resource='audit_server_id_probe').one()
 assert audit.after['id']=='generated-id' and 'generated-id' in audit.record_key


def test_own_scope_contact_privacy_and_search_do_not_reveal_hidden_content(environment,monkeypatch):
 from system_change_audit import listing
 db,(actor,person,_)=environment
 db.add(SystemChangeAudit(resource='client_contact_person',record_key='demo-contact',operation='update',actor_id=actor.id,actor_name=actor.full_name,before={'name':'保密联系人','phone':'13912345678'},after={'name':'保密联系人','phone':'13987654321'},changed_fields=['phone']))
 db.add(SystemChangeAudit(resource='consultation',record_key='someone-else',operation='update',actor_id=person.id,actor_name=person.full_name,before={},after={'remarks':'其他人'},changed_fields=['remarks']))
 db.commit()
 monkeypatch.setattr('client_contact_privacy.can_view_client_contacts',lambda *args:False)
 result=listing(keyword='',resource='',page=1,limit=20,db=db,user=actor)
 assert result['total']==1 and result['content_search_available'] is False
 assert '保密' not in str(result) and '139' not in str(result)
 assert listing(keyword='13987654321',resource='',page=1,limit=20,db=db,user=actor)['total']==0


def test_upsert_and_mapping_bulk_updates_preserve_before_state_and_ignore_noops(environment):
 from sqlalchemy.dialects.sqlite import insert as sqlite_insert
 db,(actor,person,_)=environment;bind_actor(db,actor)
 old=person.full_name
 db.execute(sqlite_insert(AppUser).values(id=person.id,username=person.username,full_name='冲突更新',password_hash='unused',is_active=True).on_conflict_do_update(index_elements=['id'],set_={'full_name':'冲突更新'}));db.commit()
 first=db.query(SystemChangeAudit).filter_by(resource='app_user').one()
 assert first.operation=='update' and first.before['full_name']==old and first.after['full_name']=='冲突更新'
 db.execute(sqlite_insert(AppUser).values(id=person.id,username=person.username,full_name='不应写入',password_hash='unused',is_active=True).on_conflict_do_nothing(index_elements=['id']));db.commit()
 assert db.query(SystemChangeAudit).filter_by(resource='app_user').count()==1
 db.bulk_update_mappings(AppUser,[{'id':person.id,'full_name':'映射批量更新'}]);db.commit()
 assert db.query(SystemChangeAudit).filter_by(resource='app_user').count()==2


def test_multiple_values_insert_records_each_real_row(environment):
 db,(actor,_,_)=environment;bind_actor(db,actor)
 identifiers=[uuid4(),uuid4()]
 db.execute(insert(AppUser).values([{'id':uid,'username':f'audit-multi-{index}','full_name':f'批量新增{index}','password_hash':'hidden','is_active':True} for index,uid in enumerate(identifiers)]));db.commit()
 logs=db.query(SystemChangeAudit).filter_by(resource='app_user').all()
 assert len(logs)==2
 assert {row.after['id'] for row in logs}=={str(uid) for uid in identifiers}
