"""结算单元的约定付款计划，与实际付款登记分开保存。"""
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


PlanAmount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2, allow_inf_nan=False)]


class PaymentPeriod(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    date: str | None = None
    time: str | None = None
    start: str | None = None
    end: str | None = None

    @model_validator(mode='after')
    def validate_dates(self):
        from datetime import date, time
        if self.start or self.end:
            if self.date or self.time:
                raise ValueError('付款日期和付款区间同时存在，请重新选择当前日期或区间')
            if not self.start or not self.end:
                raise ValueError('付款区间需同时填写开始日期和结束日期')
            try:
                self.start = date.fromisoformat(self.start).isoformat()
                self.end = date.fromisoformat(self.end).isoformat()
            except ValueError:
                raise ValueError('付款区间的日期无效，请重新选择') from None
            if self.start > self.end:
                raise ValueError('付款区间的结束日期不能早于开始日期')
        else:
            if not self.date:
                raise ValueError('请选择付款日期或完整的付款区间')
            try:
                self.date = date.fromisoformat(self.date).isoformat()
            except ValueError:
                raise ValueError('付款日期无效，请重新选择') from None
            if self.time:
                try:
                    clock = time.fromisoformat(self.time)
                    if clock.tzinfo is not None:
                        raise ValueError()
                    self.time = clock.isoformat()
                except ValueError:
                    raise ValueError('时分秒格式不正确，请重新选择时间或清空选填时间') from None
        return self


class PaymentPlanItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: Literal["deposit", "mid", "final", "full"]
    amount: PlanAmount
    # 历史计划没有时间，读取时兼容；新提交的计划在 requested_plan 中检查显式选择。
    timing: PaymentPeriod | Literal['pending'] = 'pending'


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
        "items": [{"stage": item.stage, "amount": format(item.amount, ".2f"),
                   "timing": item.timing.model_dump(exclude_none=True) if isinstance(item.timing, PaymentPeriod)
                   else item.timing} for item in value.items],
    }
