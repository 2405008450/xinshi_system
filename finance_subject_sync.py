"""普通结算的主体联动；使用现有存储与审计，特殊结算及历史快照保持独立。"""
from copy import deepcopy

from sqlalchemy import func, inspect
from fastapi import HTTPException


def scope(db, module, project, payload):
    sub_id = project.sub_client_id
    client_id = project.client_id or (project.sub_client.parent_client_id if sub_id else None)
    if module == 'interpretation' and sub_id and client_id:
        from interpretation_settlement_settings import state, party_value
        from interpretation_statements import billing_month
        setting = payload.get('settlement') or {}
        if party_value(state(db, client_id), sub_id, billing_month(project, payload), setting.get('period_number')) == 'client':
            sub_id = None
    return client_id, sub_id


def changed(before, after):
    """只以本次实际调整的字段为准，旧窗口不应反向覆盖新主体。"""
    if (after.get('settlement') or {}).get('payment_method') == 'special':
        return None
    for section, field in (('settlement', 'statement_subject_key'), ('invoice', 'subject_key')):
        value = (after.get(section) or {}).get(field)
        if value and value != (before.get(section) or {}).get(field):
            return value
    return None


def align(payload, key):
    payload.setdefault('settlement', {})['statement_subject_key'] = key
    payload.setdefault('invoice', {})['subject_key'] = key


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


def project_changed(db, user, module, project, before, after):
    if db.info.get('finance_subject_sync'):
        return
    key = changed(before, after)
    if not key:
        return
    client_id, sub_id = scope(db, module, project, after)
    if client_id:
        synchronize(db, user, client_id, key, sub_id)


def synchronize(db, user, client_id, key, sub_client_id=None, *, translation_payload=None, oral_workspace=None, oral_group=None, keep_translation_default=False):
    """同一客户/子客户普通结算统一主体。所有写入加入调用方事务，不自行提交。"""
    if db.info.get('finance_subject_sync'):
        return
    from models import Client, SubClient, TranslationProject
    import interpretation_customer_finance as oral
    import business_finance as business
    from interpretation_models import InterpretationProject
    from project_customer_finance import MODELS
    from customer_finance_sync import store_oral
    from invoice_parties import SUBJECTS
    if key not in SUBJECTS:
        raise HTTPException(422, '请选择有效的公司主体')
    db.query(Client).filter_by(id=client_id).with_for_update().one()
    db.info['finance_subject_sync'] = True
    try:
        # 对账单默认值及笔译单据使用原有审计入口。
        from statement_subject_sync import apply, write
        if translation_payload is not None:
            if not keep_translation_default:apply(db, translation_payload, key, sub_client_id)
        else:
            from customer_statement_workspace import StatementWorkspace
            if inspect(db.connection()).has_table(StatementWorkspace.__tablename__):
                write(db, user, client_id, key, sub_client_id)

        from invoice_parties import ClientInvoiceProfile, SubClientInvoiceProfile, OrganizationInvoiceSubject
        model = SubClientInvoiceProfile if sub_client_id else ClientInvoiceProfile
        if inspect(db.connection()).has_table(model.__tablename__) and db.get(OrganizationInvoiceSubject, key):
            row = db.get(model, sub_client_id or client_id)
            if row is None:
                row = model(**{('sub_client_id' if sub_client_id else 'client_id'): sub_client_id or client_id}, revision=0, data={})
                db.add(row)
            if row.subject_key != key:
                from annotation_progress_time import business_now
                row.subject_key = key
                data = deepcopy(row.data or {})
                data['_subject_keys'] = [key, *[item for item in data.get('_subject_keys', []) if item != key]]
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
                after = deepcopy(payload); align(after, key)
                if after != payload:
                    if module == 'interpretation':
                        store_oral(db, user, 'project', project.id, after, row)
                    else:
                        business.append(db, module, project, after, user)

        # 客户口译默认设置与三类共用对账单工作区在同一 JSON 中。
        if oral.ready(db):
            row = oral.record(db, 'client', client_id)
            payload = deepcopy(row.payload if row else {})
            settings = payload.setdefault('_oral_settlement_settings', {})
            selected = settings.setdefault('sub_clients', {}).setdefault(str(sub_client_id), {}) if sub_client_id else settings.setdefault('customer', {})
            if selected.get('statement_subject_key') != key:
                selected['statement_subject_key'] = key; selected['revision'] = selected.get('revision', 0) + 1
            ws = oral_workspace if oral_workspace is not None else payload.get('_oral_workspace')
            touched_groups = set()
            if ws:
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
                    if in_scope:
                        values = materials(db, key)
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
        if ready(db):
            query = db.query(TranslationProject).outerjoin(SubClient, TranslationProject.sub_client_id == SubClient.id).filter(
                func.coalesce(TranslationProject.client_id, SubClient.parent_client_id) == client_id,
                TranslationProject.annotation_migrated_at.is_(None))
            projects = query.all(); attach(db, projects)
            selections = order_invoice_selections(db, [p.id for p in projects])
            for project in projects:
                if payment_method(project) == 'special' or str(project.sub_client_id or '') != str(sub_client_id or ''):continue
                previous = selections.get(str(project.id), {})
                if previous and previous.get('subject_key') != key:
                    store_order_invoice_selection(db, project.id, key, previous.get('invoice_type'), user.id)
        db.flush()
    finally:
        db.info.pop('finance_subject_sync', None)
