"""项目付款确认与永久支付凭证，收费窗口和付款明细共用。"""
from uuid import UUID, uuid4
from decimal import Decimal
import json
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Boolean,Column,DateTime,ForeignKey,Integer,JSON,Text,Uuid,inspect
from fastapi import HTTPException
from models import Base,TranslationProject
from annotation_progress_time import business_now,business_datetime
from settlement_payment_plan import PaymentPeriod, PaymentPlan
from payment_plan_storage import check_total, only_plan, requested_plan, translation_scope, translation_totals


class TransferProject(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    module: Literal['translation', 'interpretation', 'annotation', 'recruitment']
    project_id: UUID
    order_no: str = Field(min_length=1, max_length=50)
    client_name: str = Field(max_length=255)
    project_name: str = Field(max_length=500)
    received_at: str | None = Field(default=None, max_length=40)


class TransferPayment(PaymentPeriod):
    payer: str = Field(default='',max_length=255)
    remark: str = Field(default='',max_length=2000)
    # 内层始终记录客户支付，外层仍为公司到账时间及账户。
    proofs: str = Field(default='', max_length=20000)
    payer_account: str = Field(default='', max_length=255)
    operator_name: str = Field(default='', max_length=255)
    channel: str | None = Field(default=None, min_length=1, max_length=50)
    project: TransferProject | None = None
    method: str = Field(min_length=1, max_length=50)
    recipient: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode='after')
    def validate_transfer(self):
        from editor_screenshot_service import references
        if len(references(self.proofs)) > 9:
            raise ValueError('客户经理支付截图最多9张')
        if self.channel is None and self.project is None and self.recipient and self.name:
            return self  # 兼容原人员中转记录
        if not self.channel or not self.project or self.recipient or self.name:
            raise ValueError('请填写客户负责人付款方式并选择关联项目')
        return self


class PaymentTiming(PaymentPeriod):
    payer: str = Field(default='',max_length=255)
    remark: str = Field(default='',max_length=2000)
    transfer: TransferPayment | None = None


class FullReceipt(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    id: UUID
    actual_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    payment_method: str = Field(min_length=1, max_length=50)
    payment_timing: PaymentTiming
    proofs: str = Field(default='', max_length=20000)


class PaymentConfirmationWrite(BaseModel):
    full_receipts: list[FullReceipt] = Field(default_factory=list, max_length=100)
    payment_plan: PaymentPlan | None = None
    payment_plan_version: str | None = Field(default=None,max_length=64,exclude=True)
    payment_timing: PaymentTiming | None = None
    model_config=ConfigDict(extra='ignore')
    revision:int=Field(default=0,ge=0)
    clear_details:bool=False
    replace_details:bool=False
    is_paid:bool=False
    payment_option:Literal['full','deposit','once']|None=None
    payment_account:str=Field(default='',max_length=50)
    proofs:str=Field(default='',max_length=20000)
    receipt_proofs:str=Field(default='',max_length=20000)
    full_payment_amount:Decimal|None=Field(default=None,ge=0,max_digits=14,decimal_places=2)
    full_payment_currency:str=Field(default='CNY',pattern=r'^[A-Z]{3}$')
    full_payment_total_key:str|None=Field(default=None,max_length=80)
    matched_order_ids:list[UUID]|None=Field(default=None,max_length=500)
    mismatch_reason:str=Field(default='',max_length=2000)

    @model_validator(mode='after')
    def paid_option(self):
        from editor_screenshot_service import references
        if self.full_receipts:
            parts = self.full_receipts
            if not self.is_paid or self.payment_option != 'full' or len(parts) < 2:
                raise ValueError('多笔全款至少需要两笔实收')
            if len({p.id for p in parts}) != len(parts) or any(p.id.int == 0 for p in parts):
                raise ValueError('实收明细编号重复或无效')
            if sum(p.actual_amount for p in parts) != self.full_payment_amount:
                raise ValueError('各笔实收合计必须等于全款金额')
            seen = set()
            for part in parts:
                refs = set(references(part.proofs))
                if len(refs)>9 or refs & seen:
                    raise ValueError('每笔最多9张截图，同一截图不能用于多笔实收')
                seen.update(refs)
            self.payment_timing = None
            methods = {p.payment_method for p in parts}
            self.payment_account = parts[0].payment_method if len(methods)==1 else ''
        if self.payment_timing and self.is_paid and self.payment_option=='full' and not self.payment_account.strip():
            raise ValueError('请选择付款方式')
        if self.is_paid and not self.payment_option:raise ValueError('请选择付款情况')
        if len(references(self.proofs))>9 or len(references(self.receipt_proofs))>9:raise ValueError('支付截图最多9张')
        return self


class TranslationPaymentConfirmation(Base):
    __tablename__='translation_payment_confirmation'
    project_id=Column(Uuid,ForeignKey('translation_project.id',ondelete='CASCADE'),primary_key=True)
    revision=Column(Integer,nullable=False,default=0)
    is_paid=Column(Boolean,nullable=False,default=False)
    payment_option=Column(Text)
    proofs=Column(Text,nullable=False,default='')
    updated_by=Column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    updated_at=Column(DateTime(timezone=True),nullable=False,default=business_now)


class TranslationPaymentConfirmationHistory(Base):
    __tablename__='translation_payment_confirmation_history'
    id=Column(Uuid,primary_key=True,default=uuid4)
    project_id=Column(Uuid,ForeignKey('translation_project.id',ondelete='CASCADE'),nullable=False,index=True)
    revision=Column(Integer,nullable=False)
    actor_id=Column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    actor_name=Column(Text,nullable=False)
    before=Column(JSON,nullable=False)
    after=Column(JSON,nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,default=business_now)


def ready(db):
    key='translation_payment_confirmation_ready'
    if key not in db.info:
        schema=inspect(db.connection())
        db.info[key]=all(schema.has_table(model.__tablename__) for model in (TranslationPaymentConfirmation,TranslationPaymentConfirmationHistory))
    return db.info[key]


def read(db,project_id):
    row=db.get(TranslationPaymentConfirmation,project_id) if ready(db) else None
    from incoming_payments import index, confirmation
    linked = index(db).get(str(project_id))
    return {**record_value(row),**confirmation(linked)} if linked else record_value(row)


def record_value(row):
    option=row.payment_option if row else None
    account=''
    data={}
    full={};detail_proofs={};detail_order=[];detail_matches={};receipt_proofs='';detail_receipts={}
    if option and option.startswith('{'):
        try:
            data=json.loads(option);receipt_proofs=data.get('receipt_proofs','');detail_receipts=data.get('detail_receipts',{});option=data.get('type');account=data.get('account','');full=data.get('full_payment') or {};detail_proofs=data.get('detail_proofs') or {};detail_order=data.get('detail_order') or []
            detail_matches=data.get('detail_matches') or {}
        except (ValueError,AttributeError):option=None
    detail_proofs={str(key):value for key,value in detail_proofs.items() if isinstance(value,str)} if isinstance(detail_proofs,dict) else {}
    detail_order=[key for key in detail_order if isinstance(key,str)] if isinstance(detail_order,list) else []
    return {'revision':row.revision if row else 0,'is_paid':bool(row.is_paid) if row else False,
            'payment_plan':data.get('payment_plan'),
            'payment_timing':data.get('payment_timing'),'payment_details_timing':data.get('detail_timing',{}),
            'receipt_proofs':receipt_proofs,'payment_details_receipts':detail_receipts,'payment_option':option,'payment_account':account,'proofs':row.proofs or '' if row else '',
            'full_receipts':full.get('receipts') or [],'full_payment_source':full.get('source'),'full_payment_amount':full.get('amount'),'full_payment_currency':full.get('currency','CNY'),
            'full_payment_total_key':full.get('total_key'),'mismatch_reason':full.get('mismatch_reason',''),
            'matched_order_ids':full.get('matched_order_ids',[]),
            'full_match_status':full.get('match_status','unverified' if row and row.is_paid and option=='full' else 'none'),
            'full_reference_label':full.get('reference_label',''),'full_reference_amount':full.get('reference_amount'),
            'full_payment_confirmed_by':full.get('confirmed_by'),
            'full_payment_confirmed_by_name':full.get('confirmed_by_name'),
            'full_payment_confirmed_at':full.get('confirmed_at'),
            'payment_details_proofs':detail_proofs,
            **({'payment_detail_matches':detail_matches} if detail_matches else {}),
            **({'payment_detail_order':detail_order} if detail_order else {})}


def guard_receipts(db,project_id,previous,submitted):
    """已核对的付款不能通过旧版表单丢失明细，或更换流水所指向的金额。"""
    saved=previous.get('full_receipts') or []
    if not saved and not submitted.full_receipts:
        return
    new=[p.model_dump(mode='json') for p in submitted.full_receipts]
    if new==saved and submitted.full_payment_currency==previous.get('full_payment_currency'):
        return
    if saved and 'full_receipts' not in submitted.model_fields_set and submitted.is_paid and submitted.payment_option=='full':
        raise HTTPException(409,'付款已拆分，请刷新窗口后重新登记')
    from icbc_payment_reviews import with_project_reviews
    state=with_project_reviews(db,project_id,{'confirmation':{}})
    if state['confirmation'].get('incoming_reviews'):
        raise HTTPException(409,'已有流水关联，请先在进账核对中解除关联，再调整实收明细')


def billing_reference(totals,selected,currency):
    # 整单全款不得用子集金额绕过母单核对。跨单汇总仍按结算单元核对。
    if selected and selected['key'].startswith(('monthly:', 'statement:')):
        return selected
    if selected and selected['key'].startswith('orders:'):
        group=next((row for row in totals if row['key']=='monthly:'+currency),None)
        if group:return group
    return next((row for row in totals if row['key']=='billing:'+currency),selected)


def project_totals(db,project_id):
    from translation_customer_finance import read as read_finance, payment_summary
    from translation_document_requirements import GROUPED_SETTLEMENT_MODES
    import crud
    data=read_finance(db,project_id)
    node=data['item']
    items=[]
    if node['payment_method'] in GROUPED_SETTLEMENT_MODES and node['client_id'] and node['billing_month']:
        project=crud.get_translation_project(db,project_id)
        summary=payment_summary(db,project,node['payment_method'])
        if summary['order_count']>1 and not summary['pending']:
            items.extend({'key':f'monthly:{currency}','label':'费用汇总','currency':currency,
                          'amount':format(amount,'.2f'),'taxMode':None}
                         for currency,amount in summary['billing_totals'].items())
        # Historical confirmations can still point to a generated statement.
        if ((node.get('payment_confirmation') or {}).get('full_payment_total_key') or '').startswith('statement:'):
            statement=payment_summary(db,project,'statement')
            if not statement['pending']:
                items.extend({'key':f'statement:{currency}','label':'对账单总价','currency':currency,
                              'amount':format(amount,'.2f'),'taxMode':None}
                             for currency,amount in statement['billing_totals'].items())
    for key,label,field in [('billing','项目计费金额','billing_totals'),('excl','不含税总价','totals_excl_tax'),('incl','含税总价','totals_incl_tax'),('adjusted','调整后总价','adjusted_totals')]:
        for currency,amount in node.get(field,{}).items():
            items.append({'key':f'{key}:{currency}','label':label,'currency':currency,'amount':format(Decimal(amount),'.2f'),
                          'taxMode':node.get('effective_billing_tax_mode') if key=='billing' else 'incl_tax' if key=='incl' else 'excl_tax' if key=='excl' else None})
    confirmation=node.get('payment_confirmation') or {}
    if confirmation.get('matched_order_ids'):
        try:
            items.append(matched_order_total(payment_match_roots(db,project_id),confirmation['matched_order_ids'],
                                             confirmation['full_payment_currency']))
        except HTTPException:
            pass
    return {'items':items,'version':data['version']}


def attach(db,projects):
    projects=projects or []
    if not projects:
        return
    from incoming_payments import index, confirmation, prime_translation_payments
    ids = [project.id for project in projects]
    page = db.info.get('translation_page_payments')
    if page:
        page.load_confirmations(db, ids)
        prime_translation_payments(db, ids)
        values = page.confirmations
    else:
        values={row.project_id:row for row in db.query(TranslationPaymentConfirmation).filter(TranslationPaymentConfirmation.project_id.in_(ids)).all()} if ready(db) else {}
    payments = index(db)
    for project in projects:
        row=values.get(project.id)
        linked=payments.get(str(project.id))
        project.payment_confirmation={**record_value(row),**confirmation(linked)} if linked else record_value(row)


def payment_match_roots(db, project_id):
    from translation_customer_finance import read as read_finance, payment_summary, payment_match_order
    from translation_document_requirements import GROUPED_SETTLEMENT_MODES
    root=read_finance(db,project_id)['item']
    if root['payment_method'] in GROUPED_SETTLEMENT_MODES:
        summary=payment_summary(db,db.get(TranslationProject,project_id),root['payment_method'],include_orders=True)
        if summary['order_count']>1:
            return summary['orders']
    if root.get('page_split_own'):
        return [payment_match_order(root)]
    return [payment_match_order(node) for node in root['children']]


def matched_order_total(roots, order_ids, currency=None):
    selected={str(uid) for uid in order_ids}
    if len(selected)!=len(order_ids):
        raise HTTPException(422,'匹配订单不能重复')
    found=set()
    amount=Decimal(0)
    def visit(node, parent_selected=False):
        nonlocal amount
        chosen=node['id'] in selected
        if chosen:
            if parent_selected:
                raise HTTPException(422,'请勿同时匹配上级订单和其下级订单')
            found.add(node['id'])
            own=node.get('page_split_own') or node
            totals=own['billing_totals']
            if node.get('fixed_pricing_from') or own['incomplete'] or not totals:
                raise HTTPException(422,'所选订单计费金额待补齐')
            if currency:
                if currency not in totals:
                    raise HTTPException(422,'所选订单缺少当前付款币种的计费金额')
                amount+=Decimal(str(totals[currency]))
        for child in node['children']:
            visit(child,parent_selected or (chosen and not node.get('page_split_own')))
    for node in roots:
        visit(node)
    if selected!=found:
        raise HTTPException(409,'匹配订单已不在当前结算范围，请重新选择')
    return {'key':f'orders:{currency}','label':'所选订单计费合计','currency':currency,'amount':format(amount,'.2f')}


def already_cleared(payload,current):
    return bool(payload and not payload.is_paid and payload.clear_details and not current['is_paid']
                and requested_plan(payload,current)==current.get('payment_plan')
                and not current.get('receipt_proofs') and not current.get('payment_details_receipts') and not current['payment_option'] and not current['payment_account'] and not current['proofs']
                and current['full_payment_amount'] is None)


def _save_plan(db,project_id,row,actor_id,before,plan):
    """局部更新原 JSON，避免将进账核对投影、确认信息或历史付款重写为手工实收。"""
    if plan == before.get('payment_plan'):
        return before
    if row is None:
        row=TranslationPaymentConfirmation(project_id=project_id,revision=0)
        db.add(row)
    option=row.payment_option
    try:
        data=json.loads(option) if option and option.startswith('{') else {'type':option}
    except ValueError as exc:
        raise HTTPException(409,'原付款信息无法解析，请先核实后再调整付款计划') from exc
    data['payment_plan']=plan
    row.payment_option=json.dumps(data,ensure_ascii=False)
    row.revision+=1
    row.updated_by=actor_id
    row.updated_at=business_now()
    db.flush()
    after=read(db,project_id)
    from models import AppUser
    actor=db.get(AppUser,actor_id) if actor_id else None
    append_history(db,project_id,row.revision,actor,before,
                   {**after,'action':'修改付款计划' if plan else '清除付款计划'})
    return after


def save(db,project_id,payload,actor_id,cleared_payments=None,detail_proofs=None,payment_details_before=None,payment_details_after=None,*,confirm_full=False,detail_order=None,detail_matches=None,detail_receipts=None):
    if payload is None:return read(db,project_id)
    from incoming_payments import index
    linked=str(project_id) in index(db)
    if linked and ('payment_plan' not in payload.model_fields_set or confirm_full):
        raise HTTPException(409,'已通过进账核对登记，请在进账核对中调整')
    if not ready(db):raise HTTPException(503,'付款确认存储尚未初始化')
    # 所有入口锁同一母订单，状态与既有付款记录不会分别覆盖。
    project=db.query(TranslationProject).filter_by(id=project_id).with_for_update().first()
    if project is None:raise HTTPException(404,'笔译项目不存在')
    row=db.query(TranslationPaymentConfirmation).filter_by(project_id=project_id).with_for_update().populate_existing().first()
    before=read(db,project_id)
    plan=requested_plan(payload,before)
    if payload.revision!=before['revision']:
        if already_cleared(payload,before):
            from translation_payment_service import read as read_payments
            if not read_payments(db,project)['payments']:return before
        raise HTTPException(409,'付款情况已被修改，请重新打开后编辑')
    if 'payment_plan' in payload.model_fields_set:
        _,owners,shared=translation_scope(db,project,lock=True)
        if payload.payment_plan_version and payload.payment_plan_version!=shared.get('payment_plan_version'):
            raise HTTPException(409,'付款计划或结算范围已变化，请重新打开后保存')
        prior=shared or before
        if plan and plan!=prior.get('payment_plan'):
            check_total(plan,prior,translation_totals(db,project))
        shared_change=plan!=prior.get('payment_plan')
        if shared_change:
            # 若原先各自有计划的项目后来合并，只有重新设定计划后才合并原保存点。
            for extra in owners[1:]:
                _save_plan(db,extra.project_id,extra,actor_id,read(db,extra.project_id),None)
                if extra.project_id==project_id:
                    before=read(db,project_id)
        if owners and owners[0].project_id!=project_id:
            # 从同组另一母单修改时，只更新原保存点。实付款及进账关联仍归原订单。
            owner=owners[0]
            if shared_change:
                _save_plan(db,owner.project_id,owner,actor_id,read(db,owner.project_id),plan)
            plan=before.get('payment_plan')
            if linked or only_plan(payload):
                if linked and not shared_change and not only_plan(payload):
                    raise HTTPException(409,'已通过进账核对登记，请在进账核对中调整')
                _,_,latest=translation_scope(db,project)
                return {**before,**latest}
    if linked or only_plan(payload):
        if linked and plan==before.get('payment_plan') and not only_plan(payload):
            raise HTTPException(409,'已通过进账核对登记，请在进账核对中调整')
        return _save_plan(db,project_id,row,actor_id,before,plan)
    guard_receipts(db,project_id,before,payload)
    if not payload.full_receipts and 'payment_timing' not in payload.model_fields_set and before.get('payment_timing') and payload.payment_option=='full':
        payload=payload.model_copy(update={'payment_timing':PaymentTiming.model_validate(before['payment_timing'])})
    if 'receipt_proofs' not in payload.model_fields_set:payload=payload.model_copy(update={'receipt_proofs':before.get('receipt_proofs','')})
    clearing=not payload.is_paid
    if not clearing and not before['is_paid']:
        from translation_customer_finance import preserve_paid_monthly_members
        preserve_paid_monthly_members(db,project)
    if clearing:
        if cleared_payments is None:
            from translation_payment_service import read as read_payments
            cleared_payments=read_payments(db,project)['payments']
        if payload.clear_details:payload=payload.model_copy(update={'payment_option':None,'payment_account':'','proofs':'','receipt_proofs':'','full_payment_amount':None,'full_payment_total_key':None,'mismatch_reason':''})
    replacing=payload.replace_details
    matches=payload.matched_order_ids
    matches=[str(uid) for uid in matches] if matches is not None else before['matched_order_ids']
    if clearing or payload.payment_option!='full':
        matches=[]
    previous_matches=before.get('payment_detail_matches',{})
    next_matches={} if clearing else detail_matches if detail_matches is not None else {} if replacing else previous_matches
    detail_timing=before.get('payment_details_timing',{})
    if clearing or replacing:detail_timing={}
    if payment_details_after is not None:
        detail_timing={str(item['id']):item['payment_timing'] for item in payment_details_after if item.get('payment_timing')}
    next_receipts={} if clearing else detail_receipts if detail_receipts is not None else {} if replacing else before.get('payment_details_receipts',{})
    next_proofs={} if clearing else detail_proofs if detail_proofs is not None else {} if replacing else before.get('payment_details_proofs',{})
    previous_order=before.get('payment_detail_order',[])
    next_order=[] if clearing else detail_order if detail_order is not None else [] if replacing else previous_order
    details_changed=(next_receipts!=before.get('payment_details_receipts',{}) or next_proofs!=before.get('payment_details_proofs',{})
                     or next_matches!=previous_matches
                     or next_order!=previous_order
                     or payment_details_before is not None and payment_details_before!=payment_details_after)
    if replacing and cleared_payments is None:
        from translation_payment_service import read as read_payments
        from models import FinanceRecord,FinancePayment
        cleared_payments=read_payments(db,project)['payments']
        ids=db.query(FinanceRecord.id).filter(FinanceRecord.project_id==project_id)
        db.query(FinancePayment).filter(FinancePayment.finance_id.in_(ids)).delete(synchronize_session=False)
        db.flush()
        for finance in db.query(FinanceRecord).filter(FinanceRecord.project_id==project_id):db.expire(finance,['payments'])
    source='manual'
    if payload.is_paid and payload.payment_option=='deposit':
        from models import FinanceRecord,FinancePayment
        details=db.query(FinancePayment).join(FinanceRecord,FinancePayment.finance_id==FinanceRecord.id).filter(FinanceRecord.project_id==project_id).all()
        if any(item.stage_type=='final' for item in details):
            if any(item.actual_amount is None for item in details):raise HTTPException(422,'登记尾款后，请填写每次付款的实际金额再核对总价')
            source='details'
            payload=payload.model_copy(update={'full_payment_amount':sum((Decimal(item.actual_amount) for item in details),Decimal('0')).quantize(Decimal('.01'))})
    values=payload.model_dump(exclude={'revision','clear_details','replace_details','matched_order_ids'})
    values['full_receipts']=[p.model_dump(mode='json') for p in payload.full_receipts]
    values['payment_plan']=plan
    values['payment_timing']=payload.payment_timing.model_dump(mode='json') if payload.payment_timing and payload.payment_option=='full' and payload.is_paid else None
    values['matched_order_ids']=matches
    if values['full_payment_amount'] is not None:values['full_payment_amount']=format(values['full_payment_amount'],'.2f')
    full={}
    unchanged=values=={key:before[key] for key in values}
    if (plan!=before.get('payment_plan') and not details_changed and not replacing and not confirm_full
            and not payload.clear_details and all(v==before[k] for k,v in values.items() if k!='payment_plan')):
        return _save_plan(db,project_id,row,actor_id,before,plan)
    same_full_payment=all(values[key]==before[key] for key in ('full_receipts','payment_timing','is_paid','payment_option','payment_account','proofs','receipt_proofs','full_payment_amount','full_payment_currency','matched_order_ids'))
    if payload.is_paid and (payload.payment_option=='full' or source=='details'):
        if payload.full_payment_amount is None:
            if unchanged:return before  # 兼容未登记金额的历史全款确认，不把它冒认为已匹配。
            raise HTTPException(422,'请填写已付全款金额并核对项目总价')
        totals=project_totals(db,project_id)['items']
        selected=matched_order_total(payment_match_roots(db,project_id),matches,payload.full_payment_currency) if matches else next(
            (item for item in totals if item['key']==payload.full_payment_total_key and not item['key'].startswith('orders:')),None)
        if selected is None and payload.full_payment_total_key and not payload.full_payment_total_key.startswith('orders:'):
            if payload.full_payment_total_key.startswith(('statement:', 'monthly:')):
                raise HTTPException(409,'当前付款币种的汇总金额待核对，请确认汇总项目和金额后重试')
            raise HTTPException(409,'选定的项目总价已变化，请重新选择')
        if selected is None:selected=next((item for item in totals if item['key'].split(':')[0] not in ('statement','monthly','orders') and item['currency']==payload.full_payment_currency and Decimal(item['amount'])==payload.full_payment_amount),None)
        selected = billing_reference(totals,selected,payload.full_payment_currency)
        matched=bool(selected and selected['currency']==payload.full_payment_currency and Decimal(selected['amount'])==payload.full_payment_amount)
        if not matched and not payload.mismatch_reason.strip():raise HTTPException(422,'全款金额与项目总价不匹配，请填写原因')
        values['full_payment_total_key']=selected['key'] if selected else None
        values['mismatch_reason']='' if matched else payload.mismatch_reason.strip()
        full={'receipts':values['full_receipts'],'source':source,'amount':values['full_payment_amount'],'currency':payload.full_payment_currency,'total_key':values['full_payment_total_key'],
              'matched_order_ids':matches,
              'match_status':'matched' if matched else 'mismatch','mismatch_reason':values['mismatch_reason'],
              'reference_label':selected['label'] if selected else '项目暂无匹配总价','reference_amount':selected['amount'] if selected else None}
        if unchanged and not confirm_full and not details_changed and before['full_match_status']==full['match_status'] and before['full_reference_amount']==full['reference_amount'] and before['full_payment_source']==source:return before
    elif unchanged and not details_changed and before['full_match_status']=='none' and not cleared_payments:return before
    from translation_settlement_number import apply as issue_settlement_numbers
    issue_settlement_numbers(db,project_id,only_full=not bool(cleared_payments))
    from editor_screenshot_service import references,valid_references,ready as screenshots_ready,api_time,now,promote_business_references
    from editor_screenshot_models import EditorScreenshot
    manager_proofs = [((timing or {}).get('transfer') or {}).get('proofs', '')
                      for timing in (values['payment_timing'], *detail_timing.values())]
    proof_text='\n'.join([payload.proofs,payload.receipt_proofs,*next_proofs.values(),*next_receipts.values(),*manager_proofs,
        *(p.proofs for p in payload.full_receipts),
        *(p.payment_timing.transfer.proofs for p in payload.full_receipts if p.payment_timing.transfer)])
    ids=references(proof_text)
    if ids:
        if ids!=valid_references(proof_text):raise HTTPException(422,'支付截图引用无效，请重新上传')
        if not screenshots_ready(db):raise HTTPException(503,'支付截图存储尚未初始化')
        images=db.query(EditorScreenshot).filter(EditorScreenshot.id.in_(ids)).all()
        if len(images)!=len(ids) or any(not image.blob_sha256 or (image.expires_at and api_time(image.expires_at)<=now()) for image in images):raise HTTPException(422,'支付截图不存在或已过期，请重新上传')
        promote_business_references(db,ids)
    if clearing and cleared_payments:
        from models import FinanceRecord,FinancePayment
        ids=db.query(FinanceRecord.id).filter(FinanceRecord.project_id==project_id)
        db.query(FinancePayment).filter(FinancePayment.finance_id.in_(ids)).delete(synchronize_session=False)
        db.flush()
        for finance in db.query(FinanceRecord).filter(FinanceRecord.project_id==project_id):db.expire(finance,['payments'])
    if row is None:row=TranslationPaymentConfirmation(project_id=project_id,revision=0);db.add(row)
    row.is_paid=payload.is_paid;row.proofs=payload.proofs
    row.payment_option=payload.payment_option
    from models import AppUser
    actor=db.get(AppUser,actor_id) if actor_id else None
    if full and payload.payment_option == 'full':
        if confirm_full:
            full.update(confirmed_by=str(actor_id), confirmed_by_name=(actor.full_name or actor.username) if actor else None,
                        confirmed_at=business_now().isoformat())
        elif same_full_payment and before['full_payment_confirmed_at']:
            full.update(confirmed_by=before['full_payment_confirmed_by'],
                        confirmed_by_name=before['full_payment_confirmed_by_name'],
                        confirmed_at=before['full_payment_confirmed_at'])
    # 复用既有 Text 存储付款类型及账户，兼容历史纯类型值，无需改表结构。
    if plan or payload.payment_account or full or next_proofs or next_order or next_matches or payload.receipt_proofs or next_receipts:
        row.payment_option=json.dumps({'type':payload.payment_option,'account':payload.payment_account,'full_payment':full,
            'detail_proofs':next_proofs,'detail_order':next_order,'detail_matches':next_matches,'receipt_proofs':payload.receipt_proofs,
            'detail_receipts':next_receipts,'detail_timing':detail_timing,'payment_timing':values['payment_timing'],
            'payment_plan':plan},ensure_ascii=False)
    row.revision+=1;row.updated_by=actor_id;row.updated_at=business_now();db.flush()
    after=read(db,project_id)
    history_before={**before,'payment_details':cleared_payments or []} if clearing or replacing else before
    history_after={**after,'payment_details':[],'action':'清除付款选择'} if clearing else {**after,'payment_details':[],'action':'切换付款状态并清除原付款数据'} if replacing else after
    if confirm_full:history_after['action']='确认全款'
    if replacing and payment_details_after is not None:history_after={**history_after,'payment_details':payment_details_after}
    if details_changed and not (clearing or replacing):
        history_before={**before,'payment_details':payment_details_before or []}
        history_after={**after,'payment_details':payment_details_after or [],'action':'修改付款明细'}
    append_history(db,project_id,row.revision,actor,history_before,history_after)
    issue_settlement_numbers(db,project_id,business_now(),only_full=True)
    return after


def append_history(db,project_id,revision,actor,before,after):
    db.add(TranslationPaymentConfirmationHistory(id=uuid4(),project_id=project_id,revision=revision,
        actor_id=actor.id if actor else None,actor_name=(actor.full_name or actor.username) if actor else '用户',
        before=before,after=after,created_at=business_now()))


def history(db,project_id,page=1,page_size=10):
    if not ready(db):return {'items':[],'total':0}
    query=db.query(TranslationPaymentConfirmationHistory).filter_by(project_id=project_id)
    return {'total':query.count(),'items':[{'id':str(row.id),'revision':row.revision,'actor_name':row.actor_name,
        'created_at':business_datetime(row.created_at).isoformat(),'before':row.before,'after':row.after}
        for row in query.order_by(TranslationPaymentConfirmationHistory.revision.desc(),TranslationPaymentConfirmationHistory.created_at.desc()).offset((page-1)*page_size).limit(page_size)]}


def recheck_after_fee_change(db,project_id,actor_id):
    from incoming_payments import index
    if str(project_id) in index(db):return read(db,project_id)
    current=read(db,project_id)
    if not current['is_paid'] or (current['payment_option']!='full' and current['full_payment_source']!='details') or current['full_payment_amount'] is None:return current
    totals=project_totals(db,project_id)['items']
    selected=next((item for item in totals if item['key']==current['full_payment_total_key']),None)
    if selected is None and (current['matched_order_ids'] or (current['full_payment_total_key'] or '').startswith(('statement:', 'monthly:'))):
        return current  # Keep the original payment reference if its summary is no longer available.
    if selected is None:
        selected=next((item for item in totals if item['key'].split(':')[0] not in ('statement','monthly') and item['currency']==current['full_payment_currency'] and Decimal(item['amount'])==Decimal(current['full_payment_amount'])),None)
    selected=billing_reference(totals,selected,current['full_payment_currency'])
    matched=bool(selected and selected['currency']==current['full_payment_currency'] and Decimal(selected['amount'])==Decimal(current['full_payment_amount']))
    status='matched' if matched else 'mismatch'
    if current['full_match_status']==status and current['full_reference_amount']==(selected['amount'] if selected else None):return current
    current.pop('payment_plan',None)  # 本次仅重新核对全款，不能清除同组其他母单上保存的计划。
    payload=PaymentConfirmationWrite(**{**current,'full_payment_total_key':selected['key'] if selected else None,
        'mismatch_reason':'' if matched else current['mismatch_reason'] or '项目收费总价变更后不匹配，需重新核对全款金额'})
    return save(db,project_id,payload,actor_id)
