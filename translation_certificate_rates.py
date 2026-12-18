"""凯琛证件翻译与 NAATI 盖章。三个方向共用人民币含税价，独立于普通语种单价。"""
import re
from decimal import Decimal

from fastapi import HTTPException
import pricing_scope_metadata as metadata
from translation_quantity_basis import resolve

CLIENT = '凯琛留学教育'
KIND = 'translation_certificate_rates'
DIRECTIONS = ['中文（简体）→' + name for name in ('英语（美国）', '日语', '韩语')]
STAMP = 'NAATI盖章'
RULES = (
    ('翻译', '毕业证/学位证', '', 'documents', 11),
    ('翻译', '户口簿', '', 'pages', 15),
    ('翻译', '身份证', '', 'documents', 18),
    ('翻译', '营业执照', '', 'documents', 25),
    ('翻译', '结婚证/离婚证', '', 'documents', 30),
    ('翻译', '出生证', '', 'documents', 20),
    ('翻译', '获奖证书', '', 'documents', 20),
    ('翻译', '成绩单', '', 'pages', 65),
    ('翻译', '银行流水', '柜台打印版', 'pages', 35),
    ('翻译', '银行流水', '下载版', 'pages', 25),
    ('翻译', '发票', '', 'pages', 35),
    ('翻译', '其余各类证明文件', '≤200字', 'pages', 25),
    ('翻译', '其余各类证明文件', '超过200字', 'characters_no_spaces', 125),
    (STAMP, '', '', 'pages', 25),
)
SCOPES = {(subtype, 'company_' + metric) for subtype, _, _, metric, _ in RULES}


def catalog(db, client):
    if (client.client_short_name or '').strip() != CLIENT:
        return None
    amounts = metadata.read_many(db, KIND, [client.id])[client.id]
    items = []
    for subtype, category, variant, metric, default in RULES:
        # 保留已配置的证件价格键。盖章按项目子类型计价，不占用文件类型二级。
        key = category + variant if category else subtype
        items.append(dict(key=key, project_subtype=subtype, category=category, variant=variant,
                          currency='CNY', metric='company_' + metric,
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


def chinese_english(value):
    return bool(re.fullmatch(
        r'(?:中|中文|汉语|漢語|简中|繁中|简体中文|繁体中文|简体|繁体|普通话|Chinese|zh(?:-(?:CN|TW|HK|Hans|Hant))?)'
        r'(?:[(（][^()（）]*[)）])?(?:译为|翻译成|译|到|至|→|⇒|->|=>|[-—–－]+)'
        r'(?:英|英语|英文|美英|英英|(?:美国|英国|美式|英式|澳大利亚|加拿大|澳洲|新西兰)英[语文]|English|en(?:-[A-Za-z]{2})?)'
        r'(?:[(（][^()（）]*[)）])?', ''.join((value or '').split()), re.I))


def scoped(price):
    return (price.get('currency') == 'CNY'
            and (price.get('project_subtype'), price.get('metric')) in SCOPES
            and (price.get('language_pair') in DIRECTIONS or chinese_english(price.get('language_pair'))))


def _direction(pair):
    return DIRECTIONS[0] if chinese_english(pair) else pair


def _matching_rule(catalog, node, subtype):
    certificate = node.get('certificate') or {}
    category = node.get('certificate_category') or certificate.get('category')
    category = {'出生证明': '出生证', '户口本': '户口簿'}.get(category, category)
    matrix = node.get('word_count_matrix')
    metric = None
    if subtype == '翻译' and category == '其余各类证明文件':
        count = resolve(matrix, 'company_characters_no_spaces')[0]
        if count is None:
            return None
        metric = 'company_pages' if Decimal(str(count)) <= 200 else 'company_characters_no_spaces'
    for rule in catalog['items']:
        if rule['project_subtype'] != subtype or rule['currency'] != 'CNY':
            continue
        if rule['category'] and rule['category'] != category:
            continue
        if metric and metric != rule['metric']:
            continue
        # 我司已登记工作量时，类型可确定单价。缺少该单价所需的页数或份数时，
        # 后续仍按原口径取数并留空总价，不把份数当页数或改用客户统计。
        if not any(value is not None for value in ((matrix or {}).get('company') or {}).values()):
            return None
        if rule['category'] == '银行流水':
            variant = certificate.get('variant')
            if not variant:
                # 两个版本共用页数，未选版本时只提供空单价行。
                return dict(rule, key=None, amount=None)
            if rule['variant'] != variant:
                continue
        return rule
    return None


def automatic_prices(catalog, node):
    """只构造未定价订单的候选行，不写入数据库。按原方向计价，旧中译英别名只用于匹配。"""
    if not catalog or (node.get('client_short_name') or '').strip() != CLIENT:
        return []
    if node.get('certificate_applicable') is False or node.get('pricing_mode') == 'fixed' or node.get('fixed_pricing_from') or node.get('price_aggregate'):
        return []
    directions = [part.strip() for part in re.split(r'[；;,，、\n]+', node.get('language_pair') or '')]
    directions = [pair for pair in dict.fromkeys(directions) if _direction(pair) in catalog['directions']]
    rules = [_matching_rule(catalog, node, subtype) for subtype in dict.fromkeys(node.get('project_subtypes') or [])]
    return [dict(id=None, reference_id=None, reference_revision=None, certificate_auto=True,
                 certificate_rule_key=rule['key'], project_subtype=rule['project_subtype'],
                 language_pair=pair, currency=rule['currency'], metric=rule['metric'],
                 unit_size=str(rule['unit_size']), amount=rule['amount'],
                 tax_prices={'unit_price_incl_tax':rule['amount']})
            for pair in directions for rule in rules if rule]


def automatic_reference(catalog, node, price):
    """仅补齐唯一匹配的空价，不覆盖已指定的币种、数量口径、税价或调整金额。"""
    if (price.get('amount') is not None or price.get('reference_id') or price.get('manual_reference')
            or any(value is not None for value in (price.get('tax_prices') or {}).values())):
        return None
    mode = price.get('metric') or 'customer_auto'
    size = Decimal(str(price.get('unit_size') if price.get('unit_size') is not None else 1))
    matches = []
    for auto in automatic_prices(catalog, node):
        if (price.get('currency', 'CNY') != auto['currency']
                or _direction(price.get('language_pair')) != _direction(auto['language_pair'])
                or price.get('project_subtype') and price['project_subtype'] != auto['project_subtype']
                or mode not in ('customer_auto', auto['metric'])):
            continue
        if size != Decimal(auto['unit_size']) and not (mode == 'customer_auto' and size == 1):
            continue
        matches.append(auto)
    return matches[0] if len(matches) == 1 else None


def legacy_project_category(name):
    # 旧母订单曾将分类填在文本类型里，只接受明确的证件名称。
    from typing import get_args
    from translation_certificates import Certificate
    return name if name in get_args(Certificate.model_fields['category'].annotation) else None


def certificate_summary(name, has_children):
    """无后缀的上级是汇总行。多语向原文件和没有下级的独立订单仍有自己的分类。"""
    if not has_children:
        return False
    from translation_file_name_rules import known_extension
    _, dot, suffix = (name or '').strip().rpartition('.')
    return not (dot and known_extension(suffix))


def summary_child_ids(rows):
    parents = {row.sub_order_no.rsplit('.', 1)[0] for row in rows}
    return {row.id for row in rows if getattr(row, 'folder_info', None)
            or certificate_summary(row.sub_project_name, row.sub_order_no in parents)}


def attach_categories(db, roots):
    from uuid import UUID
    from models import ProjectFile, TranslationProject
    stack = [row for row in roots if (row.get('client_short_name') or '').strip() == CLIENT]
    parents, children = {}, {}
    while stack:
        row = stack.pop()
        stack.extend(row.get('children') or [])
        target = parents if row['id'] == row.get('root_id', row['id']) else children
        target[UUID(str(row['id']))] = row
        # 即使未分类也返回完整键，已打开列表才能合并首次赋值及清空。
        row.update(certificate=None, certificate_category=None)
        row.pop('certificate_applicable', None)
        if target is parents:
            row['project_file_id'] = None
    if parents:
        files = db.query(TranslationProject.id, TranslationProject.file_type_secondary,
                         TranslationProject.source_file_name, TranslationProject.project_name,
                         TranslationProject.sub_orders.any(),
                         ProjectFile.id, ProjectFile.file_type, ProjectFile.file_type_secondary
                         ).select_from(TranslationProject).outerjoin(
            ProjectFile, ProjectFile.translation_project_id == TranslationProject.id
        ).filter(TranslationProject.id.in_(list(parents)))
        for key, legacy, source_name, project_name, has_children, file_id, kind, category in files:
            row = parents[key]
            if certificate_summary(source_name or project_name, has_children):
                row['certificate_applicable'] = False
                continue
            if file_id is None:
                row['certificate_category'] = legacy_project_category(legacy)
            elif not row['project_file_id']:
                row['project_file_id'] = str(file_id)
                if kind == '证件类':
                    row['certificate_category'] = category or None
        from translation_certificate_review import pending_projects
        for key, review in pending_projects(db, [k for k, row in parents.items() if row['certificate_category']]).items():
            if review and review.get('category') == parents[key]['certificate_category']:
                parents[key]['certificate'] = review
        bank_ids = [key for key, row in parents.items() if row['certificate_category'] == '银行流水']
        if bank_ids:
            from project_bank_variant import load_variants
            variants = load_variants(db, bank_ids)
            for key in bank_ids:
                certificate = parents[key]['certificate'] or dict(category='银行流水', review=False)
                parents[key]['certificate'] = dict(certificate, variant=variants.get(key))
        # 拆页原单可能没有项目文件记录。按剩余页计费，不能再取整份文件的类别或流水版本。
        from translation_page_certificates import root_categories
        for key, certificate in root_categories(db, parents.keys()).items():
            row = parents[key]
            row['certificate'] = certificate
            row['certificate_category'] = (certificate or {}).get('category')
            row['certificate_applicable'] = certificate is not None
    if children:
        project_ids = {UUID(str(row['root_id'])) for row in children.values()}
        certificates, summaries = child_certificate_context(db, project_ids)
        for key, row in children.items():
            if key in summaries:
                row['certificate_applicable'] = False
            elif key in certificates:
                row['certificate'] = certificates[key]
                row['certificate_category'] = certificates[key].get('category')


def child_certificate_context(db, project_ids):
    """对账单可能只列某个上级，按所属项目批量读取层级，不能只检查当前展示的行。"""
    from models import TranslationSubOrder as Child
    from translation_folder_orders import TranslationOrderFolder as Folder, ready as folders_ready
    from translation_order_inheritance import TranslationOrderInheritance as Record, ready
    if not project_ids or not ready(db):
        return {}, set()
    query = db.query(Child.id, Child.sub_order_no, Child.sub_project_name, Record.overrides).outerjoin(
        Record, Record.sub_order_id == Child.id).filter(Child.parent_project_id.in_(list(project_ids)))
    if folders_ready(db):
        query = query.outerjoin(Folder, Folder.sub_order_id == Child.id).add_columns(Folder.sub_order_id.label('folder_info'))
    rows = query.all()
    summaries = summary_child_ids(rows)
    return {row.id: row.overrides['certificate'] for row in rows
            if row.id not in summaries and (row.overrides or {}).get('certificate')}, summaries
