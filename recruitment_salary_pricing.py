"""招聘薪资组合：逐收费明细计价，兼容旧的项目级薪资设置。"""
from decimal import Decimal


def terms(payload, row):
    source = row if row.get('salary_group') else payload
    return {key: source.get(key) for key in ('salary_period', 'salary_basis', 'salary_multiplier')}


def unit_price(payload, row):
    values = terms(payload, row)
    basis, multiplier = values['salary_basis'], values['salary_multiplier']
    if basis is None or multiplier is None:
        return None
    return Decimal(str(basis)) * Decimal(str(multiplier))
