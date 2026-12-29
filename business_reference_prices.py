"""标注、招聘客户参考价与财务项目双向同步；不改验收量、调价和单据快照。"""
from typing import Literal
from copy import deepcopy
from decimal import Decimal
from uuid import UUID
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from models import Client, SubClient
from tax_prices import reference_tax_prices


def client_id(project):
    return project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)


def key(module, row, payload=None):
    direction = (row.get('direction') or '').strip()
    unit = row.get('unit') or ''
    if module == 'annotation':
        from annotation_schemas import ANNOTATION_PROJECT_TYPE_LABELS
        from customer_annotation_rate_sync import UNIT_ALIASES
        direction = row.get('project_type') or next((code for code, label in ANNOTATION_PROJECT_TYPE_LABELS.items() if label == direction), direction)
        unit = {'个':'item','项':'project'}.get(unit,UNIT_ALIASES.get(unit, unit))
    salary = bool((payload or {}).get('salary_pricing')) if module == 'recruitment' else False
    from recruitment_salary_pricing import terms
    values=terms(payload or {},row)
    variant=str(Decimal(str(values['salary_multiplier'])).normalize()) if salary and row.get('salary_group') and values['salary_multiplier'] is not None else None
    base=(direction,row.get('currency','CNY'),unit,salary,values['salary_period'] if salary else None,variant)
    return base+tuple(str(row.get(field) or '') for field in ('source_language_id','target_language_id')) if module=='annotation' else base+(row.get('project_subtype') or None,)


def library(db, module, uid):
    import interpretation_customer_finance as oral
    if module == 'annotation':
        from customer_annotation_rate_sync import library as annotation_library
        rows, version = annotation_library(db, uid)
        return dict(version=version, items=annotation_items(rows))
    stored = oral.record(db, 'client', uid)
    return deepcopy((stored.payload if stored else {}).get('_recruitment_reference_prices') or {'version': 0, 'items': []})


def annotation_items(rows):
    return [dict(direction=row.project_type, amount=str(row.amount), currency=row.currency,
        unit=row.unit, tax_prices=row.tax_prices,source_language_id=str(getattr(row,'source_language_id',None) or '') or None,
        target_language_id=str(getattr(row,'target_language_id',None) or '') or None) for row in rows]


def batch_references(db,module,clients,needed):
    if module == 'development':
        return {uid: [] for uid in needed}
    from interpretation_settlement_settings import preload_settings
    from annotation_scoped_rates import KEY,merge_rows
    key=KEY if module=='annotation' else '_recruitment_reference_prices'
    saved=preload_settings(db,module,clients,extra=key if needed else None)
    if not needed:
        return {}
    if module=='recruitment':
        return {uid:saved.get(uid,{}).get('items',[]) for uid in needed}
    from customer_annotation_rates import CustomerAnnotationRate
    base={uid:[] for uid in needed}
    for row in db.query(CustomerAnnotationRate).filter(CustomerAnnotationRate.client_id.in_(needed)):
        base[row.client_id].append(row)
    cache=db.info.setdefault('annotation_scoped_rate_cache',{})
    result={}
    for uid in needed:
        overrides=cache.setdefault(uid,saved.get(uid,{}))
        rows=merge_rows(uid,base[uid],overrides)
        result[uid]=annotation_items(sorted(rows,key=lambda r:str(r.id)))
    return result


def apply(module, payload, refs):
    result = deepcopy(payload)
    if module == 'annotation' and result.get('aggregate_children', True) and result.get('_has_children'):
        return result
    for row in result.get('rates', []):
        if row.get('dispatch_salary') or (module=='recruitment' and not result.get('salary_pricing') and row.get('salary_candidate_ids')):continue
        matches = [ref for ref in refs if key(module, row, result) == key(module, ref, ref)]
        if len(matches) != 1:
            continue
        ref = matches[0]
        def number(value):return Decimal(str(value)) if value is not None else None
        if ref.get('salary_pricing'):
            target=row if row.get('salary_group') else result
            if number(target.get('salary_multiplier'))!=number(ref.get('salary_multiplier')):
                target['salary_multiplier']=ref.get('salary_multiplier')
            continue  # 实际薪资、据此计算的单价及本项目税价不进入薪资倍数参考库。
        same=number(row.get('amount'))==number(ref.get('amount')) and all(number((row.get('tax_prices') or {}).get(name))==number((ref.get('tax_prices') or {}).get(name)) for name in ('unit_price_excl_tax','unit_price_incl_tax'))
        if not same:row['amount'] = ref.get('amount')
        # 单价税口径同步；项目独立填写的总价继续保留。
        totals = {name: value for name, value in (row.get('tax_prices') or {}).items() if name.startswith('total_')}
        tax = reference_tax_prices(ref.get('tax_prices'))
        if not same:row['tax_prices'] = {**(tax or {}), **totals} if tax is not None or any(v is not None for v in totals.values()) else None
        if ref.get('salary_pricing') and number(result.get('salary_multiplier'))!=number(ref.get('salary_multiplier')):
            result['salary_multiplier'] = ref.get('salary_multiplier')
    return result


def defaults(db, module, project, payload):
    if module == 'development':
        return payload
    uid = client_id(project)
    return apply(module, payload, library(db, module, uid)['items']) if uid else payload


def propagate(db, user, module, uid):
    import business_finance as finance
    Model = finance.source.MODELS[module]
    refs = library(db, module, uid)['items']
    projects = finance.source.project_query(db, module).outerjoin(SubClient, Model.sub_client_id == SubClient.id).filter(
        func.coalesce(Model.client_id, SubClient.parent_client_id) == uid).order_by(Model.id).with_for_update(of=Model).all()
    for project in projects:
        old = finance.record(db, module, project.id)
        stored=finance.latest(db,module,project.id)
        original=deepcopy(stored.after['_ledger'] if stored else finance.initial(module,project))
        if module == 'annotation' and old.payload.get('aggregate_children', True) and db.query(Model.id).filter_by(parent_project_id=project.id).first():
            continue
        updated = apply(module, original, refs)
        if updated != original:
            finance.append(db, module, project, updated, user)


def save_library(db, user, module, uid, items, version, *, merge=False):
    import interpretation_customer_finance as oral
    from customer_finance_sync import store_oral
    if not db.query(Client).filter_by(id=uid).with_for_update().first():
        raise HTTPException(404, '客户不存在')
    old = library(db, module, uid)
    if str(version) != str(old['version']):
        raise HTTPException(409, '客户参考价已变化，请刷新后重试')
    if len({key(module, row, row) for row in items}) != len(items):
        raise HTTPException(422, '同收费类型、币种、单位及计价方式的参考价不能重复')
    if module == 'annotation':
        from customer_annotation_rates import CustomerAnnotationRate, RateInput
        from annotation_progress_time import business_now
        for item in items:
            k = key(module, item)
            values = RateInput(project_type=k[0],currency=k[1],unit=k[2],amount=item['amount'],tax_prices=item.get('tax_prices'),source_language_id=item.get('source_language_id'),target_language_id=item.get('target_language_id'))
            if values.source_language_id:
                from annotation_scoped_rates import rows as scoped_rows,save
                previous=next((row for row in scoped_rows(db,uid) if key(module,dict(project_type=row.project_type,currency=row.currency,unit=row.unit,source_language_id=getattr(row,'source_language_id',None),target_language_id=getattr(row,'target_language_id',None)))==k),None)
                save(db,user,uid,values.model_dump(mode='json'),previous.id if previous else None,previous.revision if previous else None)
                continue
            row = db.query(CustomerAnnotationRate).filter_by(client_id=uid, project_type=k[0], currency=k[1], unit=k[2]).first()
            if row is None:
                row = CustomerAnnotationRate(client_id=uid, revision=0)
                db.add(row)
            for name, value in values.model_dump(exclude={'source_language_id','target_language_id'}).items():
                setattr(row, name, reference_tax_prices(value) if name == 'tax_prices' else value)
            row.revision += 1
            row.updated_by, row.updated_at = user.id, business_now()
        db.flush()
    else:
        combined = {key(module, row, row): row for row in old['items']} if merge else {}
        combined.update({key(module, row, row): {**row, 'tax_prices': reference_tax_prices(row.get('tax_prices'))} for row in items})
        if len(combined) > 100:
            raise HTTPException(422, '客户参考价最多100项')
        stored = oral.record(db, 'client', uid)
        payload = deepcopy(stored.payload if stored else {})
        payload['_recruitment_reference_prices'] = dict(version=int(old['version']) + 1, items=list(combined.values()))
        store_oral(db, user, 'client', uid, payload, stored)
    propagate(db, user, module, uid)
    return library(db, module, uid)


def project_saved(db, user, module, project, before, payload):
    if module == 'development':
        return
    uid = client_id(project)
    if module=='recruitment' and not payload.get('salary_pricing') and any(rate.get('dispatch_salary') or rate.get('salary_candidate_ids') for rate in payload.get('rates',[])):return
    if not uid or before.get('rates') == payload.get('rates') and all(before.get(k) == payload.get(k) for k in ('salary_pricing', 'salary_period', 'salary_multiplier')):
        return
    from annotation_schemas import ANNOTATION_PROJECT_TYPE_LABELS
    old = library(db, module, uid)
    references={key(module,row,row):row for row in old['items']}
    items = []
    for row in payload.get('rates', []):
        k = key(module, row, payload)
        if module == 'annotation' and (k[0] not in ANNOTATION_PROJECT_TYPE_LABELS or row.get('amount') is None or Decimal(str(row['amount'])) <= 0):
            continue
        salary = module == 'recruitment' and payload.get('salary_pricing')
        from recruitment_salary_pricing import terms
        salary_values=terms(payload,row)
        if salary and salary_values['salary_multiplier'] is None or not salary and row.get('amount') is None:
            continue
        item = {**row, 'tax_prices': reference_tax_prices(row.get('tax_prices'))}
        item.pop('quantity', None)
        item.pop('salary_candidate_ids',None)
        if module == 'recruitment':
            item.update(salary_pricing=payload.get('salary_pricing'),salary_period=salary_values['salary_period'],salary_multiplier=salary_values['salary_multiplier'])
            if salary:item.update(amount=None,tax_prices=None,salary_basis=None)
        previous=references.get(k)
        def number(value):return Decimal(str(value)) if value is not None else None
        if previous and all(number(previous.get(name))==number(item.get(name)) for name in ('amount','salary_multiplier')) and all(number((previous.get('tax_prices') or {}).get(name))==number((item.get('tax_prices') or {}).get(name)) for name in ('unit_price_excl_tax','unit_price_incl_tax')):
            continue
        items.append(item)
    if items:
        items=list({key(module,row,row):row for row in items}.values())
        save_library(db, user, module, uid, items, old['version'], merge=True)


class ReferencePrice(BaseModel):
    project_subtype: Literal['全职外派','兼职猎头','全职猎头'] | None = None
    salary_group: bool = False
    direction: str = Field(min_length=1,max_length=500)
    amount: Decimal | None = Field(default=None,ge=0,max_digits=18,decimal_places=6)
    currency: str = Field(default='CNY',pattern=r'^[A-Z]{3}$')
    unit: str = Field(default='人',min_length=1,max_length=30)
    salary_pricing: bool = False
    salary_period: str = Field(default='monthly',pattern=r'^(monthly|annual)$')
    salary_multiplier: Decimal | None = Field(default=None,ge=0,max_digits=14,decimal_places=6)
    tax_prices: dict | None = None


class LibraryWrite(BaseModel):
    version: int = Field(ge=0)
    items: list[ReferencePrice] = Field(default_factory=list, max_length=100)


def install(router):
    from fastapi import Depends
    from database import get_db
    from routers.auth import get_current_user
    from customer_finance_sync import require
    @router.get('/recruitment/customer/{uid}/reference-prices')
    def read(uid: UUID, db=Depends(get_db), user=Depends(get_current_user)):
        require(db, user, 'clients:read')
        if not db.get(Client, uid):raise HTTPException(404, '客户不存在')
        return library(db, 'recruitment', uid)

    @router.put('/recruitment/customer/{uid}/reference-prices')
    def write(uid: UUID, data: LibraryWrite, db=Depends(get_db), user=Depends(get_current_user)):
        from business_finance import Price
        require(db, user, 'clients:write')
        items = []
        for reference in data.items:
            row=reference.model_dump(mode='json')
            price = Price.model_validate({key: value for key, value in row.items() if key in Price.model_fields})
            salary = bool(row.get('salary_pricing'))
            period = row.get('salary_period', 'monthly')
            multiplier = row.get('salary_multiplier')
            if not price.direction.strip() or period not in ('monthly', 'annual') or salary and (multiplier is None or not Decimal(str(multiplier)).is_finite() or Decimal(str(multiplier)) < 0):
                raise HTTPException(422, '请补全有效的职位、薪资类型及倍数')
            if not salary and price.amount is None:raise HTTPException(422, '请填写参考单价')
            item={**price.model_dump(mode='json', exclude={'quantity'}), 'salary_pricing': salary, 'salary_period': period, 'salary_multiplier': str(multiplier) if salary else None,'salary_group':row.get('salary_group',False)}
            if salary:item.update(amount=None,tax_prices=None,salary_basis=None)
            items.append(item)
        try:
            result = save_library(db, user, 'recruitment', uid, items, data.version)
            db.commit()
            return result
        except Exception:
            db.rollback()
            raise
