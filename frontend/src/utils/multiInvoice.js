import { buildFinanceAuditRows, sumAuditMoney } from './financeAuditRows.js'
import { selectedModules } from './ledgerTypes.js'

// 结算单元编号在各业务类型内部唯一。界面选择用组合键，发往原接口时保留原编号。
export function invoiceRows(units, module) {
  const multi = module === 'multi'
  const rows = buildFinanceAuditRows(units, { combineUnbilled: false, module: multi ? '' : module })
  if (!multi) return rows
  return rows.map(row => ({ ...row, id: row.module + ':' + row.id }))
}

export function invoiceRef(row, multi = false) {
  return {
    ...(multi ? { module: row.module } : {}),
    client_id: row.customerId,
    unit_id: row.unit.id,
    version: row.unit.invoice_version,
  }
}

export async function loadInvoiceUnits(api, module, options) {
  const types = module === 'multi' ? selectedModules('all') : [module]
  const batches = await Promise.all(types.map(async type => {
    const data = await api.get('/invoice-parties/settlement-units/' + type, options)
    return data.items.map(unit => ({ ...unit, module: type }))
  }))
  return batches.flat()
}

export function invoiceCurrency(row) {
  const amounts = Object.entries(row.unit.ledger_amounts || {})
  if (row.unit.ledger_pending || amounts.length !== 1) return ''
  const [currency, value] = amounts[0]
  return Number.isFinite(Number(value)) && Number(value) > 0 ? currency : ''
}

export function compatibleInvoice(row, first) {
  const currency = invoiceCurrency(row)
  return !!row.unit.client_id && !!currency && (!first ||
    (row.customerId === first.customerId && currency === invoiceCurrency(first)))
}

export function combinedInvoiceTotal(rows) {
  if (!rows.length || !rows.every(row => compatibleInvoice(row, rows[0]))) return {}
  return sumAuditMoney(rows.map(row => row.unit.ledger_amounts))
}

export function mergeSavedInvoices(units, updated) {
  const byKey = new Map(updated.map(unit => [unit.module + ':' + unit.id, unit]))
  return units.map(item => {
    const saved = byKey.get(item.module + ':' + item.id)
    return saved ? { ...saved, invoice_request_records: saved.invoice_request_records ?? item.invoice_request_records } : item
  })
}
