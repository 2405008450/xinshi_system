export function convertedStatisticsMoney(row,basis,target,rates){
 const currency=target==='ALL'?'CNY':target
 const rate=Number(rates?.[currency]?.rate)
 const amounts=row['converted_'+basis]
 const missing=amounts?.missing_currencies||[]
 if(!amounts||!Number.isFinite(rate)||rate<=0||missing.length)return {currency,total_amount:null,average_amount:null,missing:missing.length?missing:[currency]}
 return {currency,total_amount:amounts.total_amount==null?null:Number(amounts.total_amount)/rate,average_amount:amounts.average_amount==null?null:Number(amounts.average_amount)/rate,missing:[]}
}
