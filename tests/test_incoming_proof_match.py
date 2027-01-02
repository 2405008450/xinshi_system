from copy import deepcopy
from uuid import uuid4

import pytest
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent

import incoming_payments as incoming
from incoming_proof_match import proof_match
from payment_proof_qwen import DOCUMENT
from payment_proof_comparison import within_window


@pytest.mark.parametrize("clock,hour,auto,notice",[
    ("02:15",2,True,True),("02:15",14,True,True),("2:15 PM",14,True,False),
    ("2:15 AM",14,False,False),("上午2:15",2,True,False),("下午2:15",14,True,False),
    ("12:15 am",0,True,False),("12:15 PM",12,True,False),("12:15",0,True,True),
    ("14:15",2,False,False),("00:15",12,False,False),("02:09:59",14,False,False),
    ("2:10",14,True,True),("13:15 PM",13,False,False),
])
def test_water_slip_period(clock,hour,auto,notice):
    row,cache,tx=sample("179.90","另一人")
    row["at"]=f"2026-12-17T{hour:02}:15:00+08:00"
    tx.update(transaction_time=clock)
    result=proof_match(None,None,row,[],cache) or {}
    assert bool(result.get("target"))==auto
    assert ("时间可能存在差异" in str(result.get("match_details")))==notice
    if notice:
        assert f"按 {hour:02}:" in str(result["match_details"])


def test_period_direct_and_occupied():
    row,cache,tx=sample()
    row["at"]="2026-12-17T14:15:00+08:00"
    tx.update(transaction_time="02:15")
    result=proof_match(None,None,row,[],cache)
    assert result["target"] and "时间可能存在差异" in str(result["match_details"])
    other=dict(row,at="2026-12-17T02:15:00+08:00",fingerprint="other")
    assert not proof_match(None,None,other,[dict(row,**result)],cache).get("target")


def test_review_can_rank_by_day_without_confirming_time():
    from incoming_proof_match import payment_evidence
    row, cache, tx = sample()
    tx.update(transaction_time=None, review_fields=['transactions[0].payer.account_name'])
    evidence = payment_evidence(None,row,cache['plans'][0],cache)
    assert evidence['group']=='proof_review' and evidence['day']=='2026-12-17'
    assert evidence.get('gap') is None and not (proof_match(None,None,row,[],cache) or {}).get('target')
    assert evidence['review_labels']==['付款方户名']


@pytest.mark.parametrize("field,label", [("transaction_date","交易日期"),("transaction_time","交易时间"),("payer.amount","付款方金额")])
def test_review_value_is_visible_but_not_automatic(field,label):
    from incoming_proof_match import payment_evidence, clock_candidates
    row,cache,tx=sample()
    tx['review_fields']=['transactions[0].'+field]
    evidence=payment_evidence(None,row,cache['plans'][0],cache)
    assert evidence['group']=='proof_review' and evidence['gap']==180
    (_,_,clock),=clock_candidates(None,row,cache)
    assert clock['review_labels']==evidence['review_labels']==[label]
    assert clock['review_required'] and clock['issues']
    assert proof_match(None,None,row,[],cache)['amount_review']


def test_review_name_does_not_block_independent_clock_rule():
    from incoming_proof_match import payment_evidence
    row,cache,tx=sample()
    tx['review_fields']=['transactions[0].payer.account_name']
    evidence=payment_evidence(None,row,cache['plans'][0],cache)
    assert evidence['group']=='proof_review' and evidence['name_basis']
    assert proof_match(None,None,row,[],cache)['target']


def test_same_day_boundary():
    assert within_window("2026-12-11 09:05:00","2026-12-11 09:00:00")
    assert not within_window("2026-12-11 09:05:01","2026-12-11 09:00:00")
    assert not within_window("2026-12-11 00:01:00","2026-12-10 23:59:00")


def sample(amount="2100.01", name="**星"):
    uid, image = str(uuid4()), str(uuid4())
    row=dict(account="alipay", payer=name, amount=amount, currency="CNY", fingerprint="new",
             at="2026-12-17T12:00:00+08:00")
    unit=dict(key="unit",client=uid, clientName="一番星",roots=["x"], period="2026-12")
    plan=dict(payment_id="p",proof_images=[image],stage="full",unit=unit,method="公司（赵震锋）支付宝",
              amount=amount,currency="CNY",start_date="2026-10-01")
    doc=deepcopy(DOCUMENT)
    tx=doc["transactions"][0]
    tx["payer"] = dict(tx["payer"], account_name="一番星", amount="-"+amount,currency="人民币")
    tx.update(transaction_date="2026/12/17",transaction_time="12:03")
    directory=incoming.ClientDirectory([(uid,"一番星","Alexandra","星星")])
    cache=dict(proof_available=True, plans=[plan], proof_plans=[plan], clients=directory,
               proof_docs={image:doc})
    return row,cache,tx


def test_transfer_checks_amount_but_matches_manager_image_only():
    row,cache,_ = sample()
    plan = cache["plans"][0]
    manager = plan["proof_images"][0]
    customer = str(uuid4())
    plan["customer_proof_images"] = [customer]
    doc = cache["proof_docs"][customer] = deepcopy(cache["proof_docs"][manager])
    doc["transactions"][0]["transaction_time"] = "08:30"
    result = proof_match(None,None,row,[],cache)
    assert result["registered_link"]["proof_hit"][0] == manager
    doc["transactions"][0]["payer"]["amount"] = "2098.80"
    result = proof_match(None,None,row,[],cache)
    assert result["amount_review"] and "相差 CNY 1.21" in result["reason"]
    assert not result.get("registered_link")


@pytest.mark.parametrize("case",["split","transfer","duplicate","wrong_total","unread","occupied","round","ambiguous","same_amount"])
def test_multiple_customer_slips(monkeypatch,case):
    from incoming_proof_match import expand_customer_proofs
    import payment_proof_store as store
    first = "200.00" if case=="round" else "179.00"
    row,cache,tx=sample(first)
    plan=cache["plans"][0]
    plan.update(amount="380.00",stage_label="全款")
    plan["unit"]["balances"]=[dict(currency="CNY",amount="381.00" if case=="wrong_total" else "380.00")]
    one=plan["proof_images"][0]
    two=str(uuid4())
    docs=cache["proof_docs"]
    tx["transaction_serial_number"]="001"
    docs[two]=deepcopy(docs[one])
    second=docs[two]["transactions"][0]
    second["payer"]["amount"]="180.00" if case=="round" else "201.00"
    second["transaction_serial_number"]="001" if case=="duplicate" else "002"
    if case in ("ambiguous","same_amount"):
        row["amount"]=tx["payer"]["amount"]=second["payer"]["amount"]="190.00"
        if case=="same_amount":
            second["transaction_time"]="15:00"
    plan["proof_images"]=[one,two]
    if case=="unread":docs.pop(two)
    if case=="transfer":
        manager=str(uuid4())
        docs[manager]=deepcopy(docs[one])
        docs[manager]["transactions"][0]["payer"]["amount"]="380.00"
        plan.update(customer_proof_images=[one,two],proof_images=[manager])
        row["amount"]="380.00"
    monkeypatch.setattr(store,"available",lambda db:True)
    monkeypatch.setattr(store,"documents",lambda *a,**kw:docs)
    cache["proof_plans"]=cache["plans"]=expand_customer_proofs(None,[plan])
    previous=[dict(target=plan["unit"],registered_link={"payment_id":"p"},fingerprint="old")] if case=="occupied" else []
    hit=proof_match(None,None,row,previous,cache)
    if case=="transfer":
        assert hit["registered_link"]["proof_hit"]==[manager,1]
    elif case in ("split","same_amount"):
        assert hit["registered_link"]["proof_hit"]==[one,1]
        previous=[dict(hit,fingerprint="old")]
        assert not proof_match(None,None,row,previous,cache).get("target")
        next_row=dict(row,amount="201.00") if case=="split" else dict(row,at="2026-12-17T15:01:00+08:00")
        other=proof_match(None,None,next_row,previous,cache)
        assert other["registered_link"]["proof_hit"]==[two,1]
        from incoming_proof_match import occupied_payments
        assert occupied_payments(previous,cache['plans'])=={hit["registered_link"]["payment_id"]}
    else:
        assert not hit.get("target") and hit["amount_review"]


@pytest.mark.parametrize("payer",["**星","星星","一番星","ALEXANDRA","O.Alexandra","一番天"])
def test_name_modes(payer):
    row,cache,_=sample(name=payer)
    result=incoming.resolve(None,None,row,[],cache)
    assert result["registered_link"]["payment_id"]=="p" and not result["reason"]
    assert result["resolution"]=="系统自动核对"
    assert not proof_match(None,None,row,[dict(result,fingerprint="old")],cache).get("target")


@pytest.mark.parametrize("why",["time","day","amount","multiple","unread","review","round","date_only"])
def test_manual(why):
    row,cache,tx=sample("2000.00" if why=="round" else "179.90")
    if why=="time":tx["transaction_time"]="12:05:01"
    if why=="day":tx["transaction_date"]="2026/12/16"
    if why=="amount":tx["payer"]["amount"]="179.91"
    if why=="multiple":cache["proof_plans"].append(dict(cache["plans"][0],payment_id="q"))
    if why=="unread":cache["proof_docs"].clear()
    if why=="review":tx["review_fields"]=["transactions[0].payer.amount"]
    if why=="date_only":row["date_only"]=True
    result=incoming.resolve(None,None,row,[],cache)
    assert result.get("amount_review") and not result.get("target")


def test_legacy():
    row,cache,_=sample()
    cache["proof_plans"]=[]
    assert proof_match(None,None,row,[],cache) is None


@pytest.mark.parametrize('currency',['USD',None,'人民币'])
def test_clock_ignores_currency_but_preserves_all_values(currency):
    from incoming_proof_match import payment_evidence, clock_candidates
    row,cache,tx=sample('358.00')
    tx['payer']['currency']=currency
    tx['review_fields']=['transactions[0].payer.currency']
    plan=cache['plans'][0]
    plan['currency']='EUR'
    assert payment_evidence(None,row,plan,cache)['group']=='proof_review'
    (_,_,proof),=clock_candidates(None,row,cache)
    assert proof['currency']==('CNY' if currency=='人民币' else currency)
    result=proof_match(None,None,row,[],cache)
    assert result['registered_link']['currency']=='EUR'
    assert '流水 CNY 358.00' in result['match_details'][1]
    assert '登记 EUR 358.00' in result['match_details'][1]
    assert '不换汇' in result['match_details'][1]


def test_clock_transfer_and_time_only_ignore_currency():
    row,cache,tx=sample('358.00')
    plan=cache['plans'][0]
    plan.update(start_date=None,currency='EUR',customer_proof_images=['customer'])
    tx.update(transaction_date=None)
    tx['payer']['currency']='USD'
    cache['proof_docs']['customer']=deepcopy(cache['proof_docs'][plan['proof_images'][0]])
    cache['proof_docs']['customer']['transactions'][0]['payer']['currency']='CNY'
    result=proof_match(None,None,row,[],cache)
    assert result['proof_recommended'] and not result.get('target')


@pytest.mark.parametrize("payer,group",[("对账客户0","proof_exact"),("代付张三","proof_direct"),
                                        ("仅时分","recommend"),("登记差额","delta")])
def test_saved_registration_to_receipt(context,monkeypatch,payer,group):
    import translation_payment_service as service
    import finance_payment_screenshots as receipts
    from editor_screenshot_service import signed_reference
    from payment_proof_store import EditorScreenshot, save_read
    from translation_payment_confirmation import PaymentConfirmationWrite
    from tests.test_incoming_payments import sample as statement
    from incoming_comparisons import read_details
    from datetime import datetime

    _, db, clients, _, actor = context
    from tools.apply_payment_proof_read_migration import apply_migration
    apply_migration(db.connection())
    monkeypatch.setattr(incoming,'now',lambda:datetime(2026,12,2,tzinfo=incoming.ZONE))
    order = project(db,clients[0],'1','2026-11',True)
    independent(db,actor,order)
    image=uuid4()
    db.add(EditorScreenshot(id=image,blob_sha256='a'*64,uploaded_by=actor.id))
    db.commit()
    doc=deepcopy(DOCUMENT)
    tx=doc['transactions'][0]
    tx['payer']=dict(tx['payer'],account_name=payer,amount='-500.01',currency='人民币元')
    tx.update(transaction_date='2026-12-01',transaction_time='09:33:01')
    if group=='recommend':
        tx['transaction_date']=None
    save_read(db,image,'a'*64,doc,actor.id)
    data=PaymentConfirmationWrite(is_paid=True,payment_option='full',payment_account='广州公司公账',
        payment_timing=dict(start='2026-11-20',end='2026-12-01') if group=='recommend' else dict(date='2026-11-20'),
        full_payment_amount='501.01' if group=='delta' else '500.01',full_payment_total_key='incl:CNY',mismatch_reason='测试按实际登记核对',
        proofs='![截图]('+signed_reference(image)+')')
    service.save(db,order,[],service.read(db,order)['version'],actor.id,data)
    db.commit()
    receipt=receipts.Receipt(account='gz_gf',created_by=actor.id,content='test',results={})
    db.add(receipt)
    db.flush()
    data=statement('500.01')
    data['rows'][1][0]['text']=payer
    result=incoming.process(db,actor,receipt,uuid4(),data)
    db.commit()
    entry,=incoming.records(db)
    if group in ('recommend','delta'):
        assert not result['booked'] and not entry.get('registered_link') and not entry.get('target')
        details=read_details(db,actor,receipt,entry)
        item,=details['proof_clock']
        if group=='recommend':
            assert entry['proof_recommended']['payment_id']==item['payment_id']
            assert item['proof']['recommended']
        else:
            assert not details['payments'] and item['proof']['delta']=='1.00'
        return
    assert result.get('linked')==1 and not result['booked'],entry.get('reason')
    assert entry['registered_link']['proof_hit']==[str(image),1]
    assert entry['amount_comparison']['rank_counts'][group]==1
    details=read_details(db,actor,receipt,entry)
    assert details['payments'][0]['proof']['gap']==180
    assert details['proof_clock'][0]['proof']['gap']==180
    assert entry['amount_comparison']['rank_counts']['proof_clock']==1
    assert details['payments'][0]['payment_id']==entry['registered_link']['payment_id']
    unit,=incoming.candidates(db,actor,summary=True)
    assert unit['received']=='500.01'


@pytest.mark.parametrize("change,group", [
    ({"transaction_time":"12:05:01"},"proof_review"),
    ({"transaction_time":"12:05:00"},"proof_exact"),
    ({"transaction_time":None},"proof_review"),
    ({"transaction_date":"2026/12/16"},"proof_review"),
])
def test_proof_tabs(change,group):
    from incoming_proof_match import payment_evidence
    row,cache,tx=sample()
    tx.update(change)
    assert payment_evidence(None,row,cache["plans"][0],cache)["group"]==group


def test_name_missing_time_tab_and_clock_match():
    from incoming_proof_match import payment_evidence
    row,cache,tx=sample(name="")
    assert payment_evidence(None,row,cache["plans"][0],cache)["group"]=="proof_time"
    assert proof_match(None,None,row,[],cache)["registered_link"]["payment_id"]=="p"


@pytest.mark.parametrize("amount,day,manual,clock,delta,mode,kind,outcome",[
    ("179.90","2026/12/17",None,"12:05",0,"A","match","auto"),
    ("179.90",None,"2026-12-17","12:05",0,"A","match","auto"),
    ("2000","2026/12/17",None,"12:03",0,"A","round","B"),
    ("2100","2026/12/17",None,"12:05",0,"A","match","auto"),
    ("5000","2026/12/17",None,"12:05",0,"A","match","auto"),
    ("10000","2026/12/17",None,"12:05",0,"A","match","auto"),
    ("2000",None,None,"12:03",0,"B","round","C"),
    ("2100",None,None,"12:05",0,"B","match","B"),
    ("179.90",None,None,"12:05",0,"B","match","B"),
    ("200",None,None,"11:57",0,"B","round","C"),
    ("179.90","2026-12-16",None,"12:00",0,"A","late","C"),
    ("179.90",None,"2026-12-15","13:00",0,"A","late","C"),
    ("179.90","2026-12-17",None,"12:05:01",0,"A","late","C"),
    ("179.90",None,None,"12:05:01",0,"B","late","C"),
    ("179.90","2026-12-17",None,"12:03",2,"A","amount","C"),
    ("179.90",None,None,"12:03",3,"B","amount","C"),
])
def test_clock_modes(amount,day,manual,clock,delta,mode,kind,outcome):
    from incoming_proof_match import clock_candidates
    from decimal import Decimal
    row,cache,tx=sample(amount,"另一人")
    tx.update(transaction_date=day,transaction_time=clock)
    tx['payer']['account_name']=None
    cache['plans'][0].update(start_date=manual,amount=str(Decimal(amount)+delta))
    (_,_,item),=clock_candidates(None,row,cache)
    assert (item['mode'],item['kind'])==(mode,kind)
    result=proof_match(None,None,row,[],cache) or {}
    assert bool(result.get('registered_link'))==(outcome=='auto')
    assert bool(result.get('target'))==(outcome=='auto')
    assert bool(result.get('proof_recommended'))==(outcome=='B')


@pytest.mark.parametrize("name",["一番星",""])
@pytest.mark.parametrize("registered,expected_gap,linked",[
    ("11:55:00",300,True),("12:05:01",301,False),("00:00:00",43200,False),
])
def test_registration_independent_of_full_receipt_time(name,registered,expected_gap,linked):
    from incoming_proof_match import clock_candidates,payment_evidence
    row,cache,tx=sample("179.90",name)
    tx.update(transaction_date="2026-12-15",transaction_time="11:59")
    plan=cache['plans'][0]
    plan.update(start_date="2026-12-17",time=registered)
    (_,_,clock),=clock_candidates(None,row,cache)
    evidence=payment_evidence(None,row,plan,cache)
    for candidate in (clock,evidence):
        assert candidate["registered_used"] and candidate["gap"]==expected_gap
        assert "按付款登记时间比对" in candidate["time_notice"]
    assert bool((proof_match(None,None,row,[],cache) or {}).get('registered_link'))==linked
    assert tx['transaction_date']=="2026-12-15"


def test_both_times_match_once_and_range_does_not_supply_clock():
    from incoming_proof_match import clock_candidates
    for clock,is_range,gap in [('12:01',False,60),('12:04',False,180),('12:01',True,180)]:
        row,cache,_=sample()
        cache['plans'][0].update(start_date='2026-12-17',time=clock,is_range=is_range)
        (_,_,candidate),=clock_candidates(None,row,cache)
        assert candidate['gap']==gap
        assert proof_match(None,None,row,[],cache)['registered_link']['payment_id']=='p'


def test_cross_day_clock_uses_elapsed_time_and_preserves_snapshot():
    from incoming_proof_match import clock_candidates, corrected_clock_snapshot
    row,cache,tx=sample('179.90')
    tx.update(transaction_date='2026-12-15',transaction_time='13:00')
    (_,_,proof),=clock_candidates(None,row,cache)
    assert proof['gap']==47*3600 and proof['cross_day']
    old=dict(proof=dict(proof,mode='B',gap=3600,recommended=True))
    corrected,=corrected_clock_snapshot([old],row)
    assert corrected['proof']==dict(proof,recommended=False)
    assert old['proof']['gap']==3600 and old['proof']['recommended']
    row['at']='2026-12-16T00:01:00+08:00'
    _,cache,tx=sample('179.90')
    tx.update(transaction_date='2026-12-15',transaction_time='23:59')
    (_,_,proof),=clock_candidates(None,row,cache)
    assert proof['gap']==120 and proof['kind']=='late'
    result=proof_match(None,None,row,[],cache)
    assert not result.get('target') and not result.get('proof_recommended')


@pytest.mark.parametrize("name,payer",[("李小华","**华"),("张三","张 三"),("O.Alexandra","Alexandra（2）")])
def test_direct(name,payer):
    row,cache,tx=sample("358.00",name)
    cache["clients"]=incoming.ClientDirectory([])
    tx["payer"]["account_name"]=payer
    result=proof_match(None,None,row,[],cache)
    assert result["registered_link"]["payment_id"]=="p"
    assert "按水单所在项目关联" in result["match_details"][0]


@pytest.mark.parametrize("why",["round","limit","missing","late","cross","account","amount","review"])
def test_direct_review(why):
    row,cache,tx=sample({"round":"500","limit":"2000"}.get(why,"358"),"张三")
    tx["payer"]["account_name"]="张三"
    if why=="missing":tx["transaction_time"]=None
    if why=="late":tx["transaction_time"]="12:05:01"
    if why=="cross":tx["transaction_date"]="2026-12-18"
    if why=="account":cache["plans"][0]["method"]="赵震锋中行"
    if why=="amount":tx["payer"]["amount"]="358.01"
    if why=="review":tx["review_fields"]=["transactions[0].transaction_time"]
    assert proof_match(None,None,row,[],cache)["amount_review"]


def test_split_proof_saved_once_and_linked_across_uploads(context,monkeypatch):
    import translation_payment_service as service
    import finance_payment_screenshots as receipts
    from editor_screenshot_service import signed_reference
    from payment_proof_store import EditorScreenshot, save_read
    from translation_payment_confirmation import PaymentConfirmationWrite
    from tests.test_incoming_payments import sample as statement
    from tools.apply_payment_proof_read_migration import apply_migration
    from datetime import datetime

    _,db,clients,_,actor=context
    apply_migration(db.connection())
    monkeypatch.setattr(incoming,'now',lambda:datetime(2026,12,2,tzinfo=incoming.ZONE))
    order=project(db,clients[0],'1','2026-11',True)
    independent(db,actor,order)
    images=[uuid4(),uuid4()]
    amounts=['180.00','320.00']
    for image,amount,char in zip(images,amounts,'ab'):
        db.add(EditorScreenshot(id=image,blob_sha256=char*64,uploaded_by=actor.id))
        db.flush()
        doc=deepcopy(DOCUMENT)
        tx=doc['transactions'][0]
        tx['payer'].update(account_name='对账客户0',amount=amount,currency='人民币元')
        tx.update(transaction_date='2026-12-01',transaction_time='09:31:01',transaction_serial_number=char)
        save_read(db,image,char*64,doc,actor.id)
    data=PaymentConfirmationWrite(is_paid=True,payment_option='full',payment_account='广州公司公账',
        payment_timing=dict(date='2026-12-01'),full_payment_amount='500.00',full_payment_total_key='excl:CNY',
        proofs=' '.join('![截图]('+signed_reference(image)+')' for image in images))
    service.save(db,order,[],service.read(db,order)['version'],actor.id,data)
    db.commit()
    for n,amount in enumerate(amounts,1):
        receipt=receipts.Receipt(account='gz_gf',created_by=actor.id,content='test',results={})
        db.add(receipt)
        db.flush()
        result=incoming.process(db,actor,receipt,uuid4(),statement(amount))
        db.commit()
        entries=incoming.records(db)
        assert result.get('linked')==1 and not result['booked'], [r.get('reason') for r in entries]
        assert {r['registered_link']['proof_hit'][0] for r in entries}==set(map(str,images[:n]))
        assert len({r['registered_link']['payment_id'] for r in entries})==n
        unit,=incoming.candidates(db,actor,summary=True)
        assert unit['received']=='500.00'
        assert [item['amount'] for item in receipts.payment_status(db,actor)]==amounts[n:]
        assert all(r['amount_comparison']['rank_counts']['proof_clock']==1 for r in entries)
        from incoming_comparisons import payment_review_states
        details=dict(payments=[],projects=[dict(key=unit['key'],full=True)])
        payment_review_states(db,details)
        assert ('1/2' in details['projects'][0]['review_status'])==(n==1)


def test_direct_and_directory_disagree():
    row,cache,tx=sample()
    plan=cache["plans"][0]
    other=dict(plan["unit"],key="another",client=str(uuid4()),clientName="其他客户")
    cache["proof_plans"].append(dict(plan,unit=other,payment_id="q"))
    result=proof_match(None,None,row,[],cache)
    assert result["amount_review"] and "2 项" in result["reason"]

def test_partial_payment_clock_only_produces_manual_candidates():
    from incoming_proof_match import clock_candidates
    row,cache,tx=sample()
    row.update(at=None,ocr_time_text="09:15")
    assert not list(clock_candidates(None,row,cache))
    (_,_,proof),=clock_candidates(None,row,cache,manual_candidates=True)
    assert proof['mode']=='B' and '仅比较时间点' in proof['time_notice']
    row['ocr_time_text']='2026-12-28'
    assert not list(clock_candidates(None,row,cache,manual_candidates=True))
