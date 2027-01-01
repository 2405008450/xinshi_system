import {paymentTimingLabel,paymentTimingPayload} from './paymentTiming.js'
import {normalizePaymentPlan} from './settlementPaymentPlan.js'
export const paymentOptions=[{value:'deposit',label:'已付定金'},{value:'full',label:'已付全款'}]
export const paymentStatusLabels={unpaid:'未付款',deposit:'已付定金',mid:'已付进度款',full:'已付全款'}
export const fullPaymentMismatchOption={value:'full_mismatch',label:'已付全款（仅有差额）'}
export const fullDepositRefundOption={value:'full_deposit_refund',label:'已付全款（可能需退定金）'}

export function isIncomingMatched(row){
  const match=row?.incoming_matched??row?.incomingMatched
  return match===true||!!(match&&typeof match==='object'&&!Array.isArray(match))||possibleDepositRefund(row)
}

function refundInfo(item){
  if(!item||(item.stage&&item.stage!=='full')||item.registered_link||item.registeredLink)return
  if(item.possible_deposit_refund===true||item.possibleDepositRefund===true)return item
  if(item.target?.possible_deposit_refund===true||item.target?.possibleDepositRefund===true)return item.target
}

function refundMatch(item){
  return refundInfo(item)||refundInfo(item?.incoming_matched??item?.incomingMatched)
}

function depositRefundDetails(row){
  if(!row)return
  const registration=row.payment_registration??row.paymentRegistration??row.payload?.payment_registration??row.payload?.paymentRegistration
  const confirmation=row.payment_confirmation??row.paymentConfirmation??registration?.confirmation??row.confirmation
  return refundMatch(row)||refundMatch(registration)||refundMatch(confirmation)||
    refundMatch((registration?.payments??row.payments)?.find?.(refundMatch))
}
export const possibleDepositRefund=row=>Boolean(depositRefundDetails(row))

export const paymentStatusFilterOptions=[{value:'unpaid',label:'未付款'},{value:'deposit',label:'已付定金'},{value:'mid',label:'已付进度款'},{value:'partial',label:'已部分付款'},{value:'paid',label:'已付款（含部分）'},fullPaymentMismatchOption,fullDepositRefundOption,{value:'full',label:'已付全款（含有差额）'}]
export function paymentStatusLabel(row){
  if(possibleDepositRefund(row))return fullDepositRefundOption.label
  const status=row.paymentStatus??row.payment_status
  return status==='full'&&(row.paymentAmountMismatch===true||row.payment_amount_mismatch===true)
    ?fullPaymentMismatchOption.label
    :paymentStatusLabels[status]||paymentStatusLabels.unpaid
}
export async function switchPaymentSelection(value,option,{payments=[],confirm}){
  const current=paymentConfirmationForm(value)
  if(current.incomingMatched||payments.some(isIncomingMatched))return null
  if(current.isPaid&&current.paymentOption===option)return null
  const hasDetails=payments.some(row=>row.planned_amount!=null||row.actual_amount!=null||row.payment_method||row.payment_timing||row.payment_time||row.proofs)
  const hasFull=current.fullPaymentSource!=='details'&&(current.fullPaymentAmount!=null||current.fullPaymentTotalKey||current.mismatchReason)
  const hasShared=!!(current.paymentTiming||current.paymentAccount||current.proofs||current.receiptProofs)
  const other=option==='full'?(hasDetails||(current.paymentOption==='deposit'&&hasShared)):(hasFull||((current.paymentOption==='full'||!current.isPaid)&&hasShared))
  if(other){
    const target=option==='full'?'已付全款':'已付定金',previous=option==='full'?'已付定金':'已付全款'
    try{await confirm(`已付定金/已付全款，只能选择填写其一。选择${target}，将自动清除${previous}的付款数据，请问是否继续？`)}catch{return null}
  }
  const next=other?clearPaymentSelection(current):current
  return {...next,isPaid:true,paymentOption:option,clearDetails:false,replaceDetails:current.replaceDetails||current.clearDetails||other,fullMatchStatus:option==='full'?'pending':'none'}
}
export function clearPaymentSelection(value){return {...paymentConfirmationForm(value),isPaid:false,paymentOption:null,fullReceipts:[],paymentTiming:null,paymentAccount:'',proofs:'',receiptProofs:'',fullPaymentSource:null,fullPaymentAmount:null,fullPaymentTotalKey:null,matchedOrderIds:[],fullMatchStatus:'none',fullReferenceLabel:'',fullReferenceAmount:null,fullPaymentConfirmedByName:null,fullPaymentConfirmedAt:null,mismatchReason:'',clearDetails:true}}
export function fixFirstDepositStage(confirmation,payments){
  if(!confirmation?.isPaid||confirmation.paymentOption!=='deposit'||!payments.length||payments[0].incoming_matched)return
  payments[0].stage_type='deposit'
}
// 先保留人工已选项；首次进入或切换币种时，优先采用流程靠后的总价。
export function preferredPaymentTotalKey(totals,currency,currentKey){
  const candidates=(totals||[]).filter(item=>item.currency===currency)
  if(candidates.some(item=>item.key===currentKey))return currentKey
  const priority={excl:1,incl:2,adjusted:3,billing:4}
  return candidates.reduce((selected,item)=>!selected||(priority[item.key.split(':')[0]]||0)>=(priority[selected.key.split(':')[0]]||0)?item:selected,null)?.key||null
}
export function paymentConfirmationForm(value,registration){
  const isPaid=!!(value?.isPaid??value?.is_paid),paymentOption=value?.paymentOption??value?.payment_option??null
  const amount=value?.fullPaymentAmount??value?.full_payment_amount
  const reviews=value?.incomingReviews??value?.incoming_reviews
  const refund=refundMatch(value)||depositRefundDetails(registration)
  return {revision:value?.revision||0,clearDetails:!!(value?.clearDetails??value?.clear_details),replaceDetails:!!(value?.replaceDetails??value?.replace_details),isPaid,paymentOption,paymentTiming:value?.paymentTiming??value?.payment_timing??null,paymentAccount:value?.paymentAccount??value?.payment_account??'',proofs:value?.proofs||'',receiptProofs:value?.receiptProofs??value?.receipt_proofs??'',
    fullReceipts:(value?.fullReceipts??value?.full_receipts??[]).map(row=>({
      id:row.id,actual_amount:(row.actual_amount??row.actualAmount)==null?null:Number(row.actual_amount??row.actualAmount),
      payment_method:row.payment_method??row.paymentMethod??'',payment_timing:row.payment_timing??row.paymentTiming??null,proofs:row.proofs||''
    })),
    paymentPlanVersion:value?.paymentPlanVersion??value?.payment_plan_version,
    paymentPlan:value?.paymentPlan===undefined&&value?.payment_plan===undefined
      ? undefined : normalizePaymentPlan(value.paymentPlan===undefined?value.payment_plan:value.paymentPlan),
    ...(value?.incoming_status||value?.incomingStatus?{incomingStatus:value.incoming_status||value.incomingStatus}:{}),
    incomingMatched:Boolean(refund)||isIncomingMatched(value),
    ...(refund?{possibleDepositRefund:true,depositAmount:refund.depositAmount??refund.deposit_amount,priorReceived:refund.priorReceived??refund.prior_received}:{}),
    incomingReviews:Array.isArray(reviews)?reviews.map(review=>({
      ...review,paymentId:review.paymentId??review.payment_id,stageLabel:review.stageLabel??review.stage_label,
      startDate:review.startDate??review.start_date,endDate:review.endDate??review.end_date,
      dateOnly:review.dateOnly??review.date_only,matchNote:review.matchNote??review.match_note,
      transactionAmount:review.transactionAmount??review.transaction_amount,
      transactionCurrency:review.transactionCurrency??review.transaction_currency??'CNY',
      conversion:review.conversion ? {...review.conversion} : null,
      differenceReason:review.differenceReason??review.difference_reason,
      reviewedAt:review.reviewedAt??review.reviewed_at,
    })):[],
    fullPaymentSource:value?.fullPaymentSource??value?.full_payment_source??null,fullPaymentAmount:amount==null?null:Number(amount),fullPaymentCurrency:value?.fullPaymentCurrency??value?.full_payment_currency??'CNY',
    matchedOrderIds:[...(value?.matchedOrderIds??value?.matched_order_ids??[])],
    fullPaymentTotalKey:value?.fullPaymentTotalKey??value?.full_payment_total_key??null,mismatchReason:value?.mismatchReason??value?.mismatch_reason??'',
    fullMatchStatus:value?.fullMatchStatus??value?.full_match_status??(isPaid&&paymentOption==='full'?'unverified':'none'),
    fullPaymentConfirmedByName:value?.fullPaymentConfirmedByName??value?.full_payment_confirmed_by_name??null,
    fullPaymentConfirmedAt:value?.fullPaymentConfirmedAt??value?.full_payment_confirmed_at??null,
    fullReferenceLabel:value?.fullReferenceLabel??value?.full_reference_label??'',fullReferenceAmount:value?.fullReferenceAmount??value?.full_reference_amount??null}
}
export function paymentConfirmationPayload(value){const item=paymentConfirmationForm(value);return {revision:item.revision,...(item.paymentPlanVersion!=null?{payment_plan_version:item.paymentPlanVersion}:{}),...(item.paymentPlan!==undefined?{payment_plan:item.paymentPlan}:{}),clear_details:item.clearDetails,replace_details:item.replaceDetails,is_paid:item.isPaid,payment_option:item.paymentOption,payment_account:item.paymentAccount,full_receipts:item.fullReceipts.map(row=>({...row,payment_timing:paymentTimingPayload(row.payment_timing)})),payment_timing:!item.fullReceipts.length&&item.isPaid&&item.paymentOption==='full'?paymentTimingPayload(item.paymentTiming):null,proofs:item.proofs,receipt_proofs:item.receiptProofs,full_payment_amount:item.fullPaymentAmount,full_payment_currency:item.fullPaymentCurrency,full_payment_total_key:item.fullPaymentTotalKey,matched_order_ids:item.matchedOrderIds,mismatch_reason:item.mismatchReason}}
export function paymentConfirmationLabel(value,formatAmount=amount=>Number(amount).toFixed(2)){const item=paymentConfirmationForm(value);return (item.possibleDepositRefund?fullDepositRefundOption.label:item.isPaid?(paymentOptions.find(option=>option.value===item.paymentOption)?.label||(item.paymentOption==='once'?'已登记分次付款':'已付款')):'未确认付款')+(item.paymentTiming?' · '+paymentTimingLabel(item.paymentTiming):'')+(item.paymentAccount?' · '+item.paymentAccount:'')+((item.paymentOption==='full'||item.fullPaymentSource==='details')&&item.fullPaymentAmount!=null?` · ${item.fullPaymentCurrency} ${formatAmount(item.fullPaymentAmount)}`:'')+(item.fullMatchStatus==='mismatch'?` · 不匹配：${item.mismatchReason}`:item.fullMatchStatus==='matched'?` · 匹配${item.fullReferenceLabel} ${formatAmount(item.fullReferenceAmount)}`:'')}
export const paymentChangeEvent='translation-payment-changed'
let paymentSyncChannel
export function connectPaymentSync(){
  if(!paymentSyncChannel&&typeof window.BroadcastChannel==='function'){
    paymentSyncChannel=new window.BroadcastChannel('translation-finance-payment-sync')
    paymentSyncChannel.onmessage=event=>{const detail=event.data;if(detail?.projectId)window.dispatchEvent(new CustomEvent(paymentChangeEvent,{detail}))}
  }
}
export function notifyPaymentChanged(projectId,confirmation,source=''){
  connectPaymentSync()
  const detail={projectId:String(projectId),confirmation:paymentConfirmationForm(confirmation),source}
  window.dispatchEvent(new CustomEvent(paymentChangeEvent,{detail}))
  paymentSyncChannel?.postMessage(detail)
}
