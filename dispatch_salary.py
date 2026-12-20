"""全职外派的客户报价和人选薪资共用算法，独立保存。"""
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict
from fastapi import HTTPException

def money(value):
    return value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)

class Hours(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    rate: Decimal = Field(ge=0, max_digits=16, decimal_places=6)
    quantity: Decimal = Field(ge=0, le=744, decimal_places=4)
    adjusted: Decimal | None = Field(None, ge=0, max_digits=16, decimal_places=2)

class Overtime(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    mode: Literal['rates','multiplier','total']
    lines: list[Hours] = Field(default_factory=list, max_length=100)
    base: Decimal | None = Field(None, ge=0, max_digits=16, decimal_places=6)
    unit: Literal['小时','天','半天','周','月','次'] = '小时'
    multiplier: Decimal | None = Field(None, gt=0, le=100, decimal_places=4)
    quantity: Decimal | None = Field(None, ge=0, le=744, decimal_places=4)
    total: Decimal | None = Field(None, ge=0, max_digits=16, decimal_places=2)

    def amount(self):
        if self.mode=='rates' and self.lines:
            return sum(x.adjusted if x.adjusted is not None else money(x.rate*x.quantity) for x in self.lines)
        if self.mode=='multiplier' and None not in (self.base,self.multiplier,self.quantity):
            return money(self.base*self.multiplier*self.quantity)
        if self.mode=='total' and self.total is not None:
            return self.total
        raise HTTPException(422,'请完整填写加班费')

class DispatchSalary(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    mode: Literal['monthly','weekly','daily']
    rate: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    quantity: Decimal | None = Field(None, ge=0, decimal_places=4)
    overtime: Overtime | None = None

    def amount(self):
        count = 1 if self.mode=='monthly' else self.quantity
        if count is None or count > (31 if self.mode=='daily' else 6):
            raise HTTPException(422,'请核对工作天数或工作周数')
        total = money(self.rate*count) + (self.overtime.amount() if self.overtime else 0)
        if total >= 10**14:
            raise HTTPException(422,'月薪金额超出范围')
        return money(total)
