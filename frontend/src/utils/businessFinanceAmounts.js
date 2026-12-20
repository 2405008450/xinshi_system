import {breakdown} from './dispatchSalary.js'
import {additionalFeeRates} from './additionalServiceFees.js'
import {quotationLineCents,quotationMoney} from './quotation.js'
import {salaryUnit} from './recruitmentSalaryPricing.js'

const amountKey={legacy:'adjusted_totals',excl_tax:'totals_excl_tax',incl_tax:'totals_incl_tax'}
const adjustmentPrefix={legacy:'legacy',excl_tax:'excl',incl_tax:'incl'}

export function businessAmounts(model,basis='legacy',aggregate=null,adjust=true){
  const totals={},missing=new Set(),key=amountKey[basis]
  const fixed=model.settlement?.pricing_mode==='fixed'
  if(aggregate&&!fixed){
    for(const child of aggregate){
      const currencies=child.amount_currencies||(child.payload.rates||[]).map(row=>row.currency)
      for(const code of currencies)if(child[key]?.[code]==null)missing.add(code)
      for(const [code,value] of Object.entries(child[key]||{})){
        totals[code]=(totals[code]||0n)+quotationLineCents({quantity:1,unit_price:value},6)
      }
    }
  }else{
    for(const row of model.rates||[]){
      const tax=row.taxPrices||{},suffix=basis==='incl_tax'?'InclTax':'ExclTax'
      let manual=basis==='legacy'?null:tax['total'+suffix]
      let unit=basis==='legacy'?row.amount:tax['unitPrice'+suffix]
      if(model.dispatchPricing&&!fixed){
        manual=null
        unit=basis==='legacy'||basis===model.settlement.tax_basis?breakdown(row.dispatch_salary).total:undefined
      }else if(model.salary_pricing&&!fixed){
        manual=null
        unit=basis==='legacy'||basis===(model.settlement?.tax_basis||'legacy')?salaryUnit(row,model):undefined
      }
      const cents=quotationLineCents({quantity:fixed?1:manual!=null?1:row.quantity,unit_price:fixed?manual:manual??unit},6)
      if(cents==null)missing.add(row.currency)
      else totals[row.currency]=(totals[row.currency]||0n)+cents
    }
  }
  for(const row of fixed?[]:additionalFeeRates(model)){
    const unit=basis==='legacy'?row.amount:row.taxPrices?.[basis==='incl_tax'?'unitPriceInclTax':'unitPriceExclTax']
    const value=quotationLineCents({quantity:row.quantity,unit_price:unit},6)
    if(value==null)missing.add(row.currency);else totals[row.currency]=(totals[row.currency]||0n)+value
  }
  for(const code of missing)delete totals[code]
  if(adjust){
    for(const row of model.settlement_adjustments||[]){
      const prefix=adjustmentPrefix[basis],manual=row[prefix+'_amount'],discount=row[prefix+'_discount']
      if(manual!=null)totals[row.currency]=quotationLineCents({quantity:1,unit_price:manual},6)
      else if(discount!=null&&totals[row.currency]!=null){
        totals[row.currency]=quotationLineCents({quantity:quotationMoney(totals[row.currency]),unit_price:Number(discount)/100},6)
      }
    }
  }
  return Object.fromEntries(Object.entries(totals).map(([code,value])=>[code,quotationMoney(value)]))
}

export function flattenFinance(rows){
  return rows.flatMap(row=>[row,...flattenFinance(row.children||[])])
}
