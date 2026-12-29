"""客户拆分只迁移当前档案的设置。单据、项目价格、收款和历史快照不随设置改写。"""
from collections import defaultdict
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json
from urllib.parse import unquote
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, inspect, or_, select, union_all

from annotation_progress_time import business_datetime
import annotation_scoped_rates as scoped
import customer_annotation_rates as annotation
import customer_translation_rates as translation
import customer_statement_workspace as statements
import interpretation_customer_finance as oral
import translation_quantity_basis as basis
from customer_contracts import CustomerContract, DevelopmentContract, contract_model
from customer_finance_settings import MODULES, INVOICE, STATEMENT, SUBJECTS
from customer_finance_sync import store_oral
from customer_statement_defaults import CustomerStatementDefault, CustomerTranslationFinanceDefault
from customer_statements import CustomerStatementPreference
from invoice_parties import ClientInvoiceProfile, InvoiceParty, INVOICE_TYPES, SUBJECTS as COMPANIES
from routers import auth
from routers.auth import require_permission
from statement_subject_sync import KEY as SUBJECT_DEFAULTS
from translation_rate_matching import unit as metric_unit


_PROFILES = {'all': '_all_settlement_settings', 'interpretation': '_oral_settlement_settings',
             'annotation': '_annotation_settlement_settings', 'recruitment': '_recruitment_settlement_settings', 'development': '_development_settlement_settings'}
_RECRUIT = '_recruitment_reference_prices'
_FIELDS = {
    'payment_method': ('结算模式', 'preference_notes', 'payment_method'),
    STATEMENT: ('对账单主体', 'preference_notes', STATEMENT),
    INVOICE: ('发票主体', 'preference_notes', INVOICE),
    'quotation_required': ('是否需报价单', 'document_notes', 'quotation'),
    'statement_required': ('是否需对账单', 'document_notes', 'statement'),
    'invoice_required': ('是否需发票', 'document_notes', 'invoice'),
    'tax_mode': ('计费口径', 'preference_notes', 'tax_mode'),
}
_LABELS = {'individual': '逐笔独立结算', 'monthly': '多单合并结算', 'statement': '多单合并结算',
           'special': '特殊结算', 'sub_client': '子客户结算', 'incl_tax': '含税', 'excl_tax': '不含税',
           True: '是', False: '否', **{k: v[0] for k, v in COMPANIES.items()}}
_UNITS = {'word': '字词', 'thousand_words': '千字', 'hour': '小时', 'work_hour': '工时',
          'effective_hour': '有效小时', 'day': '天', 'occurrence': '次', 'item': '个',
          'second': '秒', 'minute': '分钟', 'page': '页', 'image': '张', 'project': '项',
          'pages': '页', 'documents': '份', 'words': '字', 'characters_no_spaces': '字符（不计空格）',
          'foreign_words': '外文单词', 'cjk_chars_korean_words': '中文字符和朝鲜语单词',
          'minutes': '分钟', 'hours': '小时'}


def _filled(value):
    return value is not None and str(value).strip() != ''


def _join(*values):
    return ' · '.join(str(v).strip() for v in values if _filled(v))


def _unit_text(row, project_units=()):
    metric = row.get('unit') or row.get('metric')
    if not metric:
        return ''
    if metric == 'customer_auto':
        units = sorted(project_units) or [row.get('quantity_metric')]
    else:
        units = [metric_unit(metric)]
    size = row.get('unit_size')
    prefix = format(Decimal(str(size)).normalize(), 'f') + ' ' if size else ''
    names = [prefix + _UNITS.get(unit, unit) for unit in units if unit]
    if len(names) > 1:
        return '项目单位不同（' + '、'.join(names) + '）'
    return names[0] if names else ''


def _price(row, project_units=()):
    prices = row.get('tax_prices') or {}
    parts = [f'{label} {prices[k]}' for k, label in (('unit_price_excl_tax', '不含税'),
             ('unit_price_incl_tax', '含税')) if _filled(prices.get(k))]
    if row.get('salary_pricing') and _filled(row.get('salary_multiplier')):
        parts.append(('年薪' if row.get('salary_period') == 'annual' else '月薪') + ' × ' + str(row['salary_multiplier']))
    return _join(row.get('project_subtype'), row.get('direction') or row.get('language_pair') or row.get('project_type'),
                 row.get('language_display'), '、'.join(parts) or row.get('amount'), row.get('currency'),
                 _unit_text(row, project_units),
                 f"{row['hours']} 小时" if row.get('hours') else None)


def _project_units(db, client_id, rates):
    """旧参考价只有自动口径。用当前同一客户、方向及单价的订单核对单位，不写回参考价。"""
    from models import TranslationProject as Project, TranslationSubOrder as SubOrder, TranslationSubOrderChargeItem as Charge
    from pricing_scope_metadata import read_many
    from translation_duration_metrics import TranslationDurationMetric
    from word_count_models import WordCountMetric

    def signature(direction, currency, size, amount):
        return ((direction or '').strip().casefold(), currency, size or 1, amount)

    by_price = defaultdict(list)
    for rate in rates:
        if rate.metric == 'customer_auto':
            by_price[signature(rate.language_pair, rate.currency, rate.unit_size, rate.amount)].append(rate)
    if not by_price:
        return {}
    charges = db.query(Charge, SubOrder.language_pair, Project.language_pair).select_from(Charge).outerjoin(
        SubOrder, Charge.sub_order_id == SubOrder.id
    ).join(Project, Project.id == func.coalesce(Charge.translation_project_id, SubOrder.parent_project_id)).filter(
        Project.client_id == client_id, Project.sub_client_id.is_(None), Project.annotation_migrated_at.is_(None),
        Charge.pricing_mode == 'metric', Charge.item_name != '财务信息',
    ).all()
    ids = [c.id for c, _, _ in charges]
    metadata = translation.metadata(db, ids)
    scopes = read_many(db, 'translation_charge', ids)
    modes = basis.metadata(db, ids)
    matrices = defaultdict(lambda: defaultdict(dict))
    automatic = [c for c, _, _ in charges if modes.get(c.id) == 'customer_auto']
    if automatic:
        project_ids = {c.translation_project_id for c in automatic if c.translation_project_id}
        sub_ids = {c.sub_order_id for c in automatic if c.sub_order_id}
        def counts(model):
            return select(model.project_id, model.sub_order_id, model.dimension, model.metric_type,
                          model.count_value).where(model.dimension.in_(('customer', 'company')),
                or_(model.project_id.in_(project_ids), model.sub_order_id.in_(sub_ids)))
        query = counts(WordCountMetric)
        if inspect(db.connection()).has_table(TranslationDurationMetric.__tablename__):
            query = union_all(query, counts(TranslationDurationMetric))
        for pid, sid, dimension, metric, count in db.execute(query):
            matrices[pid or sid][dimension][metric] = count
    result = defaultdict(set)
    for charge, sub_pair, parent_pair in charges:
        link = metadata.get(charge.id)
        direction = (link.language_pair if link else None) or sub_pair or parent_pair
        key = signature(direction, charge.currency, charge.unit_size, translation.order_unit_amount(charge))
        scope = scopes.get(charge.id) or {}
        if scope.get('needs_price_review') or key not in by_price:
            continue
        unit = metric_unit(modes.get(charge.id, charge.metric_type),
                           matrices.get(charge.translation_project_id or charge.sub_order_id))
        if not unit:
            continue
        for rate in by_price[key]:
            if link and link.reference_id and link.reference_id != rate.id:
                continue
            if rate.project_subtype and rate.project_subtype != scope.get('project_subtype'):
                continue
            if any(rate.tax_prices and rate.tax_prices.get(field) is not None
                   and Decimal(rate.tax_prices[field]) != getattr(charge, field)
                   for field in ('unit_price_excl_tax', 'unit_price_incl_tax')):
                continue
            result[rate.id].add(unit)
    return result


class _Profile:
    def __init__(self, db, uid, lock, tables):
        self.db, self.uid = db, uid

        def rows(model):
            if model.__tablename__ not in tables:
                return []
            q = db.query(model).filter_by(client_id=uid)
            if model is translation.CustomerTranslationRate:
                q = translation.scoped_rates(db, uid).filter(translation.CustomerTranslationRate.active.is_(True))
            if lock:
                q = q.with_for_update(of=model).populate_existing()
            return q.order_by(model.id).all() if hasattr(model, 'id') else q.all()

        def one(model):
            return next(iter(rows(model)), None)

        self.finance = one(oral.InterpretationCustomerFinance)
        self.payload = deepcopy(self.finance.payload if self.finance else {})
        self.ws = one(statements.StatementWorkspace)
        self.workspace = deepcopy(self.ws.payload if self.ws else statements.empty_payload())
        self.invoice = one(ClientInvoiceProfile)
        self.invoice_data = deepcopy(self.invoice.data if self.invoice else {})
        self.contracts = [*rows(CustomerContract), *rows(DevelopmentContract)]
        self.tax = one(CustomerStatementPreference)
        self.defaults = one(CustomerTranslationFinanceDefault)
        self.required = one(CustomerStatementDefault)
        self.translation = rows(translation.CustomerTranslationRate)
        self.annotation = scoped.merge_rows(uid, rows(annotation.CustomerAnnotationRate), self.payload.get(scoped.KEY) or {})
        self.profiles = {m: (self.payload.get(key) or {}).get('customer') or {} for m, key in _PROFILES.items()}
        self.shared = self.profiles['all']
        self.automatic = set()
        # 历史笔译配置曾由项目反写。按字段查最后一次设置的来源，忽略纯项目同步的默认值。
        history = translation.CustomerTranslationRateHistory
        if (self.defaults or self.required) and history.__tablename__ in tables:
            latest = {}
            for origin, after in db.query(history.origin, history.after_snapshot).filter(
                    history.client_id == uid, history.origin.in_(['document_defaults_project', 'document_defaults_client'])
            ).order_by(history.created_at.desc(), history.id.desc()):
                for name in after:
                    latest.setdefault('statement_required' if name == 'statement_default' else name, origin)
            self.automatic = {key for key, origin in latest.items() if origin == 'document_defaults_project'}
        manual = self.shared.get('_manual') or {}
        self.automatic.difference_update(manual)
        if self.tax and (self.tax.revision == self.shared.get('_translation_auto_tax_revision')
                         or ('tax_mode' in manual and not self.shared.get('tax_mode'))
                         or (self.automatic and not self.tax.tax_included and 'tax_mode' not in manual)):
            self.automatic.add('tax_mode')
        if STATEMENT not in manual and any(STATEMENT in p.get('_project_defaults', ()) for p in self.profiles.values()):
            self.automatic.add(STATEMENT)
            if not self.shared.get('_subjects_independent') and (manual.get(INVOICE) or {}).get('kind') == 'linked':
                self.automatic.add(INVOICE)

    def _settings(self):
        # 同一个选择在共用 JSON、旧的分业务配置和笔译表各有副本，必须一起处理。
        keys = ('payment_method', 'quotation_required', 'invoice_required')
        values = {key: getattr(self.defaults, key, None) for key in keys}
        values['statement_required'] = {'required': True, 'not_required': False}.get(
            getattr(self.required, 'choice', None))
        if self.tax:
            values['tax_mode'] = 'incl_tax' if self.tax.tax_included else 'excl_tax'
        values[STATEMENT] = (self.workspace.get(SUBJECT_DEFAULTS) or {}).get('client')
        values[INVOICE] = getattr(self.invoice, 'subject_key', None)
        for field, (label, group, note) in _FIELDS.items():
            result = {}
            for module, profile in self.profiles.items():
                manual = (profile.get('_manual') or {}).get(field)
                if field in profile.get('_project_defaults', ()) and not manual:
                    continue
                value = profile.get(field)
                text = (profile.get(group) or {}).get(note)
                if field in self.automatic and (not manual or manual.get('kind') == 'linked'):
                    value, manual = None, None
                if _filled(value) or _filled(text):
                    result[module] = dict(value=value, note=text, manual=manual)
            if field not in self.automatic and _filled(values.get(field)):
                result['translation'] = dict(value=values[field])
            if field == INVOICE and self.invoice_data.get('_subject_keys') and field not in self.automatic:
                result['subjects'] = self.invoice_data['_subject_keys']
            if result:
                yield field, result

    def entries(self, units=None):
        result = []

        def add(key, section, label, value, raw):
            if value:
                result.append(dict(key='finance:' + key, section='财务信息 · ' + section,
                                   label=label, value=value, raw=raw))

        settings = dict(self._settings())
        for field, (label, _, _) in _FIELDS.items():
            if field == INVOICE:
                continue
            keys = SUBJECTS if field == STATEMENT else (field,)
            raw = {k: settings[k] for k in keys if k in settings}
            lines = []
            for k, parts in raw.items():
                seen = set()
                for module, part in parts.items():
                    if module == 'subjects':
                        text = '、'.join(_LABELS.get(v, v) for v in part)
                    else:
                        text = _join(_LABELS.get(part.get('value'), part.get('value')), part.get('note'))
                    if text and text not in seen:
                        seen.add(text)
                        lines.append(_join(_FIELDS[k][0] if k in SUBJECTS else None,
                                           MODULES.get(module) if len(seen) > 1 else None, text))
            if field == STATEMENT and raw:
                raw['link'] = {k: self.shared.get(k) for k in ('_subject_leader', '_subjects_independent')}
            add('setting:' + field, '客户结算设置', '对账单主体与发票主体' if field == STATEMENT else label,
                '；'.join(lines), raw)
        for module, label in MODULES.items():
            value = (self.workspace.get('collection_terms') or {}).get('value') if module == 'translation' else (
                self.profiles[module].get('collection_terms'))
            add('terms:' + module, '客户付款账期', label, _join(value), value)

        if self.invoice:
            # 多个买方以 buyer_index 关联，保留整组的原始次序。
            buyer = {k: v for k, v in self.invoice_data.items() if k in InvoiceParty.model_fields or k in
                     ('_parties', '_invoice_type')}
            parties = buyer.get('_parties') or [buyer]
            titles = [_join(*(p.get(k) for k in InvoiceParty.model_fields)) for p in parties]
            kind = INVOICE_TYPES.get(buyer.get('_invoice_type')) or {'normal': '普票', 'special': '专票'}.get(
                self.invoice.invoice_kind)
            add('buyer', '发票', '客户开票资料', _join(*titles, kind),
                dict(data=buyer, kind=self.invoice.invoice_kind, revision=self.invoice.revision))
        for row in self.contracts:
            files = [unquote(f.partition('&name=')[2]) or f'附件 {i}' for i, f in enumerate(row.files or [], 1)]
            add('contract:' + row.module, '客户合同', MODULES[row.module] + '合同', _join(row.path, *files),
                dict(path=row.path, files=row.files, revision=row.revision, id=str(row.id)))
        for row in self.translation:
            data = translation.serialize(row)
            add('translation:' + str(row.id), '客户单价', '笔译', _price(data, (units or {}).get(row.id, ())), data)
        for row in self.annotation:
            data = {**annotation.serialize(row), **scoped.language_fields(self.db, row)}
            add('annotation:' + str(row.id), '客户单价', '标注', _price(data), data)
        rates = self.payload.get('rates') or []
        if self.payload.get('has_overtime') and self.payload.get('overtime'):
            # 加班费可能按基础单价下标计算，不拆开关联的单价。
            add('interpretation:group', '客户单价', '口译与加班费', _join(*map(_price, rates), '含加班费'),
                dict(rates=rates, overtime=self.payload['overtime']))
        else:
            for i, row in enumerate(rates):
                add(f'interpretation:{i}', '客户单价', '口译', _price(row), row)
        for i, row in enumerate((self.payload.get(_RECRUIT) or {}).get('items') or []):
            add(f'recruitment:{i}', '客户单价', '招聘', _price(row), row)
        add('oral_note', '客户单价', '口译说明', _join(self.payload.get('explanation')), self.payload.get('explanation'))
        return result


def items(db, client, user, *, lock=False):
    require_permission('clients:read')(user, db)
    profile = _Profile(db, client.id, lock, set(inspect(db.connection()).get_table_names()))
    units = {}
    if any(r.metric == 'customer_auto' for r in profile.translation) and auth.user_has_permission(db, user.id, 'projects:read'):
        units = _project_units(db, client.id, profile.translation)
    return profile.entries(units)


def _take(values, key, keep):
    """双选时新客户独立持有副本，只有单独分给新客户的字段才从原档案移除。"""
    return deepcopy(values[key]) if keep else values.pop(key)


def _setting_fields(keys):
    fields = {key.split(':')[1] for key in keys if key.startswith('setting:')}
    if STATEMENT in fields:
        fields.add(INVOICE)
    return fields


def _move_settings(old, new, keys, shared, user, stamp):
    fields = _setting_fields(keys)
    copied = _setting_fields(shared)
    if STATEMENT in fields:
        source = old.workspace.get(SUBJECT_DEFAULTS, {})
        if source.get('client') and STATEMENT not in old.automatic:
            new.workspace[SUBJECT_DEFAULTS] = {'client': _take(source, 'client', STATEMENT in copied)}
    if 'terms:translation' in keys:
        terms = old.workspace['collection_terms']
        new.workspace['collection_terms'] = {**deepcopy(terms), 'revision': 1}
        if 'terms:translation' not in shared:
            old.workspace['collection_terms'] = dict(value='', revision=terms.get('revision', 0) + 1,
                updated_at=stamp.isoformat(), actor_name=user.full_name or user.username)

    if old.invoice and (INVOICE in fields or 'buyer' in keys):
        source = old.invoice
        destination = ClientInvoiceProfile(client_id=new.uid, revision=1, data={}, updated_by=user.id, updated_at=stamp)
        if INVOICE in fields and INVOICE not in old.automatic:
            destination.subject_key = source.subject_key
            if INVOICE not in copied:
                source.subject_key = None
            if '_subject_keys' in old.invoice_data:
                new.invoice_data['_subject_keys'] = _take(old.invoice_data, '_subject_keys', INVOICE in copied)
        if 'buyer' in keys:
            destination.invoice_kind = source.invoice_kind
            if 'buyer' not in shared:
                source.invoice_kind = None
            for name in (*InvoiceParty.model_fields, '_parties', '_invoice_type'):
                if name in old.invoice_data:
                    new.invoice_data[name] = _take(old.invoice_data, name, 'buyer' in shared)
        if new.invoice_data or destination.subject_key or destination.invoice_kind:
            destination.data = new.invoice_data
            old.db.add(destination)
        if source.data != old.invoice_data or old.db.is_modified(source):
            source.data = old.invoice_data
            source.revision += 1
            source.updated_by, source.updated_at = user.id, stamp

    # 旧笔译财务表的布尔列不可为空，未填写用共享快照的自动版本标记。
    changed = {}
    for key in fields.intersection(('payment_method', 'quotation_required', 'invoice_required')):
        if key not in old.automatic and getattr(old.defaults, key, None) is not None:
            changed[key] = getattr(old.defaults, key)
            if key not in copied:
                setattr(old.defaults, key, None)
    if changed:
        old.db.add(CustomerTranslationFinanceDefault(client_id=new.uid, **changed))
    if 'statement_required' in fields - old.automatic and old.required and old.required.choice != 'unknown':
        old.db.add(CustomerStatementDefault(client_id=new.uid, choice=old.required.choice,
                                            updated_by=user.id, updated_at=stamp))
        if 'statement_required' not in copied:
            old.required.choice = 'unknown'
            old.required.updated_by, old.required.updated_at = user.id, stamp
        changed['statement_required'] = True
    if old.tax and ('tax_mode' in fields or changed):
        auto = 'tax_mode' in old.automatic
        take_tax = 'tax_mode' in fields and not auto
        old.db.add(CustomerStatementPreference(client_id=new.uid, revision=1, tax_included=take_tax and old.tax.tax_included,
                                               updated_by=user.id, updated_at=stamp))
        move_tax = take_tax and 'tax_mode' not in copied
        if move_tax or changed.keys() - copied:
            old.tax.revision += 1
            old.tax.updated_by, old.tax.updated_at = user.id, stamp
            if move_tax:
                old.tax.tax_included = False
            if move_tax or auto:
                old.profiles['all']['_translation_auto_tax_revision'] = old.tax.revision
                old.payload.setdefault(_PROFILES['all'], {})['customer'] = old.profiles['all']
        if not take_tax:
            new.profiles['all']['_translation_auto_tax_revision'] = 1
        new.payload.setdefault(_PROFILES['all'], {})['customer'] = new.profiles['all']
        for profile in (old, new):
            old.db.info.get('customer_statement_tax_preferences', {}).pop(profile.uid, None)

    for module, key in _PROFILES.items():
        source, destination = old.profiles[module], new.profiles[module]
        received = set()
        for field in fields:
            manual = source.get('_manual') or {}
            if field in source.get('_project_defaults', ()) and field not in manual:
                continue
            _, group, name = _FIELDS[field]
            notes = source.get(group) or {}
            derived = field in old.automatic and (not manual.get(field) or manual[field].get('kind') == 'linked')
            if field in source and not derived:
                destination[field] = _take(source, field, field in copied)
                received.add(field)
            if name in notes:
                destination.setdefault(group, {})[name] = _take(notes, name, field in copied)
                received.add(field)
            if field in manual and not derived:
                destination.setdefault('_manual', {})[field] = _take(manual, field, field in copied)
                received.add(field)
        if module == 'all' and INVOICE in fields and not set(SUBJECTS).intersection(old.automatic):
            for link in ('_subject_leader', '_subjects_independent'):
                if link in source:
                    destination[link] = _take(source, link, INVOICE in copied)
                    received.add(INVOICE)
        moved = received - copied
        terms_key = 'terms:' + module
        if terms_key in keys:
            destination['collection_terms'] = _take(source, 'collection_terms', terms_key in shared)
            received.add('collection_terms')
            if terms_key not in shared:
                moved.add('collection_terms')
        if received:
            if '_shared_fields' in source:
                mirrored = set(source['_shared_fields'])
                destination['_shared_fields'] = sorted(mirrored & received)
                if moved:
                    source['_shared_fields'] = sorted(mirrored - moved)
            if moved:
                source['revision'] = source.get('revision', 0) + 1
            destination['revision'] = 1
            new.payload.setdefault(key, {})['customer'] = destination
            if module == 'all' and any(destination.get(k) for k in SUBJECTS):
                for profile, remove in ((source, True), (destination, False)):
                    if remove and INVOICE in copied:
                        continue
                    profile['_subject_revision'] = profile['revision']
                    profile['_subject_changes'] = [
                        dict(field=k, before=destination[k] if remove else None,
                             after=None if remove else destination[k], at=stamp.isoformat(), automatic=False)
                        for k in SUBJECTS if destination.get(k)]


def _move_prices(old, new, keys, shared, user, stamp):
    # 项目可能仍引用原笔译单价。新客户独立建价，只有单独转出的旧价才停用。
    selected = [r for r in old.translation if 'translation:' + str(r.id) in keys]
    if selected:
        before = [translation.serialize(r) for r in old.translation]
        created = []
        for row in selected:
            copy = translation.CustomerTranslationRate(
                id=uuid4(), client_id=new.uid, revision=1, active=True, updated_by=user.id, updated_at=stamp,
                rate_key=row.rate_key, language_pair=row.language_pair, project_subtype=row.project_subtype,
                amount=row.amount, currency=row.currency, unit_size=row.unit_size, metric=row.metric,
                tax_prices=deepcopy(row.tax_prices))
            created.append(copy)
            if 'translation:' + str(row.id) not in shared:
                row.active = False
                row.revision += 1
                row.updated_by, row.updated_at = user.id, stamp
        old.db.add_all(created)
        if any(not row.active for row in selected):
            translation.record_library_history(old.db, user, old.uid, None, before,
                [translation.serialize(r) for r in old.translation if r.active], '客户拆分转出')
        translation.record_library_history(old.db, user, new.uid, None, [],
            [translation.serialize(r) for r in created], '客户拆分转入')
    for row in old.annotation:
        uid = str(row.id)
        if 'annotation:' + uid not in keys:
            continue
        # 标注新单价可覆盖同 ID 的旧表记录。源侧必须保留删除标识防止旧价重新出现。
        value = deepcopy(annotation.serialize(row))
        value.pop('language_display', None)
        keep = 'annotation:' + uid in shared
        value.update(id=str(uuid4()) if keep else uid, revision=1 if keep else row.revision + 1,
                     updated_by=str(user.id), updated_at=stamp.isoformat())
        new.payload.setdefault(scoped.KEY, {})[value['id']] = value
        if not keep:
            old.payload.setdefault(scoped.KEY, {})[uid] = dict(id=uid, deleted=True)
    for module in ('interpretation', 'recruitment'):
        is_oral = module == 'interpretation'
        owner, name = (old.payload, 'rates') if is_oral else (old.payload.get(_RECRUIT, {}), 'items')
        received, kept = [], []
        group = is_oral and 'interpretation:group' in keys
        rates = owner.get(name) or []
        for index, row in enumerate(rates):
            key = 'interpretation:group' if group else f'{module}:{index}'
            if key in keys:
                received.append(deepcopy(row))
            if key not in keys or key in shared:
                kept.append(row)
        if received or group:
            if len(kept) != len(rates):
                owner[name] = kept
                if not is_oral:
                    owner['version'] = owner.get('version', 0) + 1
            if is_oral:
                new.payload[name] = received
                if group:
                    keep = 'interpretation:group' in shared
                    new.payload.update(has_overtime=True, overtime=_take(old.payload, 'overtime', keep))
                    if not keep:
                        old.payload['has_overtime'] = False
            else:
                new.payload[_RECRUIT] = dict(version=1, items=received)
    if 'oral_note' in keys:
        new.payload['explanation'] = _take(old.payload, 'explanation', 'oral_note' in shared)


def _persist(profile, user, stamp):
    db = profile.db
    if profile.payload != (profile.finance.payload if profile.finance else {}):
        store_oral(db, user, 'client', profile.uid, profile.payload, profile.finance)
        for cache in ('oral_settlement_settings_cache', 'annotation_scoped_rate_cache', 'financial_group_defaults'):
            db.info.pop(cache, None)
    before = profile.ws.payload if profile.ws else statements.empty_payload()
    if profile.workspace == before:
        return
    # 常规保存会重算有效单据和项目账期。这里仅改两个客户级键，完整保留任务及单据快照。
    row = profile.ws
    if not row:
        row = statements.StatementWorkspace(client_id=profile.uid, revision=0)
        db.add(row)
    row.payload = profile.workspace
    row.revision += 1
    row.updated_by, row.updated_at = user.id, stamp
    db.flush()
    db.add(statements.StatementWorkspaceHistory(client_id=profile.uid, revision=row.revision,
        actor_id=user.id, actor_name=user.full_name or user.username, action='客户拆分调整档案设置',
        before=before, after=profile.workspace, created_at=stamp,
        changes={key: dict(before=before.get(key), after=profile.workspace.get(key))
                 for key in (SUBJECT_DEFAULTS, 'collection_terms') if before.get(key) != profile.workspace.get(key)}))


def transfer(db, source, target, selected_keys, user, stamp, *, shared_keys=()):
    wanted = {key for key in selected_keys if key.startswith('finance:')}
    if not wanted:
        return
    require_permission('clients:write')(user, db)
    if not target.id or target.id == source.id:
        raise HTTPException(409, '请先建立独立的新客户档案')
    tables = set(inspect(db.connection()).get_table_names())
    old = _Profile(db, source.id, True, tables)
    if not wanted.issubset({item['key'] for item in old.entries()}):
        raise HTTPException(409, '客户财务资料已变化，请刷新后重新选择')
    new = _Profile(db, target.id, True, tables)
    if any((new.invoice, new.tax, new.defaults, new.required, new.contracts, new.translation, new.annotation,
            new.ws, new.finance)):
        raise HTTPException(409, '新客户已存在财务资料，请重新核对')
    keys = {key.removeprefix('finance:') for key in wanted}
    shared = {key.removeprefix('finance:') for key in wanted.intersection(shared_keys)}
    _move_settings(old, new, keys, shared, user, stamp)
    _move_prices(old, new, keys, shared, user, stamp)
    for row in old.contracts:
        key = 'contract:' + row.module
        if key in shared:
            db.add(contract_model(row.module)(client_id=target.id, module=row.module, path=row.path,
                                    files=deepcopy(row.files), updated_at=stamp))
        elif key in keys:
            row.client_id = target.id
            row.revision += 1
            row.updated_at = stamp
    _persist(old, user, stamp)
    _persist(new, user, stamp)
    db.flush()


def _invoice_used(invoice):
    invoice = invoice or {}
    status = invoice.get('invoice_status') or 'unissued'
    return status not in ('unissued', 'voided', 'red_credited') or (status == 'unissued' and any(
        invoice.get(k) for k in ('proofs', 'receipt_proofs', 'combined_invoice_id', 'issued_by')))


def _payment_access(db, user):
    # 四类项目的客户付款窗口均由项目读写权限控制，此处不提供金额、账号、凭证原文。
    if not user or not all(auth.user_has_permission(db, user.id, code) for code in (
            'projects:read', 'projects:write', 'clients:read', 'clients:write')):
        raise HTTPException(403, '请确认有客户及项目财务的查看和编辑权限')


def _payment_orders(db, owner_id, projects):
    from client_consolidation_projects import TYPES
    from models import SubClient

    orders = {}
    for module, (_, model) in TYPES.items():
        ids = {uid for kind, uid in projects if kind == module}
        if not ids:
            continue
        rows = db.query(model.id, model.order_no).outerjoin(SubClient, model.sub_client_id == SubClient.id).filter(
            model.id.in_(ids), func.coalesce(model.client_id, SubClient.parent_client_id) == owner_id,
            or_(model.sub_client_id.is_(None), SubClient.parent_client_id == owner_id))
        orders.update({(module, uid): number for uid, number in rows})
    if orders.keys() != set(projects):
        raise HTTPException(409, '项目收款归属已变化，请重新加载后核对')
    return orders


def _payment_labels(confirmation, details, settlement):
    labels = []
    if confirmation.get('is_paid') or confirmation.get('full_payment_amount') is not None or (
            settlement.get('payment_status') not in (None, '', 'unrecorded')):
        labels.append('付款确认')
    if details or settlement.get('payments'):
        labels.append('付款明细')
    if confirmation.get('payment_plan'):
        labels.append('付款计划')
    # 明细保存时空凭证也会按付款 ID 写入，不能仅凭字典非空就提示有凭证。
    detail_proofs = (confirmation.get('payment_details_proofs'), confirmation.get('payment_details_receipts'))
    timings = [r.get('payment_timing') for r in [confirmation, *details]]
    timings.extend((confirmation.get('payment_details_timing') or {}).values())
    if (settlement.get('payment_note') or any(r.get('proofs') or r.get('receipt_proofs') for r in [confirmation, *details])
            or any(any(values.values()) for values in detail_proofs if isinstance(values, dict))
            or any(((t or {}).get('transfer') or {}).get('proofs') for t in timings)):
        labels.append('收付款凭证')
    return labels


def _review_payments(db, source, user, payments):
    """仅将项目标识和变动摘要用于确认，凭证原文及收款账号不进入响应、调整记录。"""
    if not payments:
        return dict(items=[], fingerprint='', projects=[])
    _payment_access(db, user)
    orders = _payment_orders(db, source.id, payments)
    projects = sorted(orders, key=lambda k: (k[0], orders[k], str(k[1])))
    items, snapshots = [], []
    for key in projects:
        module, uid = key
        labels, data = payments[key]
        items.append(dict(label=f'{MODULES[module]} · {orders[key]}', detail='、'.join(labels)))
        snapshots.append((module, str(uid), orders[key], data))
    raw = json.dumps(snapshots, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str)
    return dict(items=items, fingerprint=sha256(raw.encode()).hexdigest(), projects=projects)


def transfer_project_finance(db, source, target, prepared, user, stamp):
    """项目外键就是付款归属。核实改挂结果并留痕，保留付款 ID、凭证、原确认人及所有历史版本。"""
    if not prepared['items']:
        return []
    _payment_access(db, user)
    if source.id == target.id:
        raise HTTPException(409, '项目收款必须随项目转入新客户')
    _payment_orders(db, target.id, prepared['projects'])
    return [dict(section='项目收款', label=f"{item['label']} · {item['detail']}",
                 source_code=source.client_code, before=source.client_code, after=target.client_code)
            for item in prepared['items']]


def _check_translation_groups(db, candidates, written):
    """合并付款计划可能只保存在同组另一张母单上。按付款窗口的结算组反查双向覆盖。"""
    if not candidates:
        return
    from models import TranslationProject
    from translation_customer_finance import attach_monthly_payment_peers, monthly_tax_projects
    from translation_document_requirements import attach as attach_documents
    from translation_statement_status import attach as attach_statements

    projects = db.query(TranslationProject).filter(TranslationProject.id.in_(candidates)).all()
    attach_documents(db, projects)
    attach_monthly_payment_peers(db, projects)
    for project in projects:
        peers = monthly_tax_projects(db, project)
        if len(peers) < 2:
            continue
        attach_statements(db, peers)
        scope = {peer.id for peer in peers if not peer.statement_status}
        if project.id in scope and scope & written and scope - written:
            raise HTTPException(422, '所选项目涉及合并付款或付款计划，请一并选择同组项目，或保留在原客户')


def check_project_finance(db, source, moving, *, user=None, lock=False):
    """保持单据校验。独立项目付款随母单归属，预览与确认用相同的当前快照。"""
    from invoice_workflow import InvoiceRequest
    from models import FinancePayment, FinanceRecord, SubClient, TranslationProject, TranslationSubOrder
    from project_customer_finance import ProjectCustomerFinanceHistory as History
    from statement_access import StatementTaskOwner
    from translation_document_requirements import TranslationProjectDocuments as Documents
    from translation_payment_confirmation import TranslationPaymentConfirmation as Confirmation, record_value

    tables = set(inspect(db.connection()).get_table_names())
    roots = {uid for m in MODULES for uid in moving.get(m, {})}
    payments = {}
    if not roots:
        return _review_payments(db, source, user, payments)
    written = set(moving.get('translation', {}))
    written_ids = {str(uid) for uid in written}
    if written and TranslationSubOrder.__tablename__ in tables:
        written_ids.update(str(uid) for uid, in db.query(TranslationSubOrder.id).filter(
            TranslationSubOrder.parent_project_id.in_(written)))
    ids = written_ids | {str(uid) for uid in roots}

    def block(reason):
        raise HTTPException(422, f'所选项目仍关联{reason}，请先核对财务资料，或将该项目留在原客户')

    def matches(data):
        return any(str(data.get(k)) in ids for k in ('root_id', 'project_id', 'source_project_id', 'task_id'))

    def read(query, model):
        return query.populate_existing().with_for_update(of=model) if lock else query

    def ledger(module, uid, version, data):
        if _invoice_used(data.get('invoice') or {}):
            block(MODULES[module] + '开票记录')
        registration = data.get('payment_registration') or {}
        settlement = data.get('settlement') or {}
        details = registration.get('payments') or []
        confirmation = registration.get('confirmation') or {}
        labels = _payment_labels(confirmation, details, settlement)
        if not labels and registration.get('full_payment_received_on'):
            labels.append('付款登记')
        if labels:
            for row in [confirmation, *details]:
                if set(row.get('matched_order_ids') or []) - {str(k) for k in moving[module]}:
                    block('其他项目的付款记录')
            payments[module, uid] = labels, (version, registration, settlement)

    if written:
        details = defaultdict(list)
        confirmations = {}
        grouped = set()
        # 反查本客户其他母单所登记的匹配范围，防止仅移走被匹配的一侧。
        scope = select(TranslationProject.id).outerjoin(SubClient, TranslationProject.sub_client_id == SubClient.id).where(
            func.coalesce(TranslationProject.client_id, SubClient.parent_client_id) == source.id)

        def check_group(uid, members):
            members = set(members or ())
            if members and (members - written_ids if uid in written else members & written_ids):
                raise HTTPException(422, '所选项目涉及跨订单付款，请一并选择同组项目，或保留在原客户')

        if statements.StatementWorkspace.__tablename__ in tables:
            model = statements.StatementWorkspace
            row = read(db.query(model).filter_by(client_id=source.id), model).first()
            if row:
                boards = {b['id'] for b in row.payload.get('boards', []) if b.get('status') != 'void'}
                for task in row.payload.get('tasks', {}).values():
                    if (task.get('pending') or task.get('board_id') in boards) and any(
                            matches(line) for line in task.get('rows') or []):
                        block('笔译对账单或待安排任务')
        if StatementTaskOwner.__tablename__ in tables and db.query(StatementTaskOwner.task_id).filter(
                StatementTaskOwner.task_id.in_(ids)).first():
            block('对账单任务归属')
        if FinanceRecord.__tablename__ in tables:
            records = db.query(FinanceRecord.id).filter(FinanceRecord.project_id.in_(written))
            if records.filter(FinanceRecord.invoice_status.notin_(['unissued', 'voided', 'red_credited'])).first():
                block('已开票记录')
            if FinancePayment.__tablename__ in tables:
                query = db.query(FinanceRecord.project_id, FinancePayment).join(FinancePayment,
                    FinancePayment.finance_id == FinanceRecord.id).filter(FinanceRecord.project_id.in_(written))
                for uid, row in read(query.order_by(FinancePayment.id), FinancePayment):
                    details[uid].append(dict(id=row.id, finance_id=row.finance_id, stage=row.stage_type,
                        number=row.stage_no, planned=row.planned_amount, actual=row.actual_amount,
                        method=row.payment_method, at=business_datetime(row.payment_time),
                        confirmed_by=row.confirmed_by, confirmed_at=business_datetime(row.confirmed_at)))
        if Confirmation.__tablename__ in tables:
            query = db.query(Confirmation).filter(or_(Confirmation.project_id.in_(written),
                Confirmation.project_id.in_(scope) & Confirmation.payment_option.like('{%')))
            for row in read(query.order_by(Confirmation.project_id), Confirmation):
                value = record_value(row)
                if value.get('payment_plan') or (value.get('full_payment_total_key') or '').startswith(('monthly:', 'statement:')):
                    grouped.add(row.project_id)
                check_group(row.project_id, value.get('matched_order_ids'))
                for members in (value.get('payment_detail_matches') or {}).values():
                    check_group(row.project_id, members)
                if row.project_id in written:
                    confirmations[row.project_id] = value
        if Documents.__tablename__ in tables:
            query = db.query(Documents.project_id, Documents.quotation_data).filter(or_(
                Documents.project_id.in_(written), Documents.project_id.in_(scope) &
                Documents.quotation_data['_paid_monthly_members'].as_string().is_not(None)))
            for uid, data in read(query.order_by(Documents.project_id), Documents):
                data = data or {}
                check_group(uid, data.get('_paid_monthly_members'))
                if data.get('_paid_monthly_members'):
                    grouped.discard(uid)
                if uid not in written:
                    continue
                if _invoice_used(data.get('_invoice') or {}) or any(
                        _invoice_used(v) for v in (data.get('_special_settlement') or {}).values()):
                    block('开票资料')
        _check_translation_groups(db, grouped, written)
        for uid in written:
            value = confirmations.get(uid, {})
            labels = _payment_labels(value, details[uid], {})
            if labels:
                payments['translation', uid] = labels, (value, details[uid])

    finance = oral.InterpretationCustomerFinance
    if finance.__tablename__ in tables:
        subject = read(db.query(finance).filter_by(client_id=source.id), finance).first()
        workspace = (subject.payload.get('_oral_workspace') or {}) if subject else {}
        for board in workspace.get('boards', []):
            if board.get('status') != 'void' and any(matches(r) for r in (board.get('statement') or {}).get('rows', [])):
                block('有效对账单')
        for item in workspace.get('pending', []):
            if matches(item) or any(matches(r) for r in item.get('rows', [])):
                block('待安排对账单任务')
        if any(ids.intersection(plan.get('roots', [])) for plan in workspace.get('unbilled_payment_plans', {}).values()):
            block('未出单付款计划')
        if moving.get('interpretation'):
            query = db.query(finance).filter(finance.project_id.in_(moving['interpretation'])).order_by(finance.project_id)
            for row in read(query, finance):
                ledger('interpretation', row.project_id, row.revision, row.payload)
    if History.__tablename__ in tables:
        # 标注、招聘的当前账簿是最后一个包含 _ledger 的版本，不读取旧版本判断状态。
        for module in ('annotation', 'recruitment', 'development'):
            if not moving.get(module):
                continue
            rank = func.row_number().over(partition_by=History.project_id,
                order_by=(History.created_at.desc(), History.id.desc())).label('rank')
            current = db.query(History.id, rank).filter(History.module == module,
                History.project_id.in_(moving[module]), History.after['_ledger'].as_string().is_not(None)).subquery()
            query = db.query(History.project_id, History.id, History.after['_ledger']).join(
                current, current.c.id == History.id).filter(current.c.rank == 1)
            for uid, version, data in query:
                ledger(module, uid, version, data)
    if InvoiceRequest.__tablename__ in tables:
        # 合并申请只在主列保存首个项目，还需检查所选客户在快照中的其他订单。
        query = db.query(InvoiceRequest.project_id, InvoiceRequest.snapshot['projects'])
        if db.get_bind().dialect.name == 'postgresql':
            from sqlalchemy import cast, Text
            from sqlalchemy.dialects.postgresql import ARRAY, JSONB
            values = func.jsonb_path_query_array(cast(InvoiceRequest.snapshot, JSONB), '$.projects[*].*')
            query = query.filter(InvoiceRequest.project_id.in_(roots) |
                                 cast(values, JSONB).has_any(cast(sorted(ids), ARRAY(Text))))
        for anchor, projects in query.yield_per(100):
            if anchor in roots or any(matches(p) for p in projects or []):
                block('开票申请')
    return _review_payments(db, source, user, payments)
