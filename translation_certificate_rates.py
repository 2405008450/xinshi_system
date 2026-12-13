"""凯琛证件翻译价。三个方向共用一组含税价，独立于普通语种单价。"""
from decimal import Decimal

from fastapi import HTTPException
import pricing_scope_metadata as metadata

CLIENT = '凯琛留学教育'
KIND = 'translation_certificate_rates'
DIRECTIONS = ['中文（简体）→' + name for name in ('英语（美国）', '日语', '韩语')]
RULES = (
    ('毕业证/学位证', '', 'documents', 11),
    ('户口簿', '', 'pages', 15),
    ('身份证', '', 'documents', 18),
    ('营业执照', '', 'documents', 25),
    ('结婚证/离婚证', '', 'documents', 30),
    ('出生证', '', 'documents', 20),
    ('获奖证书', '', 'documents', 20),
    ('成绩单', '', 'pages', 65),
    ('银行流水', '柜台打印版', 'pages', 35),
    ('银行流水', '下载版', 'pages', 25),
    ('发票', '', 'pages', 35),
    ('其余各类证明文件', '≤200字', 'pages', 25),
    ('其余各类证明文件', '超过200字', 'characters_no_spaces', 125),
)


def catalog(db, client):
    if (client.client_short_name or '').strip() != CLIENT:
        return None
    amounts = metadata.read_many(db, KIND, [client.id])[client.id]
    items = []
    for category, variant, metric, default in RULES:
        key = category + variant
        items.append(dict(key=key, category=category, variant=variant, metric='company_' + metric,
                          unit_size=1000 if metric == 'characters_no_spaces' else 1,
                          amount=amounts.get(key, str(default))))
    return dict(directions=DIRECTIONS, items=items)


def update(db, client_id, current, amounts):
    if not current or set(amounts) != {row['key'] for row in current['items']}:
        raise HTTPException(422, '证件单价项目不匹配，请刷新后重试')
    changes = [row for row in current['items'] if Decimal(row['amount']) != amounts[row['key']]]
    if changes:
        metadata.write(db, KIND, client_id, {key: str(value) for key, value in amounts.items()})
    return changes


def scoped(price):
    return (price.get('project_subtype') == '翻译' and price.get('language_pair') in DIRECTIONS
            and price.get('currency') == 'CNY' and price.get('metric') in
            {'company_documents', 'company_pages', 'company_characters_no_spaces'})


def attach_categories(db, project, root):
    from translation_order_inheritance import TranslationOrderInheritance, ready
    files = project.project_file
    if files and files[0].file_type == '证件类':
        root['certificate_category'] = files[0].file_type_secondary
    if not root['children'] or not ready(db):
        return
    records = db.query(TranslationOrderInheritance).filter(
        TranslationOrderInheritance.sub_order_id.in_([child.id for child in project.sub_orders]))
    categories = {str(row.sub_order_id): ((row.overrides or {}).get('certificate') or {}).get('category')
                  for row in records}
    stack = list(root['children'])
    while stack:
        child = stack.pop()
        child['certificate_category'] = categories.get(child['id'])
        stack.extend(child['children'])
