from uuid import uuid4
from datetime import datetime
import pytest
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent
import finance_payment_screenshots as f
import incoming_payments as m


def sample(amount='500.0000', header='贷方发生额'):
    return dict(rows=[[dict(text=v) for v in row] for row in [
        ['对方户名','交易日期','交易时间',header],['对账客户0','2026-12-01','09:30:01',amount]]])


def test_parser(monkeypatch):
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    assert next(m.parse(sample()))['amount']=='500.00'
    assert next(m.parse(sample('1,123.00')))['amount']=='1123.00'
    assert next(m.parse(sample('1.002')))['reason']
    assert next(m.parse(sample(header='余额')))['reason']
    assert not list(m.parse(sample('-101')))
    assert next(m.parse(sample(header='交易金额')))['reason']


def test_auto_and_review(context,monkeypatch):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    older=project(db,clients[0],'1','2026-08',True)
    fresh=project(db,clients[0],'2','2026-11',True)
    independent(db,actor,older,fresh)
    image=uuid4()
    receipt=f.Receipt(account='gz_gf',draft_key='gz_gf',content='test',created_by=actor.id,results={})
    db.add(receipt)
    db.flush()
    opts=m.candidates(db,actor,clients[0].id)
    assert len(opts)==2,opts
    m.process(db,actor,receipt,image,sample(opts[0]['amount']))
    db.commit()
    row=receipt.results[m.KEY][0]
    assert row['target']['roots']==[str(fresh.id)] and row['reason']
    import translation_payment_confirmation as tp
    assert tp.read(db,fresh.id)['is_paid']
    m.process(db,actor,receipt,uuid4(),sample(opts[0]['amount']))
    db.commit()
    assert '重复' in receipt.results[m.KEY][-1]['reason']
    m.review(db,actor,receipt,image,2,row['options'][1]['key'],'')
    db.commit()
    assert not tp.read(db,fresh.id)['is_paid']
    assert '人工核对' in tp.read(db,older.id)['receipt_proofs']


def test_match():
    item=dict(amount='100',at='2026-12-03T10:00:00+08:00',fingerprint='abc')
    o=dict(amount='100.00',date='2026-11-01',created='',key='a',roots=['1'],paid=False)
    assert not m.match(item,[o],[])['reason']
    assert not m.match(item,[dict(o,paid=True)],[]).get('target')
    assert not m.match(item,[dict(o,date='2026-12-04')],[]).get('target')
    assert m.match(item,[dict(o,paid=True,key='b',roots=['2']),o],[])['target']==o

def test_business(environment,monkeypatch):
    import business_finance as business
    from tests.test_business_finance_workspace import seed
    db,(actor,*_)=environment
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client,annotation,recruitment=seed(db)
    initial=business.read('annotation',annotation.id,db,actor)
    values=business.Write.model_validate({**initial['payload'],'rates':[{'direction':'标注','amount':'0.2','currency':'CNY','unit':'条','quantity':'3'}],'settlement':{'tax_basis':'incl_tax','payment_method':'monthly'}})
    business.put('annotation',annotation.id,values,db,actor)
    opts=m.candidates(db,actor,client.id)
    assert opts and opts[0]['amount']=='0.60',opts
    row=dict(target=opts[0],amount='0.60',at='2026-12-17T12:00:00+08:00',reason='')
    db.add(f.Receipt(account='gz_gf',created_by=actor.id,content='test',results={m.KEY:[row]}))
    db.commit()
    assert business.read('annotation',annotation.id,db,actor)['received_totals']=={'CNY':'0.60'}
    assert business.ledger('annotation',client_id=client.id,only_mine=False,db=db,user=actor)['audit_units'][0]['payment_status']=='full'


def test_interpretation(environment,monkeypatch):
    from tests.test_interpretation_settlement_settings import seed
    from tests.test_interpretation_board_payments import generate
    import interpretation_board_payments as boards
    db,actor,client,children,projects=seed(environment,monkeypatch)
    _,board=generate(db,actor,projects[0])
    opts=m.candidates(db,actor,client.id)
    target=next(o for o in opts if o['board']==board['id'])
    row=dict(target=target,amount=target['amount'],at='2026-12-17T12:00:00+08:00',reason='')
    db.add(f.Receipt(account='gz_gf',created_by=actor.id,content='test',results={m.KEY:[row]}))
    db.commit()
    data=boards.read(projects[0].id,board['id'],'sub_client',db,actor)
    assert data['registration']['confirmation']['is_paid']
    assert next(o for o in m.candidates(db,actor,client.id) if o['board']==board['id'])['paid']

from tests.test_customer_statement_workspace import setup


def test_special(setup):
    from translation_document_requirements import save
    from customer_statement_workspace import read_special_payment
    http,db,clients,_,actor,_,order=setup
    save(db,order,payment_method='special',statement_required=True,actor_id=actor.id)
    db.commit()
    state=http.post('/translation-statement-workspaces/import',json={
        'project_id':str(order.id),'months':['2026-11'],'revision':0,'confirmed':True,'settlement_scope':'special'})
    assert state.status_code==200,state.text
    opts=m.candidates(db,actor,clients[0].id)
    target=next(o for o in opts if o['special'])
    row=dict(target=target,amount=target['amount'],at='2026-12-17T12:00:00+08:00',reason='')
    db.add(f.Receipt(account='gz_gf',created_by=actor.id,content='test',results={m.KEY:[row]}))
    db.commit()
    assert read_special_payment(clients[0].id,'2026-11',None,db,actor)['confirmation']['is_paid']


def test_recruitment(environment,monkeypatch):
    import business_finance as business
    from tests.test_business_finance_workspace import seed
    db,(actor,*_)=environment
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client,_,recruitment=seed(db)
    payload=business.record(db,'recruitment',recruitment.id).payload
    payload['salary_pricing']=False
    payload['rates'][0]['amount']='1500'
    payload['settlement']['tax_basis']='incl_tax'
    recruitment.order_no='HP-261101-901'
    payload['rates'][0]['quantity']='2'
    saved=business.put('recruitment',recruitment.id,business.Write.model_validate(payload),db,actor)
    assert saved['billing_totals'],saved['payload']['rates']
    opts=m.candidates(db,actor,client.id)
    target=next(o for o in opts if o['module']=='recruitment')
    row=dict(target=target,amount=target['amount'],at='2026-12-17T12:00:00+08:00',reason='')
    db.add(f.Receipt(account='gz_gf',created_by=actor.id,content='test',results={m.KEY:[row]}))
    db.commit()
    assert business.read('recruitment',recruitment.id,db,actor)['payload']['settlement']['payment_status']=='full'

def test_ocr_credits_before_archiving(context,monkeypatch):
    from io import BytesIO
    from PIL import Image
    from uuid import UUID
    from fastapi import HTTPException
    import translation_payment_confirmation as tp
    _,db,clients,_,actor=context
    order=project(db,clients[0],'3','2026-11',True)
    independent(db,actor,order)
    opt=m.candidates(db,actor,clients[0].id)[0]
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    monkeypatch.setattr(f,'get_user_permission_codes',lambda *_:['finance:write'])
    monkeypatch.setattr(f,'recognize',lambda *_:sample(opt['amount']))
    image=uuid4()
    buffer=BytesIO()
    Image.new('RGB',(40,20),'white').save(buffer,'PNG')
    db.add(f.Blob(sha256='a'*64,content=buffer.getvalue(),byte_size=len(buffer.getvalue()),content_type='image/png'))
    db.add(f.Image(id=image,blob_sha256='a'*64,uploaded_by=actor.id,retention_kind='business'))
    db.commit()
    data=f.Edit(content=f'![截图]({f.screenshots.signed_reference(image)})')
    receipt=UUID(f.save('gz_gf',data,db,actor)['id'])
    for _ in range(2):
        f.ocr('gz_gf',receipt,image,1,db,actor)
    assert len(f.incoming(db,actor))==1
    assert tp.read(db,order.id)['is_paid']
    assert '系统自动核对' in tp.read(db,order.id)['receipt_proofs']
    assert f.source_table(receipt,image,db,actor)['rows']
    monkeypatch.setattr(f,'can_manage_hr',lambda *_:False)
    with pytest.raises(HTTPException) as denied:
        f.review_payment(receipt,image,2,f.Review(),db,actor)
    assert denied.value.status_code==403
    monkeypatch.setattr(f,'can_manage_hr',lambda *_:True)
    f.review_payment(receipt,image,2,f.Review(),db,actor)
    assert not tp.read(db,order.id)['is_paid']

def test_installments_cancel_and_scope(context,monkeypatch):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    orders=[project(db,clients[0],str(i),month,True) for i,month in enumerate(['2026-09','2026-10','2026-11'],1)]
    independent(db,actor,*orders)
    o,=m.candidates(db,actor)
    assert f.outstanding(db,actor)[0]['balances'][0]['remaining']==o['amount']
    assert o['roots']==[str(orders[-1].id)]
    image=uuid4()
    receipt=f.Receipt(account='sz_pa_web',created_by=actor.id,content='test',results={str(image):sample()})
    db.add(receipt)
    db.commit()
    import translation_payment_service as service
    for i,(stage,value) in enumerate([('deposit','0.01'),('mid','0.02'),('final','0.03')],1):
        args=dict(payer=clients[0].client_name,at='2026-12-01',amount=value,stage=stage)
        opts=m.review(db,actor,receipt,image,i,None,'',action='options',**args)
        assert len(opts)==1 and opts[0]['references']
        args['signature']=opts[0]['signature']
        if i==3:
            with pytest.raises(m.HTTPException,match='差额'):
                m.review(db,actor,receipt,image,i,o['key'],'',action='manual',**args)
            db.rollback()
        last=m.review(db,actor,receipt,image,i,o['key'],'',action='manual',difference_reason='合同减免' if i==3 else '',**args)
        db.commit()
        assert len(service.read(db,orders[-1])['payments'])==i
        current,=m.candidates(db,actor)
        assert current['received']==['0.01','0.03','0.06'][i-1],current
        assert current['full']==(i==3)
    m.review(db,actor,receipt,image,3,None,last['reviewed_at'],action='cancel')
    db.commit()
    assert m.candidates(db,actor)[0]['received']=='0.03'
    assert receipt.results[m.KEY][-1]['history'][-1]['difference_reason']=='合同减免'


def test_compare_only_three_same_account_and_restore(environment):
    db,(actor,*_)=environment
    receipt=f.Receipt(account='shop',draft_key='shop',content='test',created_by=actor.id,results={})
    db.add(receipt)
    db.flush()
    def record(value):
        table=dict(rows=[[{'text':value}]])
        uid=uuid4()
        receipt.results={**receipt.results,str(uid):table}
        m.process(db,actor,receipt,uid,table,auto=False)
        db.commit()
        return uid,receipt.results[m.KEY][-1]
    record('100')
    record('101')
    record('102')
    image,r=record('100')
    assert r['excluded']
    _,r=record('101.00')
    assert not r.get('excluded')
    _,r=record('101')
    assert not r.get('excluded')
    restored=m.review(db,actor,receipt,image,1,None,'',action='restore')
    db.commit()
    assert not restored['excluded']
    removed=m.review(db,actor,receipt,image,1,None,restored['reviewed_at'],action='exclude')
    assert removed['excluded'] and removed['reviewer_id']==str(actor.id)


def test_mobile_money_bag_and_dates(monkeypatch):
    import payment_screenshot_table as table
    import numpy as np
    import cv2
    image=np.full((460,900,3),255,dtype=np.uint8)
    words=[(10,5,180,30,'2026-12-01'),(10,40,180,60,'2027-01-15'),(300,10,390,46,'收入'),
           (440,14,550,50,'人民币'),(60,83,280,125,'99,999.99')]
    for y,stamp,money in [(150,'12-14 14:56','＋1，234.50'),(325,'01-10 14:25','-123.00')]:
        cv2.circle(image,(73,y+18),30,(217,217,217),2)
        poly=np.array([[63,0],[83,0],[79,9],[89,21],[89,34],[57,34],[57,21],[67,9]])+[0,y]
        cv2.polylines(image,[poly],True,(80,80,80),2)
        cv2.polylines(image,[np.array([[73,16],[79,22],[73,28],[67,22]])+[0,y]],True,(80,80,80),2)
        words.extend([(116,y,425,y+36,'测试户名'),(680,y,865,y+36,money),
                      (116,y+49,340,y+76,'尾号 1234 跨行转账'),(116,y+96,250,y+116,stamp)])
    result=table.pingan_mobile(image,words)
    assert len(result['rows'])==3
    assert result['rows'][2][2]['text']=='2027-01-10 14:25'
    monkeypatch.setattr(m,'now',lambda:datetime(2027,2,1,tzinfo=m.ZONE))
    first,second=m.parse(result)
    assert first['amount']=='1234.50' and first['counterparty']=='尾号1234'
    assert first['at']=='2026-12-14T14:56:00+08:00'
    assert not second.get('fingerprint')
    assert table.pingan_mobile(np.full_like(image,255),words) is None
    assert 'fingerprint' not in next(m.parse(table.pingan_mobile(image,words[2:])))


def test_account_isolation_and_recheck(context,monkeypatch):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    order=project(db,clients[0],'8','2026-11',True)
    independent(db,actor,order)
    target,=m.candidates(db,actor,clients[0].id)
    image=uuid4()
    receipt=f.Receipt(account='sh_gf',draft_key='sh_gf',content='test',created_by=actor.id,results={})
    db.add(receipt)
    db.flush()
    m.process(db,actor,receipt,image,sample(target['amount']))
    db.commit()
    row=receipt.results[m.KEY][0]
    assert row['target'] and '上海分公司' in m.memo(row)
    assert not m.already_booked(dict(row,account='gz_gf'),[row])
    with pytest.raises(m.HTTPException):
        m.review(db,actor,receipt,image,2,None,'',action='exclude')
    db.rollback()
    removed=m.review(db,actor,receipt,image,2,None,'',action='cancel')
    db.commit()
    restored=m.review(db,actor,receipt,image,2,None,removed['reviewed_at'],action='retry')
    assert restored['target']['key']==target['key']


def test_price_references():
    values=m.references(dict(received='40.00',special=True,amount='160.00'),
        [dict(totals_excl_tax={'CNY':'150'},totals_incl_tax={'CNY':'180'},billing_totals={'CNY':'175'},
              discounted_totals={'incl_tax':'162'},adjusted_total_incl_tax='175')],
        [dict(stage_type='deposit',actual_amount='30'),dict(stage_type='mid',planned_amount='20',actual_amount='10')])
    prices={v['label']:v['amount'] for v in values}
    assert prices['含税折后金额－已付定金']=='132.00'
    assert prices['含税手工调整后金额－实收金额']=='135.00'
    assert prices['实际结算金额－实收金额']=='120.00'
    assert prices['第1次进度款 · 预定付款金额']=='20.00'
