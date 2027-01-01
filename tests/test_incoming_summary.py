"""核对汇总的全部截图及历史版本，只使用内存 SQLite。"""
from copy import deepcopy
from datetime import date
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

import finance_payment_screenshots as api
import incoming_payments as payments
from icbc_matching import PENDING
from tests.test_chat_participant_access import environment


OLD = '2026-12-17T23:59:00+08:00'
NEW = '2026-12-18T00:02:00+08:00'


def test_incoming_department_and_review_column(environment, monkeypatch):
    db, (actor, *_) = environment
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[api.get_db] = lambda: db
    app.dependency_overrides[api.read] = lambda: actor
    app.dependency_overrides[api.write] = lambda: actor
    monkeypatch.setattr(api, 'get_user_permission_codes', lambda *_: ['*'])
    url = '/finance-payment-screenshots'
    with TestClient(app) as client:
        actor.username = 'lulu'
        db.commit()
        assert client.get(url).status_code == 403
        assert client.post(f'{url}/gz_gf/{uuid4()}/confirm?revision=1').status_code == 403
        actor.department = '行政与财务部'
        actor.full_name = '赵震锋'
        for username, visible in [('williamzhao', True), ('Lulu', True), ('Ethan', True), ('other', False)]:
            actor.username = username
            db.commit()
            config = client.get(url).json()
            assert config['can_confirm'] is True
            assert config['can_review_line'] is visible


def test_refund_warning_has_own_system_status_only():
    row = dict(target=dict(possible_deposit_refund=True), match_origin='system')
    assert api._summary_status(row) == '系统已成功核对（可能需退定金）'
    assert api._summary_status(dict(row, match_origin='manual')) == '人工已核对'
    assert api._summary_status(dict(row, reason='同额多单')) == '需人工核对'
    assert api._summary_status(dict(row, target=dict(key='单元'))) == '系统已成功核对'


def save(db, actor, account, image, *, entries=(), events=(), **results):
    receipt = api.Receipt(id=uuid4(), account=account, created_by=actor.id,
                          content=f'![截图]({api.screenshots.signed_reference(image)})',
                          results={**results, payments.KEY:list(entries), '_events':list(events)})
    db.add(receipt)
    return receipt


def event(image, stamp, **kwargs):
    return dict(image=image, action='提取' if stamp==OLD else '重新提取', at=stamp,
                table=dict(read_at=stamp, rows=[[dict(text='模拟原表')]]), **kwargs)


def test_saved_only_reads_receipts_once_without_live_matching(environment, monkeypatch):
    import incoming_assignments
    from sqlalchemy import event as sql_event
    db, (actor, *_) = environment

    def forbidden(*args, **kwargs):
        raise AssertionError('打开窗口只能读取已存流水')

    for name in ('client_directory', 'candidates', 'records', 'incoming_display_rows', 'show_duplicate_payments'):
        monkeypatch.setattr(payments, name, forbidden)
    monkeypatch.setattr(incoming_assignments, 'recipients', forbidden)
    monkeypatch.setattr(api, '_event_metadata', forbidden)
    for account in ('gz_gf', 'zzf_icbc'):
        image = str(uuid4())
        entry = dict(image=image, line=1, payer='测试', reason='整百金额须人工核实', amount='300.00',
                     at=OLD, fingerprint=image, extracted_at=NEW, match_details=['保留原核对依据'],
                     delivery=dict(client=str(uuid4()), managers={'m':'负责人'}, fingerprint=image, sent_at=OLD))
        save(db, actor, account, image, entries=[entry])
    save(db, actor, 'gz_gf', str(uuid4()))
    db.commit()
    statements = []
    conn = db.connection()
    def capture(conn, cursor, statement, *args):
        statements.append(statement)
    sql_event.listen(conn, 'before_cursor_execute', capture)
    try:
        rows = api.incoming(db, actor, saved_only=True)
    finally:
        sql_event.remove(conn, 'before_cursor_execute', capture)
    assert sum('finance_payment_screenshot' in sql for sql in statements) == 1
    assert len(rows) == 3 and rows[-1]['line'] == 0
    assert all(r['notified'] and r['primary_managers'] == {'m':'负责人'} for r in rows[:2])
    assert all(r['match_details'] == ['保留原核对依据'] for r in rows[:2])
    assert not db.dirty


def test_incoming_list_does_not_build_all_project_ledgers(environment,monkeypatch):
    db,(actor,*_) = environment
    def forbidden(*args,**kwargs):
        raise AssertionError('流水首屏不应计算四类项目的同额候选')
    monkeypatch.setattr(payments,'candidates',forbidden)
    for account,reason in [('gz_gf',payments.UNKNOWN_NAME),('zzf_icbc','整百金额须人工核实')]:
        image=str(uuid4())
        entry=dict(image=image,line=1,payer='未知户名',reason=reason,amount='300.00',at=OLD,
                   fingerprint=image,extracted_at=NEW,transaction_fields=[],transaction_remark_items=[])
        save(db,actor,account,image,entries=[entry])
    db.commit()
    rows=api.incoming(db,actor,include_overwritten=True)
    assert {r['account'] for r in rows}=={'gz_gf','zzf_icbc'}
    assert next(r for r in rows if r['account']=='zzf_icbc')['review_kind']=='整百金额'


def test_summary_route_all_accounts_modules_and_permissions(environment):
    db, (actor, *_) = environment
    accounts = [account for group in api.ACCOUNTS.values() for account in group]
    assert len(accounts)==13
    modules = list(payments.MODULES)
    for i, account in enumerate(accounts):
        image = str(uuid4())
        row = dict(image=image,line=1,target=dict(key=modules[i%len(modules)]+':1'),extracted_at=NEW,
                   editor='说明订正人',transaction_fields=[],transaction_remark_items=[])
        if i%2:
            row.update(resolution='人工核对', reviewer='核对员')
        save(db,actor,account,image,entries=[row])
    db.commit()
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[api.get_db] = lambda:db
    with TestClient(app) as client:
        url = '/finance-payment-screenshots/gz_gf/incoming?include_overwritten=true'
        assert client.get(url).status_code in (401,403)
        app.dependency_overrides[api.read] = lambda:actor
        assert client.get(url).status_code == 403
        actor.department = '行政与财务部'
        db.commit()
        result = client.get(url)
        assert result.status_code==200
        rows = result.json()
    assert len(rows)==13 and {r['account'] for r in rows}==set(accounts)
    assert {r['match_module'] for r in rows}==set(modules)
    for r in rows:
        assert r['match_origin']==('manual' if r.get('reviewer') else 'system')
        assert r['match_status']==('人工已核对' if r.get('reviewer') else '系统已成功核对')
        assert r['screenshot_id']==r['image'][:8] and r['extracted_at']==NEW
    assert not db.dirty


def test_all_versions_filter_by_original_extraction_and_do_not_book_history(environment):
    db, (actor, *_) = environment
    owner_image, replacement = str(uuid4()), str(uuid4())
    owner = save(db,actor,'lulu',owner_image,events=[event(owner_image,OLD)],
                 _replaced={owner_image:{'2':{'image':replacement}}})
    old = dict(image=owner_image, line=2, at=OLD, target=dict(module='translation',roots=['原订单']),
               registered_link=dict(payment_id='模拟登记'), reason=PENDING, amount='12.00')
    snapshot = dict(previous_image=owner_image, previous_receipt=str(owner.id), previous_line=2,
                    line=1,before=old)
    current = dict(image=replacement, line=1, extracted_at=NEW, at=OLD,
                   target=dict(module='recruitment',roots=['当前订单']),reviewer='模拟核对员')
    holder = save(db,actor,'lulu',replacement,entries=[current],
                  events=[event(replacement,NEW,overwrites=[snapshot],actor='模拟提取人')])
    db.commit()
    saved = deepcopy(holder.results)
    original, = api.incoming(db,actor)
    active, history = api.incoming(db,actor,include_overwritten=True)
    assert active==original and active['match_module']=='recruitment' and active['match_origin']=='manual'
    assert history['match_module']=='translation' and history['match_origin']=='system'
    assert history['match_status']==PENDING and history['archived_override']
    assert history['image']==owner_image and history['source_event']==0
    assert history['extracted_at']==OLD and history['overwritten_at']==NEW
    assert history['overwritten_by']=='模拟提取人'
    assert api.incoming(db,actor,extraction_day=date(2026,12,17),include_overwritten=True)==[history]
    assert api.incoming(db,actor,extraction_day=date(2026,12,18),include_overwritten=True)==[active]
    assert set(payments.index(db))=={'当前订单'} and len(payments.records(db))==1
    assert holder.results==saved and not db.dirty


def test_unrecognized_failed_pending_and_old_tables_are_distinct(environment):
    db, (actor, *_) = environment
    pending, failed, legacy, image = [str(uuid4()) for _ in range(4)]
    save(db,actor,'gz_gf',pending)
    save(db,actor,'sh_gf',failed,events=[dict(action='提取失败',at=NEW,image=failed)])
    save(db,actor,'sz_pa_web',legacy,**{legacy:dict(read_at='2026-12-17T16:02:00Z')})
    save(db,actor,'sz_pa_mobile',image,entries=[dict(image=image,line=0,extracted_at=NEW)],
         events=[event(image,OLD,matching=dict(unparsed=1)),event(image,NEW,matching=dict(unparsed=1))])
    db.commit()
    rows = api.incoming(db,actor,include_overwritten=True)
    assert len(rows)==5 and all(r['match_status']=='识别异常，待核实' and r['line']==0 for r in rows)
    active = {r['image']:r for r in rows if not r.get('archived_override')}
    assert active[pending]['extracted_at'] is None
    assert active[failed]['extraction_failed'] and active[failed]['extracted_at']==NEW
    assert active[legacy]['extracted_at']==NEW
    prior, = api.incoming(db,actor,include_overwritten=True,extraction_day=OLD[:10])
    assert prior['image']==image and prior['source_event']==0 and prior['archived_override']
    assert prior['match_origin']=='' and prior['overwritten_at']==NEW
    assert len(api.incoming(db,actor,include_overwritten=True,extraction_day=NEW[:10]))==3


def test_prior_target_is_not_attributed_to_person_who_cancelled(environment):
    db, (actor, *_) = environment
    image = str(uuid4())
    target = dict(module='annotation')
    base = dict(image=image,extracted_at=NEW,transaction_fields=[],transaction_remark_items=[])
    rows = [
        dict(base,line=1,removed_target=target,resolution='已取消核对',reviewer='撤销人',
             history=[dict(target=target)]),
        dict(base,line=2,excluded=True,removed_target=target,history=[dict(target=target,reviewer='核对人')]),
        dict(base,line=3,fingerprint='a',matched_client=True,reason='未找到结算单元'),
        dict(base,line=4,fingerprint='b',no_projects=True),
        dict(base,line=5,fingerprint='c',similar=[dict(name='模拟名称')]),
        dict(base,line=6,fingerprint='d'),
    ]
    save(db,actor,'gz_gf',image,entries=rows)
    db.commit()
    result = api.incoming(db,actor,include_overwritten=True)
    assert [r['match_status'] for r in result]==['已取消','已剔除','未匹配结算单元','客户无项目','需人工核对','未匹配客户']
    assert result[0]['match_origin']=='system' and result[1]['match_origin']=='manual'
    assert result[0]['match_module']==result[1]['match_module']=='annotation'


def test_profile_owner_separate_from_thread_and_delivery(environment,monkeypatch):
    import incoming_assignments as work
    db,(actor,manager,*_) = environment
    image,ref,client=map(str,(uuid4(),uuid4(),uuid4()))
    notified={str(actor.id):'发起人',str(manager.id):'核对人'}
    entry=dict(image=image,line=1,fingerprint=image,extracted_at=NEW,amount='140',
               delivery=dict(thread_ref=ref,client=client,client_name='客户',managers=notified,
                             fingerprint=image,sent_at=OLD))
    save(db,actor,'alipay',image,entries=[entry],_incoming_threads={
        'key':dict(client_id=ref,sender=str(actor.id),owners=[str(manager.id)],names=['核对人'])})
    db.commit()
    states={('client',client):dict(primaries=[dict(name='档案负责人')])}
    monkeypatch.setattr(work,'responsibility_states',lambda db,roots:(states,[],{}))
    row,=api.incoming(db,actor,saved_only=True)
    assert row['profile_manager_names']==['档案负责人']
    assert row['thread_sender']==(actor.full_name or actor.username)
    assert row['thread_recipients']=={str(manager.id):'核对人'}
    assert row['delivery']['managers']==notified and row['notified']
    assert not db.dirty
