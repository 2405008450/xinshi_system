"""笔译项目计价条件变化后的重新取价，沿用原收费项和财务审计。"""
from decimal import Decimal
from uuid import UUID

from annotation_progress_time import business_now
from models import TranslationProject, AppUser
from pricing_scope_metadata import read_many, write, ready
import translation_quantity_basis as basis
import translation_rate_matching as matching
from translation_service_content import project_subtypes


def snapshot(db, project_id):
    import customer_translation_rates as rates
    from word_count_service import attach_entity_matrices
    from translation_customer_finance import hierarchy, order_pricing_modes, inherits_fixed_pricing
    if not ready(db) or not rates.ready(db):
        return {}
    project = db.get(TranslationProject, project_id)
    if not project:
        return {}
    owners, _, parents = hierarchy(project)
    if not any(o.customer_charge_items for o in owners):
        return {}
    attach_entity_matrices(db, [project])
    modes = order_pricing_modes(db, project)
    result = {}
    for owner in owners:
        key = str(owner.id)
        if modes.get(key) == 'aggregate' or inherits_fixed_pricing(project, parents, key):
            continue
        if any(c.pricing_mode == 'fixed' for c in owner.customer_charge_items):
            continue
        languages = owner.language_pair or project.language_pair or ''
        directions = [s.strip() for s in languages.split('；') if s.strip()]
        types = project_subtypes(getattr(owner, 'service_content', None) or project.service_content)
        for index, row in enumerate(rates.order_rates(db, owner, languages)):
            result[owner.id, index] = (owner, row, directions, types,
                basis.resolve(owner.word_count_matrix, row['metric'])[1:3])
    return result


def changed_price(old, current):
    _, previous, old_dirs, old_types, old_unit = old
    _, price, directions, types, unit = current
    ambiguous = False
    changed = old_unit != unit
    for key, before, after in [('language_pair', old_dirs, directions),
                               ('project_subtype', old_types, types)]:
        if before != after and (not price.get(key) or price[key] not in after):
            changed = True
            if len(after) == 1:
                price[key] = after[0]
            else:
                ambiguous = True
        elif not price.get(key) and len(after) == 1:
            price[key] = after[0]
    import customer_translation_rates as rates
    original = dict(previous)
    if not original.get('project_subtype') and len(old_types) == 1:
        original['project_subtype'] = old_types[0]
    if not changed and rates.rate_key(original) == rates.rate_key(price):
        return None
    return price, ambiguous or not price.get('project_subtype') or not price.get('language_pair')


def rematch(db, project_id, before, actor_id):
    if not before:
        return
    import customer_translation_rates as rates
    import translation_customer_finance as finance
    import translation_finance_audit as audit
    db.flush()
    rates.invalidate_metadata(db)
    basis.invalidate(db)
    after = snapshot(db, project_id)
    old_ids = {data[1]['id']: data for data in before.values()}
    changes = []
    for key, current in after.items():
        owner, row = current[:2]
        prior = old_ids.get(row['id']) or before.get(key)
        if not prior:
            continue
        change = changed_price(prior, current)
        if change:
            changes.append((owner, *change))
    if not changes:
        return
    project = db.get(TranslationProject, project_id)
    client_id = finance.statement_client_id(project)
    quotes = rates.project_rate_defaults(
        rates.library(db, client_id)['items'] if client_id else [],
        rates.library(db, client_id, project.sub_client_id)['items'] if client_id and project.sub_client_id else [])
    user = db.get(AppUser, actor_id) if actor_id else None
    captured = audit.capture(project) if user and audit.ready(db) else None
    for owner, price, ambiguous in changes:
        ref = None if ambiguous else matching.automatic_reference(quotes, price, owner.word_count_matrix)
        uid = UUID(price['id'])
        charge = next(c for c in owner.customer_charge_items if c.id == uid)
        meta = db.get(rates.TranslationChargeDirection, uid)
        if not meta:
            meta = rates.TranslationChargeDirection(charge_id=uid)
            db.add(meta)
        meta.language_pair = price['language_pair']
        meta.reference_id = UUID(ref['id']) if ref else None
        meta.reference_revision = ref['revision'] if ref else None
        if ref:
            tax = ref.get('tax_prices') or {'unit_price_excl_tax':ref['amount']}
            for field in ('unit_price_excl_tax','unit_price_incl_tax'):
                setattr(charge, field, Decimal(str(tax[field])) if tax.get(field) is not None else None)
            charge.unit_price = charge.unit_price_excl_tax
        basis.store(db, charge, price['metric'], owner.word_count_matrix)
        write(db, 'translation_charge', uid, dict(project_subtype=price.get('project_subtype'), needs_price_review=not ref))
        owner.updated_at = charge.updated_at = project.updated_at = business_now().replace(tzinfo=None)
    db.flush()
    rates.invalidate_metadata(db)
    basis.invalidate(db)
    mark(db, project_id)
    if user and audit.ready(db):
        for owner in {owner.id: owner for owner, _, _ in changes}.values():
            previous = [data[1] for (uid, _), data in before.items() if uid == owner.id]
            current = rates.order_rates(db, owner, owner.language_pair or project.language_pair)
            finance.record_order_rates(db, user, project, owner,
                getattr(owner, 'sub_order_no', None) or project.order_no, previous, current)
    if captured is not None:
        finance.confirmations.recheck_after_fee_change(db, project.id, user.id)
        audit.append(db, user, project, captured)


def sync_order_direction(db, project, target, changes, prices, user):
    from fastapi import HTTPException
    from translation_direction_service import stored_directions, validate_direction_level
    from translation_order_inheritance import prepare, synchronize, update_state
    original = target.language_pair or project.language_pair or ''
    directions = stored_directions(original)
    retained = {p['language_pair'] for p in prices}
    for source, new in changes:
        if new in directions and source not in directions:
            continue
        old = source if source in directions else directions[0] if len(directions)==1 and source else None
        if old and old not in retained:
            directions[directions.index(old)] = new
        elif new not in directions:
            directions.append(new)
    result = '；'.join(dict.fromkeys(directions))
    if result == original:
        return
    try:
        inherited = {key:data for key,data in snapshot(db,project.id).items() if key[0]!=target.id} if project.sub_orders else {}
        validate_direction_level(getattr(target,'sub_order_no',None) or project.order_no,result)
        context = prepare(db, project.id) if target is not project or project.sub_orders else None
        if target is not project:
            update_state(context, target, {'language_pair':result})
        target.language_pair = result
        if context:
            synchronize(db, context)
            if inherited:
                rematch(db,project.id,inherited,user.id)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    mark(db,project.id)


def mark(db, project_id):
    if ready(db):
        write(db, 'translation_price_change', project_id, {'changed_at':business_now().isoformat()})


def notice(db, ids):
    if db is None:
        return ''
    valid = set()
    for key in ids:
        try:
            valid.add(UUID(str(key)))
        except ValueError:
            continue
    changes = read_many(db, 'translation_price_change', valid)
    latest = max((item.get('changed_at', '') for item in changes.values()), default='')
    if latest:
        from datetime import datetime
        from annotation_progress_time import business_datetime
        when = business_datetime(datetime.fromisoformat(latest)).strftime('%Y-%m-%d %H:%M')
        return f'关联项目单价或计价条件有变动（最近一次 {when}），请核实单价及单据金额。'
    return ''
