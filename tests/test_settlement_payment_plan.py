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
