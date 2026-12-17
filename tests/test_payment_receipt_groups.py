from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException

import finance_payment_screenshots as payments
from payment_receipt_groups import grouped_files, table_key
from tests.test_chat_participant_access import environment


def image(db, actor, digest):
    uid = uuid4()
    db.add(payments.Image(id=uid, blob_sha256=digest * 64, uploaded_by=actor.id, retention_kind='business'))
    return str(uid)


def mark(uid):
    return f'![截图]({payments.screenshots.signed_reference(uid)})'


def archive(db, actor, files, *, account='gz_gf', draft=False, note='', day=1, events=None):
    stamp = datetime(2026, 12, day, 17, 10, tzinfo=timezone.utc)
    content = note + ''.join(mark(uid) for uid in files)
    item = payments.Receipt(account=account, content=content, created_by=actor.id, created_at=stamp,
                            results={**files, '_events':events or [], '_archived_at':stamp.isoformat()},
                            draft_key=account if draft else None)
    db.add(item)
    db.flush()
    return item


def table(name, amount):
    return {'rows':[[{'text':'对方户名'},{'text':'收入'}], [{'text':name},{'text':amount}]]}


def icbc_table(stamp='2026-01-02 12:30:01', amount='1,234.56', serial='ABCDE'):
    rows = [['收支详情'], ['+1,234.56'], ['交易时间',stamp], ['交易金额',amount], ['交易流水号',serial]]
    return {'rows':[[dict(text=text) for text in row] for row in rows]}


def test_icbc_groups_only_complete_current_transactions(environment):
    db,(actor,*_) = environment
    ids = [image(db,actor,digest) for digest in 'aabcdef012']
    a,b,c,d,e,f,g,h,i,j = ids
    incomplete = icbc_table(stamp='')
    conflict = icbc_table(amount='1234.57')
    different = icbc_table(stamp='2026-01-02 12:30:02')
    previous = [dict(image=h,action='提取',table=icbc_table()),
                dict(image=h,action='重新提取',table=different)]
    archive(db,actor,{a:incomplete,b:incomplete,c:incomplete,d:conflict,e:conflict,
                      f:icbc_table(),g:icbc_table(amount='1234.56'),h:different,
                      i:icbc_table(serial='XYZ'),j:icbc_table(stamp='2026-01-02 12:30:03')},
            account='zzf_icbc',events=previous)
    groups = grouped_files(db,'zzf_icbc')
    assert {frozenset(uid for _,uid in group) for group in groups} == {
        frozenset(group) for group in [(a,b),(c,),(d,),(e,),(f,g),(h,),(i,),(j,)]}


def test_icbc_conflicting_reads_of_same_blob_cannot_join_different_transactions(environment):
    db,(actor,*_) = environment
    a,b,c,d,e = [image(db,actor,digest) for digest in 'aabcd']
    one, two = icbc_table(), icbc_table(stamp='2026-01-02 12:30:02')
    archive(db,actor,{a:one,b:two,c:one,d:two},account='zzf_icbc')
    old = archive(db,actor,{e:one},account='zzf_icbc')
    payments.delete_image('zzf_icbc',old.id,payments.UUID(e),1,db,actor)
    groups = grouped_files(db,'zzf_icbc')
    assert {frozenset(uid for _,uid in group) for group in groups} == {
        frozenset(group) for group in [(a,b),(c,e),(d,)]}


def test_same_blob_or_full_table_before_pagination(environment):
    db, (actor, *_) = environment
    a,b,c,d,e,f = [image(db, actor, k) for k in 'aabcde']
    first=archive(db, actor, {a:table('甲','1.00')},note='初次')
    second=archive(db, actor, {b:table('甲','2.00')},day=2,note='同图更正')
    archive(db, actor, {d:table('乙','2.00')},day=3)
    current=archive(db, actor, {c:dict(table('甲','2.00'),elapsed_seconds=7.2)},day=4,note='同表另图')
    archive(db, actor, {e:table('甲','2.00')},account='shop',day=5)
    archive(db, actor, {f:table('甲','2.00')},draft=True,day=6)
    assert len(grouped_files(db,'gz_gf',include_drafts=True)[0]) == 4
    page=payments.file_history('gz_gf',0,1,db,actor)
    assert page['total']==2
    group,=page['items']
    assert group['id']==group['receipt']==str(current.id)
    assert group['image']==c and group['content']=='同表另图'+mark(c)
    assert group['file_key']==f'{first.id}:{a}'
    assert [r['receipt'] for r in group['files']]==[str(r.id) for r in (current,second,first)]
    assert [r['note'] for r in group['events']]==['同表另图','同图更正','初次']
    assert [r['image'] for r in group['events']]==[c,b,a]
    assert group['events'][0]['at'].isoformat()=='2026-12-05T01:10:00+08:00'
    assert group['results']['_archived_at']==group['events'][0]['at'].isoformat()
    assert payments.file_history('gz_gf',1,1,db,actor)['items'][0]['image']==d
    page=payments.file_history('gz_gf',2,1,db,actor)
    assert page['items']==[] and page['total']==2 and page['latest']['image']==c
    assert payments.file_history('shop',0,10,db,actor)['items'][0]['image']==e
    with pytest.raises(HTTPException):
        payments.file_history('not_an_account',0,10,db,actor)


def test_same_time_events_legacy_and_deletions(environment):
    db,(actor,*_)=environment
    a,b,c=[image(db,actor,k) for k in 'abc']
    stamp='2026-12-05T10:00:00+08:00'
    original=dict(table('客户','1.00'),read_at='2026-12-03T11:00:00+08:00')
    changed=table('客户','2.00')
    first=archive(db,actor,{a:changed},note='留存')
    second=archive(db,actor,{b:changed,c:'旧文字结果'},day=2,note='多图备注',events=[
        dict(image=b,action='原存档',at=stamp,table=original,actor='甲'),
        dict(image=b,action='重新提取',at=stamp,table=changed,actor='甲',counts={'booked':1}),
        dict(image=b,action='提取失败',at=stamp,error='未提取',actor='乙')])
    def group():
        return next(g for g in payments.file_history('gz_gf',0,10,db,actor)['items']
                    if g['file_key']==f'{first.id}:{a}')
    initial=group()
    assert mark(c) not in initial['content'] and c not in initial['results']
    assert [e['action'] for e in initial['events']]==['提取失败','重新提取','原存档','原存档']
    assert initial['events'][1]['counts']=={'booked':1}
    assert initial['events'][2]['at'].isoformat()==original['read_at']
    assert initial['events'][1]['reference']==payments.screenshots.signed_reference(b)
    payments.delete_image('gz_gf',second.id,payments.UUID(b),1,db,actor)
    updated=group()
    assert updated['image']==a and not updated['deleted']
    assert len(updated['files'])==1
    assert all(e['deleted'] and not e['reference'] for e in updated['events'] if e['image']==b)
    assert any(e['action']=='删除' and e['image']==b for e in updated['events'])


def test_empty_headers_and_deleted_only_files_are_not_lost(environment):
    db,(actor,*_)=environment
    a,b,c,d,e=[image(db,actor,k) for k in 'abcde']
    one={'rows':[[dict(text='表头')]]}
    empty=table('', '')
    archive(db,actor,{a:one,b:one,c:empty,d:empty})
    r=archive(db,actor,{e:table('客户','10')},events=[
        dict(image=e,action='提取',actor='甲',at='2026-12-05T10:00:00+08:00',table=table('客户','10'))])
    payments.delete_image('gz_gf',r.id,payments.UUID(e),1,db,actor)
    result=payments.file_history('gz_gf',0,10,db,actor)
    assert result['total']==5
    deleted,=[g for g in result['items'] if g['deleted']]
    assert not deleted['files'] and not deleted['content']
    assert sorted(e['action'] for e in deleted['events'])==['删除','提取']


def test_prior_table_link_and_prefer_active_booked_receipt(environment):
    db,(actor,*_)=environment
    a,b,c,d=[image(db,actor,k) for k in 'abcd']
    old=table('甲','1.00')
    changed=table('修正名称','1.00')
    first=archive(db,actor,{a:old},day=1)
    second=archive(db,actor,{b:old},day=2)
    third=archive(db,actor,{c:old},day=3)
    fourth=archive(db,actor,{d:changed},day=4,events=[
        dict(image=d,action='提取',at='2026-12-04T21:00:00+08:00',table=old),
        dict(image=d,action='重新提取',at='2026-12-05T11:00:00+08:00',table=changed),
        dict(image=d,action='匹配',at='2026-12-05T11:00:00+08:00',counts={'booked':0})])
    first.results={**first.results,'_incoming':[
        dict(image=a,target={'key':'顺序1'}),
        dict(image=a,reason='人工剔除',excluded=True,reviewed_at='2026-12-02T10:00:00+08:00'),
        dict(image=a,reason='与同账户前三次读取整行重复',excluded=True)]}
    second.results={**second.results,'_incoming':[dict(image=b,history=[{}])]}
    third.results={**third.results,'_incoming':[dict(image=c,reason='待录入')]}
    fourth.results={**fourth.results,'_incoming':[dict(image=d,excluded=True)]}
    db.flush()
    group,=payments.file_history('gz_gf',0,10,db,actor)['items']
    assert [r['image'] for r in group['files']]==[a,b,c,d]
    assert group['manual_excluded']==1
    assert group['events'][0]['action']=='匹配'
    assert group['events'][0]['counts']=={'booked':0}


def test_only_wholly_blank_expense_column_has_legacy_group_key():
    def cells(*values):
        return [{'text':value} for value in values]
    before = {'rows':[cells('交易时间 →','币种','收入 φ 支出','对方账号','对方户名'),
                      cells('2026-12-15 17:21:28','人民币','1.00','001','测试甲'),
                      cells('2026-12-15 17:21:29','人民币','2.00','002','测试乙')]}
    after = {'rows':[cells('交易时间','币种','收入','支出','对方账号','对方户名'),
                     cells('2026-12-15 17:21:28','人民币','1.00','','001','测试甲'),
                     cells('2026-12-15 17:21:29','人民币','2.00','','002','测试乙')]}
    assert table_key(before)==table_key(after)
    assert before['rows'][0][2]['text']=='收入 φ 支出' and len(after['rows'][1])==6
    after['rows'][2][3]['text']='1.00'
    assert table_key(before)!=table_key(after)
    after['rows'][2][3]['text']=0
    assert table_key(after) is None
    after['rows'][2][3]['text']=''
    after['rows'][1][2]['text']='1.000'
    assert table_key(before)!=table_key(after)


def test_legacy_references_isolated_by_file_and_no_substitute_for_deleted_image(environment):
    db, (actor, *_) = environment
    a, b, c, d = [image(db, actor, k) for k in 'abca']
    row = archive(db, actor, {a:table('甲', '1'), b:table('乙','2'), c:table('丙','3')})
    row.content = f'旧备注![截图](screenshot://{b}){mark(a)}screenshot://{c}'
    repeated = archive(db, actor, {d:table('修正后的甲', '1')}, day=2, events=[
        dict(image=d, action='提取', actor='甲', table=table('修正后的甲','1'))])
    payments.delete_image('gz_gf', repeated.id, payments.UUID(d), 1, db, actor)
    result = payments.file_history('gz_gf', 0, 10, db, actor)
    groups = {item['image']: item for item in result['items']}
    assert groups.keys()=={a,b,c}
    assert groups[a]['content']=='旧备注'+mark(a)
    assert groups[b]['content']==f'旧备注![截图](screenshot://{b})'
    assert groups[c]['content']==f'旧备注screenshot://{c}'
    for key in (a,b,c):
        file, = groups[key]['files']
        assert file['note']=='旧备注'
        expected = payments.screenshots.signed_reference(a) if key==a else f'screenshot://{key}'
        assert file['reference']==expected
    archived = [e for e in groups[a]['events'] if e['image']==d]
    assert len(archived)==2 and all(e['deleted'] and not e['reference'] for e in archived)
