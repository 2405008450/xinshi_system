export const statisticsTaxBases = value => value === 'incl_tax' || value === 'excl_tax' ? [value] : ['incl_tax', 'excl_tax']
export const statisticsTaxLabel = basis => basis === 'incl_tax' ? '含税' : '不含税'
export const statisticsAmounts = (row, basis) => row['amounts_' + basis] ?? (basis === 'excl_tax' ? row.amounts : undefined) ?? []
export const statisticsOrderAmounts = (row, basis) => row['amounts_' + basis] ?? (basis === 'excl_tax' ? row.amounts : undefined) ?? {}
export const statisticsAmountCount = (row, field, basis) => row[field + '_' + basis] ?? (basis === 'excl_tax' ? row[field] : undefined) ?? 0
