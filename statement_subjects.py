"""对账单公司主体的简称、全称及稳定键映射。"""
from invoice_parties import SUBJECTS
import re


def normalized(value):
    return re.sub(r'\s+', '', str(value or '')).casefold()


def subject_key(company, fallback=None):
    name = normalized(company)
    for key, (city, full_name) in SUBJECTS.items():
        aliases = {key, city, full_name, f'{city}公司', f'{city}分公司'}
        if key == 'guangzhou':
            aliases.update({'广州总公司','广州信实翻译公司','广州信实翻译服务公司','信实翻译公司','信实翻译服务有限公司','信实公司','信实总公司'})
        if name in {normalized(alias) for alias in aliases}:
            return key
    # 自定义抬头不能仅因带有旧主体键就被误认为某家分公司。
    return subject_key(fallback) if not name and fallback else None


def company_name(company, fallback=None):
    key = subject_key(company, fallback)
    return SUBJECTS[key][1] if key else company
