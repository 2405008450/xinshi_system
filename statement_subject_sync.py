"""客户/子客户对账单主体的唯一配置，复用工作区 JSON 与修改历史。"""
from copy import deepcopy

from fastapi import HTTPException
from sqlalchemy import inspect

KEY = 'statement_subject_defaults'
from statement_subjects import subject_key as resolve_subject


def read(db, client_id, sub_client_id=None):
    from customer_statement_workspace import StatementWorkspace
    if not inspect(db.connection()).has_table(StatementWorkspace.__tablename__):
        return None
    row = db.get(StatementWorkspace, client_id)
    return (row.payload if row else {}).get(KEY, {}).get(str(sub_client_id or 'client'))


def apply(db, payload, subject_key, sub_client_id=None, *, only_new=False):
    from invoice_parties import SUBJECTS
    import customer_statements as source
    if subject_key is not None and subject_key not in SUBJECTS:
        raise HTTPException(422, '请选择有效的对账单主体')
    defaults = payload.setdefault(KEY, {})
    scope = str(sub_client_id or 'client')
    if subject_key is None:
        defaults.pop(scope, None)
        _, company = source.statement_company_settings(db)
        subject_key = resolve_subject(company)
        if subject_key is None:
            return
    else:
        defaults[scope] = subject_key
    settings, _ = source.statement_company_settings(db, subject_key)
    from statement_branding import read as read_branding
    fields = {'company': SUBJECTS[subject_key][1], 'subject_key': subject_key,'logo_image':read_branding(db,subject_key)['logo_image']}
    private_available = source.private_statement_settings_available()
    if private_available and settings:
        fields.update({key: getattr(settings, key) for key in source.PRIVATE_STATEMENT_FIELDS})
    for board in payload['boards']:
        if board.get('settlement_scope')=='special' or board.get('status')=='void':continue
        if str(board.get('sub_client_id') or 'client') == scope:
            current_subject = resolve_subject(board['fields'].get('company'), board['fields'].get('subject_key'))
            if not only_new or current_subject != subject_key:
                board_fields = dict(fields)
                if not private_available and current_subject != subject_key:
                    # 切换主体时不能沿用另一主体的银行账号或印章；未切换主体时保留原有正式资料。
                    board_fields.update({key: '' for key in source.PRIVATE_STATEMENT_FIELDS})
                board['fields'].update(board_fields)


def write(db, user, client_id, subject_key, sub_client_id=None):
    from customer_statement_workspace import workspace, empty_payload, save
    row = workspace(db, client_id, lock=True)
    before = deepcopy(row.payload if row else empty_payload())
    payload = deepcopy(before)
    apply(db, payload, subject_key, sub_client_id)
    if before != payload:
        save(db, user, client_id, row, before, payload, '同步对账单主体', {
            'sub_client_id': str(sub_client_id) if sub_client_id else None,
            'before': before.get(KEY, {}).get(str(sub_client_id or 'client')),
            'after': subject_key,
        }, commit=False)
    from finance_subject_sync import synchronize
    import customer_statements as source
    effective_key=subject_key or resolve_subject(source.statement_company_settings(db)[1])
    if effective_key:
        synchronize(db,user,client_id,effective_key,sub_client_id,translation_payload=payload,keep_translation_default=subject_key is None)


def apply_defaults(db, payload):
    for scope, subject_key in list(payload.get(KEY, {}).items()):
        apply(db, payload, subject_key, None if scope == 'client' else scope, only_new=True)


def fill_empty_materials(db, payload, board_ids):
    """生成时补齐缺失的整组主体资料，不覆盖已有的单据专用资料。"""
    from invoice_parties import SUBJECTS
    import customer_statements as source
    if not source.private_statement_settings_available():
        return []
    changes = []
    for board in payload['boards']:
        fields = board['fields']
        if board['id'] not in board_ids or any(fields.get(key) for key in source.PRIVATE_STATEMENT_FIELDS):
            continue
        subject_key = resolve_subject(fields.get('company'), fields.get('subject_key'))
        if subject_key is None:
            continue
        settings, _ = source.statement_company_settings(db, subject_key)
        if settings is None:
            continue
        values = {key: getattr(settings, key) for key in source.PRIVATE_STATEMENT_FIELDS}
        if not any(values.values()):
            continue
        changes.append({'board_id': board['id'], 'subject_key': subject_key,
                        'fields': {key: {'before': fields.get(key), 'after': value} for key, value in values.items()}})
        fields.update(values, subject_key=subject_key, company=SUBJECTS[subject_key][1])
    return changes
