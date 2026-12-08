"""Validate and freeze per-buyer invoice issuers without changing existing tables."""
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field
from invoice_parties import SubjectKey, InvoiceType, INVOICE_TYPES, subject


class IssuerChoice(BaseModel):
    subject_key: SubjectKey
    invoice_type: InvoiceType = 'electronic_normal'
    tax_rate: Literal[1, 3, 6] | None = None
    note: str = Field(default='', max_length=2000)
    settings_revision: int = Field(ge=0)
    expected_user_ids: list[str] = Field(min_length=1, max_length=500)


def freeze_issuers(db, projects, choices, identity):
    """Exact buyer coverage and optimistic settings check precede any persisted changes."""
    from invoice_workflow import batch_settings
    groups={str(identity(row)) for row in projects}
    if set(choices)!=groups:
        raise HTTPException(422, '请为每个开票客户分别选择主体，不得遗漏或附加其他客户')
    recipients, people, frozen = [], {}, {}
    for key, choice in choices.items():
        rate=choice.tax_rate
        if choice.invoice_type.endswith('_special'):
            rate=6 if choice.subject_key=='guangzhou' and rate is None else rate
            if rate not in ({6} if choice.subject_key=='guangzhou' else {1,3}):
                raise HTTPException(422, '请按各客户的开票主体选择专票税率')
        elif rate is not None:
            raise HTTPException(422, '普票无需选择专票税率')
        config=batch_settings(db,choice.subject_key)
        if config['revision']!=choice.settings_revision or set(config['user_ids'])!=set(choice.expected_user_ids):
            raise HTTPException(409, '客户对应主体的开票接收人设置已变化，请重新加载')
        if not config['user_ids']:
            raise HTTPException(422, '客户对应主体尚未配置开票接收人')
        recipients.extend(config['user_ids'])
        people.update({person['id']:person for person in config['users']})
        frozen[key]={**choice.model_dump(), 'tax_rate':rate,'subject':subject(db,choice.subject_key),
                     'invoice_type_label':INVOICE_TYPES[choice.invoice_type]}
    for row in projects:
        row['issuer']=frozen[str(identity(row))]
    ids=list(dict.fromkeys(recipients))
    return {'user_ids':ids,'users':[people[uid] for uid in ids]}, frozen
