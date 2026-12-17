from uuid import uuid4
import pytest
from fastapi import HTTPException
from test_chat_participant_access import environment
import finance_payment_screenshots as f
from tools.apply_finance_payment_screenshot_migration import apply_migration


def test_receipt(environment,monkeypatch):
    db,(actor,other,_) = environment
    f.Receipt.__table__.drop(db.connection(),checkfirst=True)
    apply_migration(db.connection())
    apply_migration(db.connection())
    assert sum(map(len,f.ACCOUNTS.values()))==13
    uid=uuid4()
    from PIL import Image
    from io import BytesIO
    buf=BytesIO()
    Image.new('RGB',(40,20),'white').save(buf,'PNG')
    db.add(f.Blob(sha256='a'*64,content=buf.getvalue(),byte_size=len(buf.getvalue()),content_type='image/png'))
    db.add(f.Image(id=uid,blob_sha256='a'*64,uploaded_by=actor.id,retention_kind='business'))
    db.commit()
    data=f.Edit(content=f'![截图]({f.screenshots.signed_reference(uid)})')
    with pytest.raises(HTTPException):f.save('shop',data,db,other)
    saved=f.save('shop',data,db,actor)
    from uuid import UUID
    rid=UUID(saved['id'])
    table={'layout':'aligned','columns':1,'rows':[[{'text':'CNY 123','colspan':1,'rowspan':1}]]}
    monkeypatch.setattr(f,'get_user_permission_codes',lambda db,uid:['finance:write'])
    monkeypatch.setattr(f,'recognize',lambda content,on_phase:table)
    assert f.ocr('shop',rid,uid,1,db,actor)[str(uid)]==table
    assert table['elapsed_seconds']>0
    old=db.get(f.Receipt,rid)
    assert old.draft_key is None and old.confirmed_by is None
    assert old.results['_archived_at'].endswith('+08:00')
    assert old.results['_events'][0]['actor_id']==str(actor.id)
    assert f.save('shop',data,db,actor)['id']!=saved['id']
    assert f.history('shop',0,db,actor)[0]['results'][str(uid)]==table
    assert not f.history('lulu',0,db,actor)
    monkeypatch.setattr(f,'recognize',lambda *_:dict(rows=[[dict(text='新结果')]]))
    assert f.ocr('shop',rid,uid,1,db,actor,force=True)[str(uid)]['rows'][0][0]['text']=='新结果'
    assert old.results['_events'][0]['table']['rows'][0][0]['text']=='CNY 123'
    assert len(old.results['_incoming'])==1
    with pytest.raises(HTTPException):
        f.delete_image('shop',rid,uid,1,db,actor)
    deleted=f.delete_image('shop',rid,uid,2,db,actor)
    assert not deleted['content'] and not deleted['results']['_incoming']
    assert [e['action'] for e in deleted['results']['_events']]==['提取','重新提取','删除']
    with pytest.raises(HTTPException):
        f.ocr('shop',rid,uid,3,db,actor,force=True)
    old=f.Receipt(account='shop',created_by=actor.id,confirmed_by=other.id,revision=2,content=data.content)
    db.add(old)
    old.results={str(uid):'CNY 123'}
    db.commit()
    rid=old.id
    monkeypatch.setattr(f,'recognize',lambda *_:table)
    monkeypatch.setattr(f,'get_user_permission_codes',lambda db,uid:['finance:read'])
    with pytest.raises(HTTPException):
        f.ocr('shop',rid,uid,2,db,actor,force=True)
    assert f.ocr('shop',rid,uid,2,db,actor)[str(uid)]==table
    assert old.results[str(uid)]=='CNY 123'
    monkeypatch.setattr(f,'get_user_permission_codes',lambda db,uid:['finance:write'])
    assert f.ocr('shop',rid,uid,2,db,actor)[str(uid)]==table
    assert old.confirmed_by==other.id and old.revision==2
    with pytest.raises(HTTPException):f.ocr('lulu',rid,uid,2,db,actor)
    def failed(*args):
        raise HTTPException(422,'无法识别')
    monkeypatch.setattr(f,'recognize',failed)
    with pytest.raises(HTTPException):
        f.ocr('shop',rid,uid,2,db,actor,force=True)
    assert old.results['_events'][-1]['action']=='提取失败'
    assert old.results[str(uid)]==table



def test_all_modules_followups(environment):
    import finance_collection_followup as follow
    from models import Client
    db,(actor,person,_) = environment
    client=Client(id=uuid4(),client_code='ALL',client_name='模拟跨项目客户')
    db.add(client)
    db.commit()
    for name in ('translation','interpretation','annotation','recruitment'):
        data=follow.FollowupWrite(module=name,person_id=person.id,request_id=uuid4(),
            occurred_at='2026-12-17T09:00:00+08:00',content='模拟记录')
        follow.append(client.id,data,db,actor)
    assert follow.summary('all',[client.id],None,db)['items'][0]['count']==4
    assert follow.listing(client.id,'all',None,0,10,db)['total']==4
    assert follow.listing(client.id,'translation',None,0,10,db)['total']==1
    assert follow.clients('all',False,[],'','','customer',None,0,1000,db,actor)['total']==0



def test_grid_spans_and_blank():
    import numpy as np
    from payment_screenshot_table import grid
    image=np.full((200,340,3),255,dtype=np.uint8)
    for y in (10,65,175):
        image[y:y+2,10:312]=0
    image[120:122,110:312]=0
    for x in (10,310):
        image[10:177,x:x+2]=0
    for x in (110,210):
        image[65:177,x:x+2]=0
    result=grid(image,[(35,23,112,40,'收款明细'),(32,89,77,107,'日期'),
                       (125,80,166,98,'客户甲'),(244,141,300,157,'40.00')])
    header,second,third=result['rows']
    assert header[0]['colspan']==3
    assert second[0]['rowspan']==2
    assert [c['text'] for c in third]==['','40.00']


def test_borderless_position_order():
    from payment_screenshot_table import borderless
    result=borderless([(210,50,271,68,'58.00'),(12,50,72,67,'12月'),
                       (14,10,58,24,'日期'),(112,12,172,29,'付款人'),(215,10,266,30,'金额')])
    assert [[c['text'] for c in r] for r in result['rows']]==[['日期','付款人','金额'],['12月','','58.00']]


def test_progress_queue_and_estimates(monkeypatch):
    import payment_screenshot_progress as progress
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    from time import sleep
    monkeypatch.setattr(progress,'_samples',deque(maxlen=60))
    def second():
        with progress.queued('b',200000) as job:
            assert progress.status('b')['ahead']==0
            assert job.phase=='loading'
    with ThreadPoolExecutor(1) as pool:
        with progress.queued('a',200000) as job:
            future=pool.submit(second)
            for _ in range(100):
                if progress.status('b')['phase']=='queued':break
                sleep(.01)
            assert progress.status('b')['ahead']==1
            assert progress.status('a')['phase']=='loading'
            assert progress.status('b')['remaining']>progress.status('a')['remaining']
            job.advance('recognizing')
            assert progress.status('a')['phase']=='recognizing'
            job.advance('restoring')
            assert progress.status('a')['phase']=='restoring'
        future.result(timeout=2)
    assert progress.estimate(200000)==job.durations
    assert progress.status('a')['phase']=='pending'
    with pytest.raises(RuntimeError):
        with progress.queued('broken',200000):
            raise RuntimeError()
    assert progress.status('broken')['phase']=='pending'
