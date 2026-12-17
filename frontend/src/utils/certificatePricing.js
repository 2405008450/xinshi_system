import {certificateType, isCertificateClient, isChineseEnglish} from './translationCertificate.js'
import {isFolderSummaryOrder} from './translationFileCounts.js'
import {normalizeWordCountMatrix} from './wordCountMatrix.js'
import {resolveRateQuantity} from './translationQuantityBasis.js'
import {taxPriceForm} from './taxPrices.js'

export const certificateUnit = rule => ({
  company_documents:'份', company_pages:'页', company_characters_no_spaces:'1000字',
})[rule.metric]

const directionKey = value => isChineseEnglish(value) ? '中译英' : value
const directions = order => [...new Set((order.languagePair || '').split(/[；;,，、\n]+/).map(v => v.trim()).filter(Boolean))]
const subtypeOf = rule => rule.projectSubtype || '翻译'
const summaryOrder = order => order?.certificateApplicable === false || isFolderSummaryOrder(order, order?.hasChildren || order?.priceAggregate)
export const showCertificateField = order => isCertificateClient(order) && !summaryOrder(order)

export function missingCertificateQuantity(order, price) {
  if (!price?.metric || resolveRateQuantity(order?.wordCountMatrix, price.metric).quantity != null) return ''
  const metric = {company_pages:'页数',company_documents:'份数',company_characters_no_spaces:'字符数（不计空格）'}[price.metric]
  return metric ? '请补录我司' + metric : ''
}

export function certificateQuote(order, row) {
  const catalog = order?.certificateRates
  if (!row || !catalog || summaryOrder(order) || (row.currency && row.currency !== 'CNY')
    || !catalog.directions.some(pair => directionKey(pair) === directionKey(row.languagePair))) return null
  const category = certificateType(order.certificateCategory || order.certificate?.category)
  const subtypes = order.projectSubtypes || []
  let choices = catalog.items.filter(rule => subtypes.includes(subtypeOf(rule))
    && (!row.projectSubtype || row.projectSubtype === subtypeOf(rule))
    && (!rule.currency || rule.currency === 'CNY') && (!rule.category || rule.category === category))
  if (!choices.length || new Set(choices.map(subtypeOf)).size > 1) return null
  let hint = choices[0].category || subtypeOf(choices[0])
  const matrix = order.wordCountMatrix
  if (choices[0].category === '其余各类证明文件') {
    const count = resolveRateQuantity(matrix, 'company_characters_no_spaces').quantity
    if (count == null) return {hint:'请先补录我司字符数（不计空格）', choices:[]}
    hint += ' · ' + count + '字（不计空格）'
    choices = choices.filter(rule => rule.metric === (count <= 200 ? 'company_pages' : 'company_characters_no_spaces'))
  } else if (choices[0].category === '银行流水') {
    const variant = order.certificate?.variant
    hint += ' · ' + (variant || '请人工选择版本')
    if (variant) choices = choices.filter(rule => rule.variant === variant)
  }
  if (!choices.length) return null
  const missing = missingCertificateQuantity(order, choices[0])
  if (missing) {
    hint += ' · ' + missing
    if (!Object.values(normalizeWordCountMatrix(matrix).company).some(value => value != null)) return {hint, choices:[]}
  }
  return {hint, choices}
}

export function applyCertificateRate(row, rule, automatic = false) {
  const amount = rule.amount == null ? undefined : Number(rule.amount)
  Object.assign(row, {projectSubtype:subtypeOf(rule), currency:'CNY', amount, metric:rule.metric,
    unitSize:Number(rule.unitSize), taxPrices:taxPriceForm({unitPriceInclTax:amount}),
    referenceId:null, referenceRevision:null, manualReference:!automatic,
    certificateAuto:automatic, certificateRuleKey:automatic ? rule.key : null})
}

// 只补空白单价。条件变更后，旧的自动价不能跟到另一币种或统计口径。
export function fillCertificatePrice(order, row) {
  if (!order?.certificateRates || order.pricingMode === 'fixed' || order.fixedPricingFrom || order.priceAggregate) return false
  if (row.certificateAuto) {
    Object.assign(row, {amount:undefined, taxPrices:taxPriceForm(), certificateAuto:false, certificateRuleKey:null})
  }
  if (row.manualReference || row.referenceId || row.amount != null || Object.values(row.taxPrices || {}).some(v => v != null)) return false
  if (!directions(order).some(pair => directionKey(pair) === directionKey(row.languagePair))) return false
  const quote = certificateQuote(order, row)
  if (!quote?.choices.length) return false
  const rule = quote.choices[0]
  const metric = row.metric || 'customer_auto'
  const size = Number(row.unitSize ?? 1)
  if (metric !== 'customer_auto' && metric !== rule.metric) return false
  if (size !== Number(rule.unitSize) && !(metric === 'customer_auto' && size === 1)) return false
  if (rule.category === '银行流水' && !order.certificate?.variant) {
    applyCertificateRate(row, {...rule, key:null, amount:null}, true)
  } else {
    if (quote.choices.length !== 1) return false
    applyCertificateRate(row, rule, true)
  }
  return true
}

export function newCertificatePrices(order) {
  if (!order?.certificateRates) return []
  const prices = []
  for (const languagePair of directions(order)) {
    for (const projectSubtype of new Set(order.projectSubtypes || [])) {
      const row = {languagePair, projectSubtype}
      if (fillCertificatePrice(order, row)) prices.push(row)
    }
  }
  return prices
}
