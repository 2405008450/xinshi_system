"""子客户项目单价只读视图。仅使用项目已登记的值，不套用客户参考价。"""
from decimal import Decimal

from sqlalchemy import or_
from sqlalchemy.orm import lazyload, load_only, selectinload

from models import SubClient


def _number(value):
    return format(Decimal(str(value)).normalize(), 'f') if value not in (None, '') else None


def _line(project, rate, direction, unit, pricing=''):
    tax = rate.get('tax_prices') or {}
    excl = _number(tax.get('unit_price_excl_tax'))
    incl = _number(tax.get('unit_price_incl_tax'))
    amount = _number(rate.get('amount')) if excl is None and incl is None else None
    if excl is None and incl is None and amount is None and not pricing:
        return None
    return dict(project_id=str(project.id), order_no=project.order_no,
                project_name=project.project_name or '', direction=direction, unit=unit,
                currency=rate.get('currency') or 'CNY', excl_tax=excl, incl_tax=incl,
                amount=amount, pricing=pricing)


def _projects(db, model, client_id, sub_client_id):
    # 旧项目可能只存了子客户 ID。若同时有母客户 ID，必须与子客户实际归属一致。
    return db.query(model).join(SubClient, SubClient.id == model.sub_client_id).filter(
        SubClient.parent_client_id == client_id, model.sub_client_id == sub_client_id,
        or_(model.client_id.is_(None), model.client_id == client_id),
    ).order_by(model.created_at.desc().nulls_last(), model.order_no.desc())


def _interpretation_rows(db, client_id, sub_client_id):
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance
    from interpretation_models import InterpretationProject as Project

    query = _projects(db, Project, client_id, sub_client_id).join(
        Finance, Finance.project_id == Project.id,
    ).with_entities(Project.id, Project.order_no, Project.project_name,
                    Finance.payload['rates'].label('rates'),
                    Finance.payload['settlement']['pricing_mode'].as_string().label('mode'))
    for project in query:
        if project.mode == 'fixed':
            continue
        for rate in project.rates or []:
            unit = rate.get('unit') or '天'
            if unit in ('天', '半天') and rate.get('hours'):
                unit += f"（{_number(rate['hours'])}小时）"
            yield _line(project, rate, rate.get('direction') or '口译', unit)


def _annotation_label(rate):
    from annotation_schemas import ANNOTATION_PROJECT_TYPE_LABELS

    kind = rate.get('project_type')
    title = ANNOTATION_PROJECT_TYPE_LABELS.get(kind, kind)
    direction = rate.get('direction')
    if not title:
        return ANNOTATION_PROJECT_TYPE_LABELS.get(direction, direction) or '标注'
    if not direction or direction == kind:
        return title
    return direction if title in direction else f'{title} · {direction}'


def _recruitment_pricing(project, payload, rate):
    from recruitment_salary_pricing import terms

    if not payload.get('salary_pricing'):
        return ''
    values = terms(payload, rate)
    period, factor = values['salary_period'], values['salary_multiplier']
    if not rate.get('salary_group') and period is None and factor is None:
        # 旧版项目直接保存年薪百分数、月薪倍数。
        if project.service_fee_type == 'annual_salary_rate' and project.service_fee_rate is not None:
            return f'年薪的 {_number(project.service_fee_rate)}%'
        factor = project.service_fee_multiplier
    if factor is None:
        return ''
    if period == 'annual':
        return f'年薪的 {_number(Decimal(str(factor)) * 100)}%'
    return f'月薪的 {_number(factor)} 倍'


def _business_rows(db, client_id, sub_client_id, module):
    from business_finance import initial, normalized, raw_records
    from project_customer_finance import MODELS, AnnotationProjectPriceItem as Price

    model = MODELS[module]
    columns = [model.id, model.order_no, model.project_name]
    query = _projects(db, model, client_id, sub_client_id).options(lazyload('*'))
    if module == 'annotation':
        from customer_annotation_rate_sync import UNIT_ALIASES
        units = {value: name for name, value in UNIT_ALIASES.items()}
        query = query.options(selectinload(model.price_items).options(
            selectinload(Price.tax_record), selectinload(Price.source_language), selectinload(Price.target_language)))
    elif module == 'development':
        columns.append(model.project_subtype)
    else:
        columns.extend([model.position_title, model.service_fee_type, model.service_fee_amount,
                        model.service_fee_currency, model.service_fee_rate, model.service_fee_multiplier,
                        model.headcount_min, model.headcount_max])
        query = query.options(selectinload(model.tax_record))
    projects = query.options(load_only(*columns)).all()
    # records() 会套入母客户参考价。只读取最新项目财务快照，无快照时使用项目原值。
    stored = raw_records(db, module, projects)
    for project in projects:
        payload = stored.get(project.id) or {}
        if 'rates' not in payload:
            fallback = initial(module, project)
            if module == 'recruitment':
                # “其他”或空白收费方式仍可能已单独登记税价，不能当作薪资计价清空。
                fallback.pop('salary_pricing', None)
            elif module == 'annotation':
                for item, rate in zip(project.price_items, fallback['rates']):
                    if item.unit:
                        rate['unit'] = item._normalize_display_unit()
            payload = {**fallback, **payload}
        setting = payload.get('settlement') or {}
        if setting.get('pricing_mode') == 'fixed':
            continue
        payload = {**payload, 'settlement': setting}
        if module == 'recruitment':
            if payload.get('salary_pricing') is None:
                payload['salary_pricing'] = project.service_fee_type in ('annual_salary_rate', 'monthly_salary_multiple')
            if payload['salary_pricing'] and not payload['rates']:
                payload['rates'] = [{'currency': project.service_fee_currency or 'CNY'}]
        for rate in normalized(module, project, payload)['rates']:
            if module == 'annotation':
                unit = rate.get('unit') or '个'
                yield _line(project, rate, _annotation_label(rate), units.get(unit, unit))
            elif module == 'development':
                yield _line(project, rate, rate.get('direction') or project.project_subtype, rate.get('unit') or '项')
            else:
                direction = project.position_title or rate.get('direction') or '招聘服务费'
                yield _line(project, rate, direction, rate.get('unit') or '人',
                            _recruitment_pricing(project, payload, rate))


def read_project_rates(db, client_id, sub_client_id, module):
    """按登记时间从新到旧显示项目。单价、税价和薪资计价保留各自的单位及币种。"""
    if module == 'interpretation':
        rows = _interpretation_rows(db, client_id, sub_client_id)
    elif module in ('annotation', 'recruitment', 'development'):
        rows = _business_rows(db, client_id, sub_client_id, module)
    else:
        raise ValueError('仅支持口译、标注、招聘及开发/AI项目')
    return [row for row in rows if row is not None]
