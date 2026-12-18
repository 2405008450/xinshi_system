import {financeAmountDigits} from './financeAmountDisplay.js'
import {formatFinanceGap} from './financeGap.js'

export function convertedStatisticsMoney(row,basis,target,rates){
 const currency=target==='ALL'?'CNY':target
 const rate=Number(rates?.[currency]?.rate)
 const amounts=row['converted_'+basis]
 const missing=amounts?.missing_currencies||[]
 if(!amounts||!Number.isFinite(rate)||rate<=0||missing.length)return {currency,total_amount:null,average_amount:null,missing:missing.length?missing:[currency]}
 return {currency,total_amount:amounts.total_amount==null?null:Number(amounts.total_amount)/rate,average_amount:amounts.average_amount==null?null:Number(amounts.average_amount)/rate,missing:[]}
}

// Decimal strings are accumulated before rounding, including very small FX rates.
export function summedCnyMoney(amounts,rates,places=2){
 const missing=Object.keys(amounts||{}).filter(code=>code!=='CNY'&&!(Number(rates?.[code]?.rate)>0))
 if(missing.length)return {amount:null,missing}
 const scaled=value=>{
   let text=String(value).replace(/^(-?)\./,'$10.')
   if(/e/i.test(text))text=Number(value).toFixed(8)
   const match=/^(-?)(\d+)(?:\.(\d*))?$/.exec(text)
   if(!match)throw new Error('无效统计金额')
   return (match[1]?-1n:1n)*(BigInt(match[2])*100000000n+BigInt(((match[3]||'')+'00000000').slice(0,8)))
 }
 const sum=Object.entries(amounts||{}).reduce((total,[code,value])=>total+scaled(value)*scaled(code==='CNY'?'1':rates[code].rate),0n)
 const absolute=sum<0n?-sum:sum,scale=10n**BigInt(places),divisor=10000000000000000n/scale
 const units=(absolute+divisor/2n)/divisor
 return {amount:`${sum<0n&&units?'-':''}${units/scale}${places?'.'+String(units%scale).padStart(places,'0'):''}`,missing:[]}
}

// 汇率与原币各保留八位参与计算。差额先保留完整乘积，交给统一显示函数一次舍入。
export function statisticsCnySummary(row,rates,module,client){
 const kind=row.kind||'total'
 const type=row.module||module
 const result=summedCnyMoney(row.amounts,rates,row.gap?16:financeAmountDigits(type,kind,client))
 if(!row.gap||result.amount==null)return result
 const exact=result.amount.replace(/(\.\d{2}\d*?)0+$/,'$1')
 return {...result,amount:formatFinanceGap(exact,type,client,kind)}
}
