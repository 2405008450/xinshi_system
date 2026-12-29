"""对账单与开票工作流共用的项目来源适配；请求之间不共享模块状态。"""
from contextvars import ContextVar
from copy import deepcopy
from types import SimpleNamespace
from typing import Literal
from fastapi import Query
from uuid import UUID

MODULE=ContextVar('finance_source_module',default='interpretation')


async def select_module(module:Literal['interpretation','annotation','recruitment','development']=Query('interpretation')):
    token=MODULE.set(module)
    try:yield module
    finally:MODULE.reset(token)


def owner(db,target):
    if MODULE.get()=='interpretation':
        import interpretation_customer_finance as finance
        return finance.owner(db,'project',target)
    import project_customer_finance as source
    return source.owner(db,MODULE.get(),target)


def record(db,target):
    if MODULE.get()=='interpretation':
        import interpretation_customer_finance as finance
        return finance.record(db,'project',target)
    import business_finance as business
    return business.record(db,MODULE.get(),target)


def context(db,entity,row=None):
    if MODULE.get()=='interpretation':
        import interpretation_customer_finance as finance
        return finance.finance_context('project',entity,True,row or record(db,entity.id))
    import business_finance as business
    return business.context(db,MODULE.get(),entity,stored=row)


def model():
    if MODULE.get()=='interpretation':
        from interpretation_models import InterpretationProject
        return InterpretationProject
    from project_customer_finance import MODELS
    return MODELS[MODULE.get()]


def billing_month(project,payload):
    if MODULE.get()=='interpretation':
        from interpretation_statements import billing_month
        return billing_month(project,payload)
    from business_finance import month
    return month(project,payload)


def lines(project,payload,basis):
    if MODULE.get()=='interpretation':
        from interpretation_statements import project_rows
        return project_rows(project,payload,basis)
    import business_finance as business
    from sqlalchemy.orm import object_session
    from decimal import Decimal
    db=object_session(project)
    context=business.context(db,MODULE.get(),project,payload)
    def collect(entity,value,root):
        rows=[]
        fixed=value['payload'].get('settlement',{}).get('pricing_mode')=='fixed'
        if fixed:
            for code,total in value['adjusted_totals' if basis=='legacy' else 'totals_'+basis].items():
                rows.append(dict(root_id=root,task_id=str(entity.id),source_project_id=str(entity.id),line_id=f'{entity.id}:fixed:{code}',order_no=entity.order_no,project_name=(getattr(entity,'position_title',None) or entity.project_name),received_date=None,language_pair='固定收费',quantity=None,basis='固定收费',unit_price=None,unit_label={'legacy':'税口径未确认','incl_tax':'含税','excl_tax':'不含税'}[basis],currency=code,subtotal=total,remarks=value['payload']['settlement'].get('customer_explanation','')))
        elif value.get('price_aggregate'):
            for child in value['children']:
                if child.get('billing_root_id')!=value.get('billing_root_id'):continue
                target=db.get(model(),UUID(child['id']))
                rows.extend(collect(target,child,root))
            totals=value['adjusted_totals' if basis=='legacy' else 'totals_'+basis]
            for code,total in totals.items():
                rows.insert(0,dict(root_id=root,task_id=str(entity.id),source_project_id=str(entity.id),line_id=f'{entity.id}:summary:{code}',order_no=entity.order_no,project_name=entity.project_name,received_date=None,language_pair='子订单汇总',quantity=None,basis='子订单汇总',unit_price=None,unit_label={'legacy':'税口径未确认','incl_tax':'含税','excl_tax':'不含税'}[basis],currency=code,subtotal=total,remarks='',counted_in_total=False,ordinary_parent_reference=True))
        else:
            normalized=business.normalized(MODULE.get(),entity,value['payload'])
            for index,item in enumerate(normalized['rates']):
                label=item['direction'];pricing_basis=item['unit']
                if MODULE.get()=='recruitment' and value['payload'].get('salary_pricing'):
                    period='年薪' if item.get('salary_period',value['payload'].get('salary_period'))=='annual' else '月薪'
                    multiple=item.get('salary_multiplier',value['payload'].get('salary_multiplier'))
                    multiplier=format(Decimal(str(multiple)),'f').rstrip('0').rstrip('.') if multiple is not None and Decimal(str(multiple))%1 else str(int(Decimal(str(multiple)))) if multiple is not None else '待填写'
                    pricing_basis=f'{period} × {multiplier}倍'
                    label+=f" · 薪资类型{index+1 if len(normalized['rates'])>1 else ''}（{period}）"
                prices=item.get('tax_prices') or {}
                unit=item.get('amount') if basis=='legacy' else prices.get('unit_price_'+basis)
                amount=business.rate_amount(item,basis)
                rows.append(dict(root_id=root,task_id=str(entity.id),source_project_id=str(entity.id),line_id=f'{entity.id}:{index}',order_no=entity.order_no,customer_order_no=getattr(entity,'customer_order_no','') or '',project_name=(getattr(entity,'position_title',None) or entity.project_name) if MODULE.get()=='recruitment' else entity.project_name,received_date=None,language_pair=label,quantity=item.get('quantity'),basis=pricing_basis,unit_price=unit,unit_label={'legacy':'税口径未确认','incl_tax':'含税','excl_tax':'不含税'}[basis],currency=item['currency'],subtotal=format(amount,'.2f') if amount is not None else None,remarks=value['payload']['settlement'].get('customer_explanation','')))
        from additional_service_fees import fee_rates
        for index,item in enumerate([] if fixed else fee_rates(value['payload'])):
            amount=business.rate_amount(item,basis)
            unit=item['amount'] if basis=='legacy' else (item.get('tax_prices') or {}).get('unit_price_'+basis)
            rows.append(dict(root_id=root,task_id=str(entity.id),source_project_id=str(entity.id),line_id=f'{entity.id}:service:{index}',order_no=entity.order_no,project_name=entity.project_name,received_date=None,language_pair=item['direction'],quantity=item.get('quantity'),basis='页' if item['unit']=='pages' else '份',unit_price=unit,unit_label={'legacy':'税口径未确认','incl_tax':'含税','excl_tax':'不含税'}[basis],currency=item['currency'],subtotal=format(amount,'.2f') if amount is not None else None,remarks=value['payload']['settlement'].get('customer_explanation','')))
        for row in rows:
            if row.get('source_project_id',str(entity.id))==str(entity.id):
                row.update(first_billing_period=value.get('first_billing_period'),second_billing_period=value.get('second_billing_period'),project_status=entity.project_status,settlement_mode=value['settlement_mode'],customer_explanation=value['payload']['settlement'].get('customer_explanation',''),parent_project_id=str(getattr(entity,'parent_project_id',None) or '') or None)
        final=value['adjusted_totals' if basis=='legacy' else 'totals_'+basis]
        for code,total in final.items():
            matching=[row for row in rows if row['currency']==code and row.get('counted_in_total',True)]
            if not matching:
                rows.append(dict(root_id=root,task_id=str(entity.id),source_project_id=str(entity.id),line_id=f'{entity.id}:adjustment:{code}',order_no=entity.order_no,project_name=entity.project_name,received_date=None,language_pair='结算调整',quantity=None,basis='结算调整',unit_price=None,unit_label={'legacy':'税口径未确认','incl_tax':'含税','excl_tax':'不含税'}[basis],currency=code,subtotal=total,remarks=value['payload']['settlement'].get('customer_explanation',''),project_status=entity.project_status,settlement_mode=value['settlement_mode']))
            else:
                incomplete=any(row['subtotal'] is None for row in matching)
                if incomplete:
                    for row in matching:row['counted_in_total']=False
                difference=Decimal(total) if incomplete else Decimal(total)-sum((Decimal(str(row['subtotal'])) for row in matching),Decimal(0))
                if difference or incomplete:rows.append({**matching[0],'source_project_id':str(entity.id),'task_id':str(entity.id),'counted_in_total':True,'line_id':f'{entity.id}:adjustment:{code}','project_name':entity.project_name,'order_no':entity.order_no,'basis':'结算调整','quantity':None,'unit_price':None,'subtotal':format(difference,'.2f')})
        return rows
    result = collect(project,context,str(project.id))
    if MODULE.get() == 'development':
        from annotation_progress_time import business_datetime
        for line in result:
            line['received_date'] = business_datetime(project.customer_consultation_time).date().isoformat()
    return result


def template(db,target,month):
    if MODULE.get()=='interpretation':
        from interpretation_statements import build
        return build(db,target,month,'settlement')
    import customer_statements as statements
    from annotation_progress_time import business_now
    project=owner(db,target);client=project.sub_client or project.client
    row=record(db,target)
    subject_key=(row.payload.get('settlement') or {}).get('statement_subject_key') if row else None
    setting_row,company=statements.statement_company_settings(db,subject_key)
    private=statements.private_statement_settings_available()
    settings=statements.settings_value(setting_row,company,db=db) if private else {}
    from statement_subjects import subject_key as resolve_subject
    return dict(module=MODULE.get(),subject_key=subject_key or resolve_subject(company),company=company,title={'annotation':'标注','recruitment':'招聘', 'development': '开发/AI'}[MODULE.get()]+'对账单',client_name=client.client_name if client else '',client_short_name=client.client_short_name if client else '',month=month,
                issue_date=business_now().date().isoformat(),tax_included=False,scope='settlement',rows=[],totals={},pending=[],private_settings_available=private,settings={key:settings[key] for key in statements.PAYMENT_ACCOUNT_FIELDS} if private else {},logo_image=settings.get('logo_image') if private else None,stamp_image=(settings['stamp_image'] or settings['default_stamp']) if private else None)
