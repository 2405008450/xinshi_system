import {formatFinanceAmount} from './financeAmountDisplay.js'
import {isSplitSource,pricingAmounts} from './financePageSplit.js'

export function paymentMatchOrders(order){
  return isSplitSource(order)?[order]:order.children||[]
}

export function isMatchableOrder(order,currency){
  const amounts=pricingAmounts(order)
  const totals=amounts.billingTotals||{}
  return !amounts.incomplete&&!order.fixedPricingFrom&&
    (currency?Object.hasOwn(totals,currency):Object.keys(totals).length>0)
}

export function collectMatchTotals(orders,ids){
  const cents={}
  function visit(nodes){
    for(const order of nodes){
      if(ids.has(order.id)){
        for(const [currency,amount] of Object.entries(pricingAmounts(order).billingTotals||{})){
          cents[currency]=(cents[currency]||0)+Math.round(Number(amount)*100)
        }
      }
      if(!ids.has(order.id)||isSplitSource(order))visit(order.children||[])
    }
  }
  visit(orders)
  return Object.fromEntries(Object.entries(cents).map(([currency,value])=>[currency,(value/100).toFixed(2)]))
}

export function formatMatchTotals(totals,module='translation',clientId=null){
  return Object.entries(totals||{}).map(([currency,amount])=>`${currency} ${formatFinanceAmount(amount,module,2,'-','total',clientId)}`).join('\n')||'—'
}
