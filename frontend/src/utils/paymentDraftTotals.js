import {effectiveBillingTaxMode} from './billingTaxMode.js'
import {isSplitSource} from './financePageSplit.js'
import {quotationLineCents,quotationMoney} from './quotation.js'

export function paymentDraftTotals(order,calculated){
  const filled=value=>value!=null&&value!==''
  const currency=order.currency||order.prices?.[0]?.currency||'CNY'
  const excl=order.pricingMode==='fixed'?{}:{...calculated.excl.totals}
  const incl=order.pricingMode==='fixed'?{}:{...calculated.incl.totals}
  for(const [totals,base,discount,manual] of [
    [excl,order.adjustedTotal,order.discountExcl,order.totalAdjustmentExcl],
    [incl,order.adjustedTotalInclTax,order.discountIncl,order.totalAdjustmentIncl],
  ]){
    const target=order.totalAdjustment?.currency||currency
    if(filled(base))totals[currency]=Number(base).toFixed(2)
    if(filled(manual))totals[target]=Number(manual).toFixed(2)
    else if((order.pricingMode==='fixed'||!filled(base))&&filled(discount)&&filled(totals[target])){
      const cents=Math.round(Number(totals[target])*100)
      totals[target]=(Math.round(cents*discount/100)/100).toFixed(2)
    }
  }
  const mode=effectiveBillingTaxMode(order)
  const items=[]
  for(const [key,label,totals] of [['billing','项目计费金额',mode==='incl_tax'?incl:excl],['excl','不含税总价',excl],['incl','含税总价',incl]]){
    for(const [currency,amount] of Object.entries(totals))items.push({key:`${key}:${currency}`,label,currency,amount:Number(amount).toFixed(2),taxMode:key==='billing'?mode:key==='incl'?'incl_tax':'excl_tax'})
  }
  return items
}

// 母订单本身被拆页时，付款／开票用原单草稿和各拆页子单已保存的金额。
// 计价编辑框仍只使用 paymentDraftTotals，不能把结算合计回写到原单。
export function settlementDraftTotals(order,calculated){
  const own=paymentDraftTotals(order,calculated)
  if(!isSplitSource(order)||order.id!==order.rootId)return own
  const items=new Map(own.map(item=>[item.key,item]))
  for(const child of order.children||[]){
    for(const [kind,label,values,taxMode] of [
      ['billing','项目计费金额',child.billingTotals,effectiveBillingTaxMode(child)],
      ['excl','不含税总价',child.totalsExclTax,'excl_tax'],
      ['incl','含税总价',child.totalsInclTax,'incl_tax'],
    ]){
      for(const [currency,amount] of Object.entries(values||{})){
        const cents=quotationLineCents({quantity:1,unit_price:amount})
        if(cents==null)continue
        const key=kind+':'+currency
        const item=items.get(key)||{key,label,currency,taxMode,amount:'0.00'}
        item.amount=quotationMoney(quotationLineCents({quantity:1,unit_price:item.amount})+cents)
        if(item.taxMode!==taxMode)item.taxMode='mixed'
        items.set(key,item)
      }
    }
  }
  return [...items.values()]
}
