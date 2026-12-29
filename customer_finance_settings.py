"""客户财务设置。跨四类统计仅在打开设置时读取，人工设置复用客户财务快照和历史。"""
from copy import deepcopy

from fastapi import HTTPException
from sqlalchemy import inspect

from annotation_progress_time import business_now
from customer_settlement_choices import project_choices


MODULES = {'translation': '笔译', 'interpretation': '口译', 'annotation': '标注', 'recruitment': '招聘', 'development': '开发/AI'}
CHOICES = {
    'payment_method': 'payment_method', 'statement_subject_key': 'statement_subject_key',
    'quotation_required': 'quotation_required', 'statement_required': 'statement_required',
    'invoice_requirement_override': 'invoice_required', 'tax_basis': 'tax_mode',
}
FIELDS = frozenset(CHOICES.values())
STATEMENT = 'statement_subject_key'
INVOICE = 'invoice_subject_key'
SUBJECTS = (STATEMENT, INVOICE)
SHARED_FIELDS = FIELDS | {INVOICE}
NOTES = {'document_notes': ('quotation', 'statement', 'invoice'),
         'preference_notes': ('payment_method', STATEMENT, INVOICE, 'tax_mode')}


def update_preferences(old, changes, user):
    current = {**deepcopy(old), **changes, 'revision': old.get('revision', 0) + 1}
    for group in NOTES.keys() & changes.keys():
        current[group] = {**(old.get(group) or {}), **(changes[group] or {})}
    for key in SHARED_FIELDS.intersection(changes):
        current.setdefault('_manual', {})[key] = dict(
            kind='manual', actor_name=user.full_name or user.username, at=business_now().isoformat())
    return current


def with_sources(value, votes, fields=FIELDS):
    result = {key: value.get(key) for key in fields}
    sources = {}
    for key in fields:
        manual = value.get('_manual', {}).get(key)
        if manual:
            sources[key] = {k: manual[k] for k in ('kind', 'actor_name', 'at')}
        elif key in votes:
            result[key] = votes[key]['value']
            sources[key] = {'kind': 'project', **votes[key]}
    return dict(**result, choice_sources=sources,
                **{group: value.get(group) or {} for group in NOTES})


def _profiles(db, client_id):
    from interpretation_settlement_settings import state
    from translation_settlement_choices import read_translation_choices
    return {module: (read_translation_choices(db, client_id) if module == 'translation'
                     else state(db, client_id, module).get('customer', {})) for module in MODULES}


def _invoice_profile(db, client_id):
    from invoice_parties import ClientInvoiceProfile
    if inspect(db.connection()).has_table(ClientInvoiceProfile.__tablename__):
        return db.get(ClientInvoiceProfile, client_id)


def _versions(profiles, invoice):
    return {**{module: profile.get('revision', 0) for module, profile in profiles.items()},
            'invoice': invoice.revision if invoice else 0}


def _subject_history(db, client_id):
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance
    from interpretation_customer_finance import InterpretationCustomerFinanceHistory as History
    # 仅投影本次变动，避免每次写入都复制客户的完整主体历史。
    before = History.before['_all_settlement_settings']['customer']
    after = History.after['_all_settlement_settings']['customer']
    rows = db.query(History.actor_name, after['_subject_changes']).join(
        Finance, Finance.id == History.finance_id).filter(
        Finance.client_id == client_id,
        after['_subject_revision'].as_integer().is_distinct_from(before['_subject_revision'].as_integer())
    ).order_by(History.revision.desc())
    return [dict(**change, actor_name=actor) for actor, changes in rows for change in changes or []]


def _change_subjects(old, before, changes, user, *, external=False, project_vote=None):
    """一个主体先填，另一个跟随。手动改动跟随项可分开使用，改回一致后恢复联动。"""
    edited = [key for key in SUBJECTS if key in changes]
    independent = old.get('_subjects_independent', bool(before.get(STATEMENT) and before.get(INVOICE)
                                                        and before[STATEMENT] != before[INVOICE]))
    leader = old.get('_subject_leader')
    if not leader:
        leader = next((key for key in SUBJECTS if before.get(key) and
                       before.get('choice_sources', {}).get(key, {}).get('kind') != 'linked'), None)
    values = {key: changes.get(key, before.get(key)) for key in SUBJECTS}
    if len(edited) == 1:
        key = edited[0]
        other = INVOICE if key == STATEMENT else STATEMENT
        if not independent and (external or leader in (None, key) or not before.get(other)):
            values[other] = values[key]
    current = update_preferences(old, {**changes, **values}, user)
    current['_subjects_independent'] = values[STATEMENT] != values[INVOICE]
    current['_subject_leader'] = edited[0] if not current['_subjects_independent'] else None
    at = business_now().isoformat()
    deltas = []
    for key, value in values.items():
        if key == STATEMENT and project_vote:
            current['_manual'].pop(key, None)
        elif key not in edited and current['_subjects_independent']:
            # 独立使用时，另一项沿用之前的来源和调整时间。
            previous = old.get('_manual', {}).get(key)
            if previous:
                current['_manual'][key] = previous
            else:
                current['_manual'].pop(key, None)
        elif key not in edited:
            current['_manual'][key]['kind'] = 'linked'
        elif not external:
            current['_manual'][key]['locked'] = True
        if before.get(key) != value:
            deltas.append(dict(field=key, before=before.get(key), after=value, at=at,
                               automatic=bool(project_vote) or key not in edited))
    if deltas:
        current['_subject_changes'] = deltas
        current['_subject_revision'] = current['revision']
    return current


def record_subject_sync(db, user, client_id, source, key, *, project_vote=None):
    """其他单据入口在原事务内调用。已分开的主体只更新对应一侧。"""
    from interpretation_settlement_settings import state, store
    from statement_subject_sync import read
    shared = state(db, client_id, 'all')
    old = shared.get('customer', {})
    field = INVOICE if source == 'invoice' else STATEMENT
    before = {STATEMENT: old[STATEMENT] if STATEMENT in old else read(db, client_id),
              INVOICE: old[INVOICE] if INVOICE in old else getattr(_invoice_profile(db, client_id), 'subject_key', None)}
    if project_vote and old.get('_manual', {}).get(STATEMENT, {}).get('locked'):
        return before[STATEMENT], before[INVOICE]
    # 单据入口可能已将本次选择写入原表。首次同步以另一侧的旧值为准。
    if field not in old and before[field] == key:
        before[field] = before[INVOICE if field == STATEMENT else STATEMENT]
    if before[field] == key and field in old and not (project_vote and field in old.get('_manual', {})):
        return before[STATEMENT], before[INVOICE]
    current = _change_subjects(old, before, {field: key}, user, external=True, project_vote=project_vote)
    shared['customer'] = current
    store(db, user, client_id, shared, '同步客户财务主体', 'all')
    return current[STATEMENT], current[INVOICE]


def read_shared(db, client_id):
    from interpretation_settlement_settings import state
    profiles = _profiles(db, client_id)
    value = state(db, client_id, 'all').get('customer', {})
    if profiles['translation'].get('revision') == value.get('_translation_auto_tax_revision'):
        profiles['translation'].pop('tax_mode', None)
    votes = project_choices(db, client_id, 'all')
    invoice = _invoice_profile(db, client_id)
    result = with_sources(value, votes, SHARED_FIELDS)
    # 老档案可能四类业务各有一份设置。没有项目选择依据时仅沿用无冲突的值。
    for key in FIELDS - result['choice_sources'].keys():
        available = {MODULES[m]: row[key] for m, row in profiles.items() if row.get(key) is not None}
        if len(set(available.values())) == 1:
            result[key] = next(iter(available.values()))
            result['choice_sources'][key] = dict(kind='legacy', label='、'.join(available))
        elif available:
            result['choice_sources'][key] = dict(kind='conflict', labels=list(available))
    if INVOICE not in value and invoice and invoice.subject_key:
        result[INVOICE] = invoice.subject_key
        result['choice_sources'][INVOICE] = dict(kind='legacy', label='客户开票信息')
    if not value.get('_subjects_independent'):
        for key, other in ((INVOICE, STATEMENT), (STATEMENT, INVOICE)):
            if result[other] and not result[key] and key not in result['choice_sources']:
                result[key] = result[other]
                result['choice_sources'][key] = dict(kind='linked')
    for group, keys in NOTES.items():
        for key in keys:
            if key in result[group]:
                continue
            notes = {MODULES[m]: (row.get(group) or {}).get(key) for m, row in profiles.items()}
            notes = {label: text for label, text in notes.items() if text}
            if notes:
                result[group][key] = (next(iter(notes.values())) if len(set(notes.values())) == 1
                                      else ' / '.join(f'【{label}】{text}' for label, text in notes.items()))
    return dict(client_id=str(client_id), revision=value.get('revision', 0),
                versions=_versions(profiles, invoice),
                subject_history=_subject_history(db, client_id) if value.get('_subject_revision') else [], **result)


def write_shared(db, user, client_id, data):
    from interpretation_settlement_settings import state, store_modules
    from translation_settlement_choices import apply_translation_choices
    from finance_subject_sync import synchronize
    from interpretation_customer_finance import user_has_permission

    if not user_has_permission(db, user.id, 'clients:write'):
        raise HTTPException(403, '没有客户财务设置修改权限')
    shared = state(db, client_id, 'all')
    old = shared.get('customer', {})
    profiles = _profiles(db, client_id)
    versions = _versions(profiles, _invoice_profile(db, client_id))
    if old.get('revision', 0) != data.revision or data.versions != versions:
        raise HTTPException(409, '客户财务设置已变化，请核对后重试')
    changes = data.model_dump(mode='json', exclude_unset=True, exclude={'revision', 'versions'})
    if not changes or not changes.keys() <= SHARED_FIELDS.union(NOTES):
        raise HTTPException(422, '请选择要修改的客户财务设置')
    subjects_changed = bool(changes.keys() & set(SUBJECTS))
    if subjects_changed:
        current = _change_subjects(old, read_shared(db, client_id), changes, user)
        changes[STATEMENT] = current[STATEMENT]
    else:
        current = update_preferences(old, changes, user)
    shared['customer'] = current
    changes.pop(INVOICE, None)
    # 只传递本次主动修改的字段。打开窗口、查看统计和编辑说明均不批量重写项目。
    if FIELDS.intersection(changes):
        revision = apply_translation_choices(db, user, client_id, changes, revision=versions['translation'])
        # 旧表含税列为非空布尔。首次只填单据需求时，不能把占位的 False 当作手选「不含税」。
        if 'tax_mode' in changes:
            shared['customer'].pop('_translation_auto_tax_revision', None)
        elif not profiles['translation'].get('tax_mode') or versions['translation'] == old.get('_translation_auto_tax_revision'):
            shared['customer']['_translation_auto_tax_revision'] = revision
    modules = {'all': shared}
    for module in ('interpretation', 'annotation', 'recruitment','development'):
        values = state(db, client_id, module)
        profile = update_preferences(values.get('customer', {}), changes, user)
        profile['_shared_fields'] = sorted(set(profile.get('_shared_fields', ())) | (FIELDS & changes.keys()))
        values['customer'] = profile
        modules[module] = values
    store_modules(db, user, client_id, modules)
    if subjects_changed:
        synchronize(db, user, client_id, current[STATEMENT], source='statement', invoice_key=current[INVOICE])
    db.commit()
    return read_shared(db, client_id)
