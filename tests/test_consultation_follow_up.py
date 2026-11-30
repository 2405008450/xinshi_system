from datetime import datetime, timezone, timedelta
from uuid import uuid4
from test_chat_participant_access import environment
from models import Consultation
import consultation_follow_up as follow


def test_append_keeps_legacy_and_deduplicates_retry(environment):
    db, (actor, person, _) = environment
    row=Consultation(id=uuid4(), consultation_code='INQ-FOLLOW', follow_up_count=3, follow_up_status='原状态', follow_up_remarks='历史备注')
    db.add(row);db.commit()
    first=follow.FollowUpWrite(request_id=uuid4(), occurred_at=datetime(2026,11,30,10,tzinfo=timezone(timedelta(hours=8))), status='等待回复', remarks='已联系客户', person_id=person.id)
    result=follow.create(row.id, first, db, actor)
    assert follow.create(row.id, first, db, actor)['id']==result['id']
    second=first.model_copy(update={'request_id':uuid4(), 'status':'已回复', 'remarks':'确认需求'})
    follow.create(row.id, second, db, actor)
    data=follow.listing(row.id,1,10,db)
    assert data['total']==2 and data['total_follow_up_count']==5
    assert data['legacy']['count']==3 and data['legacy']['remarks']=='历史备注'
    assert {item['remarks'] for item in data['items']}=={'已联系客户','确认需求'}
    assert follow.listing(row.id,2,1,db)['total']==2
    assert len(follow.listing(row.id,2,1,db)['items'])==1


def test_migration_creates_only_follow_up_table_and_is_repeatable(environment):
    from sqlalchemy import inspect
    from tools.apply_consultation_follow_up_migration import apply_migration
    db,_=environment
    follow.ConsultationFollowUp.__table__.drop(db.connection())
    before=set(inspect(db.connection()).get_table_names())
    apply_migration(db.connection());apply_migration(db.connection())
    assert set(inspect(db.connection()).get_table_names())-before=={'consultation_follow_up'}


def test_batch_is_atomic_and_retry_does_not_duplicate(environment):
    import pytest
    from fastapi import HTTPException
    db,(actor,person,_)=environment
    row=Consultation(id=uuid4(),consultation_code='INQ-BATCH',follow_up_count=0)
    db.add(row);db.commit()
    def entry(**changes):
        return follow.FollowUpWrite(request_id=uuid4(),occurred_at=datetime(2026,11,30,10,tzinfo=timezone(timedelta(hours=8))),status='已联系',remarks='批量记录',**changes)
    first=entry();invalid=entry(person_id=uuid4())
    with pytest.raises(HTTPException):follow.create_batch(row.id,follow.FollowUpBatch(items=[first,invalid]),db,actor)
    assert follow.listing(row.id,1,10,db)['total']==0
    batch=follow.FollowUpBatch(items=[first,entry(person_id=person.id)])
    follow.create_batch(row.id,batch,db,actor);follow.create_batch(row.id,batch,db,actor)
    assert follow.listing(row.id,1,10,db)['total']==2
    assert db.get(Consultation,row.id).follow_up_count==2
