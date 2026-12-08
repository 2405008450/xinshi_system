"""笔译多选服务内容继续使用现有文本字段；按独立服务项筛选并兼容历史组合。"""
from sqlalchemy import case, false, func, or_


def service_selection_condition(expression, values, dialect):
    wanted = list(dict.fromkeys(str(value).strip() for value in values if value is not None and str(value).strip()))
    if not wanted:
        return false()
    normalized = func.coalesce(expression, '')
    for separator in ('+', '＋', ';'):
        normalized = func.replace(normalized, separator, '；')
    normalized = func.replace(normalized, ':', '：')
    marker = '其他排版：'
    position = func.strpos(normalized, marker) if dialect == 'postgresql' else func.instr(normalized, marker)
    # “其他排版”后是说明文字，其中的“翻译”、加号等不能误匹配为服务项。
    services = case((position > 0, func.substr(normalized, 1, position + len('其他排版') - 1)), else_=normalized)
    tokens = '；' + services + '；'
    conditions = [expression.in_(wanted)]
    for value in wanted:
        normalized_value = value.replace('+', '；').replace('＋', '；').replace(';', '；')
        conditions.append(tokens.contains('；' + normalized_value + '；', autoescape=True))
    return or_(*conditions)


def project_subtypes(value):
    """拆分登记的项目子类型；自定义排版说明不当作额外类型。"""
    import re
    text = re.split(r'其他排版[：:]', str(value or ''), maxsplit=1)
    return list(dict.fromkeys([part.strip() for part in re.split(r'[+＋;；]', text[0]) if part.strip()] + (['其他排版'] if len(text)>1 else [])))
