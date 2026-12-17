"""整理、排版单价；默认取当前订单数量，允许独立调整计费数量。"""
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

KINDS={'sorting':'整理单价','layout':'排版单价'}

class ServiceFeeTaxPrices(BaseModel):
    model_config=ConfigDict(extra='forbid')
    unit_price_excl_tax:Decimal|None=Field(default=None,ge=0,max_digits=16,decimal_places=6)
    unit_price_incl_tax:Decimal|None=Field(default=None,ge=0,max_digits=16,decimal_places=6)

class ServiceFee(BaseModel):
    model_config=ConfigDict(extra='forbid')
    amount:Decimal|None=Field(default=None,ge=0,max_digits=16,decimal_places=6)
    unit:Literal['documents','pages']='pages'
    currency:str=Field(default='CNY',pattern=r'^[A-Z]{3}$')
    tax_basis:Literal['legacy','excl_tax','incl_tax']='excl_tax'
    tax_prices:ServiceFeeTaxPrices|None=None
    quantity_mode:Literal['auto','manual']='auto'
    quantity_override:Decimal|None=Field(default=None,ge=0,max_digits=16,decimal_places=4)

class ServiceFees(BaseModel):
    model_config=ConfigDict(extra='forbid')
    sorting:ServiceFee|None=None
    layout:ServiceFee|None=None

class ServiceWorkload(BaseModel):
    model_config=ConfigDict(extra='forbid')
    pages:Decimal|None=Field(default=None,ge=0,max_digits=16,decimal_places=4)
    documents:Decimal|None=Field(default=None,ge=0,max_digits=16,decimal_places=4)

def quantity(unit,*,matrix=None,counts=None,rates=None):
    for dimension in ('customer','company'):
        values=(matrix or {}).get(dimension) or {}
        value=values.get(unit)
        if value is None and unit=='documents':value=values.get('documentCount')
        if value is not None and value!='':return Decimal(str(value)),dimension
    value=(counts or {}).get(unit)
    if value is not None and value!='':return Decimal(str(value)),'order'
    aliases={'pages':{'页','pages'},'documents':{'份','documents'}}
    relevant=[row for row in rates or [] if row.get('unit') in aliases[unit]]
    if relevant and all(row.get('quantity') is not None for row in relevant):
        return sum((Decimal(str(row['quantity'])) for row in relevant),Decimal(0)),'rates'
    return None,None

def lines(fees,*,matrix=None,counts=None,rates=None):
    fees=fees.model_dump(mode='json') if isinstance(fees,ServiceFees) else fees or {}
    result=[]
    for kind,label in KINDS.items():
        fee=fees.get(kind)
        if not fee or fee.get('amount') is None:continue
        if fee.get('quantity_mode','auto')=='manual':
            override=fee.get('quantity_override')
            value,source=(Decimal(str(override)) if override is not None else None),'manual'
        else:
            value,source=quantity(fee.get('unit','pages'),matrix=matrix,counts=counts,rates=rates)
        prices=dict(fee.get('tax_prices') or {})
        if fee.get('tax_basis','excl_tax')!='legacy':prices['unit_price_'+fee.get('tax_basis','excl_tax')]=fee['amount']
        total=(Decimal(str(fee['amount']))*value).quantize(Decimal('.01'),rounding=ROUND_HALF_UP) if value is not None else None
        result.append({**fee,'tax_prices':prices,'kind':kind,'label':label,'quantity':str(value) if value is not None else None,'quantity_source':source,'total':format(total,'.2f') if total is not None else None})
    return result

def payload_lines(payload):
    return lines(payload.get('additional_fees'),matrix=payload.get('word_count_matrix'),counts=payload.get('workload_counts'),rates=payload.get('rates'))

def fee_rates(payload):
    return [dict(direction=line['label'],currency=line.get('currency','CNY'),unit=line.get('unit','pages'),quantity=line['quantity'],amount=line['amount'],
                 tax_prices=line.get('tax_prices') or None) for line in payload_lines(payload)]

def apply_translation(node):
    """在本订单计算完成后追加；子单先算，母单自然汇总，不同步至翻译参考价。"""
    values=lines(node.get('additional_fees'),matrix=node.get('word_count_matrix'))
    node['additional_fee_lines']=values
    node['additional_fee_pending']=any(line['total'] is None for line in values)
    incomplete_discounts=set()
    for line in values:
        currency=line.get('currency','CNY')
        for basis in ('excl_tax','incl_tax'):
            unit=(line.get('tax_prices') or {}).get('unit_price_'+basis)
            if unit is None and line.get('tax_basis')=='legacy' and basis=='excl_tax':unit=line['amount']
            fields=['calculated_totals_'+basis,'totals_'+basis,'adjusted_totals_'+basis]
            if basis=='excl_tax':fields+=['totals','adjusted_totals']
            if line['quantity'] is None or unit is None:
                for field in fields:node[field]={code:amount for code,amount in node.get(field,{}).items() if code!=currency}
                if (node.get('total_adjustment') or {}).get('currency')==currency:
                    incomplete_discounts.add(basis)
                    node.get('discounted_totals',{}).pop(basis,None)
                if line['quantity'] is None:node['incomplete']=True
                continue
            amount=(Decimal(str(unit))*Decimal(line['quantity'])).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
            adjustment=node.get('total_adjustment') or {}
            manual=adjustment.get(basis)
            if manual is None and not node.get('price_aggregate') and node.get('pricing_mode')!='fixed':manual=node.get('adjusted_total_incl_tax' if basis=='incl_tax' else 'adjusted_total')
            discount=adjustment.get('incl_discount' if basis=='incl_tax' else 'excl_discount')
            if discount is not None and adjustment.get('currency')==currency and basis not in incomplete_discounts:
                preview=node.setdefault('discounted_totals',{})
                fee_after_discount=(amount*Decimal(str(discount))/100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
                preview[basis]=format(Decimal(str(preview.get(basis,0)))+fee_after_discount,'.2f')
            for field in fields:
                if field!='calculated_totals_'+basis and manual is not None and (adjustment.get('currency') or node.get('currency'))==currency:continue
                addition=amount
                if field!='calculated_totals_'+basis and discount is not None:addition=(addition*Decimal(str(discount))/100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
                values=dict(node.get(field) or {})
                values[currency]=format(Decimal(str(values.get(currency,0)))+addition,'.2f')
                node[field]=values


def save_translation(db,project,order_id,fees,actor_id):
    from fastapi import HTTPException
    from translation_document_requirements import TranslationProjectDocuments,ready
    from annotation_progress_time import business_now
    if not ready(db):raise HTTPException(503,'项目单据存储尚未初始化')
    row=db.get(TranslationProjectDocuments,project.id)
    if row is None:
        row=TranslationProjectDocuments(project_id=project.id,quotation_revision=0);db.add(row)
    stored=dict(row.quotation_data or {});orders=dict(stored.get('_additional_service_fees') or {})
    orders[str(order_id)]=fees.model_dump(mode='json')
    row.quotation_data={**stored,'_additional_service_fees':orders}
    row.updated_by=actor_id;row.updated_at=business_now()
    project.additional_service_fees=orders
