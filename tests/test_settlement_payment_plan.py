from decimal import Decimal

import pytest
from pydantic import ValidationError

from settlement_payment_plan import PaymentPlan, plan_dict


def plan(*items, mode='installments', total='6000'):
    return dict(mode=mode, currency='CNY', total=total,
                items=[dict(stage=stage, amount=value) for stage, value in items])


def test_payment_plan_json_is_decimal_and_stable():
    value = plan(('deposit', '0.10'), ('mid', Decimal('0.20')), ('mid', 5000), ('final', 999.7))
    serialized = plan_dict(value)
    assert [item['amount'] for item in serialized['items']] == ['0.10', '0.20', '5000.00', '999.70']
    assert serialized == plan_dict(PaymentPlan.model_validate(serialized))
    assert plan_dict(plan(('full', 6000), mode='once'))['total'] == '6000.00'
    assert plan_dict(plan(('deposit', 1000), ('final', 5000)))['total'] == '6000.00'
    assert plan_dict(None) is None


@pytest.mark.parametrize('invalid', [
    plan(('deposit', 3000), ('final', '2999.99')),
    plan(('deposit', 6000)), plan(('mid', 4000), ('final', 2000)),
    plan(('deposit', 3000), ('mid', 3000)), plan(('final', 6000), mode='once'),
    plan(('full', 5999), mode='once'), plan(('full', True), mode='once', total=1),
    plan(('deposit', 0), ('final', 6000)), plan(('deposit', -1), ('final', 6001)),
    plan(('deposit', '1.001'), ('final', '5998.999')),
    plan(('deposit', 1), *[('mid', 1)] * 99, ('final', 5900)),
])
def test_payment_plan_rejects_invalid_amounts_and_stages(invalid):
    with pytest.raises(ValidationError):
        plan_dict(invalid)


@pytest.mark.parametrize('timing',[None,{},'unknown',{'date':'2026-02-30'},{'time':'14:00'},
                                 {'start':'2026-12-12'},{'start':'2026-12-12','end':'2026-12-11'},
                                 {'date':'2026-12-01','start':'2026-12-01','end':'2026-12-02'}])
def test_invalid_plan_timing(timing):
    value=plan(('full',6000),mode='once')
    value['items'][0]['timing']=timing
    with pytest.raises(ValidationError):
        plan_dict(value)


def test_legacy_schedule_is_readable_but_new_schedule_requires_explicit_choice():
    from fastapi import HTTPException
    from payment_plan_storage import requested_plan
    from translation_payment_confirmation import PaymentConfirmationWrite
    old=plan(('full','6000.00'),mode='once',total='6000.00')
    request=PaymentConfirmationWrite(payment_plan=old)
    assert requested_plan(request,{'payment_plan':old})==old
    assert plan_dict(old)['items'][0]['timing']=='pending'
    with pytest.raises(HTTPException) as exc:
        requested_plan(request,{})
    assert exc.value.status_code==422
