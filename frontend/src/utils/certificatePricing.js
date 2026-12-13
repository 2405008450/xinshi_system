import {certificateType} from './translationCertificate.js'
import {resolveRateQuantity} from './translationQuantityBasis.js'
import {taxPriceForm} from './taxPrices.js'

export const certificateUnit = rule => ({
  company_documents:'份', company_pages:'页', company_characters_no_spaces:'1000字',
})[rule.metric]

export function certificateQuote(order, row) {
  const catalog = order.certificateRates
  const category = certificateType(order.certificateCategory)
  if (!row || !catalog || !category || !catalog.directions.includes(row.languagePair)
      || !order.projectSubtypes?.includes('翻译') || (row.projectSubtype && row.projectSubtype !== '翻译')) return null
  const matrix = order.wordCountMatrix
  let choices = catalog.items.filter(rule => rule.category === category)
  if (!choices.length) return null
  let hint = category
  if (category === '其余各类证明文件') {
    const count = resolveRateQuantity(matrix, 'company_characters_no_spaces').quantity
    if (count == null) return {hint:'请先补录我司字符数（不计空格）', choices:[]}
    hint += ' · ' + count + '字（不计空格）'
    choices = choices.filter(rule => rule.metric === (count <= 200 ? 'company_pages' : 'company_characters_no_spaces'))
  }
  if (category === '银行流水') hint += ' · 请人工选择版本'
  const quantity = resolveRateQuantity(matrix, choices[0].metric).quantity
  if (quantity == null) return {hint:hint+' · 请先补录我司'+certificateUnit(choices[0])+'数', choices:[]}
  return {hint, choices}
}

export function applyCertificateRate(row, rule) {
  const amount = Number(rule.amount)
  Object.assign(row, {projectSubtype:'翻译', currency:'CNY', amount, metric:rule.metric,
    unitSize:Number(rule.unitSize), taxPrices:taxPriceForm({unitPriceInclTax:amount}),
    referenceId:null, referenceRevision:null, manualReference:true})
}
