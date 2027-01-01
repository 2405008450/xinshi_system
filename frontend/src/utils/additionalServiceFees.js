import {normalizeWordCountMatrix} from './wordCountMatrix.js'
import {quotationLineCents,quotationMoney} from './quotation.js'
export const serviceFeeKinds=[{key:'sorting',label:'整理单价'},{key:'layout',label:'排版单价'}]
const numeric=value=>value==null||value===''?null:Number(value)
const adjustment=value=>({discount:numeric(value?.discount),excl:numeric(value?.excl),incl:numeric(value?.incl)})
function feeForm(input,manual=false){
 const value=input||{}, prices=value.tax_prices||value.taxPrices
 const quantity='quantity_override' in value?value.quantity_override:'quantityOverride' in value?value.quantityOverride:manual?1:null
 return {...adjustment(value),amount:numeric(value.amount),unit:value.unit??(manual?'次':'pages'),currency:value.currency||'CNY',
  quantity_mode:manual?'manual':value.quantity_mode||value.quantityMode||'auto',quantity_override:numeric(quantity),
  tax_basis:value.tax_basis||value.taxBasis||'excl_tax',tax_prices:{
   unit_price_excl_tax:numeric(prices?.unit_price_excl_tax??prices?.unitPriceExclTax),
   unit_price_incl_tax:numeric(prices?.unit_price_incl_tax??prices?.unitPriceInclTax)}}
}
export function serviceFeesForm(value={}){
 return {sorting:feeForm(value?.sorting),layout:feeForm(value?.layout),courier:feeForm(value?.courier,true),
  custom:(value?.custom||[]).map(item=>({...feeForm(item,true),name:item.name||''})),
  groups:Object.fromEntries(Object.entries(value?.groups||{}).map(([key,item])=>[key,adjustment(item)]))}
}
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
 const form=serviceFeesForm(fees)
 const items=[...serviceFeeKinds,{key:'courier',label:'快递费用'},...form.custom.map((item,i)=>({key:'custom'+i,label:item.name,item}))]
 return items.flatMap(({key,label,item})=>{
  const fee=item||form[key]
  if(fee.amount==null)return []
  const {quantity,source}=serviceFeeEffectiveQuantity(fee,context),cents=quotationLineCents({quantity,unit_price:fee.amount},6)
  return [{...fee,kind:key,label,quantity,quantitySource:source,total:cents==null?null:quotationMoney(cents)}]
 })
}
export function additionalFeeRates(model){return additionalFeeLines(model.additional_fees||model.additionalFees,{matrix:model.word_count_matrix||model.wordCountMatrix,counts:model.workload_counts||model.workloadCounts,rates:model.rates}).map(line=>({direction:line.label,currency:line.currency,unit:line.unit,quantity:line.quantity,amount:line.amount,taxPrices:{unitPriceExclTax:line.tax_prices?.unit_price_excl_tax??null,unitPriceInclTax:line.tax_prices?.unit_price_incl_tax??null,...(line.tax_basis==='legacy'?{}:{[line.tax_basis==='incl_tax'?'unitPriceInclTax':'unitPriceExclTax']:line.amount})}}))}
export function serviceFeePayload(value){
 const form=serviceFeesForm(value)
 const active=new Set(translationFees(form).summaries.map(row=>row.key))
 form.groups=Object.fromEntries(Object.entries(form.groups).filter(([key])=>active.has(key)))
 if(!value?.courier)form.courier=null
 return form
}

export function feeAdjustment(subtotal,settings,basis){
 if(subtotal==null)return null
 if(settings?.[basis]!=null)return quotationLineCents({quantity:1,unit_price:settings[basis]},2)
 const rate=BigInt(Math.round((settings?.discount??100)*100))
 return (subtotal*rate+5000n)/10000n
}
export function translationFees(fees,context={},basis='excl'){
 const tax=basis+'_tax'
 const details=additionalFeeLines(fees,context).map(line=>{
  const unit=line.tax_basis===tax||basis==='excl'&&line.tax_basis==='legacy'?line.amount:line.tax_prices['unit_price_'+tax]
  const subtotal=quotationLineCents({quantity:line.quantity,unit_price:unit},6)
  return {...line,subtotal,cents:feeAdjustment(subtotal,line,basis)}
 })
 let charges=details
 const summaries=[]
 for(const group of ['services','custom','total']){
  for(const currency of new Set(charges.map(row=>row.currency))){
   const selected=charges.filter(row=>row.currency===currency&&(group==='total'||(group==='services'?['sorting','layout'].includes(row.kind):row.kind.startsWith('custom'))))
   if(!selected.length)continue
   const key=group+':'+currency,settings=fees?.groups?.[key]
   const subtotal=selected.some(row=>row.cents==null)?null:selected.reduce((sum,row)=>sum+row.cents,0n)
   const summary={kind:group,group,key,currency,subtotal,cents:feeAdjustment(subtotal,settings,basis)}
   summaries.push(summary)
   if(Object.values(settings||{}).some(value=>value!=null))charges=[...charges.filter(row=>!selected.includes(row)),summary]
  }
 }
 return {details,summaries,charges}
}
