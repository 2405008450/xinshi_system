"""口译收费在项目表单与财务表单之间共用的字段。"""
from invoice_status import InvoiceStatus
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from additional_service_fees import ServiceFees,ServiceWorkload
from tax_prices import TaxPrices
from translation_document_requirements import PaymentMethod, QuotationDraft, QuotationLine, DocumentNotes


class InterpretationSettlement(BaseModel):
    model_config = ConfigDict(extra='forbid')

    billing_month: str | None = Field(default=None, pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
    period_number: int | None = Field(default=None, ge=1, le=999)
    tax_basis: Literal['excl_tax', 'incl_tax', 'legacy'] = 'legacy'
    pricing_mode: Literal['time', 'fixed'] = 'time'
    payment_method: PaymentMethod = 'individual'
    payment_status: Literal['unrecorded', 'deposit', 'partial', 'full'] = 'unrecorded'
    payments: list['InterpretationReceipt'] = Field(default_factory=list, max_length=100)
    quotation_required: bool = False
    invoice_required: bool = False
    statement_required: bool = True
    invoice_requirement_override: bool | None = None
    document_notes: DocumentNotes = Field(default_factory=DocumentNotes)
    statement_subject_key: Literal['guangzhou','shenzhen','shanghai'] | None = None
    customer_explanation: str = Field(default='', max_length=5000)
    payment_note: str = Field(default='', max_length=5000)


class InterpretationReceipt(BaseModel):
    model_config = ConfigDict(extra='forbid')

    amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    currency: str = Field(default='CNY', pattern=r'^[A-Z]{3}$')
    received_on: date | None = None
    note: str = Field(default='', max_length=2000)
    stage_type: Literal['deposit','mid','tail','full'] | None = None


class StrictInput(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class Rate(StrictInput):
    project_subtype: str | None = Field(default=None,max_length=100)
    group_adjustments: list['SettlementAmountAdjustment'] = Field(default_factory=list, max_length=20)
    combined_adjustments: list['SettlementAmountAdjustment'] = Field(default_factory=list, max_length=20)
    tax_prices: TaxPrices | None = None
    direction: str = Field(min_length=1, max_length=500)
    amount: Decimal = Field(ge=0, max_digits=18, decimal_places=6)
    currency: str = Field(default='CNY', pattern='^[A-Z]{3}$')
    unit: Literal['月', '周', '天', '半天', '小时'] = '天'
    quantity: Decimal = Field(default=1, ge=0, max_digits=10, decimal_places=4)
    hours: Decimal | None = Field(default=None, gt=0, le=744, max_digits=8, decimal_places=4)
    includes_lunch: bool = False

    @model_validator(mode='after')
    def defaults(self):
        self.direction = self.direction.strip()
        if not self.direction:
            raise ValueError('请填写口译方向')
        if self.unit in ('天', '半天'):
            self.hours = self.hours or Decimal(8 if self.unit == '天' else 3)
        else:
            self.hours = None
        if self.unit != '天':
            self.includes_lunch = False
        return self


class Money(StrictInput):
    amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    currency: str = Field(default='CNY', pattern='^[A-Z]{3}$')
    tax_prices: TaxPrices | None = None


class Overtime(Money):
    pricing_mode: Literal['total','multiplier','rates'] = 'total'
    multiplier: Decimal = Field(default=Decimal('1'), gt=0, le=100, max_digits=8, decimal_places=4)
    quantity: Decimal = Field(default=Decimal('1'), ge=0, max_digits=10, decimal_places=4)
    base_rate_index: int = Field(default=0, ge=0, le=99)
    # 手填基准价使用 tax_prices 的两种单价。旧记录没有 base_unit，仍引用常规单价。
    base_unit: Literal['月', '周', '天', '半天', '小时'] | None = None
    rates: list[Rate] = Field(default_factory=list, max_length=100)

    @model_validator(mode='after')
    def check_manual_base(self):
        if self.pricing_mode == 'multiplier' and self.base_unit:
            if not self.tax_prices or (self.tax_prices.unit_price_excl_tax is None and self.tax_prices.unit_price_incl_tax is None):
                raise ValueError('请填写加班费基准单价（不含税或含税）')
        return self


class SettlementAmountAdjustment(StrictInput):
    currency: str = Field(default='CNY', pattern=r'^[A-Z]{3}$')
    excl_discount: int | None = Field(default=None, ge=1, le=99)
    incl_discount: int | None = Field(default=None, ge=1, le=99)
    legacy_discount: int | None = Field(default=None, ge=1, le=99)
    excl_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    incl_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    legacy_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)


class FinanceWrite(StrictInput):
    additional_fees: ServiceFees | None = None
    workload_counts: ServiceWorkload | None = None
    billing_periods_state: dict | None = Field(default=None,alias='_billing_periods',exclude=True)
    revision: int = Field(ge=0)
    rates: list[Rate] = Field(default_factory=list, max_length=100)
    has_overtime: bool = False
    overtime: Overtime | None = None
    adjusted_totals: list[Money] = Field(default_factory=list, max_length=20)
    fixed_totals: list[Money] = Field(default_factory=list, max_length=20)
    settlement_adjustments: list[SettlementAmountAdjustment] = Field(default_factory=list, max_length=20)
    explanation: str = Field(default='', max_length=5000)
    settlement: InterpretationSettlement | None = None
    update_library: bool = False
    library_revision: int | None = Field(default=None, ge=0)
    sync_confirmed: bool = False
    payment_registration: dict | None = None

    @model_validator(mode='before')
    @classmethod
    def server_metadata(cls,value):
        # 允许内部参考价同步读取旧快照；客户端不能覆盖独立单据工作区和需求记录。
        if isinstance(value,dict):return {key:item for key,item in value.items() if key not in (
            '_oral_workspace','_oral_invoice_requests','_oral_settlement_settings','_settlement_mode_explicit',
            '_annotation_settlement_settings','_recruitment_settlement_settings','_development_settlement_settings','_all_settlement_settings',
            '_project_settlement_choices')}
        return value

    @model_validator(mode='after')
    def validate_totals(self):
        if self.payment_registration is not None:
            from business_finance_payment import Registration
            self.payment_registration = Registration.model_validate(self.payment_registration).input_payload()
        currencies=[row.currency for row in self.settlement_adjustments]
        if len(set(currencies))!=len(currencies):
            raise ValueError('每种货币只能填写一组结算折扣和调整后金额')
        if self.has_overtime and self.overtime is None:
            raise ValueError('有加班费时请填写总加班费')
        if not self.has_overtime:
            self.overtime = None
        for rows, label in ((self.adjusted_totals, '调整后总价'), (self.fixed_totals, '固定收费')):
            currencies = [row.currency for row in rows]
            if len(set(currencies)) != len(currencies):
                raise ValueError(f'每种货币只能填写一个{label}')
        if self.settlement and self.settlement.pricing_mode == 'fixed' and not self.fixed_totals:
            raise ValueError('请至少填写一项固定收费')
        return self


class InterpretationQuotationLine(QuotationLine):
    unit: Literal['月', '周', '天', '半天', '小时', '项'] = '天'
    currency: str = Field(default='CNY', pattern=r'^[A-Z]{3}$')
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=6)


class InterpretationQuotation(QuotationDraft):
    title: str = Field(default='口译服务报价单', min_length=1, max_length=255)
    items: list[InterpretationQuotationLine] = Field(min_length=1, max_length=100)


class InterpretationQuotationWrite(StrictInput):
    revision: int = Field(ge=0)
    document: InterpretationQuotation


class InterpretationInvoice(StrictInput):
    invoice_status: InvoiceStatus = 'unissued'
    proofs: str = Field(default='', max_length=20000)
    receipt_proofs: str = Field(default='', max_length=20000)
    subject_key: Literal['guangzhou','shenzhen','shanghai'] | None = None
    invoice_type: Literal['electronic_special','electronic_normal','paper_special','paper_normal'] = 'electronic_normal'
    buyer_index: int = Field(default=0, ge=0, le=29)


class InterpretationInvoiceWrite(InterpretationInvoice):
    revision: int = Field(ge=0)


class InterpretationSettlementModeWrite(StrictInput):
    revision: int = Field(ge=0)
    mode: Literal['individual', 'monthly', 'sub_client', 'special']


class InterpretationProjectFinanceDraft(FinanceWrite):
    quotation_draft: InterpretationQuotation | None = None
    library_client_id: UUID | None = None
