from uuid import uuid4

import pytest
from fastapi import HTTPException

import incoming_assignments as work
import incoming_payments as payments
from client_primary_managers import ClientPrimaryManagerChange
from finance_payment_screenshots import Receipt, Review
from models import AppUser, AppNotification
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_incoming_payments import sample
from tests.test_translation_payment_filters import independent


def test_manager_reason_and_saved_delivery(context):
    _, db, clients, _, boss = context
    rows = [dict(image='image', receipt='receipt', line=n, payer=name, reason='需人工核对')
            for n, name in enumerate(['对账客户0', '陌生付款人'])]
    work.decorate_rows(db, rows, boss)
    assert [r['manager_reason'] for r in rows] == ['客户未设置主负责人', '未匹配客户']
    assert [r['can_designate'] for r in rows] == [False, True]
    saved = dict(rows[0], delivery=dict(client=str(clients[0].id), managers={},
                 fingerprint=work.identity(rows[0]), manager_reason='客户未设置主负责人'))
    work.decorate_rows(None, [saved], boss, saved_only=True)
    assert saved['manager_reason'] == '客户未设置主负责人' and not saved['can_designate']
    saved['delivery'].pop('manager_reason')
    work.decorate_rows(None, [saved], boss, saved_only=True)
    assert saved['manager_reason'] == '未记录客户主负责人'


@pytest.mark.parametrize('flags', [dict(matched_client=True), dict(no_projects=True)])
def test_saved_match_without_delivery_cannot_designate(flags):
    row = dict(image='image', receipt='receipt', line=3, reason='未匹配结算单元', **flags)
    work.decorate_rows(None, [row], None, saved_only=True)
    assert not row['can_designate']
    assert row['manager_reason'] == '未记录客户主负责人'


def test_saved_masked_assignment_resolves_only_saved_id(context,monkeypatch):
    _,db,clients,_,actor=context
    row=dict(payer='*春',mask_priority=True,fingerprint='f',account='alipay',
             delivery=dict(fingerprint='f',client=str(clients[0].id),managers={'a':'经理'}))
    monkeypatch.setattr(work,'recipients',lambda *args:pytest.fail('打开列表不重新分派'))
    work.decorate_rows(db,[row],actor,saved_only=True)
    assert row['assigned_client']==clients[0].client_name and row['payer']=='*春'
    assert not row['primary_managers'] and row['can_designate']


def test_mask_and_refund_notification(context,monkeypatch):
    _,db,clients,_,boss=context
    boss.username='williamzhao'
    boss.department='行政与财务部'
    manager=db.query(AppUser).filter(AppUser.id!=boss.id).first()
    manager.department='客户部'
    db.add(ClientPrimaryManagerChange(owner_type='client',owner_id=clients[0].id,revision=1,action='adjust',
            actor_id=boss.id,actor_name='行政',reason='测试',new_managers=[
            dict(key=str(manager.id),id=str(manager.id),name=manager.username)]))
    image=uuid4()
    base=dict(image=str(image),line=1,amount='300.00',payer=clients[0].client_name,
              at='2026-12-01T09:30:01+08:00',fingerprint='f',target=dict(client=str(clients[0].id),
              key='translation:test',label='测试',possible_deposit_refund=True,deposit_amount='100.00'))
    masked=dict(base,line=2,fingerprint='m',payer='＊春',match_name=base['payer'])
    receipt=Receipt(account='gz_gf',content='test',created_by=boss.id,results={payments.KEY:[base,masked]})
    db.add(receipt)
    db.commit()
    monkeypatch.setattr(work,'broadcast_to_users',lambda *a:None)
    monkeypatch.setattr(work,'dispatch_personal_message',lambda *a:None)
    work.commit_image(db,receipt,image)
    notices=db.query(AppNotification).all()
    assert len(notices)==2 and all('请核实是否需要退回定金' in n.content and '1 笔' in n.content for n in notices)
    assert not receipt.results[payments.KEY][1]['delivery']['managers']
    assert not work.pending(dict(base,reviewer='人工'))
    assert not work.pending(dict(base,target=dict(base['target'],possible_deposit_refund=False)))
    row,=work.inbox(db,manager)['items']
    assert row['refund_review']
    work.finish(receipt.id,image,1,work.Note(text='不需要退回',fingerprint='f'),manager.id,db,manager)
    assert not work.inbox(db,manager)['items']
    assert receipt.results[payments.KEY][0]['target']==base['target']


def test_grouped_delivery_and_delegation(context, monkeypatch):
    _, db, clients, _, boss = context
    boss.username = 'williamzhao'
    boss.department = '行政与财务部'
    manager, sales = db.query(AppUser).filter(AppUser.id != boss.id).all()
    manager.department = '客户部'
    sales.department = '销售部'
    ethan = AppUser(id=uuid4(), username='ethan', full_name='Ethan', is_active=True, password_hash='disabled', department='行政与财务部')
    db.add(ethan)
    db.commit()
    order = project(db, clients[0], '1', '2026-10', True)
    independent(db, boss, order)
    db.add(ClientPrimaryManagerChange(owner_type='client',owner_id=clients[0].id,revision=1,action='adjust',
            actor_id=boss.id,actor_name='行政',reason='测试', new_managers=[
                dict(key=str(p.id), id=str(p.id), name=p.username) for p in [manager,sales,ethan]]))
    image = uuid4()
    receipt = Receipt(account='gz_gf',content='test',created_by=boss.id,results={})
    db.add(receipt)
    db.flush()
    table = sample('99.00')
    table['rows'].append(sample('88.00')['rows'][1])
    payments.process(db,boss,receipt,image,table)
    pushes = []
    broadcasts = []
    monkeypatch.setattr(work,'broadcast_to_users',lambda ids,payload: broadcasts.append((set(ids),payload)))
    monkeypatch.setattr(work,'dispatch_personal_message',lambda uid,payload: pushes.append((uid,payload)))
    work.commit_image(db, receipt, image)
    assert len(pushes) == 4, receipt.results[payments.KEY]
    assert all(p['notification']['created_at'].endswith('+08:00') for _,p in pushes)
    work.commit_image(db, receipt, image)
    assert len(pushes) == db.query(AppNotification).count() == 4
    assert work.dispatch_pending(db,boss)['updated'] == 0
    assert len(work.inbox(db,boss)['items']) == 4
    assert len(work.inbox(db,ethan)['items']) == 4
    from unittest.mock import patch
    with patch.object(payments, 'client_directory', wraps=payments.client_directory) as directory, \
         patch.object(work, 'can_manage_hr', wraps=work.can_manage_hr) as permission:
        items = work.inbox(db,manager)['items']
        directory.assert_called_once_with(db)
        permission.assert_called_once_with(db, manager)
    assert len(items) == 2 and len({r['notice_id'] for r in items}) == 1
    assert all(r['manager_id']==str(manager.id) for r in items)
    first = items[0]
    stored = next(r for r in receipt.results[payments.KEY] if r['line']==first['line'])
    assert first['match_details']==stored['match_details']
    assert first['amount_comparison']==stored['amount_comparison']
    assert first['match_status']=='未匹配结算单元'
    assert 'delivery' not in first and 'options' not in first
    args = receipt.id,image,first['line'],first['comparison_ref'],manager.id,db
    assert work.comparison(*args,manager)['saved']
    import editor_screenshot_service as screenshots
    digest = screenshots.store_blob(db,b'original','image/png')
    db.add(screenshots.Image(id=image,uploaded_by=boss.id,blob_sha256=digest))
    db.flush()
    original_args = receipt.id,image,first['line'],manager.id,db
    for viewer in (manager,boss):
        response = work.assignment_original(*original_args,viewer)
        assert response.body==b'original' and response.media_type=='image/png'
    with pytest.raises(HTTPException) as forbidden:
        work.assignment_original(*original_args,sales)
    assert forbidden.value.status_code==403
    with pytest.raises(HTTPException) as denied:
        work.comparison(*args,sales)
    assert denied.value.status_code == 403
    line, fp = first['line'], first['fingerprint']
    work.annotate(receipt.id,image,line,work.Note(text='已核实户名',fingerprint=fp),db,boss)
    assert db.query(AppNotification).count() == 4
    assert work.inbox(db,manager)['items'][0]['notes'][0]['text']=='已核实户名'
    for action in ('exclude','cancel','retry','review'):
        with pytest.raises(HTTPException):
            work.match(receipt.id,image,line,Review(action=action),fp,manager.id,db,manager)
    with pytest.raises(HTTPException):
        work.match(receipt.id,image,line,Review(action='options'),fp,sales.id,db,manager)
    work.acknowledge(receipt.id,image,'view',db,manager)
    work.acknowledge(receipt.id,image,'ack',db,manager)
    work.acknowledge(receipt.id,image,'ack',db,manager)
    assert all(r['acknowledged'] for r in work.inbox(db,manager)['items'])
    with pytest.raises(HTTPException):
        work.match(receipt.id,image,line,Review(action='manual',choice='invalid',match_note='错误单元'),fp,manager.id,db,manager)
    data = work.match(receipt.id,image,line,Review(action='options',include_paid=True),fp,manager.id,db,ethan)
    option = data['options'][0]
    submit = Review(action='manual',choice=option['key'],signature=option['signature'],stage='deposit',match_note='首笔定金')
    work.match(receipt.id,image,line,submit,fp,manager.id,db,ethan)
    assert broadcasts[-1] == ({manager.id,sales.id,boss.id,ethan.id},{'type':'incoming_assignments_changed'})
    for viewer, expected in ((manager,1),(sales,1),(boss,2),(ethan,2)):
        snapshot = work.inbox(db,viewer)
        assert len(snapshot['items']) == len(snapshot['matched']) == expected
        assert all(r['match_status']=='人工已核对' and r['reviewer']=='Ethan' and r['match_note']=='首笔定金' and r['label']==option['label']
                   for r in snapshot['matched'])
        assert all(r['line']!=line for r in snapshot['items'])
    assert all('1 笔' in n.content for n in db.query(AppNotification))
    events = receipt.results[payments.KEY][0]['delivery']['events']
    assert [e['action'] for e in events] == ['查看通知','确认收到','匹配未完成','进入人工匹配','匹配成功']
    assert events[-1]['actor']=='Ethan' and events[-1]['manager']==manager.full_name
    with pytest.raises(HTTPException):
        work.match(receipt.id,image,line,submit,fp,manager.id,db,manager)
    second = work.inbox(db,manager)['items'][0]
    work.match(receipt.id,image,second['line'],Review(action='options',include_paid=True),
               second['fingerprint'],manager.id,db,manager)
    work.annotate(receipt.id,image,second['line'],work.Note(text='请复核',fingerprint=second['fingerprint']),db,boss)
    assert not work.inbox(db,manager)['items'][0]['acknowledged']
    assert db.query(AppNotification).count()==4
    # 旧图此前只有流水，没有通知。补发不能重发已有截图。
    legacy = Receipt(account='gz_gf',content='legacy',created_by=boss.id,results={})
    db.add(legacy)
    db.flush()
    image2 = uuid4()
    payments.process(db,boss,legacy,image2,sample('58.00'))
    db.commit()
    assert work.dispatch_pending(db,boss)==dict(sent=4,updated=1)
    assert work.dispatch_pending(db,boss)==dict(sent=0,updated=0)
    assert len(work.inbox(db,manager)['items'])==2
    work.acknowledge(legacy.id,image2,'ack',db,manager)
    payments.process(db,boss,legacy,image2,sample('58.00'),reextract=True)
    work.commit_image(db,legacy,image2)
    assert db.query(AppNotification).count()==8
    assert legacy.results[payments.KEY][0]['delivery']['events'][0]['action']=='确认收到'
    manager.department = '项目部'
    db.commit()
    with pytest.raises(HTTPException):
        work.inbox(db,manager)


def test_no_project_confirmation(context, monkeypatch):
    _, db, clients, _, boss = context
    boss.username, boss.department = 'williamzhao', '行政与财务部'
    manager, other = db.query(AppUser).filter(AppUser.id != boss.id).all()
    manager.department, other.department = '客户部', '销售部'
    db.add(ClientPrimaryManagerChange(owner_type='client', owner_id=clients[0].id, revision=1,
           action='adjust', actor_id=boss.id, actor_name='行政', reason='测试',
           new_managers=[dict(key=str(manager.id), id=str(manager.id), name=manager.username)]))
    image = uuid4()
    receipt = Receipt(account='gz_gf', content='test', created_by=boss.id, results={})
    db.add(receipt)
    db.flush()
    monkeypatch.setattr(work, 'broadcast_to_users', lambda *args: None)
    monkeypatch.setattr(work, 'dispatch_personal_message', lambda *args: None)
    payments.process(db, boss, receipt, image, sample('99.00'))
    work.commit_image(db, receipt, image)
    assert db.query(AppNotification).count() == 2, receipt.results[payments.KEY]
    assert all('1 笔客户无项目' in n.content for n in db.query(AppNotification))
    row, = work.inbox(db, manager)['items']
    assert row['status'] == '客户无项目'
    def confirm(actor, text='原总表第8行，已核实并登记'):
        return work.confirm_legacy(receipt.id, image, row['line'],
            work.LegacyNote(project_month='2026-08',text=text, fingerprint=row['fingerprint']), manager.id, db, actor)
    for actor, text, code in [(other, '测试', 403), (manager, '   ', 422)]:
        with pytest.raises(HTTPException) as exc:
            confirm(actor, text)
        assert exc.value.status_code == code
    assert confirm(boss)['status'] == '新系统以前的项目'
    with pytest.raises(HTTPException):
        confirm(manager)
    payments.process(db, boss, receipt, image, sample('99.00'), reextract=True)
    work.commit_image(db, receipt, image)
    assert not receipt.results[payments.KEY][0].get('target')
    assert work.dispatch_pending(db, boss)['updated'] == 0
    for actor in (manager, boss):
        snapshot = work.inbox(db, actor)
        assert not snapshot['items']
        result, = snapshot['matched']
        assert result['match_note'] == '2026年8月的项目款 · 原总表第8行，已核实并登记'
        assert result['reviewer'] == (boss.full_name or boss.username)
        assert result['matched_at'].endswith('+08:00')


@pytest.mark.parametrize('flags,label,send', [
    (dict(target={'key':'a'},reason='同金额有多个结算单元'),'同金额多个结算单元',True),
    (dict(amount_candidates=['a']),'仅金额匹配',True),
    (dict(similar=[dict(name='甲')]),'近似匹配',True),
    (dict(target={'key':'a'},reason='存疑'),'已匹配但存在疑点',True),
    (dict(sub_client_review=True),'二级子客户',True),
    (dict(progress_review=True),'已有进度款',True),
    (dict(payer_review=True,similar=[dict(name='甲')]),'户名识别不一致',True),
    (dict(unverified_amount=True,fingerprint=None),'收入或金额存疑',True),
    (dict(account='zzf_icbc'),'个人账户未匹配',True),
    (dict(recheck_conflict=True,progress_review=True),'再次提取结果冲突',False),
])
def test_assignment_kinds(flags,label,send):
    row = dict(account='gz_gf',fingerprint='f')
    row.update(flags)
    assert work.kind(row)==label
    assert work.pending(row) is send
    assert not work.pending(dict(row,duplicate_of='old'))


def test_mixed_review_assignment(context, monkeypatch):
    _, db, clients, _, boss = context
    boss.username, boss.department = 'williamzhao', '行政与财务部'
    manager, other = db.query(AppUser).filter(AppUser.id != boss.id).all()
    manager.department, other.department = '客户部', '销售部'
    db.add(ClientPrimaryManagerChange(owner_type='client', owner_id=clients[0].id, revision=1,
           action='adjust', actor_id=boss.id, actor_name='行政', reason='测试',
           new_managers=[dict(key=str(manager.id), id=str(manager.id), name=manager.username)]))
    image = uuid4()
    monkeypatch.setattr(work, 'broadcast_to_users', lambda *args: None)
    monkeypatch.setattr(work, 'dispatch_personal_message', lambda *args: None)
    entries = [dict(image=str(image),line=n,payer=clients[0].client_name,
                    at='2026-12-01T09:30:01+08:00',**flags) for n,flags in enumerate([
            dict(progress_review=True,amount='700.00',fingerprint='a'),
            dict(possible_income='230.00'),
            dict(payer_review=True,fingerprint='b'),
            dict(recheck_conflict=True,fingerprint='c'),
            dict(unverified_amount=True),
            dict(amount='400.00',fingerprint='d',similar=[dict(name=clients[0].client_name)]),
            dict(amount='800.00',fingerprint='e',amount_candidates=[str(clients[0].id)]),
        ],1)]
    entries[4]['payer']='未确定的代付人'
    entries[5]['payer']='不完整户名'
    entries[6]['payer']='未知公司'
    receipt = Receipt(account='gz_gf',content='test',created_by=boss.id,results={payments.KEY:entries})
    db.add(receipt)
    work.commit_image(db,receipt,image)
    notices = db.query(AppNotification).all()
    assert len(notices)==3
    assert sum('已有进度款' in n.content and '收入或金额存疑' in n.content for n in notices)==2
    assert [n.recipient_user_id for n in notices if '户名识别不一致' in n.content]==[boss.id]
    assert {r['line'] for r in work.inbox(db,manager)['items']}=={1,2,6,7}
    assert not work.inbox(db,other)['items']
    row = next(r for r in work.inbox(db,manager)['items'] if r['line']==2)
    note = work.Note(fingerprint=row['assignment_token'],text='已请客户确认')
    with pytest.raises(HTTPException):
        work.reply(receipt.id,image,2,note,manager.id,db,other)
    work.reply(receipt.id,image,2,note,manager.id,db,manager)
    updated = next(r for r in work.inbox(db,boss)['items'] if r['line']==2)
    assert updated['replies'][0]['result']==note.text
    work.designate(receipt.id,image,5,work.Note(fingerprint=work.identity(entries[4]),
                   text=clients[0].client_name),db,boss)
    assert {r['line'] for r in work.inbox(db,manager)['items']}=={1,2,5,6,7}
    rows = [dict(r) for r in payments.incoming_display_rows(db)]
    work.decorate_rows(db,rows,None)
    assert {r['line'] for r in rows if r['notified']}=={1,2,3,5,6,7}
    assert db.query(AppNotification).count()==3
    assert work.dispatch_pending(db,boss)['updated']==0


@pytest.mark.parametrize('mode', ['confirm', 'manual_same', 'adjust', 'round', 'ambiguous'])
def test_personal_registration_delivery_and_review(context, monkeypatch, mode):
    import icbc_matching as bank
    from tests.test_icbc_matching import registered
    _, db, clients, _, boss = context
    boss.username, boss.department = 'williamzhao', '行政与财务部'
    manager, other = db.query(AppUser).filter(AppUser.id != boss.id).all()
    manager.department, other.department = '客户部', '销售部'
    for client, person in zip(clients, (manager, other)):
        db.add(ClientPrimaryManagerChange(owner_type='client', owner_id=client.id, revision=1,
               action='adjust', actor_id=boss.id, actor_name='行政', reason='测试',
               new_managers=[dict(key=str(person.id), id=str(person.id), name=person.username)]))
    monkeypatch.setattr(work, 'broadcast_to_users', lambda *args: None)
    monkeypatch.setattr(work, 'dispatch_personal_message', lambda *args: None)
    rounded = mode in ('round', 'ambiguous')
    amount = '300.00' if rounded else '240.00'
    plans = [registered('first', amount=amount), registered('second', amount='245.00'),
             registered('other', amount=amount if mode=='ambiguous' else '101.00')]
    account = bank.ACCOUNT
    if mode == 'manual_same':
        account = bank.WECHAT
        plans = [registered('first', amount=amount, method='LULU微信', stage='full', stage_label='全款')]
    for i, plan in enumerate(plans):
        client = clients[int(i==2)]
        plan['unit'].update(client=str(client.id), clientName=client.client_name, key='translation:'+str(i))
    monkeypatch.setattr(payments,'candidates',lambda *a,**kw:[])
    monkeypatch.setattr(bank,'payment_plans',lambda *a:plans)
    db.commit()
    image = uuid4()
    row = dict(image=str(image), line=3, account=account, amount=amount,
               icbc_detail_amount=amount, icbc_transaction_amount=amount,
               fingerprint='demo', at='2026-11-23T09:30:01+08:00', currency='CNY',
               payer='' if rounded else clients[1].client_name)
    row.update(bank.resolve_personal(db,boss,row,[],{}))
    receipt = Receipt(account=account, content='test', created_by=boss.id, results={payments.KEY:[row]})
    db.add(receipt)
    work.commit_image(db,receipt,image,actor=boss)
    assert not work.inbox(db,other)['items']
    if mode == 'ambiguous':
        assert not work.inbox(db,manager)['items'] and not db.query(AppNotification).count()
        return
    item, = work.inbox(db,manager)['items']
    assert item['status'] == ('整百金额' if rounded else '已匹配但存在疑点')
    assert item['registration_review'] == ('' if rounded else '待确认')
    assert db.query(AppNotification).count()==2
    assert work.dispatch_pending(db,boss)['sent']==0
    args = receipt.id, image, 3
    auth = 'demo', manager.id, db, manager
    if mode == 'confirm':
        work.confirm_link(*args,Review(match_note='已核对原付款'),*auth)
    elif mode == 'manual_same':
        option, = work.match(*args,Review(action='options', include_paid=True),*auth)['options']
        assert option['registration']['payment_id'] == item['registered_link']['payment_id']
        note = f'![截图](screenshot://{uuid4()}#{"a"*64})'
        work.match(*args,Review(action='manual', registration_only=True, choice=option['key'],
                                signature=option['signature'], match_note=note),*auth)
        assert work.inbox(db,manager)['matched'][0]['match_note'] == note
    else:
        choices = work.match(*args,Review(action='options'),*auth)['options']
        assert {o['key'] for o in choices} == {'translation:0','translation:1'}
        option = next(o for o in choices if o['key']==('translation:0' if rounded else 'translation:1'))
        work.match(*args,Review(action='manual',choice=option['key'],signature=option['signature'],
                               match_note='核对原登记'),*auth)
    result, = work.inbox(db,manager)['matched']
    assert result['registration_review'] == {'round':'','confirm':'已确认原关联','manual_same':'已确认原关联','adjust':'已调整匹配'}[mode]
    assert result['reviewer'] == manager.full_name
    assert not work.inbox(db,manager)['items']
    assert receipt.results[payments.KEY][0]['registered_link']['payment_id'] == plans[int(mode=='adjust')]['payment_id']
    with pytest.raises(HTTPException):
        work.match(*args,Review(action='options'),*auth)


def test_retry_only_dispatches_and_rechecks_one_line(context,monkeypatch):
    from copy import deepcopy
    import finance_payment_screenshots as screenshots
    _,db,clients,_,actor=context
    monkeypatch.setattr(screenshots,'can_manage_hr',lambda *_:True)
    monkeypatch.setattr(work,'broadcast_to_users',lambda *_:None)
    monkeypatch.setattr(work,'dispatch_personal_message',lambda *_:None)
    image=uuid4()
    table=sample('99.00')
    table['rows'].append(sample('88.00')['rows'][1])
    receipt=Receipt(account='gz_gf',content='test',created_by=actor.id,results={str(image):table})
    db.add(receipt)
    db.flush()
    payments.process(db,actor,receipt,image,table)
    db.commit()
    first,second=deepcopy(receipt.results[payments.KEY])
    seen=[]
    resolve=payments.resolve
    recipients=work.recipients
    def tracked(db,user,row,*args):
        seen.append(('核对',row['line']))
        return resolve(db,user,row,*args)
    def routed(db,rows):
        seen.extend(('通知',r['line']) for r in rows)
        return recipients(db,rows)
    monkeypatch.setattr(payments,'resolve',tracked)
    monkeypatch.setattr(work,'recipients',routed)
    def retry(fp):
        return screenshots.review_payment(receipt.id,image,first['line'],Review(action='retry',retry_fingerprint=fp),db,actor)
    with pytest.raises(HTTPException) as changed:retry('changed')
    assert changed.value.status_code==409 and not seen
    retry(first['fingerprint'])
    assert seen==[('核对',first['line']),('通知',first['line'])]
    assert receipt.results[payments.KEY][1]==second
    assert len(receipt.results[payments.KEY][0]['history'])==1
