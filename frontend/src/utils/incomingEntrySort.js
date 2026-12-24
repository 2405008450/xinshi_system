import { businessDateTimeInputValue } from './dateTime.js'
import { sourceAmount } from './incomingHistory.js'
import { displayRow } from './incomingOcr.js'

const collator = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' })

export function nextIncomingSort(current, field) {
  if (current?.field !== field) return { field, order: 'ascending' }
  return current.order === 'ascending' ? { field, order: 'descending' } : null
}

function entryAmount(row) {
  if (row.amount === 0) return 0
  const raw = sourceAmount(row) ?? row.boc_evidence?.amount ?? row.shop_payment_amount ??
    row.shop_actual_amount ?? row.icbc_detail_amount ?? row.icbc_transaction_amount
  const text = String(raw ?? '').normalize('NFKC').replace(/[\s,]/g, '').replace(/^[+¥$€]+/, '')
  return /^-?\d+(\.\d+)?$/.test(text) ? Number(text) : null
}

function extractionTime(row) {
  if (!row.extracted_at) return null
  const local = businessDateTimeInputValue(row.extracted_at)
  if (!local) return null
  const fraction = String(row.extracted_at).match(/\.(\d+)/)?.[1] || ''
  return local + '.' + fraction.padEnd(6, '0')
}

// 保持原筛选和历史归并结果。同值沿用列表默认优先级，未提取的值始终排在最后。
export function sortIncomingEntries(rows, sort, category, states) {
  if (!sort) return rows
  const key = {
    payer: row => displayRow(row).payer?.trim() || null,
    amount: row => entryAmount(displayRow(row)),
    unit: row => (row.target || row.removed_target || row.duplicate_payment)?.label?.trim() || null,
    result: row => {
      const index = states.indexOf(category(row))
      return index < 0 ? null : index
    },
    extracted_at: extractionTime,
  }[sort.field]
  if (!key) return rows
  const direction = sort.order === 'ascending' ? 1 : -1
  return rows.map(row => ({ row, value: key(row) }))
    .sort(({ value: a }, { value: b }) => {
      if (a == null || b == null) return Number(a == null) - Number(b == null)
      return direction * (typeof a === 'number' ? a - b : collator.compare(a, b))
    })
    .map(item => item.row)
}
