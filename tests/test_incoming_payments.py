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


def test_name_threshold():
    directory={'甲乙丙丁戊':[1]}
    for name in ['甲乙丙丁','甲乙错丁戊','甲乙丙丁戊己']:
        assert m.similar_names(name,directory)[0]['percent']>=80
    for name in ['甲乙丙','甲乙丙错错','戊丁丙乙甲','甲甲甲甲甲','甲乙丙丁戊']:
        assert not m.similar_names(name,directory)
    assert m.unmatched_name('甲乙',{'甲乙':[1,2]})['reason']==m.DUPLICATE_NAME


def test_payer_hints_never_book_automatically(context,monkeypatch):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    order=project(db,clients[0],'1','2026-10',True)
    independent(db,actor,order)
    amount=m.candidates(db,actor)[0]['amount']
    row=next(m.parse(sample(amount)))
    row['payer']='对账客户9'
    hints=m.resolve(db,actor,row,[],{})
    assert hints['reason']==m.SIMILAR_NAME and not hints.get('target')
    assert len(hints['similar'])==2 and hints['similar'][0]['percent']==80
    assert m.options_for(db,actor,row,[])==hints
    assert '同额 1 个' in hints['match_details'][-1]
    assert m.options_for(db,actor,dict(row,match_name=clients[0].client_name),[])[0]['roots']==[str(order.id)]
    row['payer']='不存在的测试机构'
    assert m.resolve(db,actor,row,[],{})['reason']==m.UNKNOWN_NAME
    with pytest.raises(m.HTTPException,match=m.UNKNOWN_NAME):
        m.options_for(db,actor,row,[])
    assert not m.candidates(db,actor)[0]['paid']


def test_no_projects_is_not_a_missing_amount(context,monkeypatch):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    image=uuid4()
    receipt=f.Receipt(account='gz_gf',draft_key='gz_gf',content='test',created_by=actor.id,results={})
    db.add(receipt)
    db.flush()
    m.process(db,actor,receipt,image,sample('999.00'))
    db.commit()
    row,=receipt.results[m.KEY]
    assert row['reason']==m.NO_PROJECTS and not row.get('target')
    assert f.incoming(db,actor)[0]['no_projects']
    with pytest.raises(m.HTTPException,match=m.NO_PROJECTS):
        m.options_for(db,actor,row,[])
    order=project(db,clients[0],'1','2026-10',True)
    independent(db,actor,order)
    current,=f.incoming(db,actor)
    assert not current['no_projects'] and current['reason']==m.NO_AMOUNT_MATCH
    assert receipt.results[m.KEY][0]['reason']==m.NO_PROJECTS
    assert m.resolve(db,actor,row,[],{})['reason']==m.NO_AMOUNT_MATCH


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
    notices=f.paid_notices(db,actor)
    assert [n['key'] for n in notices[row['payer']]]==[row['target']['key']]
    assert notices[row['payer']][0]['clientId']==str(clients[0].id)
    assert notices[row['payer']][0]['module']=='translation'
    lookup=m.options_for(db,actor,row,[],include_paid=True)
    assert lookup['paid']==notices[row['payer']]
    assert [o['roots'] for o in lookup['options']]==[[str(older.id)]]
    m.process(db,actor,receipt,uuid4(),sample(opts[0]['amount']))
    db.commit()
    assert '重复' in receipt.results[m.KEY][-1]['reason']
    with pytest.raises(m.HTTPException,match='匹配说明'):
        m.review(db,actor,receipt,image,2,row['options'][1]['key'],'',match_note='  ')
    m.review(db,actor,receipt,image,2,row['options'][1]['key'],'',match_note='  客户确认归属上期账单  ')
    db.commit()
    assert not tp.read(db,fresh.id)['is_paid']
    assert [n['key'] for n in f.paid_notices(db,actor)[row['payer']]]==[row['options'][1]['key']]
    assert '人工核对' in tp.read(db,older.id)['receipt_proofs']
    assert '匹配说明 客户确认归属上期账单' in tp.read(db,older.id)['receipt_proofs']


def test_match():
    item=dict(amount='100',at='2026-12-03T10:00:00+08:00',fingerprint='abc')
    o=dict(amount='100.00',date='2026-11-01',created='',key='a',roots=['1'],paid=False)
    assert not m.match(item,[o],[])['reason']
    assert not m.match(item,[dict(o,paid=True)],[]).get('target')
    assert m.match(item,[dict(o,date='2026-12-04')],[]).get('target')
    assert not m.match(item,[dict(o,date='2026-12-05')],[]).get('target')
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
    monkeypatch.setattr(f,'recognize',lambda *_:sample('777.00'))
    version=f.ocr('gz_gf',receipt,image,1,db,actor,force=True)
    assert version['_events'][-1]['counts']==dict(retained=1,conflicts=1,checked=1,booked=0)
    assert version['_events'][-1]['table']['rows']==version[str(image)]['rows']
    previous,=[r for r in version[m.KEY] if r.get('target')]
    assert previous['line']<0 and previous['source_line']==2
    assert f.source_table(receipt,image,db,actor,line=previous['line'])['rows']==version['_events'][0]['table']['rows']
    conflict = next(r for r in version[m.KEY] if r['line']==2)
    assert conflict['recheck_conflict']
    original, = conflict['conflict_originals']
    assert original['line'] == 2 and original['amount'] == previous['amount']
    assert original['label'] == previous['target']['label']
    deleted=f.delete_image('gz_gf',receipt,image,2,db,actor)
    assert deleted['results']['_events'][-1]['linked']==1
    assert not deleted['content'] and len(f.incoming(db,actor))==1
    assert tp.read(db,order.id)['is_paid']
    assert f.source_table(receipt,image,db,actor)['rows']
    monkeypatch.setattr(f,'can_manage_hr',lambda *_:False)
    with pytest.raises(HTTPException) as denied:
        f.review_payment(receipt,image,previous['line'],f.Review(),db,actor)
    assert denied.value.status_code==403
    monkeypatch.setattr(f,'can_manage_hr',lambda *_:True)
    f.review_payment(receipt,image,previous['line'],f.Review(),db,actor)
    assert not tp.read(db,order.id)['is_paid']

def test_reextract_rebuilds_old_columns_and_archives_exclusions(context,monkeypatch):
    from io import BytesIO
    from PIL import Image
    from fastapi import HTTPException
    _,db,clients,_,actor=context
    order=project(db,clients[0],'3','2026-11',True)
    independent(db,actor,order)
    amount=m.candidates(db,actor,clients[0].id)[0]['amount']
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    monkeypatch.setattr(f,'get_user_permission_codes',lambda *_:['finance:write'])
    def table(old):
        columns=['交易时间 →','币种',*(['收入 φ 支出'] if old else ['收入','支出']),'对方账号','对方户名']
        row=['2026-12-01 09:30:01','人民币',amount,*([] if old else ['']),'123456',clients[0].client_name]
        return dict(rows=[[dict(text=x) for x in values] for values in (columns,row)])
    def create(digest,entry):
        uid=uuid4()
        buffer=BytesIO()
        Image.new('RGB',(40,20),digest=='a' and 'white' or 'grey').save(buffer,'PNG')
        db.add(f.Blob(sha256=digest*64,content=buffer.getvalue(),byte_size=len(buffer.getvalue()),content_type='image/png'))
        db.add(f.Image(id=uid,blob_sha256=digest*64,uploaded_by=actor.id,retention_kind='business'))
        row=f.Receipt(account='gz_gf',content=f'![截图]({f.screenshots.signed_reference(uid)})',created_by=actor.id,
                      results={str(uid):table(True),m.KEY:[dict(entry,image=str(uid),line=2)]})
        db.add(row)
        db.commit()
        return row.id,uid
    rid,image=create('a',dict(excluded=True,resolution='人工剔除',reason='人工剔除',history=[{'reason':'请核对表头'}]))
    copy,other=create('b',dict(excluded=True,reason='与同账户前三次读取整行重复'))
    group,=f.file_history('gz_gf',0,10,db,actor)['items']
    assert group['id']==str(rid) and group['manual_excluded']==1 and len(group['events'])==2
    monkeypatch.setattr(f,'can_manage_hr',lambda *_:False)
    with pytest.raises(HTTPException) as denied:
        f.match_image('gz_gf',rid,image,1,db,actor)
    assert denied.value.status_code==403
    monkeypatch.setattr(f,'can_manage_hr',lambda *_:True)
    assert f.file_history('gz_gf',0,10,db,actor)['latest']['image']==str(other)
    calls=[]
    def recognize(*_):
        calls.append(True)
        return table(False)
    monkeypatch.setattr(f,'recognize',recognize)
    duplicate=f.ocr('gz_gf',copy,other,1,db,actor,force=True)
    assert duplicate['_events'][-1]['matching']['overwritten']==1
    event=duplicate['_events'][-1]
    assert event['matching']['manual_excluded']==0
    assert event['counts']==dict(checked=1,booked=1,retained=0,conflicts=0)
    assert any(e['before'].get('resolution')=='人工剔除' for e in event['overwrites'])
    assert duplicate[m.KEY][0]['history'][-1]['resolution']=='人工剔除'
    assert duplicate[m.KEY][0]['target']['roots']==[str(order.id)]
    assert len(f.incoming(db,actor))==1
    with pytest.raises(HTTPException,match='覆盖'):
        m.review(db,actor,db.get(f.Receipt,rid),image,2,None,'',action='restore')
    result=f.match_image('gz_gf',rid,image,1,db,actor)
    item,=result[m.KEY]
    assert not item.get('excluded') and item['fingerprint'] and item['target']
    assert result['_events'][-1]['matching']['manual_excluded']==0
    assert result['_events'][-1]['counts']['booked']==0
    assert result['_events'][-1]['duplicate_payments'][0]['payer']==clients[0].client_name
    stamp=result[str(image)]['read_at']
    again=f.match_image('gz_gf',rid,image,2,db,actor)
    assert again['_events'][-1]['counts']['booked']==0
    assert again[str(image)]['read_at']==stamp
    assert again[m.KEY][0]['target']['roots']==[str(order.id)]
    with pytest.raises(HTTPException) as stale:
        f.match_image('gz_gf',rid,image,2,db,actor)
    assert stale.value.status_code==409
    latest=f.match_image('gz_gf',rid,image,3,db,actor)
    assert latest['_events'][-1]['counts']['booked']==0 and len(calls)==2
    assert len([r for r in m.records(db) if r.get('target')])==1
    group,=f.file_history('gz_gf',0,10,db,actor)['items']
    assert group['manual_excluded']==0 and len(group['events'])==6


def test_repeated_partial_upload_and_reextract_cover_without_double_payment(context,monkeypatch):
    import translation_payment_confirmation as tp
    from fastapi import HTTPException
    _,db,clients,_,actor=context
    db.autoflush=False
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    order=project(db,clients[0],'3','2026-11',True)
    independent(db,actor,order)
    amount=m.candidates(db,actor,clients[0].id)[0]['amount']
    def upload(name):
        uid=uuid4()
        table=sample(amount)
        table['rows'].append(sample('4000.00')['rows'][1])
        table['rows'][2][0]['text']=name
        row=f.Receipt(account='gz_gf',created_by=actor.id,results={str(uid):table},
                      content=f'![截图]({f.screenshots.signed_reference(uid)})')
        db.add(row)
        db.flush()
        audit={}
        counts=m.process(db,actor,row,uid,table,audit=audit)
        db.commit()
        return row,uid,counts,audit
    first,img,counts,audit=upload('甲未命中')
    assert counts['booked']==1 and not audit['overwrites']
    original=first.results[m.KEY][0]
    second,new,counts,audit=upload('乙未命中')
    assert len(audit['overwrites'])==1 and counts['retained']==1 and not counts['booked']
    assert audit['overwrites'][0]['before']['target']==original['target']
    notice,=audit['duplicate_payments']
    assert notice['payer']==clients[0].client_name and notice['period']==original['target']['period']
    assert order.order_no in notice['label'] and notice['amount']==original['amount']
    assert len(f.incoming(db,actor))==3 and len(m.parts(m.index(db)[str(order.id)]))==1
    assert tp.read(db,order.id)['is_paid']
    with pytest.raises(HTTPException,match='覆盖'):
        m.review(db,actor,first,img,2,None,'',action='manual')
    table=first.results[str(img)]
    audit={}
    counts=m.process(db,actor,first,img,table,reextract=True,audit=audit,old_table=table)
    db.commit()
    assert not counts['booked'] and len(audit['duplicate_payments'])==1
    assert {e['previous_image'] for e in audit['overwrites']}=={str(new),str(img)}
    assert len(f.incoming(db,actor))==3 and len(m.parts(m.index(db)[str(order.id)]))==1
    assert m.index(db)[str(order.id)]['image']==str(img)
    m.review(db,actor,first,img,2,None,'',action='cancel')
    db.commit()
    assert not tp.read(db,order.id)['is_paid']
    later,_,counts,audit=upload('丙未命中')
    assert counts['checked']==2 and counts['booked']==1 and tp.read(db,order.id)['incoming_matched']
    rematched=later.results[m.KEY][0]
    assert rematched['resolution']=='重新核对' and not rematched.get('reviewer')
    assert order.order_no in rematched['target']['label']
    removed=rematched['history'][-1]
    assert removed['resolution']=='已取消核对' and removed['reviewer_id']==str(actor.id)
    assert removed['removed_target']['key']==original['target']['key']
    assert len(m.parts(m.index(db)[str(order.id)]))==1


def test_overwrite_retries_unmatched_and_warns_about_same_amount(context,monkeypatch):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    order=project(db,clients[0],'3','2026-11',True)
    independent(db,actor,order)
    target,=m.candidates(db,actor,clients[0].id)
    monkeypatch.setattr(m,'candidates',lambda *_,**kw:[dict(target,paid=True)])
    first,second=uuid4(),uuid4()
    table=sample(target['amount'])
    row=f.Receipt(account='gz_gf',created_by=actor.id,content='test',results={str(first):table})
    db.add(row)
    db.flush()
    audit={}
    m.process(db,actor,row,first,table,audit=audit)
    assert audit['possible_duplicates'][0]['period']==target['period'] and not audit['duplicate_payments']
    db.commit()
    monkeypatch.setattr(m,'candidates',lambda *_,**kw:[target])
    later=sample(target['amount'])
    row.results={**row.results,str(second):later}
    counts=m.process(db,actor,row,second,later,audit=audit)
    assert counts['checked']==counts['booked']==1 and not audit['possible_duplicates']
    assert audit['overwrites'][0]['before']['reason']=='已有付款登记，保留原记录'
    item,=row.results[m.KEY]
    assert item['target']['key']==target['key'] and item['image']==str(second)


def test_reextract_mixed_sheet(context,monkeypatch):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    orders=[project(db,c,str(i+1),'2026-11',True) for i,c in enumerate(clients)]
    independent(db,actor,*orders)
    amount=m.candidates(db,actor,clients[0].id)[0]['amount']
    image=uuid4()
    receipt=f.Receipt(account='gz_gf',content='test',created_by=actor.id,results={})
    db.add(receipt)
    db.flush()
    table=sample(amount)
    table['rows'].append(sample(amount)['rows'][1])
    table['rows'][2][0]['text']='未识别客户'
    m.process(db,actor,receipt,image,table)
    db.commit()
    old=receipt.results[m.KEY][0]['target']
    table['rows'][2][0]['text']=clients[1].client_name
    table['rows'][1:]=reversed(table['rows'][1:])
    result=m.process(db,actor,receipt,image,table,reextract=True)
    db.commit()
    assert result==dict(retained=1,booked=1,checked=1,conflicts=0)
    assert len(receipt.results[m.KEY])==2
    assert receipt.results[m.KEY][1]['target']==old
    assert receipt.results[m.KEY][0]['target']['roots']==[str(orders[1].id)]
    assert m.process(db,actor,receipt,image,table,reextract=True)['booked']==0
    assert len(receipt.results[m.KEY])==2


def test_all_order_months_in_matching_and_outstanding(context,monkeypatch):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    orders=[project(db,clients[0],str(i),month,True) for i,month in enumerate(['2026-09','2026-10','2026-11'],1)]
    independent(db,actor,*orders)
    expected={str(order.id) for order in orders}
    for units in (m.candidates(db,actor), f.outstanding(db,actor)):
        assert {root for unit in units for root in unit['roots']} == expected


@pytest.mark.parametrize('month',['2026-09','2026-10','2026-11'])
def test_installments_cancel_and_scope(context,monkeypatch,month):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    order=project(db,clients[0],'1',month,True)
    independent(db,actor,order)
    o,=m.candidates(db,actor)
    assert f.outstanding(db,actor)[0]['balances'][0]['remaining']==o['amount']
    assert o['roots']==[str(order.id)]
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
        args['match_note']=f'核对第{i}笔转账凭证'
        if i==3:
            with pytest.raises(m.HTTPException,match='差额'):
                m.review(db,actor,receipt,image,i,o['key'],'',action='manual',**args)
            db.rollback()
        last=m.review(db,actor,receipt,image,i,o['key'],'',action='manual',difference_reason='合同减免' if i==3 else '',**args)
        db.commit()
        details=service.read(db,order)['payments']
        assert len(details)==i and all(p['incoming_matched'] for p in details)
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
    assert not r.get('excluded') and len(receipt.results[m.KEY])==3
    assert any('1' in values for values in receipt.results['_replaced'].values())
    _,r=record('101.00')
    assert not r.get('excluded')
    _,r=record('101')
    assert not r.get('excluded')
    removed=m.review(db,actor,receipt,image,1,None,'',action='exclude')
    db.commit()
    restored=m.review(db,actor,receipt,image,1,None,removed['reviewed_at'],action='restore')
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
    monkeypatch.setattr(f,'can_manage_hr',lambda *_:True)
    import hr_access
    import translation_payment_service as svc
    monkeypatch.setattr(hr_access,'can_manage_hr',lambda *_:True)
    state=svc.read(db,order)
    assert state['confirmation']['incoming_matched']
    with pytest.raises(m.HTTPException,match='进账核对'):
        svc.confirm(db,order,svc.PaymentConfirm(version=state['version']),actor)
    response=f.review_payment(receipt.id,image,2,f.Review(action='options',include_paid=True),db,actor,key='sh_gf')
    assert [option['key'] for option in response['options']]==[target['key']]
    assert response['paid']==[] and str(order.id) in m.index(db)
    with pytest.raises(m.HTTPException):
        m.review(db,actor,receipt,image,2,None,'',action='exclude')
    db.rollback()
    removed=m.review(db,actor,receipt,image,2,None,'',action='cancel')
    db.commit()
    restored=m.review(db,actor,receipt,image,2,None,removed['reviewed_at'],action='retry')
    assert restored['target']['key']==target['key']
    assert restored['history'][-1]['resolution']=='已取消核对'
    db.commit()
    m.review(db,actor,receipt,image,2,None,restored['reviewed_at'],action='cancel')
    db.commit()
    result=m.process(db,actor,receipt,image,sample(target['amount']),reextract=True,match_only=True)
    assert result['booked']==1
    assert receipt.results[m.KEY][0]['history'][-1]['resolution']=='已取消核对'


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


def test_short_name_before_prefix_is_manual_even_for_exact_amount(context,monkeypatch):
    _,db,clients,_,actor=context
    monkeypatch.setattr(m,'now',lambda:datetime(2026,12,2,tzinfo=m.ZONE))
    clients[0].client_name='深圳甲乙丙丁戊己科技有限公司'
    clients[0].client_short_name='深圳甲乙丙丁戊己'
    order=project(db,clients[0],'1','2026-10',True)
    independent(db,actor,order)
    amount=m.candidates(db,actor)[0]['amount']
    row=dict(next(m.parse(sample(amount))),payer=clients[0].client_short_name)
    assert m.payer_ids(m.client_directory(db),row['payer'])==[clients[0].id]
    result=m.resolve(db,actor,row,[],{})
    assert result['short_name_review'] and not result.get('target')
    assert m.options_for(db,actor,row,[])[0]['roots']==[str(order.id)]
    assert not m.candidates(db,actor)[0]['paid']
