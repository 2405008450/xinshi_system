from uuid import uuid4
import pytest
from pydantic import ValidationError
from tests.test_chat_participant_access import environment
from tests.test_translation_payments import project
import translation_payment_confirmation as pc
from icbc_payment_plans import _entries
from business_finance_payment import apply_registration


def split():
    return dict(is_paid=True,payment_option='full',full_payment_amount='330.00',
                mismatch_reason='已核对两笔凭证',full_receipts=[
                    dict(id=str(uuid4()),actual_amount=amount,payment_method='支付宝',
                         payment_timing=dict(date='2026-12-09',time=clock))
                    for amount,clock in [('230.00','15:36'),('100.00','16:01')]])


def check(conf):
    rows=list(_entries({},'translation:project:sample',dict(confirmation=conf)))
    assert [row['amount'] for row in rows]==['230.00','100.00']
    assert len({row['payment_id'] for row in rows})==2
    assert all(row['stage']=='full' for row in rows)
    assert rows[0]['time']!=rows[1]['time']


def test_translation_split(environment):
    db,(actor,*_)=environment
    root=project(db,actor)
    pc.save(db,root.id,pc.PaymentConfirmationWrite(**split()),actor.id)
    db.commit()
    db.expire_all()
    saved=pc.record_value(db.get(pc.TranslationPaymentConfirmation,root.id))
    check(saved)
    assert saved['full_payment_amount']=='330.00'


def test_business_split():
    data=dict(payment_registration=dict(confirmation=split()),settlement={})
    apply_registration(data,dict(CNY='330'))
    check(data['payment_registration']['confirmation'])
    assert sum(float(p['amount']) for p in data['settlement']['payments'])==330


def test_reject_inconsistent_or_duplicate_receipts():
    data=split()
    with pytest.raises(ValidationError):
        pc.PaymentConfirmationWrite(**dict(data,full_payment_amount=230))
    data['full_receipts'][0]['id']=data['full_receipts'][1]['id']
    with pytest.raises(ValidationError):
        pc.PaymentConfirmationWrite(**data)
