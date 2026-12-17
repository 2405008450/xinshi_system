"""旧进账只读补显备注。全部数据来自隔离的 SQLite 内存库。"""
from copy import deepcopy
from uuid import uuid4

from sqlalchemy import event

import finance_payment_screenshots as api
import incoming_payments as payments
from tests.test_chat_participant_access import environment


FIRST = '2026-12-16T23:45:00+08:00'
LATEST = '2026-12-17T09:12:11+08:00'


def table(*notes, stamp=FIRST):
    values = [['交易时间','收入','对方户名','备注']]
    values.extend(['2026-12-15 10:20:00','10.00','测试付款人',note] for note in notes)
    return dict(rows=[[dict(text=text) for text in row] for row in values], read_at=stamp)


def save(db,actor,results,account='gz_gf'):
    receipt = api.Receipt(id=uuid4(),account=account,created_by=actor.id,content='模拟凭证',results=results)
    db.add(receipt)
    return receipt


def test_old_rows_and_source_events_are_projected_without_changing_payment_data(environment):
    db,(actor,*_) = environment
    image = str(uuid4())
    original = table('旧版备注')
    current = table('新备注','不应替换已存空值','不应替换已存文字',stamp=LATEST)
    entries = [dict(image=image,line=2),dict(image=image,line=3,transaction_remark=''),
               dict(image=image,line=4,transaction_remark='已存备注'),
               dict(image=image,line=-1,source_line=2,source_event=0),
               dict(image=image,line=-2,manual_input=True)]
    results = {image:current,'_incoming':entries,
               '_events':[dict(action='原存档',image=image,table=original,at=FIRST),
                          dict(action='重新提取',image=image,table=current,at=LATEST)]}
    receipt = save(db,actor,results)
    db.commit()
    saved = deepcopy(receipt.results)
    cached = deepcopy(payments.records(db))
    rows = {r['line']:r for r in api.incoming(db,actor)}
    assert {k:v['transaction_remark'] for k,v in rows.items()} == {
        2:'新备注',3:'',4:'已存备注',-1:'旧版备注',-2:''}
    assert rows[2]['extracted_at'] == LATEST and rows[-1]['extracted_at'] == FIRST
    assert rows[-2]['extracted_at'] is None
    assert payments.records(db) == cached
    assert not db.dirty and receipt.results == saved
    db.expire(receipt)
    assert receipt.results == saved


def test_overwritten_cross_receipt_uses_original_table_only(environment):
    db,(actor,*_) = environment
    image = str(uuid4())
    owner = save(db,actor,{image:table('同图后来内容',stamp=LATEST),
                           '_events':[dict(action='提取',image=image,at=FIRST,table=table('覆盖前原文'))]})
    replacement = str(uuid4())
    before = dict(image=image,line=2,extracted_at=FIRST)
    overrides = [dict(previous_receipt=str(owner.id),previous_image=image,previous_line=2,line=2,before=before),
                 dict(previous_receipt=str(owner.id),previous_image=image,previous_line=2,line=3,
                      before=dict(before,source_event=8))]
    save(db,actor,{replacement:table('替代凭证备注',stamp=LATEST),
                   '_incoming':[dict(image=replacement,line=2,extracted_at=LATEST)],
                   '_events':[dict(action='重新提取',image=replacement,at=LATEST,
                                   overwrites=overrides,table=table('替代凭证备注',stamp=LATEST))]})
    db.commit()
    old = api.incoming(db,actor,extraction_day=FIRST[:10])
    assert all(r.get('archived_override') for r in old)
    assert {r['replacement_line']:r['transaction_remark'] for r in old} == {2:'覆盖前原文',3:''}
    current, = api.incoming(db,actor)
    assert current['transaction_remark']=='替代凭证备注'
    assert not db.dirty


def test_previous_manual_mobile_layout_groups_only_its_own_notes(environment):
    db,(actor,*_) = environment
    image = str(uuid4())
    texts = ['甲 ￥100.00','15:30:05','付款方备注：翻译','乙 ￥100.00','10:03:12','付款方备注：校对']
    rows = [[dict(text=text)] for text in texts]
    save(db,actor,{image:dict(rows=rows),'_archived_at':FIRST,
                   '_incoming':[dict(image=image,line=n,reason='待人工录入流水') for n in range(1,7)]},'lulu')
    db.commit()
    data = api.incoming(db,actor)
    assert {r['line']:r['transaction_remark'] for r in data if r['transaction_remark']} == {1:'翻译',4:'校对'}
    assert all(r['extracted_at']==FIRST for r in data)


def test_mismatched_extraction_or_image_never_inherits_another_note(environment):
    db,(actor,*_) = environment
    image = str(uuid4())
    save(db,actor,{image:table('后来重新提取的文字',stamp=LATEST),
                   '_events':[dict(action='提取',image=str(uuid4()),at=FIRST,table=table('另一张图'))],
                   '_incoming':[dict(image=image,line=2,extracted_at=FIRST),
                                dict(image=image,line=-1,source_line=2,source_event=0,extracted_at=FIRST)]})
    db.commit()
    data = api.incoming(db,actor)
    assert [r['transaction_remark'] for r in data]==['','']


def test_legacy_lookup_is_batched_and_skips_different_days_and_existing_keys(environment):
    db,(actor,*_) = environment
    for n in range(105):
        image = str(uuid4())
        save(db,actor,{image:table(str(n)), '_incoming':[dict(image=image,line=2,extracted_at=FIRST)]})
    image = str(uuid4())
    save(db,actor,{image:table('已有备注'), '_incoming':[dict(image=image,line=2,extracted_at=LATEST,transaction_remark='',transaction_accounts='',transaction_remark_items=[],transaction_fields=[])]})
    db.commit()
    payments.records(db)
    queries = []

    def collect(conn,cursor,statement,parameters,context,executemany):
        if 'json_each(' in statement.lower() and '$._events' not in parameters:
            queries.append(statement)

    engine = db.get_bind()
    event.listen(engine,'before_cursor_execute',collect)
    try:
        latest, = api.incoming(db,actor,extraction_day=LATEST[:10])
        assert latest['transaction_remark']=='' and not queries
        batch = api.incoming(db,actor)
        assert {r['transaction_remark'] for r in batch} == {'',*map(str,range(105))}
        assert len(queries)==2
    finally:
        event.remove(engine,'before_cursor_execute',collect)
