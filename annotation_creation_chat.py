"""新建标注项目的结构化会话通知。"""
from annotation_progress_chat import enqueue
from annotation_task_images import chat_attachments
from annotation_schemas import ANNOTATION_PROJECT_STATUS_LABELS, ANNOTATION_PROJECT_TYPE_LABELS
from business_time import business_iso
from consultation_project_supplement import chat_supplement


def creation_card(project,db=None,*,emergency=False):
    pairs=[('订单号',project.order_no),('项目名称',project.project_name),
        ('项目子类型','、'.join(ANNOTATION_PROJECT_TYPE_LABELS.get(code,code) for code in project.project_types or [])),
        ('项目状态/进度',ANNOTATION_PROJECT_STATUS_LABELS.get(project.project_status,project.project_status)),
        ('客户简称',project.client_short_name),('语言方向',project.language_items_display),
        ('任务提交时间',business_iso(project.task_submitted_at) if project.task_submitted_at else '待定'),
        ('客户单价',project.customer_price_summary),('具体任务',project.task_description)]
    supplement = chat_supplement(db, project)
    if supplement:
        pairs.insert(2, ('补充说明', supplement))
    if getattr(project, 'potential_demand', None):
        pairs.append(('潜在需求量', project.potential_demand))
    from project_conversation_context import project_fields
    pairs.extend(project_fields('annotation',project,db))
    if db is not None and hasattr(project, '_sa_instance_state'):
        from project_chat_finance import project_amounts
        pairs.extend(project_amounts(db,'annotation',project))
    if getattr(project,'project_path',None):pairs.append(('项目路径',project.project_path))
    title = '新建标注项目'
    if emergency:
        from project_delivery import WARNING
        title = WARNING
    # 卡片与可检索的消息正文共用同一份已脱敏字段。
    contact = str(getattr(getattr(project, 'selected_client', None), 'manager_contact', None) or '').strip()
    fields = []
    for label, value in pairs:
        text = str(value or '-')
        fields.append({'label': label, 'value': text.replace(contact, '[联系方式受限]') if contact else text})
    return {'type':'annotation_creation','title':title,'fields':fields}


def send_creation(db,project,user_id,delivery):
    if not delivery or not delivery.send_to_chat:return
    card=creation_card(project,db,emergency=getattr(delivery,'emergency_notice',False))
    content=card['title']+'\n'+'\n'.join(f"{row['label']}：{row['value']}" for row in card['fields'])
    enqueue(db,project.id,user_id,delivery,track='creation',note=content,effective_on=project.created_at,
        attachment_ids=chat_attachments(db,project,user_id),content_json=card)
