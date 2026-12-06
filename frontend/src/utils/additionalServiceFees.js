import {normalizeWordCountMatrix} from './wordCountMatrix.js'
import {quotationLineCents,quotationMoney} from './quotation.js'
export const serviceFeeKinds=[{key:'sorting',label:'整理单价'},{key:'layout',label:'排版单价'}]
export function serviceFeesForm(value={}){return Object.fromEntries(serviceFeeKinds.map(({key})=>[key,{amount:value?.[key]?.amount==null?null:Number(value[key].amount),unit:value?.[key]?.unit||'pages',currency:value?.[key]?.currency||'CNY',quantity_mode:value?.[key]?.quantity_mode||'auto',quantity_override:value?.[key]?.quantity_override==null?null:Number(value[key].quantity_override),tax_basis:value?.[key]?.tax_basis||value?.[key]?.taxBasis||'excl_tax',tax_prices:{unit_price_excl_tax:value?.[key]?.tax_prices?.unit_price_excl_tax??value?.[key]?.taxPrices?.unitPriceExclTax??null,unit_price_incl_tax:value?.[key]?.tax_prices?.unit_price_incl_tax??value?.[key]?.taxPrices?.unitPriceInclTax??null}}]))}
export function serviceFeeQuantity(unit,{matrix,counts,rates}={}){
 const values=normalizeWordCountMatrix(matrix||{})
 for(const dimension of ['customer','company'])if(values[dimension]?.[unit]!=null)return {quantity:values[dimension][unit],source:dimension==='customer'?'客户统计':'我司统计'}
 if(counts?.[unit]!=null&&counts[unit]!=='')return {quantity:Number(counts[unit]),source:'当前订单工作量'}
 const rows=(rates||[]).filter(row=>[unit,unit==='pages'?'页':'份'].includes(row.unit))
 if(rows.length&&rows.every(row=>row.quantity!=null&&row.quantity!==''))return {quantity:Number(rows.reduce((total,row)=>total+Number(row.quantity),0).toFixed(4)),source:'当前订单工作量'}
 return {quantity:null,source:'数量待补'}
}
export function serviceFeeEffectiveQuantity(fee,context={}){
 if(fee.quantity_mode==='manual')return {quantity:fee.quantity_override==null?null:Number(fee.quantity_override),source:'人工调整'}
 return serviceFeeQuantity(fee.unit,context)
}
export function additionalFeeLines(fees,context={}){
 return serviceFeeKinds.flatMap(({key,label})=>{
  const fee=serviceFeesForm(fees)[key]
  if(fee.amount==null)return []
  const {quantity,source}=serviceFeeEffectiveQuantity(fee,context),cents=quotationLineCents({quantity,unit_price:fee.amount},6)
  return [{...fee,kind:key,label,quantity,quantitySource:source,total:cents==null?null:quotationMoney(cents)}]
 })
}
export function additionalFeeRates(model){return additionalFeeLines(model.additional_fees||model.additionalFees,{matrix:model.word_count_matrix||model.wordCountMatrix,counts:model.workload_counts||model.workloadCounts,rates:model.rates}).map(line=>({direction:line.label,currency:line.currency,unit:line.unit,quantity:line.quantity,amount:line.amount,taxPrices:{unitPriceExclTax:line.tax_prices?.unit_price_excl_tax??null,unitPriceInclTax:line.tax_prices?.unit_price_incl_tax??null,...(line.tax_basis==='legacy'?{}:{[line.tax_basis==='incl_tax'?'unitPriceInclTax':'unitPriceExclTax']:line.amount})}}))}
export function serviceFeePayload(value){return serviceFeesForm(value)}
