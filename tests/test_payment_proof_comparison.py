import pytest
import hr_access
import incoming_payments
from payment_proof_comparison import Comparison, compare_proofs, minute, normalized_amount


def test_normalization():
    assert minute('2026年12月15日 9时03分25秒') == '2026-12-15T09:03+08:00'
    assert minute('2026-12-15T01:03:55.999Z') == '2026-12-15T09:03+08:00'
    assert minute('2026.12.15 09:03') == '2026-12-15T09:03+08:00'
    assert minute('2026/12/15') is None
    assert minute('2026/02/30 11:01') is None
    assert normalized_amount('−1,230.4000') == '1230.40'
    assert normalized_amount('＋￥1,230.40') == '1230.40'
    assert normalized_amount('1,23.50') is None
    assert normalized_amount('12.355') is None


def test_match(monkeypatch):
    monkeypatch.setattr(hr_access,'can_manage_hr',lambda *_:True)
    data = dict(name='Ａ B C',currency='RMB',amount='-1,200.000',day='2026/12/15',
                clock='09:03:01',timestamp=None)
    row = dict(account='zzf_boc',amount='1200',at='2026-12-15T09:03:59+08:00',
               payer='abc',currency='CNY',transaction_no=3)
    rows = [row,dict(row,currency='USD'),dict(row,excluded=True),dict(row,date_only=True),
            dict(row,at='2026-12-15T09:08:02+08:00'),dict(row,account='alipay')]
    monkeypatch.setattr(incoming_payments,'records',lambda _: rows)
    def check(**overrides):
        payload = Comparison(method='赵震锋中行',transactions=[dict(data,**overrides)])
        return compare_proofs(None,None,payload)[0]
    assert '不超过 5 分钟' in check()['status']
    assert len(check()['matches']) == 1
    payload = Comparison(method='赵震锋中行',transactions=[data],registered_day='2026-12-15',registered_time='09:04:00')
    both = compare_proofs(None,None,payload)[0]
    assert len(both['matches']) == 2
    assert '已同时比对登记时间' in both['status']
    payload.transactions[0].day='2026-12-13'
    assert len(compare_proofs(None,None,payload)[0]['matches'])==2
    assert check()['matches'][0]['number']==3
    assert check(name='*Bc')['matches'][0]['review']
    assert not check(name='*aC')['matches']
    assert check(currency='$')['matches'][0]['review']
    assert '不完整' in check(clock=None)['status']
    assert '时间可能存在差异' in check()['status']
    assert not check(clock='9:03 PM')['matches']
    rows.append(dict(row,at='2026-12-15T21:03:00+08:00',transaction_no=4))
    assert len(check()['matches'])==2
    assert [hit['number'] for hit in check(clock='下午9:03')['matches']]==[4]
    assert not check(clock='9:03 AM')['alternate_at']
    assert not check(clock=None,timestamp='2026-12-15T09:03:00+08:00')['alternate_at']
    rows.append(row)
    assert '人工核实' in check()['status']
    monkeypatch.setattr(hr_access,'can_manage_hr',lambda *_:False)
    monkeypatch.setattr(incoming_payments,'records',lambda _:pytest.fail('未授权访问'))
    assert 'matches' not in check()


def test_read_table_migration_and_replacement():
    import main  # noqa: F401 注册完整模型，单独运行此测试时也可初始化映射。
    from uuid import uuid4
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from tools.apply_payment_proof_read_migration import apply_migration
    from payment_proof_store import EditorScreenshot, save_read, saved_read, documents, available
    engine=create_engine("sqlite://")
    with engine.begin() as connection:
        EditorScreenshot.__table__.create(connection)
        apply_migration(connection)
        apply_migration(connection)
    with Session(engine) as db:
        image, user = uuid4(), uuid4()
        db.add(EditorScreenshot(id=image, blob_sha256="a"*64, uploaded_by=user))
        db.commit()
        assert available(db)
        assert saved_read(db,image) is None
        save_read(db,image,"a"*64,None,user,error='识别服务不可用',duration_ms=112)
        assert documents(db,[image])=={}
        assert saved_read(db,image)['extraction']['error']=='识别服务不可用'
        for n in [1,2]:
            save_read(db,image,"a"*64,{"n":n},user)
            assert documents(db,[image])=={str(image):{"n":n}}
        doc={'transactions':[{'transaction_amount':'12.34'}]}
        attempts=[{'error':'JSON 格式异常'},{'issues':{'transactions[0].currency':'字段类型不正确'}}]
        metadata=save_read(db,image,"a"*64,doc,user,duration_ms=3210,attempts=attempts)
        assert saved_read(db,image)['extraction']['attempts']==attempts
        assert documents(db,[image])=={str(image):doc}
        assert metadata['at'].endswith('+08:00') and metadata['duration_ms']==3210
        assert saved_read(db,image)==dict(doc,extraction=metadata)
        for reason in ('超时','识别失败'):
            save_read(db,image,"a"*64,None,user,error=reason,duration_ms=100)
            latest=saved_read(db,image)
            assert latest['extraction']['previous_at']==metadata['at']
            assert latest['extraction']['error']==reason
            assert documents(db,[image])=={str(image):doc}
        save_read(db,image,"a"*64,{'transactions':[]},user,duration_ms=1200)
        assert not saved_read(db,image)['extraction']['error']
        assert documents(db,[image])=={str(image):{'transactions':[]}}


def test_two_proof_names_and_business_day():
    from payment_proof_comparison import proof_name_basis, transaction_day
    assert transaction_day("2026/12/17")=="2026-12-17"
    assert transaction_day("2026-12-16T16:30:00Z")=="2026-12-17"
    assert not transaction_day("2026/2/29")
    assert proof_name_basis(" ＡＢ C","abc")
    assert proof_name_basis("**星","一番星")
    assert proof_name_basis("O.ALEXANDRA","Alexandra（2）")
    assert not proof_name_basis("**星","星一番")
    assert not proof_name_basis("***","一番星")
    assert not proof_name_basis("[UNK]星","一番星")


def test_proof_account_channels():
    from payment_proof_comparison import proof_accounts
    from finance_payment_screenshots import ACCOUNTS
    for group in ACCOUNTS.values():
        for channel, label in group.items():
            assert proof_accounts(label) == {channel}
    assert proof_accounts('深圳公司公账') == {'sz_pa_mobile', 'sz_pa_web'}
    assert not proof_accounts('未知方式')
