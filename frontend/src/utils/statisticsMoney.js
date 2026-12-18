import {financeClientId,financeSummaryModule,formatFinanceAmount} from './financeAmountDisplay.js'

export function statisticsAmountScope(rows,module='all',client=null){
  return {
    client_id:financeClientId(client)||financeClientId(rows),
    module:financeSummaryModule(rows.map(row=>row?.amount_modules?.length?row.amount_modules:row),module),
  }
}

// 排名中 orders 是客户所有来单，金额只取本次筛选与币种实际涉及的类型。
export function statisticsMoneyText(value,client,module='all',kind='total',grouped=true){
  if(value==null)return '—'
  const scope=client?.amount_modules?.length?client.amount_modules:client
  const type=typeof scope==='object'?financeSummaryModule(scope,module):module
  const amount=formatFinanceAmount(value,type,null,'—',kind,client)
  return grouped?amount.replace(/^[-]?\d+/,whole=>whole.replace(/\B(?=(\d{3})+(?!\d))/g,',')):amount
}

export const statisticsTaxBases = value => value === 'incl_tax' || value === 'excl_tax' ? [value] : ['incl_tax', 'excl_tax']
export const statisticsTaxLabel = basis => basis === 'incl_tax' ? '含税' : '不含税'
export const statisticsAmounts = (row, basis) => row['amounts_' + basis] ?? (basis === 'excl_tax' ? row.amounts : undefined) ?? []
export const statisticsOrderAmounts = (row, basis) => row['amounts_' + basis] ?? (basis === 'excl_tax' ? row.amounts : undefined) ?? {}
export const statisticsAmountCount = (row, field, basis) => row[field + '_' + basis] ?? (basis === 'excl_tax' ? row[field] : undefined) ?? 0
