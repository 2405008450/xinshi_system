"""标注、招聘报价单：沿用财务审计存储，报价快照独立于项目计费。"""
from copy import deepcopy
from decimal import Decimal
from uuid import UUID
from fastapi import Depends, HTTPException
from pydantic import Field
from database import get_db
import project_customer_finance as source
from interpretation_finance_schemas import StrictInput
from translation_document_requirements import QuotationDraft, QuotationLine


class BusinessQuotationLine(QuotationLine):
    currency: str = Field(default='CNY',pattern=r'^[A-Z]{3}$')
    unit_price: Decimal | None = Field(default=None,ge=0,max_digits=30,decimal_places=8)


class BusinessQuotation(QuotationDraft):
    title: str = Field(min_length=1,max_length=255)
    items: list[BusinessQuotationLine] = Field(min_length=1,max_length=100)


class Write(StrictInput):
    revision: int = Field(ge=0)
    document: BusinessQuotation


def context(db,module,project,saved):
    import business_finance as finance
    document=saved.payload.get('quotation')
    if document is None:
        current=finance.context(db,module,project,stored=saved)
        payload=current['payload'];basis=payload['settlement'].get('tax_basis','legacy')
        name=(getattr(project,'position_title',None) if module=='recruitment' else None) or project.project_name
        title={'annotation':'标注服务报价单','recruitment':'招聘服务报价单','development':'开发/AI服务报价单'}[module]
        notes=[{'incl_tax':'计费口径：含税','excl_tax':'计费口径：不含税','legacy':'计费口径待确认'}[basis],payload['settlement'].get('customer_explanation','')]
        items=[]
        for index,rate in enumerate(current['price_lines']):
            prices=rate.get('tax_prices') or {}
            unit=rate.get('amount') if basis=='legacy' else prices.get('unit_price_'+basis)
            terms=rate.get('direction') or ''
            if module=='annotation':
                from annotation_schemas import ANNOTATION_PROJECT_TYPE_LABELS
                kind=rate.get('project_type');label=ANNOTATION_PROJECT_TYPE_LABELS.get(kind,kind or '')
                terms='／'.join(value for value in [label,terms if terms not in (kind,label) else ''] if value)
            if module=='recruitment' and payload.get('salary_pricing'):
                from recruitment_salary_pricing import terms as salary_terms
                salary=salary_terms(payload,payload['rates'][index])
                amount=salary['salary_basis'];multiple=salary['salary_multiplier']
                terms=('年薪' if salary['salary_period']=='annual' else '月薪')+' '+('待填写' if amount is None else format(Decimal(str(amount)),'f'))+' '+rate['currency']+' × '+('待填写' if multiple is None else format(Decimal(str(multiple)),'f'))+'倍'
            total=prices.get('total_'+basis) if basis!='legacy' else None
            items.append(dict(description=name or '',language_pair=terms,quantity=1 if total is not None else rate.get('quantity'),unit='项' if total is not None else rate.get('unit') or ('人' if module=='recruitment' else '条'),unit_price=total if total is not None else unit,currency=rate['currency']))
        for rate in finance.fee_rates(finance.normalized(module,project,payload)):
            prices=rate.get('tax_prices') or {}
            total=prices.get('total_'+basis) if basis!='legacy' else None
            unit={'pages':'页','documents':'份','words':'字'}.get(rate.get('unit'),rate.get('unit') or '项')
            items.append(dict(description=rate.get('direction') or '附加服务费',quantity=1 if total is not None else rate.get('quantity'),unit='项' if total is not None else unit,unit_price=total if total is not None else rate.get('amount') if basis=='legacy' else prices.get('unit_price_'+basis),currency=rate['currency']))
        if current.get('price_aggregate') or any(any(value is not None for key,value in row.items() if key!='currency') for row in payload.get('settlement_adjustments',[])):
            notes.extend(item.get('language_pair','') for item in items if item.get('language_pair'))
            items=[dict(description=(name or '')+'（子订单汇总／含结算调整）',quantity=1,unit='项',unit_price=amount,currency=currency) for currency,amount in current['billing_totals'].items()]
        document=dict(title=title,client_name=current['sub_client_full_name'] or current['client_full_name'] or current['client_name'],items=items[:100] or [dict(description=name or '',unit='人' if module=='recruitment' else '项' if module=='development' else '条')],notes='\n'.join(filter(None,notes)))
    return dict(order_no=project.order_no,revision=saved.revision,document=BusinessQuotation.model_validate(document).model_dump(mode='json'))


def read(module:source.LedgerModule,uid:UUID,db=Depends(get_db),user=Depends(source.access)):
    import business_finance as finance
    project=source.owner(db,module,uid)
    return context(db,module,project,finance.record(db,module,uid))


def write(module:source.LedgerModule,uid:UUID,data:Write,db=Depends(get_db),user=Depends(source.access)):
    from permission_service import user_has_permission
    if not user_has_permission(db,user.id,'projects:write'):raise HTTPException(403,'没有报价单编辑权限')
    import business_finance as finance
    project=source.owner(db,module,uid,True);saved=finance.record(db,module,uid)
    if saved.revision!=data.revision:raise HTTPException(409,'项目财务或报价单已修改，请重新打开报价单')
    payload=deepcopy(saved.payload);payload['quotation']=data.document.model_dump(mode='json')
    finance.append(db,module,project,payload,user);db.commit()
    return context(db,module,project,finance.record(db,module,uid))


def install(router):
    router.add_api_route('/{module}/quotation/project/{uid}',read,methods=['GET'])
    router.add_api_route('/{module}/quotation/project/{uid}',write,methods=['PUT'])
