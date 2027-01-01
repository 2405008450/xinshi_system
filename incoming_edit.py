"""只订正当前进账流水。原图、OCR 原表、已登记付款及历史版本均保留。"""
from collections import Counter, defaultdict, deque
from hashlib import sha256

from fastapi import HTTPException

from chat_time import now
from boc_receipt import _income, boc_fingerprint
from icbc_matching import BOC_ACCOUNTS
import incoming_payments as incoming
from payment_receipt_accounts import _INFO_LABEL, _PARTY_ID, _PARTY_NAME
from payment_receipt_remarks import _store


_CORE = {'payer', 'counterparty', 'amount'}
_DETAILS = {'transaction_fields', 'transaction_remark_items'}


def _text(value, limit):
    if not isinstance(value, str) or len(value) > limit or '\x00' in value:
        raise HTTPException(422, '请检查订正内容及长度')
    return value.strip()


def _details(original, updates):
    """只按已有标签及其出现顺序更新。重复标签不能只提交其中一个。"""
    if not isinstance(updates, list) or len(updates) > 100:
        raise HTTPException(422, '请检查流水明细')
    counts = Counter(field['label'] for field in original)
    pending = defaultdict(deque)
    for item in updates:
        if not isinstance(item, dict) or set(item) != {'label', 'value'}:
            raise HTTPException(422, '请检查流水的标签和内容')
        label = _text(item['label'], 80)
        pending[label].append(_text(item['value'], 2000))
    if any(counts[label] != len(values) for label, values in pending.items()):
        raise HTTPException(422, '只能订正原有标签，重复标签请一并提交')
    result = []
    for item in original:
        queue = pending.get(item['label'])
        result.append(dict(item, value=queue.popleft()) if queue else dict(item))
    return result


def _changes(row, values, account):
    if not isinstance(values, dict) or values.keys() - _CORE - _DETAILS - {'cancel_match'}:
        raise HTTPException(422, '包含不可编辑的流水字段')
    updates = {}
    for key in _CORE.intersection(values):
        value = _text(values[key], 32 if key == 'amount' else 250)
        if key == 'amount':
            currency = row.get('currency') or ('' if account in BOC_ACCOUNTS else 'CNY')
            value = _income(value, currency)
            if not value:
                raise HTTPException(422, '请填写原币种正数进账金额，最小单位为分')
        if key == 'payer' and not value:
            raise HTTPException(422, '对方户名不能为空')
        if value != (row.get(key) or ''):
            updates[key] = value
    core = bool(updates)
    if 'transaction_remark_items' in values:
        original = row.get('transaction_remark_items') or []
        items = _details(original, values['transaction_remark_items'])
        if items != original:
            _store(updates, items)
            # 清空的标签仍属于该流水，后续允许填回。
            updates['transaction_remark_items'] = items

    original = row.get('transaction_fields') or []
    items = _details(original, values.get('transaction_fields', []))
    for old, item in zip(original, items):
        label = old['label']
        if old == item or _INFO_LABEL.fullmatch(label):
            continue
        core = True
        # 旧版可能只在明细中有对方账户。编辑时同步到主字段，防止显示两套账号。
        key = ('counterparty' if _PARTY_ID.fullmatch(label) else
               'payer' if _PARTY_NAME.fullmatch(label) else None)
        if not key:
            continue
        value = _text(item['value'], 250)
        if key in updates and updates[key] != value:
            raise HTTPException(422, '对方户名或账号有多处不一致，请核实')
        if not row.get(key) or incoming.clean(old['value']) == incoming.clean(row[key]):
            if key == 'payer' and not value and row.get(key):
                raise HTTPException(422, '对方户名不能为空')
            updates[key] = value
    for key, marker in (('counterparty', _PARTY_ID), ('payer', _PARTY_NAME)):
        if key not in updates:
            continue
        aliases = [item for item in items if marker.fullmatch(item['label'])]
        for item in aliases:
            if ((not row.get(key) and len(aliases) == 1)
                    or incoming.clean(item['value']) == incoming.clean(row.get(key))):
                item['value'] = updates[key]
    if items != original or ('counterparty' in updates and items):
        number = incoming.clean(updates.get('counterparty', row.get('counterparty')))
        updates['transaction_fields'] = items
        updates['transaction_accounts'] = '\n'.join(
            f"{item['label']}：{item['value']}" for item in items
            if item['value'] and not (_PARTY_ID.fullmatch(item['label'])
                                      and incoming.clean(item['value']) == number))
    if not updates:
        raise HTTPException(422, '请先修改流水内容')
    return updates, core


def _reset_match(row, account):
    """核心信息变化后清除旧候选，再次自动核对和人工匹配均使用订正后的信息。"""
    for key in ('match_name', 'matched_client', 'match_details', 'suggestions', 'similar', 'no_projects',
                'duplicate_detected_at', 'amount_only', 'match_note', 'mask_priority',
                'wechat_near', 'wechat_payer_text', 'registration_clients', 'registration_checked', 'proof_recommended',
                'possible_duplicates', 'recheck_conflict', 'sub_client_review', 'possible_income', 'unverified_amount', 'amount_review', 'payer_review'):
        row.pop(key, None)
    row.update(reason='已人工订正，可再次自动核对或人工匹配', options=[], manual_input=True)
    payer = incoming.clean(row.get('payer'))
    at, amount = row.get('at'), row.get('amount')
    if row.get('fingerprint') and at and amount and (
            account not in BOC_ACCOUNTS or row.get('currency')):
        row['fingerprint'] = (
            boc_fingerprint(payer, at, amount, row['currency']) if account in BOC_ACCOUNTS
            else sha256(f'{payer}|{at}|{amount}'.encode()).hexdigest())


def edit_entry(db, user, receipt, image, line, *, version, fingerprint, values):
    """调用方已鉴权并锁定凭证。撤销原匹配、记录修改和提交由同一事务完成。"""
    from finance_payment_screenshots import _legacy_remarks, log_event

    results = receipt.results or {}
    image = str(image)
    entries = list(results.get(incoming.KEY, []))
    index = next((i for i, item in enumerate(entries)
                  if item.get('image') == image and item.get('line') == line), None)
    if index is None or line <= 0 or str(line) in results.get('_replaced', {}).get(image, {}):
        raise HTTPException(409, '只能订正当前提取的流水，请刷新后重试')
    row = dict(entries[index])
    if row.get('legacy_project'):
        raise HTTPException(409, '已在原财务总表登记，不能编辑')
    if row.get('excluded') or row.get('archived_override') or row.get('source_line'):
        raise HTTPException(409, '已剔除或被覆盖的流水不能编辑')
    current = max(row.get('edited_at') or '', row.get('reviewed_at') or '')
    if version != (current or row.get('processed_at') or '') or fingerprint != (row.get('fingerprint') or ''):
        raise HTTPException(409, '流水已变化，请刷新后重试')
    details = dict(row, receipt=str(receipt.id), account=receipt.account)
    _legacy_remarks(db, [details])
    projection = {key: details[key] for key in (*_DETAILS, 'transaction_accounts', 'transaction_remark')
                  if key in details}
    row.update(projection)
    updates, core = _changes(row, values, receipt.account)
    cancel = bool(core and (row.get('target') or row.get('registered_link')))
    if cancel and values.get('cancel_match') is not True:
        raise HTTPException(409, '修改交易信息会同时撤销原匹配，请确认后再保存')
    before = {key: row.get(key) for key in updates}
    if cancel:
        row = dict(incoming.review(db, user, receipt, image, line, None, current, action='cancel'))
        row.update(projection)
    row.setdefault('ocr_fingerprint', row.get('fingerprint') or '')
    row.setdefault('ocr_counterparty', row.get('counterparty') or '')
    row.setdefault('ocr_payer', row.get('payer') or '')
    row.update(updates)
    if core:
        _reset_match(row, receipt.account)
        row['account'] = receipt.account
        incoming.save_amount_check(db, user, row, {}, receipt)
    elif not row.get('target'):
        row['manual_input'] = True
    at, actor = now().isoformat(), user.full_name or user.username
    change = dict(at=at, actor=actor, actor_id=str(user.id), before=before, after=updates, cancelled=cancel)
    row.update(manual_edit=True, edited_at=at, editor=actor, editor_id=str(user.id),
               edited_fields=sorted(set(row.get('edited_fields', [])) | set(updates)),
               edit_history=[*row.get('edit_history', []), change])
    entries[index] = row
    receipt.results = {**receipt.results, incoming.KEY: entries}
    log_event(receipt, user, image, '编辑流水', line=line, before=before, after=updates, cancelled=cancel)
    receipt.revision = (receipt.revision or 0) + 1
    incoming.refresh(db)
    return row


def restore_edits(keep, parsed, *, single=False):
    """同图重提时优先按原始识别身份关联人工订正，最后才尝试原行号。"""
    times = Counter(item.get('at') for item in parsed)

    def same_transaction(old, new):
        # 行号和金额都被重新识别时，只接受时间唯一、有对方信息佐证的同一笔。
        if (old.get('date_only') or not old.get('at') or old['at'] != new.get('at')
                or times[old['at']] != 1 or old.get('serial') and new.get('serial')):
            return False
        return any(new.get(k) and new[k] in (old.get(k), old.get('ocr_' + k))
                   for k in ('payer', 'counterparty'))

    def same_position(old, new):
        if single:
            return True
        if old.get('source_line', old['line']) != new['line']:
            return False
        # 另一笔流水挤到原行号时不能套用旧订正，留给 process 标识冲突，禁止自动入账。
        return not any(old.get(k) and new.get(k) and old[k] != new[k] for k in ('at', 'serial'))

    retained = {}
    for matches in (
        lambda old, new: old.get('ocr_fingerprint') and old['ocr_fingerprint'] == new.get('fingerprint'),
        lambda old, new: old.get('serial') and old['serial'] == new.get('serial'),
        same_transaction,
        same_position,
    ):
        for item in parsed:
            if item['line'] in retained:
                continue
            existing = next((old for old in keep if old.get('manual_edit') and matches(old, item)), None)
            if existing:
                keep.remove(existing)
                retained[item['line']] = existing
    return retained
