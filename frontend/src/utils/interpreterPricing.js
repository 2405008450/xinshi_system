import { quotationMoney } from './quotation.js'
import { financeDraft, interpretationFinancePayload, interpretationFinanceTotals } from './interpretationCustomerFinance.js'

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

// 沿用组合折扣、调整金额及三种加班费的计算口径，分别按税口径和币种汇总。
export function interpreterPricingTotals(item = {}) {
  const draft = financeDraft(snakeKeys({
    rates: item.rates || [],
    hasOvertime: item.hasOvertime ?? item.has_overtime ?? false,
    overtime: item.overtime || null,
  }))
  return {
    excl_tax: interpretationFinanceTotals(draft, 'excl_tax'),
    incl_tax: interpretationFinanceTotals(draft, 'incl_tax'),
  }
}

// 每位译员的小计已经包含加班费；项目汇总只累加小计，不重复叠加加班费。
export function interpreterAssignmentsTotals(items = []) {
  const result = {excl_tax: {}, incl_tax: {}}
  for (const item of items) {
    const totals = interpreterPricingTotals(item)
    for (const basis of ['excl_tax', 'incl_tax']) {
      for (const [currency, amount] of Object.entries(totals[basis])) {
        const cents = BigInt(amount.replace('.', ''))
        result[basis][currency] = (result[basis][currency] ?? 0n) + cents
      }
    }
  }
  return Object.fromEntries(Object.entries(result).map(([basis, amounts]) => [
    basis, Object.fromEntries(Object.entries(amounts).map(([currency, cents]) => [currency, quotationMoney(cents)])),
  ]))
}
