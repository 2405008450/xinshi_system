export function convertedStatisticsMoney(row,basis,target,rates){
 const currency=target==='ALL'?'CNY':target
 const rate=Number(rates?.[currency]?.rate)
 const amounts=row['converted_'+basis]
 const missing=amounts?.missing_currencies||[]
 if(!amounts||!Number.isFinite(rate)||rate<=0||missing.length)return {currency,total_amount:null,average_amount:null,missing:missing.length?missing:[currency]}
 return {currency,total_amount:amounts.total_amount==null?null:Number(amounts.total_amount)/rate,average_amount:amounts.average_amount==null?null:Number(amounts.average_amount)/rate,missing:[]}
}

// Decimal strings are accumulated before rounding, including very small FX rates.
export function summedCnyMoney(amounts,rates){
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
 const absolute=sum<0n?-sum:sum,cents=(absolute+50000000000000n)/100000000000000n
 return {amount:`${sum<0n&&cents?'-':''}${cents/100n}.${String(cents%100n).padStart(2,'0')}`,missing:[]}
}
