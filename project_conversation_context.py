"""各类项目带入会话的公共业务信息；不写数据，不扩大会话联系方式权限。"""
from datetime import date, datetime
import re
from annotation_progress_time import business_datetime


SUB_CLIENT_FIELDS = (
    ('子客户编号', 'sub_client_code'), ('子客户全称', 'client_name'),
    ('子客户简称', 'client_short_name'), ('子客户英文全称', 'english_name'),
    ('子客户英文简称', 'english_short_name'), ('子客户类型', 'customer_type'),
    ('子客户一级领域', 'field_level1'), ('子客户二级领域', 'field_level2'),
    ('子客户国家', 'country'), ('子客户省份', 'province'), ('子客户城市', 'city'),
    ('子客户区县', 'district'), ('子客户完整地址', 'full_address'),
    ('子客户详细地址', 'detailed_address'), ('子客户状态', 'client_status'),
    ('子客户开始合作时间', 'cooperation_start_date'), ('子客户备注', 'remarks'),
)


def text(value):
    if value is None:
        return ''
    if isinstance(value, datetime):
        return business_datetime(value).strftime('%Y年%m月%d日 %H:%M:%S +08:00')
    if isinstance(value, date):
        return value.strftime('%Y年%m月%d日')
    if isinstance(value, (list, tuple)):
        return '；'.join(filter(None, (text(item) for item in value)))
    return str(value).strip()


def sub_client_fields(project, db=None):
    child = getattr(project, 'sub_client', None)
    if child is None:
        return []
    if db is not None:
        from client_contact_people import attach
        from translation_customer_type import attach_clients
        attach(db, sub_clients=[child])
        attach_clients(db, sub_clients=[child])
    fields = []
    for label, key in SUB_CLIENT_FIELDS:
        value = text(getattr(child, key, None))
        if key == 'client_status':
            value = {'pending': '待合作', 'active': '合作中', 'inactive': '已停止'}.get(value, value)
        if value:
            fields.append((label, value))
    contacts = getattr(child, 'contact_people', None) or [
        {'name': getattr(child, 'client_manager', None), 'contact_method': getattr(child, 'manager_contact', None)}
    ]
    details = []
    for person in contacts:
        parts = [f'{label}：{text(person.get(key))}' for label, key in (
            ('姓名', 'name'), ('职位', 'job_title'), ('部门', 'department'),
            ('公司', 'company'), ('说明', 'description')) if text(person.get(key))]
        if text(person.get('contact_method')):
            parts.append('联系方式：[联系方式受限]')
        if parts:
            details.append('；'.join(parts))
    if details:
        fields.append(('子客户联系人', '\n'.join(details)))
    return fields


def service_content(module, project):
    explicit = text(getattr(project, 'service_content', None))
    if explicit:
        return explicit
    if module in {'annotation', 'interpretation'}:
        if module == 'annotation':
            from annotation_schemas import ANNOTATION_PROJECT_TYPE_LABELS as labels
        else:
            from interpretation_schemas import PROJECT_TYPE_LABELS as labels
        kinds = [labels.get(code, code) for code in getattr(project, 'project_types', None) or []]
        return text([*kinds, getattr(project, 'task_description', None)])
    if module == 'recruitment':
        return text([getattr(project, 'position_title', None), getattr(project, 'job_description', None)])
    return ''


def project_fields(module, project, db=None):
    values = [('客户单号/项目标识', text(getattr(project, 'customer_order_no', None))),
              ('项目子类型' if module == 'translation' else '服务内容', service_content(module, project)), *sub_client_fields(project, db)]
    if module=='annotation' and db is not None:
        from annotation_language_evidence import project_evidence_fields
        values.extend(project_evidence_fields(db,project))
    return [(label, value) for label, value in values if value]


def complete_chat_body(db, module, project, body):
    from consultation_project_supplement import chat_supplement
    # 笔译邮件的说明另起一行，其他模块与标题同行。仅处理首个补充说明。
    marker = re.search(r'(?m)^补充说明[：:][ \t]*(?:\r?\n)?', body)
    if marker:
        # 邮件正文在补充说明之后还有项目资料和签名，不能当作客户标记处理。
        separator = re.search(r'\r?\n[ \t]*\r?\n', body[marker.end():])
        end = marker.end() + separator.start() if separator else len(body)
        original = body[marker.end():end]
        updated = chat_supplement(db, project, original)
        if updated != original:
            body = body[:marker.start()] + '补充说明：' + updated + body[end:]
    else:
        note = chat_supplement(db, project)
        if note:
            body = '补充说明：' + note + '\n\n' + body
    # 已在邮件正文中的字段保留一次；带入会话只补充未带出的字段。
    labels = {line.partition('：')[0].strip() for line in body.splitlines() if '：' in line}
    if module == 'translation' and {'服务内容','项目类型'} & labels:labels.add('项目子类型')
    additions = [f'{label}：{value}' for label, value in project_fields(module, project, db) if label not in labels]
    if not additions:
        return body
    supplement='\n'.join(additions)
    # 口译补充说明须继续位于正文开头。
    return body+'\n\n'+supplement if module=='interpretation' else supplement+'\n\n'+body
