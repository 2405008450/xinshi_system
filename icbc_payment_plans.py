"""按当前结算单元批量读取价格与付款的原币实付记录，不叠加进账核对分录。"""
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace
from uuid import UUID

from annotation_progress_time import business_datetime
from translation_payment_confirmation import PaymentTiming


def _dates(timing, legacy):
    if timing:
        # 客户交给中转人的时间、方式与最终进账无关。
        period = PaymentTiming.model_validate(timing)
        return dict(start_date=period.date or period.start, end_date=period.date or period.end,
                    time=period.time, is_range=period.start is not None)
    if not legacy:
        return None
    stamp = business_datetime(legacy if isinstance(legacy, datetime) else datetime.fromisoformat(legacy))
    day = stamp.date().isoformat()
    clock = None if isinstance(legacy, str) and len(legacy) == 10 else stamp.time().isoformat()
    return dict(start_date=day, end_date=day, time=clock,
                is_range=False)


def _entries(unit, source, registration, *, include_incomplete=False):
    confirmation = registration.get('confirmation') or {}
    if (confirmation.get('is_paid') and confirmation.get('payment_option') == 'full'
            and confirmation.get('full_payment_source') != 'details'):
        if confirmation.get('incoming_matched'):
            return
        payments = [dict(id='full', stage_type='full', proofs=confirmation.get('proofs'), payment_method=confirmation.get('payment_account'),
                         currency=confirmation.get('full_payment_currency') or 'CNY',
                         actual_amount=confirmation.get('full_payment_amount'),
                         payment_timing=confirmation.get('payment_timing'),
                         payment_time=registration.get('full_payment_received_on'))]
        if confirmation.get('full_receipts'):
            payments = [dict(part, stage_type='full', currency=confirmation.get('full_payment_currency') or 'CNY')
                        for part in confirmation['full_receipts']]
    else:
        payments = registration.get('payments') or []
    # 笔译（含特殊结算）没有逐笔币种，只有登记尾款后才会确认整组实收币种。
    # 其余类型优先使用每笔登记的币种。未登记外币时沿用旧付款人民币口径，不能按报价推算。
    group_currency = (confirmation.get('full_payment_currency')
                      if confirmation.get('full_payment_source') == 'details' else None)
    mid = 0
    for index, payment in enumerate(payments, 1):
        stage = payment.get('stage_type')
        if payment.get('incoming_matched') or stage not in ('full', 'deposit', 'mid', 'final'):
            continue
        if stage == 'mid':
            mid += 1
        method = (payment.get('payment_method') or '').strip()
        if (not method and not include_incomplete) or payment.get('actual_amount') is None:
            continue
        try:
            amount = Decimal(str(payment['actual_amount']))
            if not amount.is_finite() or amount <= 0 or amount != amount.quantize(Decimal('.01')):
                continue
        except (InvalidOperation, TypeError, ValueError, OverflowError):
            continue
        try:
            dates = _dates(payment.get('payment_timing'), payment.get('payment_time'))
        except (InvalidOperation, TypeError, ValueError, OverflowError):
            # 旧数据有误时不可推算付款日期、金额或放宽匹配条件。
            dates = None
        if dates or include_incomplete:
            label = {'full': '全款', 'deposit': '定金', 'mid': f'第{mid}次进度款', 'final': '尾款'}[stage]
            if stage=='full' and len(payments)>1:
                label=f'全款第{index}笔'
            detail = payment.get('id') or f'legacy-{index}'
            extra = {}
            timing = payment.get('payment_timing') or {}
            transfer = timing.get('transfer') if isinstance(timing, dict) else None
            from editor_screenshot_service import references
            customer = sorted(map(str, references(payment.get("proofs") or "")))
            if isinstance(transfer, dict):
                # 客户付给经办人的凭证仅用于交叉核实，不是公司收款凭证。
                manager = sorted(map(str, references(transfer.get("proofs") or "")))
                if manager:
                    extra.update(proof_images=manager, customer_proof_images=customer)
                else:
                    extra.update(transfer_proof_missing=True, proof_images=[])
            elif customer:
                extra["proof_images"] = customer
            if dates and isinstance(transfer, dict) and isinstance(transfer.get('project'), dict):
                extra.update(transfer_operator=transfer.get('operator_name') or '',
                             transfer_order=transfer['project'].get('order_no') or '')
            yield dict(unit=unit, payment_id=f'{source}:{detail}', stage=stage, stage_label=label,
                       method=method, currency=payment.get('currency') or group_currency or 'CNY',
                       amount=format(amount, '.2f'),
                       **extra, **(dates or {}))


def _translation(db, units, *, include_incomplete=False):
    from models import FinancePayment, FinanceRecord
    from translation_payment_confirmation import TranslationPaymentConfirmation as Confirmation, ready, record_value

    ids = {UUID(root) for unit in units for root in unit['roots']}
    confirmations = {}
    if ready(db):
        confirmations = {str(row.project_id): record_value(row) for row in db.query(Confirmation)
                         .filter(Confirmation.project_id.in_(ids))}
    details = defaultdict(list)
    query = (db.query(FinanceRecord.project_id, FinancePayment)
             .join(FinancePayment, FinancePayment.finance_id == FinanceRecord.id)
             .filter(FinanceRecord.project_id.in_(ids))
             .order_by(FinanceRecord.project_id, FinancePayment.stage_no, FinancePayment.id))
    for project_id, payment in query:
        root = str(project_id)
        timing = confirmations.get(root, {}).get('payment_details_timing') or {}
        proofs = confirmations.get(root, {}).get('payment_details_proofs') or {}
        details[root].append(dict(id=str(payment.id), stage_type=payment.stage_type, proofs=proofs.get(str(payment.id)),
                                  actual_amount=payment.actual_amount, payment_method=payment.payment_method,
                                  payment_time=payment.payment_time, payment_timing=timing.get(str(payment.id))))
    for unit in units:
        for root in unit['roots']:
            confirmation = confirmations.get(root, {})
            payments = details[root]
            order = {key: i for i, key in enumerate(confirmation.get('payment_detail_order', []))}
            if order:
                payments.sort(key=lambda p: order.get(p['id'], len(order)))
            yield from _entries(unit, f'translation:project:{root}',
                                dict(confirmation=confirmation, payments=payments), include_incomplete=include_incomplete)


def _special(db, units, *, include_incomplete=False):
    from customer_statement_workspace import StatementWorkspace as Workspace
    from statement_document_status import number

    clients = {UUID(unit['client']) for unit in units}
    data = {}
    for client, states, boards in db.query(Workspace.client_id, Workspace.payload['special_payments'],
                                           Workspace.payload['boards']).filter(Workspace.client_id.in_(clients)):
        data[str(client)] = states or {}, {b['id']: number(b) for b in boards or [] if b.get('status') != 'void'}
    for unit in units:
        client = unit['client']
        states, periods = data.get(client, ({}, {}))
        period = periods.get(unit.get('board')) or unit.get('settlementPeriodNumber')
        months = (unit.get('period') or unit['billingMonth']).split(' ')[0].split('、')
        for month in months:
            # 特殊结算可以按整月登记，也可以按指定账期登记。
            for part in ([0, period] if period else [0]):
                key = f'{month}:{part}'
                if key in states:
                    yield from _entries(unit, f'translation:special:{client}:{key}', states[key], include_incomplete=include_incomplete)


def project_registrations(db, module, ids):
    from business_finance import raw_records
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance

    if module == 'interpretation':
        return {uid: value for uid, value in db.query(Finance.project_id, Finance.payload['payment_registration'])
                .filter(Finance.project_id.in_(ids))}
    values = raw_records(db, module, [SimpleNamespace(id=uid) for uid in ids])
    return {uid: value.get('payment_registration') for uid, value in values.items()}


def _business(db, units, *, include_incomplete=False):
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance

    clients = {UUID(unit['client']) for unit in units if unit.get('board')}
    boards = {}
    uses = Counter()
    if clients:
        for client, items in db.query(Finance.client_id, Finance.payload['_oral_workspace']['boards']).filter(
                Finance.client_id.in_(clients)):
            for board in items or []:
                if board.get('status') != 'active':
                    continue
                module = board['group'].split(':', 1)[0]
                boards[module, str(client), board['id']] = board
                uses.update({(module, line['root_id']) for line in board.get('statement', {}).get('rows', [])})
    projects = defaultdict(list)
    for unit in units:
        module = unit['module']
        roots = unit['roots']
        if unit.get('board'):
            board = boards.get((module, unit['client'], unit['board']))
            if not board:
                continue
            if board.get('payment_registration') is not None:
                yield from _entries(unit, f"{module}:board:{unit['board']}", board['payment_registration'], include_incomplete=include_incomplete)
                continue
            # 沿用对账单的旧项目付款带入范围，同项目拆到多份有效单时不能归给其中任一份。
            roots = {line['root_id'] for line in board['statement']['rows']
                     if line.get('counted_in_total', True) and line['root_id'] in roots
                     and uses[module, line['root_id']] == 1}
        for root in roots:
            projects[module].append((unit, UUID(root)))
    for module, pairs in projects.items():
        ids = {uid for _, uid in pairs}
        records = project_registrations(db, module, ids)
        for unit, uid in pairs:
            if records.get(uid):
                yield from _entries(unit, f'{module}:project:{uid}', records[uid], include_incomplete=include_incomplete)


def payment_plans(db, units, *, include_incomplete=False):
    """读取 candidates 的单元对应的手工实付。保留跨单歧义，同一来源的 payment_id 相同。"""
    groups = defaultdict(list)
    for unit in units:
        if unit['module'] == 'translation':
            groups[_special if unit.get('special') else _translation].append(unit)
        else:
            groups[_business].append(unit)
    plans = [payment for reader, batch in groups.items() for payment in reader(db, batch, include_incomplete=include_incomplete)]
    from incoming_proof_match import expand_customer_proofs
    return expand_customer_proofs(db, plans)
