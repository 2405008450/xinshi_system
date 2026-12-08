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
  return String(languagePair||'').split(/[；;，,、\n]+/).map(direction=>direction.trim())
    .find(direction=>direction&&!prices.some(price=>price.languagePair===direction))||''
}
export const ratePayload=row=>({id:row.id||null,project_subtype:row.projectSubtype||null,language_pair:row.languagePair,amount:row.amount,currency:row.currency||'CNY',metric:row.metric,unit_size:row.unitSize||1,reference_id:row.referenceId||null,reference_revision:row.referenceRevision??null,...(row.taxPrices?{tax_prices:taxPricePayload(row.taxPrices)}:{})})
export const referenceDraft=row=>({...newCustomerRate(row.languagePair),projectSubtype:row.projectSubtype||row.project_subtype||null,amount:Number(row.amount),taxPrices:taxPriceForm(row.taxPrices||row.tax_prices),currency:row.currency,metric:row.metric,unitSize:Number(row.unitSize),referenceId:row.id,referenceRevision:row.revision})
