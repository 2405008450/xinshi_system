import {quotationLineCents,quotationMoney} from './quotation.js'

export function rebatePaymentBalance(amounts, status, paidAmounts = {}) {
  const paid = {}, remaining = {}
  for (const [currency, amount] of Object.entries(amounts || {})) {
    const total = quotationLineCents({quantity:1,unit_price:amount}, 2) ?? 0n
    const value = status === 'full' ? total : status === 'partial'
      ? quotationLineCents({quantity:1,unit_price:paidAmounts[currency] ?? 0}, 2) ?? 0n : 0n
    paid[currency] = quotationMoney(value)
    remaining[currency] = quotationMoney(total - value)
  }
  return {paid, remaining}
}
