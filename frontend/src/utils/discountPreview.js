import {formatFinanceAmount} from './financeAmountDisplay.js'
import {additionalFeeLines} from './additionalServiceFees.js'
import {quotationLineCents,quotationMoney} from './quotation.js'

// 折扣按百分数输入。先取该币种的折前金额（分），手工调整只影响最终结算。
function reduced(cents,rate){
  const scaled=cents*BigInt(rate)
  return (scaled+(scaled<0n?-50n:50n))/100n
}

export function discountPreview(base, rate, currency='CNY',module='translation',clientId=null,kind='total'){
  if(rate==null||rate==='')return ''
  const cents=typeof base==='bigint'?base:base==null||base===''?null:quotationLineCents({quantity:1,unit_price:base},6)
  if(cents==null||!Number.isInteger(Number(rate))||rate<1||rate>99)return '折后金额待计算'
  return '折后金额 '+currency+' '+formatFinanceAmount(quotationMoney(reduced(cents,rate)),module,2,'-',kind,clientId)
}

export function orderDiscountPreview(order,kind,totals){
  const incl=kind==='incl'
  const currency=order.totalAdjustment?.currency||order.currency||order.prices?.[0]?.currency||'CNY'
  const rate=incl?order.discountIncl:order.discountExcl
  if(rate==null||rate==='')return ''
  const fixed=order.pricingMode==='fixed'
  const aggregate=order.discountBases?.[incl?'inclTax':'exclTax']
  const base=fixed?(incl?order.adjustedTotalInclTax:order.adjustedTotal):(aggregate||totals)?.[currency]
  const fees=additionalFeeLines(order.additionalFees||{},{matrix:order.wordCountMatrix}).filter(row=>row.currency===currency)
  if(!fees.length)return discountPreview(base,rate,currency,'translation',order)
  // 整理和排版逐项折算、逐项取分，普通工作量的自动计算值已经包含这些费用。
  let sum=0n,discounted=0n
  for(const fee of fees){
    const tax=incl?'incl_tax':'excl_tax'
    const unit=fee.tax_basis===tax||!incl&&fee.tax_basis==='legacy'?fee.amount:fee.tax_prices?.['unit_price_'+tax]
    const cents=quotationLineCents({quantity:fee.quantity,unit_price:unit},6)
    if(cents==null)return '折后金额待计算'
    sum+=cents
    discounted+=reduced(cents,rate)
  }
  const original=quotationLineCents({quantity:1,unit_price:base},6)
  if(original==null)return '折后金额待计算'
  return '折后金额 '+currency+' '+formatFinanceAmount(quotationMoney(discounted+reduced(fixed||aggregate?original:original-sum,rate)),'translation',2,'-','total',order)
}
