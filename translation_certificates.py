"""凯琛证件分类。只在统计进程内检查文字，不保存证件号码或原文。"""
from pathlib import PureWindowsPath
from typing import Literal
from pydantic import BaseModel, field_validator, model_serializer

BankVariant = Literal['柜台打印版', '下载版']


class Certificate(BaseModel):
    category: Literal['身份证', '成绩单', '毕业证/学位证', '获奖证书', '户口簿', '营业执照',
                      '结婚证/离婚证', '出生证', '银行流水', '发票', '其余各类证明文件']
    review: bool = False
    variant: BankVariant | None = None

    @field_validator('variant')
    @classmethod
    def bank_only(cls, value, info):
        return value if info.data.get('category') == '银行流水' else None

    @model_serializer(mode='wrap')
    def serialize(self, handler):
        data = handler(self)
        if self.variant is None:
            data.pop('variant', None)
        return data


def compact(text):
    return ''.join((text or '').split())


def classify(name, texts, pages, *, uncertain=False):
    filename = compact(PureWindowsPath(name).stem)
    parts = [compact(text) for text in texts]
    body = ''.join(parts)
    either = lambda key: key in filename or key in body
    strong = [
        ('身份证', '身份证' in filename or '居民身份证' in body or '公民身份号码' in body),
        ('成绩单', either('成绩单')),
        ('毕业证/学位证', either('毕业证') or either('学位证')),
        ('获奖证书', either('荣誉证书')),
        ('户口簿', '户口' in filename or any(k in body for k in ('户主姓名','常驻人口登记卡','常住人口登记卡'))),
        ('营业执照', either('营业执照')),
        ('结婚证/离婚证', either('婚证')),
        ('出生证', either('出生证') or either('出生医学证明')),
        ('银行流水', either('流水')),
        ('发票', either('发票')),
    ]
    matches = [key for key, hit in strong if hit]
    review = uncertain or len(matches) != 1
    if matches:
        category = matches[0]
    elif '成绩' in filename:
        category = '成绩单'
    elif either('奖') or '赛' in filename or '优秀' in filename:
        category = '获奖证书'
    else:
        category = '其余各类证明文件'
    if category == '获奖证书' and '奖' in body:
        review = True
    count = 1
    if category == '身份证':
        number_pages = sum('公民身份号码' in part for part in parts)
        count = max(1, number_pages)
        if pages == 2:
            review |= len(parts) != 2 or not (number_pages == 2 or any(
                '居民身份证' in parts[i] and '公民身份号码' in parts[1-i] for i in range(2)))
        elif not pages or pages > 2 or number_pages > pages:
            review = True
    elif category == '户口簿':
        review |= not pages or pages > 4
    elif category != '其余各类证明文件':
        count = pages or 1
        if pages == 1 and category in ('毕业证/学位证','结婚证/离婚证'):
            if any(all(key in source for key in category.split('/')) for source in (filename, body)):
                count = 2
        review |= not pages or count > 1
    return dict(category=category, review=bool(review), documents=count)


def word_pages(path):
    """Word 仅采用明确的分页信息，遇到缺失的分页标记由调用方提示核实。"""
    from zipfile import ZipFile
    from lxml import etree
    with ZipFile(path) as z:
        root = etree.fromstring(z.read('word/document.xml'), etree.XMLParser(resolve_entities=False, no_network=True))
    pages = ['']
    for node in root.iter('{*}t', '{*}br', '{*}lastRenderedPageBreak'):
        if node.tag.endswith('}t'):
            pages[-1] += node.text or ''
        elif node.tag.endswith('}lastRenderedPageBreak') or 'page' in node.attrib.values():
            if pages[-1]:
                pages.append('')
    return pages
