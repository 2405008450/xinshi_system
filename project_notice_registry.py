"""须知共用行为，各业务独立选择栏目与附件表。"""
PROJECT_NOTICE_MODULES = {'translation','interpretation','recruitment'}
SUPPORTED_NOTICE_MODULES = PROJECT_NOTICE_MODULES | {'development', 'technical', 'sales', 'bids', 'customer', 'finance'}


def notice_models(module):
    if module == 'finance':
        from finance_notice_models import FinanceNoticeSection, FinanceNoticeAttachment
        return FinanceNoticeSection, FinanceNoticeAttachment
    if module == 'customer':
        from customer_notice_models import CustomerNoticeSection, CustomerNoticeAttachment
        return CustomerNoticeSection, CustomerNoticeAttachment
    if module == 'bids':
        from sales_notice_models import BidMaterialSection, BidMaterialAttachment
        return BidMaterialSection, BidMaterialAttachment
    if module == 'sales':
        from sales_notice_models import SalesNoticeSection, SalesNoticeAttachment
        return SalesNoticeSection, SalesNoticeAttachment
    if module == 'technical':
        from technical_notice_models import TechnicalNoticeSection, TechnicalNoticeAttachment
        return TechnicalNoticeSection, TechnicalNoticeAttachment
    if module == 'development':
        from development_notice_models import DevelopmentNoticeSection, DevelopmentNoticeAttachment
        return DevelopmentNoticeSection, DevelopmentNoticeAttachment
    if module in PROJECT_NOTICE_MODULES:
        from project_notice_models import ProjectNoticeSection, ProjectNoticeAttachment
        return ProjectNoticeSection, ProjectNoticeAttachment
    from fastapi import HTTPException
    raise HTTPException(404,'须知板块不存在')
