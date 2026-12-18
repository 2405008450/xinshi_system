"""Delete only the selected invoice round's editable proofs. Keep receipts and issued status intact."""
from copy import deepcopy
from uuid import UUID, uuid4

from fastapi import HTTPException

from annotation_progress_time import business_now
from invoice_lifecycle_state import actor_value, delete_cycle_proofs, ensure_cycles
import invoice_settlement_units as units


def log_request_deletion(request, user, proofs, **details):
    if proofs:
        request.setdefault('proof_deletions', []).append({
            **actor_value(user, business_now()), 'id': str(uuid4()), 'actor_id': str(user.id),
            'proofs': proofs, **details,
        })


def clear_open_request(db, user, module, unit):
    """Pending notifications must not offer to deliver a file that was just deleted."""
    invoice = unit['unit_invoice']
    uid = invoice.get('issue_request_id')
    if not uid or invoice.get('multi_request_id'):
        return

    def matches(project):
        scope = project.get('settlement_unit') or {}
        return (scope.get('module') == module and str(scope.get('client_id')) == str(unit['client_id'])
                and scope.get('unit_id') == str(unit['id']))

    if module == 'translation':
        from invoice_workflow import InvoiceRequest
        record = db.query(InvoiceRequest).filter_by(id=UUID(uid)).with_for_update().populate_existing().first()
        if not record:
            return
        snapshot = deepcopy(record.snapshot)
        for project in snapshot.get('projects', []):
            key = project['project_id']
            if matches(project) and key not in snapshot.get('deliveries', {}):
                prior = snapshot.get('uploaded_invoices', {}).pop(key, {})
                log_request_deletion(snapshot, user, prior.get('proofs'), project_id=key)
        record.snapshot = snapshot
        return
    from interpretation_invoice_requests import finance, save
    model = finance.InterpretationCustomerFinance
    record = db.query(model).filter(model.payload['_oral_invoice_requests'][uid].as_string().is_not(None)
                                    ).with_for_update().populate_existing().first()
    if not record:
        return
    payload = deepcopy(record.payload)
    request = payload['_oral_invoice_requests'][uid]
    if request.get('completed_by'):
        return
    for project in request['snapshot']['projects']:
        if matches(project):
            saved = request.get('invoices', {}).get(project['id'])
            if not saved or not saved.get('proofs'):
                continue
            log_request_deletion(request, user, saved['proofs'], project_id=project['id'])
            saved['proofs'] = ''
            request['revision'] += 1
            save(db, user, record, record.payload, payload)
            break


def remove_cycle(db, user, module, client_id, data):
    from models import Client
    if not db.query(Client.id).filter_by(id=client_id).with_for_update().first():
        raise HTTPException(404, '客户不存在')
    ref = units.UnitRef(client_id=client_id, unit_id=data.unit_id, version=data.version)
    source = units.resolve_ref(db, user, module, ref)
    invoice = deepcopy(source['unit_invoice'])
    cycle = next((c for c in ensure_cycles(invoice) if c['number'] == data.cycle), None)
    if not cycle:
        raise HTTPException(409, '发票轮次已变化，请重新加载')

    # Rounds may have different numbers across projects. Only the original request ties them together.
    joint_id = cycle.get('multi_request_id')
    targets = [(module, source, invoice, cycle)]
    requests = {}
    if joint_id:
        from multi_invoice_requests import lock_request
        record, request = requests[joint_id] = lock_request(db, UUID(joint_id))
        targets = []
        for project in request['snapshot']['projects']:
            scope = project['settlement_unit']
            if str(scope['client_id']) != str(client_id):
                raise HTTPException(409, '合开发票客户不一致，请重新加载')
            other = units.current_request_unit(db, user, scope)
            copy = deepcopy(other['unit_invoice'])
            linked = [c for c in ensure_cycles(copy) if c.get('multi_request_id') == joint_id]
            if len(linked) != 1 or linked[0].get('proofs') != cycle.get('proofs'):
                raise HTTPException(409, '各结算单元的合开发票已变化，请重新核对')
            targets.append((scope['module'], other, copy, linked[0]))
        if not any(kind == module and str(unit['id']) == data.unit_id for kind, unit, _, _ in targets):
            raise HTTPException(409, '合开发票范围已变化，请重新核对')
        log_request_deletion(request, user, cycle.get('proofs'))
        for saved in request.get('invoices', {}).values():
            saved['proofs'] = ''

    stamp = business_now()
    for kind, unit, saved, selected in targets:
        delete_cycle_proofs(saved, selected, user, stamp)
        units.store_lifecycle(db, user, kind, unit, saved)
        if selected is saved['cycles'][-1] and not joint_id:
            clear_open_request(db, user, kind, unit)
        active = saved.get('multi_request_id')
        if active:
            from multi_invoice_requests import lock_request
            if active not in requests:
                requests[active] = lock_request(db, UUID(active))
            current = requests[active][1]
            for project in current['snapshot']['projects']:
                scope = project['settlement_unit']
                if scope['module'] == kind and scope['unit_id'] == str(unit['id']):
                    current.setdefault('versions', {})[project['id']] = units.version(unit, saved)
    if requests:
        from multi_invoice_requests import persist
        for record, request in requests.values():
            persist(db, user, record, request)
    db.commit()
    return {'deleted': len(targets)}
