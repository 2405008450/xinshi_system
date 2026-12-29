"""按实际项目类型显示开票通知；历史标题只在读取时修正，不回写数据库。"""
from types import SimpleNamespace
from sqlalchemy import or_

LABELS={'interpretation':'口译','annotation':'标注','recruitment':'招聘', 'development': '开发/AI'}


def title(request, value):
    label=LABELS.get(request.get('module','interpretation'),'业务')
    return label+value[2:] if value.startswith('口译') else value


def present(db, rows):
    targets=[row for row in rows if row.related_project_type=='business_invoice_request' and row.related_entity_id and row.title.startswith('口译')]
    if not targets:
        return rows
    from interpretation_customer_finance import InterpretationCustomerFinance
    ids={str(row.related_entity_id) for row in targets}
    payloads=db.query(InterpretationCustomerFinance.payload).filter(or_(*[InterpretationCustomerFinance.payload['_oral_invoice_requests'][uid].as_string().is_not(None) for uid in ids])).all()
    requests={uid:value for (payload,) in payloads for uid,value in (payload.get('_oral_invoice_requests') or {}).items() if uid in ids}
    result=[]
    for row in rows:
        request=requests.get(str(row.related_entity_id)) if row.related_project_type=='business_invoice_request' else None
        result.append(SimpleNamespace(**{**row.__dict__,'title':title(request,row.title)}) if request else row)
    return result
