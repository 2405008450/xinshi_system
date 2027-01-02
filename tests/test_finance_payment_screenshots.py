from collections import deque
from uuid import uuid4
import pytest
from fastapi import HTTPException
from test_chat_participant_access import environment
import finance_payment_screenshots as f
import payment_screenshot_progress as progress
from tools.apply_finance_payment_screenshot_migration import apply_migration


@pytest.fixture
def empty_samples(monkeypatch):
    monkeypatch.setattr(progress,'_samples',deque(maxlen=progress._samples.maxlen))


@pytest.mark.parametrize('stage',['ledger','saving'])
def test_retry_after_ledger_timeout_uses_saved_ocr(environment,monkeypatch,stage):
    import incoming_payments
    import incoming_assignments
    from io import BytesIO
    from PIL import Image
    from uuid import UUID
    db,(actor,*_)=environment
    image=uuid4()
    buf=BytesIO()
    Image.new('RGB',(40,20),'white').save(buf,'PNG')
    db.add(f.Blob(sha256='b'*64,content=buf.getvalue(),byte_size=len(buf.getvalue()),content_type='image/png'))
    db.add(f.Image(id=image,blob_sha256='b'*64,uploaded_by=actor.id,retention_kind='business'))
    db.commit()
    saved=f.save('shop',f.Edit(content=f'![截图]({f.screenshots.signed_reference(image)})'),db,actor)
    rid=UUID(saved['id'])
    key=(actor.id,'shop',rid,image)
    op=uuid4()
    monkeypatch.setattr(f,'get_user_permission_codes',lambda *_:['finance:write'])
    monkeypatch.setattr(f,'recognize',lambda *_:dict(layout='aligned',columns=1,rows=[[dict(text='CNY 123')]]))
    module,name=(incoming_payments,'process') if stage=='ledger' else (incoming_assignments,'commit_image')
    real=getattr(module,name)
    def timeout(db,user,row,*args,**kwargs):
        assert progress.status(key)['phase']=='checking'
        progress.phase('ledger')
        assert progress.status(key)['phase']=='ledger'
        row.results={**row.results,'_incoming':[{'invalid':True}]}
        db.flush()
        raise TimeoutError()
    def fail_commit(db,row,*args,**kwargs):
        assert progress.status(key)['phase']=='saving'
        db.flush()
        raise TimeoutError()
    monkeypatch.setattr(module,name,timeout if stage=='ledger' else fail_commit)
    with pytest.raises(HTTPException,match='识别结果已保存'):
        f.ocr('shop',rid,image,1,db,actor,operation_id=op)
    assert progress.status(key)['phase']=='pending'
    assert f.saved_operation('shop',rid,image,op,db,actor)['state']=='failed'
    record=db.get(f.Receipt,rid)
    assert '_pending_ocr' in record.results and '_pending_ocr' not in f.serialize(record)['results']
    assert str(image) not in record.results and not record.results.get('_incoming')
    monkeypatch.setattr(module,name,real)
    monkeypatch.setattr(f,'recognize',lambda *_:pytest.fail('重复识别'))
    result=f.ocr('shop',rid,image,1,db,actor)
    assert result[str(image)]['rows'][0][0]['text']=='CNY 123'
    assert '_pending_ocr' not in db.get(f.Receipt,rid).results
    assert len(f.ocr('shop',rid,image,1,db,actor)['_events'])==2


def test_receipt(environment,monkeypatch,empty_samples):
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
    results=iter([table,dict(rows=[[dict(text='新结果')]])])
    def recognize(content,on_phase):
        on_phase('recognizing')
        on_phase('restoring')
        return next(results)
    monkeypatch.setattr(f,'recognize',recognize)
    operation=uuid4()
    assert f.ocr('shop',rid,uid,1,db,actor,operation_id=operation)[str(uid)]==table
    result=f.saved_operation('shop',rid,uid,operation,db,actor)
    assert result['state']=='saved' and result['results'][str(uid)]==table
    assert f.saved_operation('shop',rid,uid,uuid4(),db,actor)['state']=='pending'
    assert f.saved_operation('shop',rid,uid,operation,db,other)['state']=='pending'
    assert table['elapsed_seconds']>0
    assert f.ocr('shop',rid,uid,1,db,actor)[str(uid)]==table
    assert len(progress._samples)==1  # 打开缓存原表不产生新样本。
    old=db.get(f.Receipt,rid)
    assert old.draft_key is None and old.confirmed_by is None
    assert old.results['_archived_at'].endswith('+08:00')
    assert old.results['_events'][0]['actor_id']==str(actor.id)
    assert f.save('shop',data,db,actor)['id']!=saved['id']
    assert f.history('shop',0,db,actor)[0]['results'][str(uid)]==table
    assert not f.history('lulu',0,db,actor)
    assert f.ocr('shop',rid,uid,1,db,actor,force=True)[str(uid)]['rows'][0][0]['text']=='新结果'
    assert len(progress._samples)==2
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


def test_progress_queue_and_estimates(empty_samples):
    from concurrent.futures import ThreadPoolExecutor
    from time import sleep
    def second():
        with progress.queued('b',200000) as job:
            assert progress.status('b')['ahead']==0
            assert job.phase=='loading'
            assert job.estimates==progress.estimate(200000)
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


def test_progress_uses_last_ten_completed_reads_including_repeated_images(monkeypatch,empty_samples):
    clock=int(progress.monotonic())+1
    monkeypatch.setattr(progress,'monotonic',lambda:clock)
    assert progress.estimate(500000)==dict(loading=10,recognizing=3,restoring=.8)
    for i,duration in enumerate([999,1,2,3,4,5,6,7,8,9,25]):
        with progress.queued('same-image',500000+i) as job:
            if i==1:
                assert job.estimates==dict(loading=999,recognizing=1998,restoring=2997)
            clock+=duration
            job.advance('recognizing')
            clock+=2*duration
            job.advance('restoring')
            clock+=3*duration
    with pytest.raises(RuntimeError):
        with progress.queued('failed',500000) as job:
            clock+=100
            job.advance('recognizing')
            clock+=100
            job.advance('restoring')
            raise RuntimeError()
    # 首次同尺寸的极慢样本已滚出窗口，剩余十次耗时均值为 7，区别于中位数 5.5。
    with progress.queued('next',500000) as job:
        assert job.estimates==dict(loading=7,recognizing=14,restoring=21)
        assert progress.status('next')['estimate']==42
        clock+=4
        job.advance('recognizing')
        clock+=3
        assert progress.status('next')['remaining']==32


def test_upload_info_and_unique_names(environment):
    from datetime import timedelta
    from uuid import UUID
    db, (actor, *_) = environment
    now = f.now()
    for index in range(12):
        uid = str(uuid4())
        db.add(f.Receipt(account='lulu', created_by=actor.id, created_at=now-timedelta(minutes=index),
                         content='test', results={'_upload_names': {uid:f'{index}.png'},
                         uid:{'elapsed_seconds':index+1}}))
    db.commit()
    info = f.upload_info('lulu', db, actor)
    assert info['samples'] == list(range(1,11)) and len(info['names']) == 12
    assert f.upload_info('shop', db, actor)['names'] == []
    uid = uuid4()
    db.add(f.Blob(sha256='b'*64,content=b'123',byte_size=3,content_type='image/png'))
    db.add(f.Image(id=uid,blob_sha256='b'*64,uploaded_by=actor.id,retention_kind='business'))
    db.commit()
    data = f.Edit(content=f'![截图]({f.screenshots.signed_reference(uid)})', upload_name='11.png')
    with pytest.raises(HTTPException) as exc:
        f.save('lulu',data,db,actor)
    assert exc.value.status_code == 409
    saved = f.save('shop',data,db,actor)
    assert f.upload_info('shop',db,actor)['names'] == ['11.png']
    f.delete_image('shop',UUID(saved['id']),uid,1,db,actor)
    assert f.upload_info('shop',db,actor)['names'] == []


@pytest.mark.parametrize('action',['提取失败','暂停识别','停止识别'])
def test_failed_named_image_does_not_keep_next_image_in_draft(environment,action):
    from uuid import UUID
    db, (actor, *_) = environment
    first, second = uuid4(), uuid4()
    db.add(f.Blob(sha256='c'*64,content=b'123',byte_size=3,content_type='image/png'))
    for uid in (first, second):
        db.add(f.Image(id=uid,blob_sha256='c'*64,uploaded_by=actor.id,retention_kind='business'))
    db.commit()
    text = f'备注![截图]({f.screenshots.signed_reference(first)})'
    saved = f.save('lulu', f.Edit(content=text,upload_name='A.png'), db, actor)
    original = db.get(f.Receipt,UUID(saved['id']))
    f.log_event(original,actor,first,action)
    db.commit()
    new = f.save('lulu',f.Edit(id=original.id,revision=1,upload_name='B.png',
                 content=text+f'![截图]({f.screenshots.signed_reference(second)})'),db,actor)
    assert original.content == text and original.draft_key is None
    assert original.results['_events'][0]['action'] == action
    assert new['id'] != saved['id'] and f.screenshots.references(new['content']) == {second}
    assert f.upload_info('lulu',db,actor)['names'] == ['A.png','B.png']


@pytest.mark.parametrize('action',['pause','stop'])
def test_interrupt_draft_prevents_stale_ocr(environment,monkeypatch,action,empty_samples):
    from uuid import UUID
    from unittest.mock import Mock
    from io import BytesIO
    from PIL import Image
    db,(actor,*_)=environment
    apply_migration(db.connection())
    image=uuid4()
    content=BytesIO()
    Image.new('RGB',(20,20),'white').save(content,'PNG')
    db.add(f.Blob(sha256='b'*64,content=content.getvalue(),byte_size=len(content.getvalue()),content_type='image/png'))
    db.add(f.Image(id=image,blob_sha256='b'*64,uploaded_by=actor.id,retention_kind='business'))
    db.commit()
    monkeypatch.setattr(f,'get_user_permission_codes',lambda db,uid:['finance:write'])
    data=f.Edit(content=f'![截图]({f.screenshots.signed_reference(image)})')
    saved=f.save('shop',data,db,actor)
    uid=UUID(saved['id'])
    worker=Mock()
    def interrupted(content,advance):
        progress.bind_worker(worker)
        advance('recognizing')
        progress.interrupt((actor.id,'shop',uid,image),0)
        worker.kill.assert_not_called()
        result=f.interrupt_upload('shop',uid,image,1,action,db,actor)
        assert result['revision']==2
        worker.kill.assert_called_once()
        return dict(rows=[[{'text':'不能写入'}]])
    monkeypatch.setattr(f,'recognize',interrupted)
    with pytest.raises(HTTPException) as exc:
        f.ocr('shop',uid,image,1,db,actor)
    assert exc.value.status_code==409
    assert not progress._samples
    draft=db.get(f.Receipt,uid)
    assert str(image) not in draft.results and draft.draft_key and draft.content==data.content
    with pytest.raises(HTTPException):
        f.ocr('shop',uid,image,1,db,actor)
    if action=='pause':
        monkeypatch.setattr(f,'recognize',lambda *_:dict(rows=[[{'text':'重新读取'}]]))
        result=f.ocr('shop',uid,image,2,db,actor)
        assert result[str(image)]['rows'][0][0]['text']=='重新读取'
        with pytest.raises(HTTPException):
            f.interrupt_upload('shop',uid,image,2,'stop',db,actor)
    else:
        result=f.delete_image('shop',uid,image,2,db,actor)
        assert not result['content']
        assert [e['action'] for e in result['results']['_events']]==['停止识别','删除']
