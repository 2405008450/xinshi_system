"""旧进账只读补显备注。全部数据来自隔离的 SQLite 内存库。"""
from copy import deepcopy
from datetime import datetime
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


def test_partial_time_is_display_only_even_when_old_row_already_has_remarks(environment):
    db,(actor,*_) = environment
    image = str(uuid4())
    source = table('模拟备注')
    source['rows'][1][0]['text'] = '2026-12-15 10:2?'
    entry = dict(image=image,line=2,payer='测试付款人',transaction_fields=[],transaction_remark_items=[],
                 recognition_issue='交易时间缺失或无效',reason='请核对表头、交易时间、币种及收入金额')
    receipt = save(db,actor,{image:source,'_incoming':[entry]})
    db.commit()
    saved = deepcopy(receipt.results)
    row, = api.incoming(db,actor)
    assert row['ocr_time_text']=='2026-12-15 10:2?' and row['ocr_amount_text']=='10.00'
    assert not {'at','amount','fingerprint'} & row.keys()
    assert receipt.results == saved and not db.dirty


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


def test_missing_amount_reads_only_the_same_extraction_row_without_posting(environment, monkeypatch):
    db,(actor,*_) = environment
    monkeypatch.setattr(payments,'now',lambda:datetime(2026,12,18,tzinfo=payments.ZONE))
    image = str(uuid4())
    original = table('旧提取')
    original['rows'][1][1]['text'] = '358.000'
    current = table(*['新提取']*8,stamp=LATEST)
    current['rows'][1][1]['text'] = '+1,358.00'
    current['rows'][2][1]['text'] = ''
    current['rows'][3][1]['text'] = '-100'
    base = dict(image=image,payer='测试付款人',at='2026-12-15T10:20:00+08:00',
                transaction_fields=[],transaction_remark_items=[],reason='请核实收支列及金额')
    entries = [dict(base,line=-1,source_event=0,source_line=2),dict(base,line=2),dict(base,line=3),
               dict(base,line=4),dict(base,line=5,payer='另一户名'),dict(base,line=6,manual_edit=True),
               dict(base,line=7,at='2026-12-15T10:20:01+08:00'),dict(base,line=8,counterparty='123'),
               dict(base,line=9,extracted_at=FIRST)]
    receipt = save(db,actor,{image:current,'_incoming':entries,
                             '_events':[dict(action='提取',image=image,at=FIRST,table=original)]})
    db.commit()
    saved = deepcopy(receipt.results)
    cached = deepcopy(payments.records(db))
    rows = api.incoming(db,actor)
    assert {r['line']:r['possible_income'] for r in rows if 'possible_income' in r}=={-1:'358.00',2:'1358.00'}
    assert all(not any(r.get(k) for k in ('amount','target','fingerprint','unverified_amount')) for r in rows)
    assert payments.records(db)==cached and not db.dirty
    db.expire(receipt)
    assert receipt.results==saved


def test_merged_income_and_expense_display_only_single_amount_from_its_own_cell(environment, monkeypatch):
    db,(actor,*_) = environment
    monkeypatch.setattr(payments,'now',lambda:datetime(2026,12,18,tzinfo=payments.ZONE))
    image = str(uuid4())
    header = ['交易时间↑','币种','收入 φ 支出','对方账号','对方户名','余额']
    values = ['358.0000','＋￥1,358.00','35 8.00','358.00 20.00','','-358.00','358.00','358.00']
    body = [['2026-12-15 10:20:00','人民币',v,'001','测试付款人','99,999.00'] for v in values]
    body[-2][1] = '美元'
    source = dict(rows=[[dict(text=text) for text in row] for row in [header,*body]],read_at=FIRST)
    source['rows'][-1][2]['colspan'] = 2
    entries = [dict(image=image,line=i,payer='测试付款人',counterparty='001',
                    at='2026-12-15T10:20:00+08:00',transaction_fields=[],transaction_remark_items=[],
                    reason='请核实收支列及金额') for i in range(2,len(body)+2)]
    receipt = save(db,actor,{image:source,'_incoming':entries},account='sh_gf')
    db.commit()
    saved = deepcopy(receipt.results)
    rows = api.incoming(db,actor)
    assert {r['line']:r['unverified_amount'] for r in rows if 'unverified_amount' in r}=={2:'358.00'}
    assert {r['line']:r['possible_income'] for r in rows if 'possible_income' in r}=={3:'1358.00'}
    assert all(not any(r.get(k) for k in ('amount','target','fingerprint','duplicate_payment')) for r in rows)
    assert not db.dirty and receipt.results==saved and not payments.index(db)


def test_payer_candidates_are_read_only_and_belong_to_same_extraction(environment):
    db,(actor,*_) = environment
    image = str(uuid4())
    old, latest = table('旧'), table('新','已订正','错行',stamp=LATEST)
    old['rows'][1][2]['ocr_candidates'] = ['测试原付款人']
    for cells in latest['rows'][1:]:
        cells[2]['ocr_candidates'] = ['测试新付款人']
    base = dict(image=image,payer='测试付款人',payer_review=True,transaction_fields=[],
                transaction_remark_items=[],extracted_at=LATEST)
    entries = [dict(base,line=2),dict(base,line=3,manual_edit=True),dict(base,line=4,payer='其他付款人'),
               dict(base,line=-1,source_event=0,source_line=2,extracted_at=FIRST),
               dict(base,line=-2,source_event=0,source_line=2)]
    receipt = save(db,actor,{image:latest,'_incoming':entries,
        '_events':[dict(action='原存档',image=image,table=old,at=FIRST)]})
    db.commit()
    saved = deepcopy(receipt.results)
    rows = api.incoming(db,actor)
    assert {r['line']:r['payer_candidates'] for r in rows if 'payer_candidates' in r} == {
        2:['测试新付款人'],-1:['测试原付款人']}
    assert all(r.get('payer')=='测试付款人' for r in rows if r['line'] in (2,-1))
    assert not any(r.get('fingerprint') or r.get('target') for r in rows)
    assert not db.dirty and receipt.results==saved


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


def test_old_conflicting_expense_is_history_evidence_only(environment,monkeypatch):
    db,(actor,*_) = environment
    monkeypatch.setattr(payments, 'now', lambda:datetime(2026,12,18,tzinfo=payments.ZONE))
    image = str(uuid4())
    cells = [['交易时间','币种','收入','支出','对方账号','对方户名','余额','摘要','备注'],
             ['2026-12-15 10:20:00','人民币','358.00','1','001','测试付款人','900','测试','']]
    source = dict(layout='bank_columns',uncertain=[],read_at=FIRST,
                  rows=[[dict(text=value) for value in row] for row in cells])
    entry = dict(image=image, line=2, extracted_at=FIRST, at='2026-12-15T10:20:00+08:00',
                 counterparty='001', payer='测试付款人', reason='请核实收支列及金额',
                 transaction_fields=[],transaction_remark_items=[])
    receipt = save(db,actor,{image:source,'_incoming':[entry]})
    db.commit()
    saved = deepcopy(receipt.results)
    for filters in ({},{'include_overwritten':True},{'extraction_day':FIRST[:10]}):
        row, = api.incoming(db,actor,**filters)
        assert row['match_status']=='识别异常，待核实'
        assert row['ocr_income']=='358.00'
        assert '收入 358.00 元、支出 1.00 元' in row['recognition_issue']
        assert not any(row.get(k) for k in ('amount','fingerprint','target','duplicate_payment','possible_income'))
    assert not db.dirty and not payments.index(db)
    assert not payments.records(db)[0].get('ocr_income')
    assert receipt.results==saved
