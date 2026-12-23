import {ratePayload} from './customerTranslationRates.js'
import {taxPriceForm,taxUnitAmount} from './taxPrices.js'
import {orderStatementMonth} from './statementRequirementMonth.js'
import {expectedOrderPrices} from './customerRateMatching.js'

export const financeDraftFields=['pricingMode','currency','prices','adjustedTotal','adjustedTotalInclTax','totalAdjustmentExcl','totalAdjustmentIncl','discountExcl','discountIncl','billingMonth','explanation','customerExplanation']
export const totalAdjustmentPatchKeys={totalAdjustmentExcl:'excl_tax',totalAdjustmentIncl:'incl_tax',discountExcl:'excl_discount',discountIncl:'incl_discount'}
export const financePatchKeys={pricingMode:'pricing_mode',currency:'currency',prices:'prices',adjustedTotal:'adjusted_total',adjustedTotalInclTax:'adjusted_total_incl_tax',billingMonth:'billing_month',explanation:'explanation',customerExplanation:'customer_explanation'}
export const copyFinanceValue=value=>JSON.parse(JSON.stringify(value??null))
export function financeDraft(row){
  const prices=(row.priceAggregate?[]:row.prices||[]).map(price=>({...copyFinanceValue(price),taxPrices:taxPriceForm(price.taxPrices),amount:price.amount==null?null:Number(price.amount),unitSize:Number(price.unitSize||1)}))
  if(!prices.length&&!row.priceAggregate&&!row.fixedPricingFrom&&row.pricingMode==='metric'){
    const expected=expectedOrderPrices([],row.languagePair,row.wordCountMatrix)
    if(expected.length===1)prices.push({...expected[0],amount:null,taxPrices:taxPriceForm()})
  }
  return {pricingMode:row.pricingMode||'metric',currency:row.currency||'CNY',prices,adjustedTotal:row.adjustedTotal==null?null:Number(row.adjustedTotal),adjustedTotalInclTax:row.adjustedTotalInclTax==null?null:Number(row.adjustedTotalInclTax),billingMonth:row.billingPeriod?.month||orderStatementMonth(row.orderNo)||row.billingMonth||null,explanation:row.explanation||'',customerExplanation:row.customerExplanation||'',...totalAdjustmentDraft(row)}
}
export function totalAdjustmentDraft(row){
  const {exclTax,inclTax,exclDiscount,inclDiscount}=row.totalAdjustment||{}
  return {totalAdjustmentExcl:exclTax==null?null:Number(exclTax),totalAdjustmentIncl:inclTax==null?null:Number(inclTax),
    discountExcl:exclDiscount??null,discountIncl:inclDiscount??null}
}
export function financeFieldValue(field,value){
  if(field==='prices')return (value||[]).map(price=>ratePayload({...price,amount:taxUnitAmount(price.taxPrices,price.amount)??null})).map(price=>({...price,amount:price.amount??null,tax_prices:{...price.tax_prices,total_excl_tax:null,total_incl_tax:null}}))
  return value===''&&!['explanation','customerExplanation'].includes(field)?null:value??null
}
export const sameFinanceField=(field,a,b)=>{
  const comparable=value=>field==='prices'?financeFieldValue(field,value).map(({id,...price})=>price):financeFieldValue(field,value)
  return JSON.stringify(comparable(a))===JSON.stringify(comparable(b))
}
