"""咨询建项的补充说明，复用项目备注和咨询 JSON，避免丢失原有人工说明。"""
import re

KEY = '_project_supplement'
LABEL = '新客户'


def with_new_customer(value):
    value = str(value or '').strip()
    if re.search(r'(^|\n)新客户(?:\n|$)', value):
        return value
    return LABEL + ('\n' + value if value else '')


def project_supplement(db, project):
    value = str(getattr(project, 'remarks', None) or '').strip()
    consultation_id = getattr(project, 'consultation_id', None)
    if not consultation_id:
        return value
    if not value and db is not None:
        from models import Consultation
        consultation = db.get(Consultation, consultation_id)
        intake = getattr(consultation, 'project_intake', None) or {}
        value = intake.get(KEY) or (intake.get('translation_draft') or {}).get('remarks') or intake.get('remarks') or ''
    return with_new_customer(value)


def new_customer_document(content):
    """只给自动补充说明中的“新客户”上红色，正文文字与换行保持一致。"""
    pattern = re.compile(r'(^|\n)(?:补充说明[：:]\s*)?(新客户)(?=\n|$)')
    spans = [match.span(2) for match in pattern.finditer(content)]
    if not spans:
        return None
    nodes, offset = [], 0
    for start, end in spans:
        if start > offset:
            nodes.append(dict(type='text', text=content[offset:start]))
        nodes.append(dict(type='text', text=content[start:end], marks=[dict(type='textColor', attrs=dict(color='#dc2626'))]))
        offset = end
    if offset < len(content):
        nodes.append(dict(type='text', text=content[offset:]))
    return dict(type='doc', content=[dict(type='paragraph', content=nodes)])
