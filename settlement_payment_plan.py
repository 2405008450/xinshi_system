"""结算单元的约定付款计划，与实际付款登记分开保存。"""
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


PlanAmount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2, allow_inf_nan=False)]


class PaymentPlanItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: Literal["deposit", "mid", "final", "full"]
    amount: PlanAmount


class PaymentPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["once", "installments"]
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    total: PlanAmount
    items: list[PaymentPlanItem] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_schedule(self):
        stages = [item.stage for item in self.items]
        if self.mode == "once":
            if stages != ["full"]:
                raise ValueError("一次性付款只能包含一笔全款")
        elif stages != ["deposit", *(["mid"] * (len(stages) - 2)), "final"]:
            raise ValueError("分期付款必须先填定金、最后填尾款，中间可添加多笔中期款")
        if sum(item.amount for item in self.items) != self.total:
            raise ValueError("付款计划各期金额合计必须等于结算单元应收总额")
        return self


def plan_dict(plan: PaymentPlan | dict | None) -> dict | None:
    """统一为可持久化的十进制金额字符串，避免浮点偏差。"""
    if plan is None:
        return None
    value = PaymentPlan.model_validate(plan)
    return {
        "mode": value.mode,
        "currency": value.currency,
        "total": format(value.total, ".2f"),
        "items": [{"stage": item.stage, "amount": format(item.amount, ".2f")} for item in value.items],
    }
