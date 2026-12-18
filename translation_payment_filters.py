"""付款状态筛选：四种阶段互斥，已付款汇总各已付阶段；实付尾款按全款处理。"""
from sqlalchemy import select,exists,and_,or_,false,func,case
from models import TranslationProject,FinanceRecord,FinancePayment


def payment_record_condition(db):
    recorded=exists(select(1).select_from(FinancePayment).join(
        FinanceRecord,FinanceRecord.id==FinancePayment.finance_id
    ).where(FinanceRecord.project_id==TranslationProject.id).correlate(TranslationProject))
    return or_(recorded,payment_status_condition(db,'paid'))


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

    groups = {}
    monthly_groups = {}
    for project in projects:
        groups[project.id] = (project.id,)
        key=settlement_group_key(project)
        if key[3] not in GROUPED_SETTLEMENT_MODES:
            continue
        client,month=key[:2]
        if not client or not month:
            continue
        if key not in monthly_groups:
            monthly_groups[key]=tuple(sorted({project.id,*(peer.id for peer in monthly_tax_projects(db,project))}))
        groups[project.id]=monthly_groups[key]
    ids = sorted({uid for group in groups.values() for uid in group})
    # 银行进账在下面一次覆盖每个项目，SQL 仅查原始登记。
    state = case((payment_status_condition(db,'full',include_incoming=False),'full'),
                 (payment_status_condition(db,'mid',include_incoming=False),'mid'),
                 (payment_status_condition(db,'deposit',include_incoming=False),'deposit'),else_='unpaid')
    states = {}
    for offset in range(0,len(ids),1000):
        states.update(db.query(TranslationProject.id,state).filter(TranslationProject.id.in_(ids[offset:offset+1000])).all())
    from incoming_payments import index, possible_deposit_refund, status
    linked = index(db)
    for uid in ids:
        if str(uid) in linked:
            states[uid]=status(linked[str(uid)])
    priority = {'unpaid':0,'deposit':1,'mid':2,'full':3}
    shared = {}
    result = {}
    for project_id, group in groups.items():
        if group not in shared:
            source = max(group,key=lambda uid:(priority[states.get(uid,'unpaid')],
                                               possible_deposit_refund(linked.get(str(uid)))))
            shared[group] = (source,states.get(source,'unpaid'),len(group)>1)
        result[str(project_id)] = shared[group]
    return result


def attach_payment_status(db,result,*,settlement_states,check_amount=True):
    from decimal import Decimal
    from payment_deposit_refund import incoming_receipt_total,refund_fields
    from translation_payment_confirmation import TranslationPaymentConfirmation,ready,record_value
    items=result.get('items',[])
    if not items:return result
    ids={settlement_states[item['id']][0] for item in items}
    amounts={str(uid):amount for uid,amount in db.query(FinanceRecord.project_id,func.sum(FinancePayment.actual_amount)).join(FinancePayment,FinancePayment.finance_id==FinanceRecord.id).filter(FinanceRecord.project_id.in_(ids)).group_by(FinanceRecord.project_id)}
    confirmations={str(row.project_id):record_value(row) for row in db.query(TranslationPaymentConfirmation).filter(TranslationPaymentConfirmation.project_id.in_(ids))} if ready(db) else {}
    from incoming_payments import index, confirmation as auto_payment
    linked=index(db)
    reference_totals={}
    for item in items:
        source_id,status,merged=settlement_states[item['id']]
        source_key=str(source_id)
        confirmation=confirmations.get(source_key,{})
        original_currency=(confirmation.get('full_payment_currency') if confirmation.get('full_payment_source')=='details' else None) or 'CNY'
        incoming=linked.get(str(item['id'])) or linked.get(source_key)
        if incoming:
            confirmation=auto_payment(incoming)
            item['incoming_note']=confirmation['receipt_proofs']
        amount=confirmation.get('full_payment_amount') if confirmation.get('is_paid') and confirmation.get('payment_option')=='full' else amounts.get(source_key,0)
        refund_total=incoming_receipt_total(confirmation)
        if refund_total:
            code,amount=refund_total
            item.update(refund_fields(confirmation),payment_received_totals={code:format(amount,'.2f')},
                        received_totals={code:format(amount,'.2f')},
                        payment_amount_mismatch=amount!=Decimal(str(confirmation['full_payment_amount'])))
            # 即使同一对账单跨月或含逐笔项目，整单实收也只按一个来源累计一次。
            item['ledger_payment_source_id']=str(incoming['target']['roots'][0])
            if item.get('payment_confirmation') is not None:
                item['payment_confirmation']={**item['payment_confirmation'],**confirmation}
        elif incoming and confirmation.get('payment_option')!='full':
            from incoming_payments import parts
            from finance_settlement_ledger import money_sum
            # 原手工实付和各次银行进账保留各自币种，不能将人民币定金算入美元尾款。
            totals=money_sum([{original_currency:amount} if amount else {},
                              *[{r.get('currency') or 'CNY':r['amount']} for r in parts(incoming)]])
            amount=totals[confirmation['full_payment_currency']]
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
                if source_id not in reference_totals:
                    reference_totals[source_id]=project_totals(db,source_id)['items']
                selected = next((total for total in reference_totals[source_id] if total['key'] == reference_key), None)
                reference_item = {**item, 'billing_totals': {selected['currency']: selected['amount']} if selected else {}}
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
        from uuid import UUID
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
