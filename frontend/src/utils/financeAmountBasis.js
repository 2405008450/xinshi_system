export function normalizeBillingBasis(billingBasis) {
  if (billingBasis === 'incl' || billingBasis === 'incl_tax') return 'incl'
  if (billingBasis === 'excl' || billingBasis === 'excl_tax') return 'excl'
  return null
}

export function hasFinanceAmount(value) {
  if (value == null || value === '') return false
  if (typeof value === 'object') {
    return Object.values(value).some((item) => item != null && item !== '')
  }
  return true
}

export function singleFilledFinanceBasis(excl, incl) {
  const hasExcl = hasFinanceAmount(excl)
  const hasIncl = hasFinanceAmount(incl)
  if (hasIncl && !hasExcl) return 'incl'
  if (hasExcl && !hasIncl) return 'excl'
  return null
}

export function resolveAutoFinanceBasis({
  billingBasis,
  excl,
  incl,
  prevSingleBasis = null,
  resetChanged = false,
  billingBasisChanged = false,
}) {
  const normalizedBilling = normalizeBillingBasis(billingBasis)
  const singleBasis = singleFilledFinanceBasis(excl, incl)

  if (resetChanged) {
    return singleBasis || normalizedBilling || null
  }
  if (billingBasisChanged && normalizedBilling) {
    return normalizedBilling
  }
  if (singleBasis && singleBasis !== prevSingleBasis) {
    return singleBasis
  }
  return null
}
