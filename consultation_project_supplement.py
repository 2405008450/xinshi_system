"""咨询建项的补充说明，复用项目备注和咨询 JSON，避免丢失原有人工说明。"""
from collections import Counter
import re

KEY = '_project_supplement'
LABEL = '新客户'
PROJECT_LABELS = (
    ('translation', '笔译项目'), ('interpretation', '口译项目'),
    ('annotation', '标注项目'), ('recruitment', '招聘项目'),
)
PROJECT_COUNT = r'(?:' + '|'.join(name for _, name in PROJECT_LABELS) + r')第\d+次'
CUSTOMER_LINE = re.compile(rf'^(?:新客户|老客户(?:（{PROJECT_COUNT}(?:，{PROJECT_COUNT})*）)?)[ \t]*(?:\r?\n|$)', re.M)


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


def chat_customer_label(db, project):
    """只在发送项目概览时读取母客户的实际订单，沿用客户管理的手动设置和去重规则。"""
    client_id = getattr(project, 'client_id', None) or getattr(getattr(project, 'sub_client', None), 'parent_client_id', None)
    if db is None or not client_id:
        return LABEL if getattr(project, 'consultation_id', None) else ''
    from client_cohort import order_records, snapshots
    records = order_records(db, [client_id])
    state = snapshots(db, [client_id], records=records)[str(client_id)]
    if state['cohort'] != 'old':
        return LABEL
    counts = Counter(row['module'] for row in records)
    details = '，'.join(f'{name}第{counts[key]}次' for key, name in PROJECT_LABELS if counts[key])
    return f'老客户（{details}）' if details else '老客户'


def chat_supplement(db, project, existing=None):
    """替换自动带入的独立标记行，保留人工说明，不回写项目或已发送邮件。"""
    note = project_supplement(db, project) if existing is None else existing
    label = chat_customer_label(db, project)
    if not label:
        return note
    note = CUSTOMER_LINE.sub('', note)
    return label + ('\n' + note if note else '')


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
