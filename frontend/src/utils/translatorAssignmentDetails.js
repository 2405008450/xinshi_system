import { businessDateTimeInputValue } from './dateTime.js'

export const TRANSLATOR_PREVIEW_COUNT = 2

// 母单按译员计数，同一人多笔派稿仍逐笔保留在回稿和结算明细中。
export const getAssignedTranslatorSummary = (row) => {
  const people = new Map()
  for (const item of row.assignedTranslators || []) {
    const name = item.translatorName || item.translator_name
    const id = item.translatorId || item.translator_id || item.arrangementId || item.arrangement_id || item
    if (name && !people.has(id)) people.set(id, name)
  }
  return {
    primary: people.values().next().value || row.translatorName || '-',
    extraCount: Math.max(0, people.size - 1),
  }
}

const readCompatibleField = (item, camelKey, snakeKey) => (
  Object.prototype.hasOwnProperty.call(item, camelKey) ? item[camelKey] : item[snakeKey]
)

export const toNullablePrice = (value) => {
  if (value === null || value === undefined || value === '') return null
  const normalized = Number(value)
  return Number.isFinite(normalized) ? normalized : null
}

export const toDateTimeInputValue = (value) => {
  if (!value) return ''
  return businessDateTimeInputValue(value) || String(value)
}

export const normalizeTranslatorAssignmentDetails = (translators = []) => translators
  .map((item, index) => ({
    arrangementId: item.arrangementId || item.arrangement_id || '',
    dispatchOrderNo: item.dispatchOrderNo || item.dispatch_order_no || '',
    translatorName: item.translatorName || item.translator_name || '译员',
    returnTime: toDateTimeInputValue(item.translatorReturnTime || item.translator_return_time),
    completionRemarks: item.completionRemarks || item.completion_remarks || '',
    translatorUnitPrice: toNullablePrice(
      readCompatibleField(item, 'translatorUnitPrice', 'translator_unit_price'),
    ),
    translatorTotalPrice: toNullablePrice(
      readCompatibleField(item, 'translatorTotalPrice', 'translator_total_price'),
    ),
    index,
  }))
  .filter((item) => item.arrangementId)

export const buildTranslatorAssignmentDetailUpdates = (draft = []) => draft.map((item) => ({
  arrangementId: item.arrangementId,
  translatorReturnTime: item.returnTime || null,
  completionRemarks: item.completionRemarks?.trim() || null,
  translatorUnitPrice: toNullablePrice(item.translatorUnitPrice),
  translatorTotalPrice: toNullablePrice(item.translatorTotalPrice),
}))

export const formatTranslatorPrice = (value, precision) => {
  const normalized = toNullablePrice(value)
  if (normalized === null) return '-'
  return `¥${normalized.toLocaleString('zh-CN', {
    minimumFractionDigits: 0,
    maximumFractionDigits: precision,
  })}`
}
