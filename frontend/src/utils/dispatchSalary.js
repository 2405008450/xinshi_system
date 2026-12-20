// 输入按十进制定点相乘，每笔以分为单位四舍五入。
export function product(...values) {
  if(values.some(v=>v==null||v===''||!Number.isFinite(Number(v))||v>=1e14||v<0))return null
  let numerator=100n, denominator=1n
  for(const value of values){
    const [integer,fraction='']=Number(value).toFixed(6).split('.')
    numerator*=BigInt(integer+fraction)
    denominator*=1000000n
  }
  return Number((numerator+denominator/2n)/denominator)/100
}
export function breakdown(plan){
  const base=plan?product(plan.rate,plan.mode==='monthly'?1:plan.quantity):null
  const ot=plan?.overtime
  let overtime=0
  if(ot?.mode==='total')overtime=product(ot.total)
  if(ot?.mode==='multiplier')overtime=product(ot.base,ot.multiplier,ot.quantity)
  if(ot?.mode==='rates'){
    const lines=ot.lines.map(line=>line.adjusted??product(line.rate,line.quantity))
    overtime=lines.length&&!lines.includes(null)?lines.reduce((sum,x)=>sum+Math.round(Number(x)*100),0)/100:null
  }
  return {base,overtime,total:base==null||overtime==null?null:Math.round((base+overtime)*100)/100}
}
export function salaryForm(plan,rate){
  if(!plan)return {mode:'monthly',rate:rate==null?undefined:Number(rate)}
  return JSON.parse(JSON.stringify(plan),(key,value)=>value!=null&&['rate','quantity','adjusted','base','multiplier','total'].includes(key)?Number(value):value)
}
export const salaryText=value=>value==null?'待填写':Number(value).toFixed(2)

export function dispatchFixedAmount(rate,basis){
  if(basis==='incl_tax')return rate.taxPrices?.unitPriceInclTax
  if(basis==='excl_tax')return rate.taxPrices?.unitPriceExclTax
  return rate.amount
}
