import {taxPriceForm,taxPricePayload} from './taxPrices.js'
import {createIdempotencyKey} from './idempotency.js'
export const isChinese=value=>/^(中|简中|繁中)$|^zh|中文|汉语|简体|繁体|簡體|繁體/.test(String(value||'').replace(/\s/g,'').toLowerCase())
export function defaultRateMetric(direction){return 'customer_auto'}
export const newCustomerRate=(direction='')=>({_key:createIdempotencyKey(),languagePair:direction,projectSubtype:null,amount:undefined,taxPrices:taxPriceForm(),currency:'CNY',metric:defaultRateMetric(direction),unitSize:1})
export function hasCustomerRateContent(rate){
  const filled=value=>value!=null&&String(value).trim()!==''
  return Boolean(rate.referenceId || filled(rate.languagePair) || filled(rate.amount)
    || Object.values(rate.taxPrices||{}).some(filled) || (rate.currency && rate.currency!=='CNY')
    || (rate.metric && rate.metric!==defaultRateMetric(rate.languagePair)) || Number(rate.unitSize||1)!==1)
}
export function nextCustomerRateDirection(languagePair,prices){
  if(prices.length)return ''
  return String(languagePair||'').split(/[；;，,、\n]+/).map(direction=>direction.trim())
    .find(direction=>direction&&!prices.some(price=>price.languagePair===direction))||''
}
export function newOrderRate(order,prices=[]){
  const rate=newCustomerRate(nextCustomerRateDirection(order.languagePair,prices))
  if(order.projectSubtypes?.length===1)rate.projectSubtype=order.projectSubtypes[0]
  if(order.currency)rate.currency=order.currency
  return rate
}
export function missingRateFields(rate){
  return [['项目子类型',rate.projectSubtype],['翻译方向',rate.languagePair],['统计口径',rate.metric],
    ['计量单位',rate.metric&&rate.metric!=='customer_auto'],['单价对应数量',Number(rate.unitSize)>0],['币种',rate.currency]]
    .filter(([,value])=>!value).map(([label])=>label)
}
export function syncedOrderDirection(languagePair,prices){
  let directions=String(languagePair||'').split('；').map(x=>x.trim()).filter(Boolean)
  const retained=new Set(prices.map(p=>p.languagePair))
  for(const {syncDirectionFrom:source,languagePair:value} of prices){
    if(source==null||!value)continue
    if(directions.includes(value)&&!directions.includes(source))continue
    const old=directions.includes(source)?source:directions.length===1&&source?directions[0]:null
    if(old&&!retained.has(old))directions[directions.indexOf(old)]=value
    else if(!directions.includes(value))directions.push(value)
  }
  return [...new Set(directions)].join('；')
}
export async function changeOrderRateDirection(order,prices,row,value,confirm){
  if(!value||value===row.languagePair)return []
  const old=row.languagePair
  const affected=prices.filter(p=>p===row||(old&&p.languagePair===old))
  const updates=prices.map(p=>affected.includes(p)?{...p,syncDirectionFrom:p.syncDirectionFrom??p.languagePair??'',languagePair:value}:p)
  const projected=syncedOrderDirection(order.languagePair,updates)
  const message=[order.orderNo||'本订单','将第'+affected.map(p=>prices.indexOf(p)+1).join('、')+'条单价由「'+(old||'未填')+'」改为「'+value+'」。',
    '项目方向由「'+(order.languagePair||'未填')+'」同步为「'+projected+'」。财务表和价格与付款同步更新，已生成单据需另行核实。'].join(' ')
  try{await confirm(message)}catch{return []}
  if(affected.some(p=>!prices.includes(p)||p.languagePair!==old))return []
  for(const p of affected){
    p.syncDirectionFrom??=p.languagePair??''
    p.languagePair=value
  }
  return affected
}
export const ratePayload=row=>({...(row.syncDirectionFrom!=null?{sync_direction_from:row.syncDirectionFrom}:{}),...(row.reviewConfirmed?{review_confirmed:true}:{}),id:row.id||null,project_subtype:row.projectSubtype||null,language_pair:row.languagePair,amount:row.amount,currency:row.currency||'CNY',metric:row.metric,unit_size:row.unitSize||1,reference_id:row.referenceId||null,reference_revision:row.referenceRevision??null,...(row.taxPrices?{tax_prices:taxPricePayload(row.taxPrices)}:{})})
export const referenceDraft=row=>({...newCustomerRate(row.languagePair),projectSubtype:row.projectSubtype||row.project_subtype||null,amount:Number(row.amount),taxPrices:taxPriceForm(row.taxPrices||row.tax_prices),currency:row.currency,metric:row.metric,unitSize:Number(row.unitSize),referenceId:row.id,referenceRevision:row.revision})
