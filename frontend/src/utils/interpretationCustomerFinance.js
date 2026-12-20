import {discountPreview} from './discountPreview.js'
import {businessAmounts} from './businessFinanceAmounts.js'
import {invoiceStatusLabels} from './documentRequirements.js'
import {additionalFeeRates} from './additionalServiceFees.js'
import {formatFinanceMoney,formatFinanceAmount,formatFinanceUnitPrice,formatFinanceTaxPrice} from './financeAmountDisplay.js'
import {combinedRateTotals,meaningfulRates,hasOvertimeContent} from './interpretationRateGroups.js'
import {taxPriceForm,taxPricePayload,taxPriceSummary} from './taxPrices.js'
import {quotationLineCents,quotationMoney} from './quotation.js'
import {businessPaymentForm,businessPaymentPayload,legacyBusinessPaymentRegistration} from './businessFinancePayment.js'
export const interpretationUnits = ['月','周','天','半天','小时']
export const interpretationCurrencies = ['CNY','USD','EUR','HKD','GBP','JPY','KRW','AUD','CAD','SGD']
export const emptyInterpretationFinance = () => ({
  rates: [], has_overtime: false, overtime: null, adjusted_totals: [], fixed_totals: [], settlement_adjustments:[], explanation: '',
  settlement: {billing_month:null,tax_basis:'legacy',pricing_mode:'time',payment_method:'individual',quotation_required:false,
    invoice_required:false,customer_explanation:'',payment_note:'',payment_status:'unrecorded',payments:[]},
})

export function interpretationFinancePayload(draft){
  const {paymentConfirmation,paymentDraft,paymentLegacyFullReceivedOn,...fields}=draft
  const money = ({taxPrices,tax_prices,...row}) => ({...row,tax_prices:taxPricePayload(taxPrices)})
  return {
    ...fields,
    has_overtime:!!draft.has_overtime&&hasOvertimeContent(draft.overtime),
    ...(paymentConfirmation?{payment_registration:businessPaymentPayload(draft)}:{}),
    settlement:{...draft.settlement,payments:draft.settlement.payments.map(row=>({...row,received_on:row.received_on||null})),billing_month:draft.settlement.billing_month||null},
    rates:meaningfulRates(draft.rates).map(money),
    adjusted_totals:draft.adjusted_totals.map(money),
    fixed_totals:draft.fixed_totals.map(money),
    overtime:draft.has_overtime&&hasOvertimeContent(draft.overtime) ? {...money(draft.overtime),amount:draft.overtime.pricing_mode&&draft.overtime.pricing_mode!=='total'?0:draft.overtime.amount,rates:meaningfulRates(draft.overtime.rates).map(money)} : null,
  }
}

export function interpretationLineTotal(row,basis,automatic=false){
  const included=basis==='incl_tax'
  if (basis!=='legacy'&&!automatic){
    const override=included?row.taxPrices?.totalInclTax:row.taxPrices?.totalExclTax
    if(override!=null)return quotationLineCents({quantity:1,unit_price:override},6)
  }
  const unit=basis==='legacy'?row.amount:included?row.taxPrices?.unitPriceInclTax:row.taxPrices?.unitPriceExclTax
  return quotationLineCents({quantity:row.quantity,unit_price:unit},6)
}

export function interpretationOvertimeRates(draft){
 const row=draft?.overtime
 if(!draft?.has_overtime||!row||!row.pricing_mode||row.pricing_mode==='total')return []
 if(row.pricing_mode==='rates')return row.rates||[]
 const manual=taxPriceForm(row.taxPrices||row.tax_prices)
 const base=row.base_unit
   ? {direction:'手填基准单价',currency:row.currency,unit:row.base_unit,amount:manual.unitPriceExclTax??manual.unitPriceInclTax,taxPrices:manual}
   : draft.rates?.[row.base_rate_index||0]
 if(row.base_unit && base.amount==null)return []
 if(!base)return []
 const multiplier=Number(row.multiplier??1),prices=taxPriceForm(base.taxPrices||base.tax_prices)
 return [{...base,group_adjustments:[],combined_adjustments:[],amount:Number(base.amount||0)*multiplier,quantity:Number(row.quantity??1),taxPrices:{...prices,totalExclTax:null,totalInclTax:null,unitPriceExclTax:prices.unitPriceExclTax==null?null:prices.unitPriceExclTax*multiplier,unitPriceInclTax:prices.unitPriceInclTax==null?null:prices.unitPriceInclTax*multiplier}}]
}

export function interpretationFinanceTotals(draft,basis=draft?.settlement.tax_basis,automatic=false,final=true){
  if(!draft)return {}
  const result={}
  function add(code, cents){
    if(cents!=null)result[code]=(result[code]??0n)+cents
  }
  const toCents=amount=>quotationLineCents({quantity:1,unit_price:amount},6)
  const taxTotal=row=>basis==='incl_tax'?row.taxPrices?.totalInclTax:row.taxPrices?.totalExclTax
  const fixed=draft.settlement.pricing_mode==='fixed'
  if(!fixed)for(const rows of [draft.rates,interpretationOvertimeRates(draft)])for(const [currency,value] of Object.entries(combinedRateTotals(rows,basis)))add(currency,value)
  if(!fixed&&draft.has_overtime&&(!draft.overtime.pricing_mode||draft.overtime.pricing_mode==='total')){
    const row=draft.overtime
    add(row.currency,toCents(basis==='legacy'?row.amount:taxTotal(row)))
  }
  for(const row of fixed?draft.fixed_totals:automatic?[]:draft.adjusted_totals){
    const cents=toCents(basis==='legacy'?row.amount:taxTotal(row))
    if(cents!=null)result[row.currency]=cents
  }
  for(const row of additionalFeeRates(draft)){const cents=interpretationLineTotal(row,basis,true);if(cents==null)delete result[row.currency];else add(row.currency,cents)}
  if(!automatic&&final){
    const prefix=basis==='incl_tax'?'incl':basis==='excl_tax'?'excl':'legacy'
    for(const row of draft.settlement_adjustments||[]){
      const manual=row[prefix+'_amount'],discount=row[prefix+'_discount']
      if(manual!=null&&manual!=='')addFinal(row.currency,toCents(manual))
      else if(discount!=null&&result[row.currency]!=null)addFinal(row.currency,(result[row.currency]*BigInt(discount)+50n)/100n)
    }
  }
  function addFinal(currency,value){if(value!=null)result[currency]=value}
  return Object.fromEntries(Object.entries(result).map(([code,cents])=>[code,quotationMoney(cents)]))
}
export function interpretationUnitPrice(row,module='interpretation',clientId=row){
  return taxPriceSummary(row.taxPrices||row.tax_prices,row.currency,row.unit,false,value=>formatFinanceUnitPrice(value,module,'-',clientId))
    || (row.amount!=null ? `原单价（税口径未确认）：${row.currency} ${formatFinanceUnitPrice(row.amount,module,'-',clientId)}/${row.unit}` : '待填写单价')
}

export function interpretationWorkload(row,module='interpretation'){
  if(row.quantity==null)return module==='recruitment'?'待填写人数':'待填写工作量'
  const hours=['天','半天'].includes(row.unit) && row.hours!=null ? `（每${row.unit} ${row.hours} 小时${row.includes_lunch?'，含午餐':''}）` : ''
  return `${row.quantity} ${row.unit}${hours}`
}

// 金额明细、其他财务窗口和修改记录共用。已调整的总价不能反推折前金额。
export function discountLines(data,module='interpretation',basis,order,clientId=order){
  const adjustments=data?.settlement_adjustments||[]
  const lines=[]
  for(const [key,tax,label] of [['excl','excl_tax','不含税'],['incl','incl_tax','含税'],['legacy','legacy','税口径未确认']]){
    if(basis&&basis!==key&&key!=='legacy')continue
    const active=adjustments.filter(row=>row[key+'_discount']!=null)
    if(!active.length)continue
    let bases
    for(const row of active){
      const rate=row[key+'_discount'],currency=row.currency,manual=row[key+'_amount']
      const saved=order?.[tax==='legacy'?'adjusted_totals':'totals_'+tax]?.[currency]
      let preview
      if(manual==null&&saved!=null){
        preview='折后金额 '+currency+' '+formatFinanceAmount(saved,module,null,'-','total',clientId)
      }else{
        if(!bases){
          if(module==='interpretation'){
            const money=row=>({...row,taxPrices:taxPriceForm(row.taxPrices||row.tax_prices)})
            const draft={...emptyInterpretationFinance(),...data,settlement:data.settlement||{}}
            for(const field of ['rates','fixed_totals','adjusted_totals'])draft[field]=(draft[field]||[]).map(money)
            if(draft.overtime)draft.overtime={...money(draft.overtime),rates:(draft.overtime.rates||[]).map(money)}
            bases=interpretationFinanceTotals(draft,tax,false,false)
          }else{
            const rates=(order?.price_lines||data.rates||[]).map(r=>({...r,taxPrices:taxPriceForm(r.taxPrices||r.tax_prices)}))
            const model={...data,rates,salary_pricing:order?.price_lines?false:data.salary_pricing}
            bases=order?.price_aggregate&&!order.children?.length||!order&&data.aggregate_children?{}:
              businessAmounts(model,tax,order?.price_aggregate?order.children:null,false)
          }
        }
        preview=discountPreview(bases[currency],rate,currency,module,clientId)
      }
      lines.push(label+'折扣 '+rate+'% · '+preview+(manual==null?'':' · 调整后金额 '+currency+' '+formatFinanceAmount(manual,module,null,'-','total',clientId)))
    }
  }
  return lines
}

export function financeSummary(data={},module='interpretation',clientId=data){
  const amountText=value=>formatFinanceAmount(value,module,null,'-','total',clientId)
  const priceSummary=(value,currency,unit='',totals=true)=>taxPriceSummary(value,currency,unit,totals,(amount,key)=>formatFinanceTaxPrice(amount,module,key,clientId))
  const rates=(data.rates||[]).map(row=>{
    const totals=priceSummary(row.taxPrices||row.tax_prices,row.currency).split('\n').filter(line=>line.includes('总价：'))
    return [row.direction,interpretationUnitPrice(row,module,clientId),`${module==='recruitment'?'人数':'工作量'}：${interpretationWorkload(row,module)}`,...totals].join('\n')
  })
  if(data.has_overtime&&data.overtime){
    const overtimeRates=interpretationOvertimeRates(data)
    if((data.overtime.pricing_mode||'total')==='total')rates.push(priceSummary(data.overtime.taxPrices||data.overtime.tax_prices,data.overtime.currency)||`原加班费（税口径未确认）：${data.overtime.currency} ${amountText(data.overtime.amount)}`)
    else for(const row of overtimeRates)rates.push(`加班费：${row.direction}\n${interpretationUnitPrice(row,module,clientId)}\n工作量：${interpretationWorkload(row)}`)
  }
  for(const row of data.adjusted_totals||[])rates.push(priceSummary(row.taxPrices||row.tax_prices,row.currency)||`原调整总价（税口径未确认）：${row.currency} ${amountText(row.amount)}`)
  for(const row of data.fixed_totals||[])rates.push(`固定收费：${priceSummary(row.taxPrices||row.tax_prices,row.currency)||row.currency+' '+amountText(row.amount)}`)
  rates.push(...discountLines(data,module,undefined,undefined,clientId))
  for(const row of data.settlement_adjustments||[])for(const [key,label] of [['excl','不含税'],['incl','含税'],['legacy','税口径未确认']]){
    if(row[key+'_amount']!=null&&row[key+'_discount']==null)rates.push(label+'调整后金额 '+row.currency+' '+amountText(row[key+'_amount']))
  }
  if(data.invoice){
    const labels=invoiceStatusLabels
    rates.push(`发票状态：${labels[data.invoice.invoice_status]||'未开票'}`)
  }
  if(data._billing_periods){const label=value=>`${value?.month||'未设置'} · ${value?.number?'第'+value.number+'期':'整月（不分期）'}`;rates.push('第一账期：'+label(data._billing_periods.first));if(data._billing_periods.second)rates.push('第二账期：'+label(data._billing_periods.second))}
  if(data.explanation)rates.push(`说明：${data.explanation}`)
  return rates.join('\n')||'未设置'
}
export const formatFinanceAmounts=(data,module='interpretation',clientId=null)=>formatFinanceMoney(data,module,'待设置',clientId)
export function financeDraft(data){
  const defaults=emptyInterpretationFinance()
  const draft=JSON.parse(JSON.stringify({...defaults,...data,settlement:{...defaults.settlement,...data?.settlement}}))
  if(draft.settlement.payment_method==='statement')draft.settlement.payment_method='monthly'
  for(const row of draft.rates){row.taxPrices=taxPriceForm(row.taxPrices||row.tax_prices);row.amount=row.amount==null?undefined:Number(row.amount);row.quantity=row.quantity==null?undefined:Number(row.quantity);row.hours=row.hours==null?null:Number(row.hours)}
  draft.overtime=draft.overtime?{...draft.overtime,taxPrices:taxPriceForm(draft.overtime.taxPrices||draft.overtime.tax_prices),amount:Number(draft.overtime.amount)}:{amount:undefined,currency:'CNY'}
  draft.overtime.rates=(draft.overtime.rates||[]).map(row=>({...row,amount:Number(row.amount),quantity:row.quantity==null?undefined:Number(row.quantity),hours:row.hours==null?null:Number(row.hours),taxPrices:taxPriceForm(row.taxPrices||row.tax_prices)}))
  draft.adjusted_totals=draft.adjusted_totals.map(row=>({...row,taxPrices:taxPriceForm(row.taxPrices||row.tax_prices),amount:Number(row.amount)}))
  draft.fixed_totals=draft.fixed_totals.map(row=>({...row,taxPrices:taxPriceForm(row.taxPrices||row.tax_prices),amount:Number(row.amount)}))
  draft.settlement.payments=draft.settlement.payments.map(row=>({...row,amount:row.amount==null?undefined:Number(row.amount)}))
  for(const row of draft.settlement_adjustments||[])for(const key of Object.keys(row))if(key!=='currency'&&row[key]!=null)row[key]=Number(row[key])
  if(draft.settlement.pricing_mode!=='fixed'&&draft.adjusted_totals.length){
    // 旧版手工总价合并到同一调整入口，按原最终金额转换，避免丢失历史折扣效果。
    const bases=[['excl','excl_tax','totalExclTax'],['incl','incl_tax','totalInclTax'],['legacy','legacy',null]]
    const totals=Object.fromEntries(bases.map(([key,basis])=>[key,interpretationFinanceTotals(draft,basis)]))
    for(const old of draft.adjusted_totals){
      let target=draft.settlement_adjustments.find(row=>row.currency===old.currency)
      if(!target){target={currency:old.currency};draft.settlement_adjustments.push(target)}
      for(const [key,,field] of bases)if((field?old.taxPrices?.[field]:old.amount)!=null&&target[key+'_amount']==null&&totals[key][old.currency]!=null)target[key+'_amount']=Number(totals[key][old.currency])
    }
    draft.adjusted_totals=[]
  }
  Object.assign(draft,businessPaymentForm(legacyBusinessPaymentRegistration(draft)))
  if(draft.paymentConfirmation.isPaid&&(draft.paymentConfirmation.paymentOption==='full'||draft.paymentConfirmation.fullPaymentSource==='details')){
    const code=draft.paymentConfirmation.fullPaymentCurrency||'CNY'
    if(interpretationFinanceTotals(draft)[code]!=null)draft.paymentConfirmation.fullPaymentTotalKey=`billing:${code}`
  }
  if(draft.paymentConfirmation.isPaid&&draft.paymentConfirmation.paymentOption==='deposit'){
    if(!draft.paymentDraft.length)draft.paymentDraft.push({stage_type:'deposit',stage_no:1,currency:draft.paymentConfirmation.fullPaymentCurrency||'CNY',planned_amount:undefined,actual_amount:undefined,payment_time:null,payment_method:draft.paymentConfirmation.paymentAccount||'',proofs:draft.paymentConfirmation.proofs||'',matched_order_ids:[],confirmed_by_name:null,confirmed_at:null})
    if(!draft.paymentDraft[0].payment_method)draft.paymentDraft[0].payment_method=draft.paymentConfirmation.paymentAccount||''
  }
  return draft
}
