"""付款状态筛选：四种阶段互斥，已付款汇总各已付阶段；实付尾款按全款处理。"""
from collections import defaultdict
from uuid import UUID

from sqlalchemy import select,exists,and_,or_,false,func,case
from models import TranslationProject,FinanceRecord,FinancePayment
from translation_page_payments import translation_page_payments


def payment_record_condition(db):
    recorded=exists(select(1).select_from(FinancePayment).join(
        FinanceRecord,FinanceRecord.id==FinancePayment.finance_id
    ).where(FinanceRecord.project_id==TranslationProject.id).correlate(TranslationProject))
    if 'translation_page_payments' in db.info:
        # recorded 已包含全部付款阶段。银行退定金提示等查出同组母单后统一补入。
        from translation_payment_confirmation import TranslationPaymentConfirmation as Confirmation, ready
        if ready(db):
            return or_(recorded, exists(select(1).where(
                Confirmation.project_id == TranslationProject.id,
                Confirmation.is_paid.is_(True)).correlate(TranslationProject)))
        return recorded
    return or_(recorded,payment_status_condition(db,'paid'))


def payment_candidate_flags(db, candidates):
    if 'translation_page_payments' not in db.info:
        return candidates
    from incoming_payments import index, possible_deposit_refund, prime_translation_payments
    rows = list(candidates)
    prime_translation_payments(db, (row[0] for row in rows))
    linked = index(db)
    def paid(uid, recorded):
        row = linked.get(str(uid))
        return recorded or (possible_deposit_refund(row) and row['target'].get('module') == 'translation')
    return ((uid, client, number, paid(uid, recorded), *rest) for uid, client, number, recorded, *rest in rows)


def payment_amount_mismatches(item, confirmation):
    """按已选核对口径或当前计费总价比较；币种不同、金额缺失也需核对。"""
    from decimal import Decimal
    amount = item.get('payment_actual_total')
    currency = item.get('payment_currency') or 'CNY'
    key = confirmation.get('full_payment_total_key')
    fields = {'billing': 'billing_totals', 'excl': 'totals_excl_tax',
              'incl': 'totals_incl_tax', 'adjusted': 'adjusted_totals'}
    if key:
        kind, _, selected_currency = key.partition(':')
        totals = item.get(fields.get(kind, ''), {})
        expected = totals.get(selected_currency) if selected_currency == currency else None
        if kind=='orders' and selected_currency==currency:
            expected=confirmation.get('full_reference_amount')
    else:
        totals = item.get('billing_totals', {})
        expected = totals.get(currency) if len(totals) == 1 else None
    return (amount is None or expected is None
            or Decimal(str(amount)).quantize(Decimal('.01')) != Decimal(str(expected)).quantize(Decimal('.01')))


def settlement_payment_states(db, projects):
    """Resolve the effective payment stage before filtering or paginating orders."""
    from translation_customer_finance import monthly_tax_projects, settlement_group_key
    from translation_document_requirements import GROUPED_SETTLEMENT_MODES

    page = db.info.get('translation_page_payments')
    groups = {}
    monthly_groups = {}
    for project in projects:
        if page:
            page.projects[project.id] = project
        groups[project.id] = (project.id,)
        key=settlement_group_key(project)
        if key[3] not in GROUPED_SETTLEMENT_MODES:
            continue
        client,month=key[:2]
        if not client or not month:
            continue
        if key not in monthly_groups:
            peers = monthly_tax_projects(db,project)
            if page:
                page.projects.update((peer.id, peer) for peer in peers)
            monthly_groups[key]=tuple(sorted({project.id,*(peer.id for peer in peers)}))
        groups[project.id]=monthly_groups[key]
    ids = sorted({uid for group in groups.values() for uid in group})
    # 银行进账在下面一次覆盖每个项目，SQL 仅查原始登记。
    if page:
        from incoming_payments import prime_translation_payments
        prime_translation_payments(db, ids)
        page.load_payments(db, ids)
        states = dict(page.stages)
    else:
        state = case((payment_status_condition(db,'full',include_incoming=False),'full'),
                     (payment_status_condition(db,'mid',include_incoming=False),'mid'),
                     (payment_status_condition(db,'deposit',include_incoming=False),'deposit'),else_='unpaid')
        states = {}
        for offset in range(0,len(ids),1000):
            states.update(db.query(TranslationProject.id,state).filter(TranslationProject.id.in_(ids[offset:offset+1000])).all())
    from incoming_payments import index, possible_deposit_refund, status
    linked = index(db)
    on_board = set()
    for uid in ids:
        if str(uid) in linked:
            states[uid]=status(linked[str(uid)])
            if linked[str(uid)]['target'].get('board'):
                on_board.add(uid)
    priority = {'unpaid':0,'deposit':1,'mid':2,'full':3}
    shared = {}
    result = {}
    for project_id, group in groups.items():
        # 同月可能拆成多张单据。已明确归属单据的进账不能再扩散给同月其他结算单元。
        if project_id in on_board:
            result[str(project_id)] = (project_id, states[project_id], False)
            continue
        if group not in shared:
            peers = [uid for uid in group if uid not in on_board]
            source = max(peers,key=lambda uid:(priority[states.get(uid,'unpaid')],
                                               possible_deposit_refund(linked.get(str(uid)))))
            shared[group] = (source,states.get(source,'unpaid'),len(peers)>1)
        result[str(project_id)] = shared[group]
    return result


def attach_payment_status(db,result,*,settlement_states,check_amount=True):
    from decimal import Decimal
    from finance_settlement_ledger import money_sum
    from incoming_payments import index, confirmation as auto_payment, parts
    from payment_deposit_refund import incoming_receipt_total,refund_fields
    from translation_payment_confirmation import TranslationPaymentConfirmation,ready,record_value
    items=result.get('items',[])
    if not items:return result
    ids={settlement_states[item['id']][0] for item in items}
    linked=index(db)
    # 状态可以共用一个来源，但手工实付可能分别登记在不同母单。按实际登记根汇总，
    # 银行流水则在整个结算单元只加一次，不按月、逐笔项目或当前分页重复计算。
    peers=defaultdict(set)
    for root,(source,_,merged) in settlement_states.items():
        if merged and source in ids and str(source) not in linked:
            peers[str(source)].update((root,str(source)))
    for source in ids:
        bank=linked.get(str(source))
        if bank:
            roots=bank['target']['roots']
            if roots[0] not in peers:
                peers[roots[0]]=set(roots)
    ids.update(UUID(root) for roots in peers.values() for root in roots)
    page = db.info.get('translation_page_payments')
    if page:
        page.load_payments(db, ids)
        amounts = page.amounts
        confirmations = {str(uid):record_value(page.confirmations[uid]) for uid in ids if page.confirmations[uid]}
    else:
        amounts={str(uid):amount for uid,amount in db.query(FinanceRecord.project_id,func.sum(FinancePayment.actual_amount)).join(FinancePayment,FinancePayment.finance_id==FinanceRecord.id).filter(FinanceRecord.project_id.in_(ids)).group_by(FinanceRecord.project_id)}
        confirmations={str(row.project_id):record_value(row) for row in db.query(TranslationPaymentConfirmation).filter(TranslationPaymentConfirmation.project_id.in_(ids))} if ready(db) else {}
    def registered(root):
        state=confirmations.get(root,{})
        if state.get('is_paid') and state.get('payment_option')=='full':
            return {state.get('full_payment_currency') or 'CNY':state.get('full_payment_amount')}
        code=state.get('full_payment_currency') if state.get('full_payment_source')=='details' else None
        return {code or 'CNY':amounts[root]} if amounts.get(root) else {}
    received_by_source={}
    reference_totals = page.reference_totals if page else {}
    for item in items:
        source_id,status,merged=settlement_states[item['id']]
        source_key=str(source_id)
        confirmation=confirmations.get(source_key,{})
        incoming=linked.get(str(item['id'])) or linked.get(source_key)
        if incoming:
            confirmation=auto_payment(incoming)
            item['incoming_note']=confirmation['receipt_proofs']
            item['ledger_payment_source_id']=str(incoming['target']['roots'][0])
            if incoming['target'].get('board'):
                item['incoming_board']=incoming['target']['board']
        amount=confirmation.get('full_payment_amount') if confirmation.get('is_paid') and confirmation.get('payment_option')=='full' else amounts.get(source_key,0)
        refund_total=incoming_receipt_total(confirmation)
        if refund_total:
            code,amount=refund_total
            item.update(refund_fields(confirmation),payment_received_totals={code:format(amount,'.2f')},
                        received_totals={code:format(amount,'.2f')},
                        payment_amount_mismatch=amount!=Decimal(str(confirmation['full_payment_amount'])))
            if item.get('payment_confirmation') is not None:
                item['payment_confirmation']={**item['payment_confirmation'],**confirmation}
        elif (incoming or merged) and confirmation.get('payment_option')!='full':
            # 原手工实付和各次银行进账保留各自币种，不能将人民币定金算入美元尾款。
            anchor=item.get('ledger_payment_source_id',source_key)
            if anchor not in received_by_source:
                sources=[registered(root) for root in peers.get(anchor, {source_key})]
                if incoming:
                    sources.extend({r.get('currency') or 'CNY':r['amount']} for r in parts(incoming))
                received_by_source[anchor]=money_sum(sources)
            totals=received_by_source[anchor]
            if totals:
                amount=totals.get(confirmation.get('full_payment_currency') or 'CNY',amount)
                item['payment_received_totals']=totals
        item['payment_status']=status;item['payment_actual_total']=format(Decimal(str(amount)),'.2f') if amount is not None else None
        item['payment_currency']=confirmation.get('full_payment_currency','CNY')
        billed = item.get('billing_totals') or {}
        if status=='unpaid' and not amount and len(billed)==1:
            item['payment_currency']=next(iter(billed))
        if check_amount and status=='full' and not incoming:
            reference_key = confirmation.get('full_payment_total_key') or f"billing:{item['payment_currency']}"
            from translation_payment_confirmation import project_totals
            if merged or reference_key.startswith(('statement:', 'monthly:', 'orders:')):
                scope = (source_id, reference_key)
                if scope not in reference_totals:
                    if page and source_id in page.projects:
                        reference_totals[scope] = page.reference(db, source_id, reference_key, confirmation)
                    else:
                        totals = project_totals(db, source_id)['items']
                        reference_totals[scope] = next((t['amount'] for t in totals if t['key'] == reference_key), None)
                expected = reference_totals[scope]
                reference_item = {**item, 'billing_totals': {reference_key.partition(':')[2]:expected}}
                reference = {'full_payment_total_key': f"billing:{reference_key.partition(':')[2]}"}
                item['payment_amount_mismatch']=payment_amount_mismatches(reference_item,reference)
            else:
                item['payment_amount_mismatch']=payment_amount_mismatches(item,confirmation)
        # 付款属于母订单，下级展示同一份付款状态。
        pending=list(item.get('children',[]))
        while pending:
            child=pending.pop();child['payment_status']=item['payment_status']
            if refund_total:
                child.update(refund_fields(confirmation))
            if 'payment_amount_mismatch' in item:
                child['payment_amount_mismatch']=item['payment_amount_mismatch']
            pending.extend(child.get('children',[]))
    return result

def payment_status_condition(db,status,*,include_incoming=True):
    from translation_payment_confirmation import TranslationPaymentConfirmation,ready
    from payment_deposit_refund import FILTER
    flagged=false()
    if include_incoming:
        from incoming_payments import index,possible_deposit_refund
        ids=[UUID(uid) for uid,row in index(db).items() if possible_deposit_refund(row)
             and row['target'].get('module')=='translation']
        if ids:
            flagged=TranslationProject.id.in_(ids)
    if status==FILTER:
        return flagged
    def paid_stage(stage=None):
        conditions=[FinanceRecord.project_id==TranslationProject.id,FinancePayment.actual_amount.is_not(None)]
        if stage:conditions.append(FinancePayment.stage_type==stage)
        else:conditions.append(FinancePayment.actual_amount>0)
        return exists(select(1).select_from(FinancePayment).join(FinanceRecord,FinanceRecord.id==FinancePayment.finance_id).where(*conditions).correlate(TranslationProject))
    paid=false();manual_full=false()
    if ready(db):
        base=[TranslationPaymentConfirmation.project_id==TranslationProject.id,TranslationPaymentConfirmation.is_paid.is_(True)]
        paid=exists(select(1).where(*base).correlate(TranslationProject))
        option=func.replace(TranslationPaymentConfirmation.payment_option,' ','')
        manual_full=exists(select(1).where(*base,or_(option=='full',option.contains('"type":"full"'))).correlate(TranslationProject))
    full=or_(manual_full,paid_stage('final'),flagged)
    mid=paid_stage('mid')
    any_paid=or_(paid,paid_stage())
    return {'paid':or_(full,mid,any_paid),'full':full,'mid':and_(~full,mid),'deposit':and_(~full,~mid,any_paid),'unpaid':and_(~full,~mid,~any_paid)}[status]
