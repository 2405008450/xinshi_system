import {isIncomingMatched,possibleDepositRefund} from './paymentConfirmation.js'
import {paymentTiming,paymentTimingPayload} from './paymentTiming.js'
import {businessDateTimeInputValue} from './dateTime.js'

export function paymentDetailsForm(rows=[]){
  return rows.map((row,index)=>({id:row.id||undefined,stage_type:row.stage_type??row.stageType??'deposit',stage_no:index+1,
    incoming_matched:isIncomingMatched(row),
    ...((row.mid_no??row.midNo)?{mid_no:row.mid_no??row.midNo}:{}),
    ...(possibleDepositRefund(row)?{possible_deposit_refund:true}:{}),
    ...(row.currency?{currency:row.currency}:{}),
    planned_amount:(row.planned_amount??row.plannedAmount)==null?undefined:Number(row.planned_amount??row.plannedAmount),
    actual_amount:(row.actual_amount??row.actualAmount)==null?undefined:Number(row.actual_amount??row.actualAmount),
    payment_timing:paymentTiming(row),
    payment_time:(row.payment_time??row.paymentTime)?businessDateTimeInputValue(row.payment_time??row.paymentTime):null,
    matched_order_ids:[...(row.matched_order_ids??row.matchedOrderIds??[])],
    payment_method:row.payment_method??row.paymentMethod??'',proofs:row.proofs||'',receipt_proofs:row.receipt_proofs??row.receiptProofs??'',
    confirmed_by_name:row.confirmed_by_name??row.confirmedByName??null,
    confirmed_at:row.confirmed_at??row.confirmedAt??null}))
}
export function paymentDetailsPayload(rows=[]){
  return paymentDetailsForm(rows).map(({confirmed_by_name,confirmed_at,incoming_matched,mid_no,possible_deposit_refund,currency,...row})=>({...row,planned_amount:row.planned_amount??null,actual_amount:row.actual_amount??null,
    payment_timing:paymentTimingPayload(row.payment_timing),
    payment_time:row.payment_timing?.date?row.payment_timing.date+'T'+(row.payment_timing.time||'00:00:00')+'+08:00':null}))
}
export const paymentDetailsSignature=rows=>JSON.stringify(paymentDetailsPayload(rows))
