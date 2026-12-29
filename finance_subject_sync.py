"""普通结算的主体联动；使用现有存储与审计，特殊结算及历史快照保持独立。"""
from copy import deepcopy

from sqlalchemy import func, inspect
from fastapi import HTTPException


_UNSET = object()


def scope(db, module, project, payload):
    sub_id = project.sub_client_id
    client_id = project.client_id or (project.sub_client.parent_client_id if sub_id else None)
    if sub_id and client_id:
        from interpretation_settlement_settings import state, party_value, project_month
        setting = payload.get('settlement') or {}
        if party_value(state(db, client_id, module), sub_id, project_month(project, payload, module),
                       setting.get('period_number')) == 'client':
            sub_id = None
    return client_id, sub_id


def translation_parties(db, projects):
    """和笔译开票记录使用同一账期归属，子客户项目本期也可由母客户结算。"""
    from translation_customer_finance import attach_monthly_payment_peers
    children = [project for project in projects if project.sub_client_id]
    if children:
        attach_monthly_payment_peers(db, children)
    return {project.id: project.sub_client_id for project in children if project.settlement_party == 'sub_client'}


def _shared(db, client_id, sub_client_id):
    if sub_client_id or not client_id:
        return {}
    if 'shared_subject_storage_ready' not in db.info:
        from interpretation_customer_finance import InterpretationCustomerFinance
        db.info['shared_subject_storage_ready'] = inspect(db.connection()).has_table(
            InterpretationCustomerFinance.__tablename__)
    if not db.info['shared_subject_storage_ready']:
        return {}
    from interpretation_settlement_settings import state
    return state(db, client_id, 'all').get('customer', {})


def invoice_default(db, client_id, sub_client_id, fallback):
    """新项目尚无发票资料时，已分开的主体仍各自生效，允许发票主体为空。"""
    values = _shared(db, client_id, sub_client_id)
    if values.get('_subjects_independent') or 'invoice_subject_key' in values.get('_manual', {}):
        return values.get('invoice_subject_key')
    return fallback


def align(payload, statement_key, invoice_key):
    for section, field, key in (('settlement', 'statement_subject_key', statement_key),
                                ('invoice', 'subject_key', invoice_key)):
        if key is _UNSET or (payload.get(section) or {}).get(field) == key:
            continue
        payload[section] = {**(payload.get(section) or {}), field: key}


def prepare_change(db, module, project, before, after):
    """联动前记录实际修改来源。发票反向带入的主体不能当作人工修改对账单。"""
    if db.info.get('finance_subject_sync') or (after.get('settlement') or {}).get('payment_method') == 'special':
        return None
    for section, field, source in (('settlement', 'statement_subject_key', 'statement'),
                                   ('invoice', 'subject_key', 'invoice')):
        value = (after.get(section) or {}).get(field)
        if value and value != (before.get(section) or {}).get(field):
            client_id, sub_id = scope(db, module, project, after)
            if not _shared(db, client_id, sub_id).get('_subjects_independent'):
                align(after, value, value)
            return client_id, sub_id, source, value
    return None


def materials(db, key):
    import customer_statements as statements
    from invoice_parties import SUBJECTS
    if key not in SUBJECTS:
        raise HTTPException(422, '请选择有效的公司主体')
    row, company = statements.statement_company_settings(db, key)
    values = statements.settings_value(row, company,db=db) if statements.private_statement_settings_available() else {}
    return dict(subject_key=key, company=company,
                settings={field: values.get(field, '') for field in statements.PAYMENT_ACCOUNT_FIELDS},
                logo_image=values.get('logo_image') if values else None,stamp_image=(values.get('stamp_image') or values.get('default_stamp')) if values else None)


def project_changed(db, user, change, payload):
    if not change:
        return
    client_id, sub_id, source, key = change
    if not client_id:
        return
    vote = None
    if (not sub_id and source == 'statement'
            and (payload.get('_project_settlement_choices') or {}).get('statement_subject_key') == key):
        # 发起项目已经写入当前事务，直接按四类项目逐单计票，避免最后一次保存覆盖多数选择。
        from customer_settlement_choices import project_choices
        vote = project_choices(db, client_id, 'all').get('statement_subject_key')
        if not vote:
            return
        key = vote['value']
    synchronize(db, user, client_id, key, sub_id, source=source, project_vote=vote)


def synchronize(db, user, client_id, key, sub_client_id=None, *, source='statement', invoice_key=_UNSET, project_vote=None,
                translation_payload=None, oral_workspace=None, oral_group=None, keep_translation_default=False):
    """显式双值按各自用途下发。单入口编辑仅在主体仍联动时同步另一侧。"""
    if db.info.get('finance_subject_sync'):
        return
    from models import Client, SubClient, TranslationProject
    import interpretation_customer_finance as oral
    import business_finance as business
    from interpretation_models import InterpretationProject
    from project_customer_finance import MODELS
    from customer_finance_sync import store_oral
    from invoice_parties import SUBJECTS
    if (source not in ('statement', 'invoice') or (key is not None and key not in SUBJECTS)
            or (invoice_key not in (_UNSET, None) and invoice_key not in SUBJECTS)):
        raise HTTPException(422, '请选择有效的公司主体')
    db.query(Client).filter_by(id=client_id).with_for_update().one()
    db.info['finance_subject_sync'] = True
    try:
        if invoice_key is _UNSET:
            pair = None
            if not sub_client_id and oral.ready(db):
                from customer_finance_settings import record_subject_sync
                pair = record_subject_sync(db, user, client_id, source, key, project_vote=project_vote)
                if pair is None and _shared(db, client_id, sub_client_id).get('_subjects_independent'):
                    pair = (key, _UNSET) if source == 'statement' else (_UNSET, key)
            key, invoice_key = pair or (key, key)
            if key != invoice_key:
                if source == 'statement':
                    invoice_key = _UNSET
                else:
                    key = _UNSET
        # 对账单默认值及笔译单据使用原有审计入口。
        from statement_subject_sync import apply, write
        if key is not _UNSET and translation_payload is not None:
            if not keep_translation_default:apply(db, translation_payload, key, sub_client_id)
        elif key is not _UNSET:
            from customer_statement_workspace import StatementWorkspace
            if inspect(db.connection()).has_table(StatementWorkspace.__tablename__):
                write(db, user, client_id, key, sub_client_id)

        from invoice_parties import ClientInvoiceProfile, SubClientInvoiceProfile, OrganizationInvoiceSubject
        model = SubClientInvoiceProfile if sub_client_id else ClientInvoiceProfile
        if (invoice_key is not _UNSET and inspect(db.connection()).has_table(model.__tablename__)
                and (invoice_key is None or db.get(OrganizationInvoiceSubject, invoice_key))):
            row = db.get(model, sub_client_id or client_id)
            if row is None and invoice_key:
                row = model(**{('sub_client_id' if sub_client_id else 'client_id'): sub_client_id or client_id}, revision=0, data={})
                db.add(row)
            if row is not None and row.subject_key != invoice_key:
                from annotation_progress_time import business_now
                row.subject_key = invoice_key
                data = deepcopy(row.data or {})
                if invoice_key:
                    data['_subject_keys'] = [invoice_key, *[item for item in data.get('_subject_keys', []) if item != invoice_key]]
                row.data = data; row.revision += 1; row.updated_by = user.id; row.updated_at = business_now()

        matched = set()
        for module, model in [('interpretation', InterpretationProject), *MODELS.items()]:
            if not inspect(db.connection()).has_table(model.__tablename__):
                continue
            projects = db.query(model).outerjoin(SubClient, model.sub_client_id == SubClient.id).filter(
                func.coalesce(model.client_id, SubClient.parent_client_id) == client_id).order_by(model.id).all()
            for project in projects:
                row = oral.record(db, 'project', project.id) if module == 'interpretation' else business.record(db, module, project.id)
                payload = deepcopy(row.payload if row else {})
                if (payload.get('settlement') or {}).get('payment_method') == 'special':
                    continue
                _, actual_sub = scope(db, module, project, payload)
                if str(actual_sub or '') != str(sub_client_id or ''):
                    continue
                matched.add(str(project.id))
                project_key, project_invoice = key, invoice_key
                chosen = (payload.get('_project_settlement_choices') or {}).get('statement_subject_key')
                if chosen and source == 'statement' and key is not _UNSET:
                    # 默认值变更不覆盖项目手选。仍联动时，该项目发票随本项目的对账单主体。
                    project_key = chosen
                    if key == invoice_key:
                        project_invoice = chosen
                after = deepcopy(payload)
                align(after, project_key, project_invoice)
                if after != payload:
                    if (after.get('settlement') or {}).get('statement_subject_key') != (payload.get('settlement') or {}).get('statement_subject_key'):
                        after.setdefault('_project_settlement_choices', {}).setdefault('statement_subject_key', None)
                    if module == 'interpretation':
                        store_oral(db, user, 'project', project.id, after, row)
                    else:
                        business.append(db, module, project, after, user)

        # 客户口译默认设置与三类共用对账单工作区在同一 JSON 中。
        if key is not _UNSET and oral.ready(db):
            row = oral.record(db, 'client', client_id)
            payload = deepcopy(row.payload if row else {})
            for name in ('_oral_settlement_settings', '_annotation_settlement_settings', '_recruitment_settlement_settings','_development_settlement_settings'):
                if name not in payload and name != '_oral_settlement_settings':
                    continue
                settings = payload.setdefault(name, {})
                if sub_client_id:
                    selected = settings.setdefault('sub_clients', {}).setdefault(str(sub_client_id), {})
                else:
                    selected = settings.setdefault('customer', {})
                if project_vote:
                    selected['_project_defaults'] = sorted(set(selected.get('_project_defaults', ())) | {'statement_subject_key'})
                if selected.get('statement_subject_key') != key:
                    selected['statement_subject_key'] = key
                    selected['revision'] = selected.get('revision', 0) + 1
            ws = oral_workspace if oral_workspace is not None else payload.get('_oral_workspace')
            touched_groups = set()
            if ws:
                board_key = key
                if not board_key:
                    from customer_statements import statement_company_settings
                    from statement_subjects import subject_key
                    board_key = subject_key(statement_company_settings(db)[1])
                for board in ws.get('boards', []):
                    if board.get('status') != 'active' or board.get('mode') == 'special':
                        continue
                    roots = {line['root_id'] for line in board['statement']['rows']}
                    group = board.get('group', '').split(':')
                    in_scope = bool(roots & matched)
                    if not roots and len(group)==3:
                        in_scope=(group[1]=='individual' and group[2] in matched or
                                  group[1]=='sub_client' and group[2]==str(sub_client_id) or
                                  group[1]=='monthly' and not sub_client_id)
                    if in_scope and board_key:
                        values = materials(db, board_key)
                        if any(board['statement'].get(field) != value for field, value in values.items()):
                            board['statement'].update(values); touched_groups.add(board['group'])
                if touched_groups:
                    from annotation_progress_time import business_now
                    from uuid import uuid4
                    before_ws = (row.payload if row else {}).get('_oral_workspace', {})
                    revision=ws.get('revision',0)+1
                    if oral_workspace is None:ws['revision']=revision
                    for group in touched_groups-{oral_group}:
                        ws.setdefault('history', []).insert(0, dict(id=str(uuid4()), revision=revision, group=group,
                            action='同步财务主体', actor_name=user.full_name or user.username, created_at=business_now().isoformat(),
                            before=[deepcopy(b) for b in before_ws.get('boards', []) if b['group'] == group],
                            before_pending=[deepcopy(p) for p in before_ws.get('pending', []) if p['group'] == group]))
                    ws['history'] = ws['history'][:50]
                if oral_workspace is None:payload['_oral_workspace'] = ws
            if payload != (row.payload if row else {}):store_oral(db, user, 'client', client_id, payload, row)
            db.info.pop('oral_settlement_settings_cache', None)

        # 笔译订单的独立开票选择同步，特殊结算单据不进入此链路。
        from translation_document_requirements import attach, payment_method, ready
        from invoice_parties import order_invoice_selections, store_order_invoice_selection
        if invoice_key is not _UNSET and ready(db):
            query = db.query(TranslationProject).outerjoin(SubClient, TranslationProject.sub_client_id == SubClient.id).filter(
                func.coalesce(TranslationProject.client_id, SubClient.parent_client_id) == client_id,
                TranslationProject.annotation_migrated_at.is_(None))
            projects = query.all(); attach(db, projects)
            parties = translation_parties(db, projects)
            selections = order_invoice_selections(db, [p.id for p in projects])
            for project in projects:
                if payment_method(project) == 'special' or str(parties.get(project.id) or '') != str(sub_client_id or ''):continue
                previous = selections.get(str(project.id), {})
                if previous and previous.get('subject_key') != invoice_key:
                    store_order_invoice_selection(db, project.id, invoice_key, previous.get('invoice_type'), user.id)
        db.flush()
    finally:
        db.info.pop('finance_subject_sync', None)
