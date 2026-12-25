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


def test_same_day_boundary():
    assert within_window("2026-12-11 09:03:00","2026-12-11 09:00:00")
    assert not within_window("2026-12-11 09:03:01","2026-12-11 09:00:00")
    assert not within_window("2026-12-11 00:01:00","2026-12-10 23:59:00")


def sample(amount="2100.00", name="**星"):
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


@pytest.mark.parametrize("payer",["**星","星星","一番星","ALEXANDRA","O.Alexandra","一番天"])
def test_name_modes(payer):
    row,cache,_=sample(name=payer)
    result=incoming.resolve(None,None,row,[],cache)
    assert result["registered_link"]["payment_id"]=="p" and not result["reason"]
    assert result["resolution"]=="系统自动核对"
    assert not proof_match(None,None,row,[dict(result,fingerprint="old")],cache).get("target")


@pytest.mark.parametrize("why",["time","day","amount","currency","multiple","name","unread","review","round","date_only"])
def test_manual(why):
    row,cache,tx=sample("2000.00" if why=="round" else "179.90")
    if why=="time":tx["transaction_time"]="12:03:01"
    if why=="day":tx["transaction_date"]="2026/12/16"
    if why=="amount":tx["payer"]["amount"]="179.91"
    if why=="currency":tx["payer"]["currency"]="USD"
    if why=="multiple":cache["proof_plans"].append(dict(cache["plans"][0],payment_id="q"))
    if why=="name":tx["payer"]["account_name"]="无关"
    if why=="unread":cache["proof_docs"].clear()
    if why=="review":tx["review_fields"]=["transactions[0].payer.amount"]
    if why=="date_only":row["date_only"]=True
    result=incoming.resolve(None,None,row,[],cache)
    assert result.get("amount_review") and not result.get("target")


def test_legacy():
    row,cache,_=sample()
    cache["proof_plans"]=[]
    assert proof_match(None,None,row,[],cache) is None


@pytest.mark.parametrize("payer,group",[("对账客户0","proof_exact"),("代付张三","proof_direct")])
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
    save_read(db,image,'a'*64,doc,actor.id)
    data=PaymentConfirmationWrite(is_paid=True,payment_option='full',payment_account='广州公司公账',
        payment_timing=dict(date='2026-11-20'),full_payment_amount='500.01',full_payment_total_key='incl:CNY',mismatch_reason='测试按实际登记核对',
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
    assert result.get('linked')==1 and not result['booked'],entry.get('reason')
    assert entry['registered_link']['proof_hit']==[str(image),1]
    assert entry['amount_comparison']['rank_counts'][group]==1
    details=read_details(db,actor,receipt,entry)
    assert details['payments'][0]['proof']['gap']==180
    assert details['payments'][0]['payment_id']==entry['registered_link']['payment_id']
    unit,=incoming.candidates(db,actor,summary=True)
    assert unit['received']=='500.01'


@pytest.mark.parametrize("change,group", [
    ({"transaction_time":"12:03:01"},"proof_review"),
    ({"transaction_time":"12:03:00"},"proof_exact"),
    ({"transaction_time":None},"proof_review"),
    ({"transaction_date":"2026/12/16"},"proof_review"),
])
def test_proof_tabs(change,group):
    from incoming_proof_match import payment_evidence
    row,cache,tx=sample()
    tx.update(change)
    assert payment_evidence(None,row,cache["plans"][0],cache)["group"]==group


def test_name_missing_time_tab_and_manual():
    from incoming_proof_match import payment_evidence
    row,cache,tx=sample(name="")
    assert payment_evidence(None,row,cache["plans"][0],cache)["group"]=="proof_time"
    assert proof_match(None,None,row,[],cache)["amount_review"]


@pytest.mark.parametrize("name,payer",[("李小华","**华"),("张三","张 三"),("O.Alexandra","Alexandra（2）")])
def test_direct(name,payer):
    row,cache,tx=sample("358.00",name)
    cache["clients"]=incoming.ClientDirectory([])
    tx["payer"]["account_name"]=payer
    result=proof_match(None,None,row,[],cache)
    assert result["registered_link"]["payment_id"]=="p"
    assert "按水单所在项目关联" in result["match_details"][0]


@pytest.mark.parametrize("why",["round","limit","missing","late","cross","account","currency","amount","review"])
def test_direct_review(why):
    row,cache,tx=sample({"round":"500","limit":"2000"}.get(why,"358"),"张三")
    tx["payer"]["account_name"]="张三"
    if why=="missing":tx["transaction_time"]=None
    if why=="late":tx["transaction_time"]="12:03:01"
    if why=="cross":tx["transaction_date"]="2026-12-18"
    if why=="account":cache["plans"][0]["method"]="赵震锋中行"
    if why=="currency":tx["payer"]["currency"]="USD"
    if why=="amount":tx["payer"]["amount"]="358.01"
    if why=="review":tx["review_fields"]=["transactions[0].transaction_time"]
    assert proof_match(None,None,row,[],cache)["amount_review"]


def test_direct_and_directory_disagree():
    row,cache,tx=sample()
    plan=cache["plans"][0]
    other=dict(plan["unit"],key="another",client=str(uuid4()),clientName="其他客户")
    cache["proof_plans"].append(dict(plan,unit=other,payment_id="q"))
    result=proof_match(None,None,row,[],cache)
    assert result["amount_review"] and "2 项" in result["reason"]
