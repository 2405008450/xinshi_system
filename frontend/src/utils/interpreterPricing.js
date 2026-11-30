import { financeDraft, interpretationFinancePayload } from './interpretationCustomerFinance.js'

function snakeKeys(value) {
  if (Array.isArray(value)) return value.map(snakeKeys)
  if (value && value.constructor === Object) return Object.fromEntries(Object.entries(value).map(([key, item]) => [key.replace(/[A-Z]/g, letter => `_${letter.toLowerCase()}`), snakeKeys(item)]))
  return value
}

export function interpreterPricingForm(item = {}) {
  const draft = financeDraft(snakeKeys({rates:item.rates || [], hasOvertime:item.hasOvertime ?? item.has_overtime ?? false, overtime:item.overtime || null}))
  return {rates:draft.rates, hasOvertime:draft.has_overtime, overtime:draft.overtime}
}

export function interpreterPricingPayload(item) {
  const draft = financeDraft({rates:item.rates || [], has_overtime:!!item.hasOvertime, overtime:item.overtime})
  const payload = interpretationFinancePayload(draft)
  return {rates:payload.rates, hasOvertime:payload.has_overtime, overtime:payload.overtime}
}
