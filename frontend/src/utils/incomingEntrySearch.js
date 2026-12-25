import { timeEvidence, amountEvidence, displayRow } from './incomingOcr.js'
import { receiptDetails } from './incomingAccounts.js'
import { recognitionIssue } from './incomingHistory.js'
import { incomingReason, incomingPayerSummary, incomingMatchSteps } from './incomingMatchDetails.js'
import { matchesSearchFields } from './searchMatching.js'

const normalize = value => String(value ?? '').normalize('NFKC').replace(/(\d),(?=\d{3}(?:\D|$))/g, '$1')

// 收款账户由账户下拉单独筛选，不能让“（广州总公司）”之类的配置名称命中该账户的所有流水。
export function matchesIncomingEntry(row, keyword, { moduleLabel, currency, refundText, resultLabel } = {}) {
  if (!keyword) return true
  row = displayRow(row)
  const target = row.target || row.removed_target
  const fields = [
    row.payer, row.ocr_payer_text, timeEvidence(row), ...amountEvidence(row).map(f=>f.text), ...(row.payer_candidates || []), ...(row.similar || []).map(hit => hit.name),
    row.amount, row.possible_income, row.unverified_amount, row.ocr_income, currency || row.currency,
    row.duplicate_payment?.amount, row.duplicate_payment?.label, row.duplicate_payment?.period,
    row.registered_link?.amount, row.registered_link?.currency,
    target?.period, target?.label, target?.clientName, target?.projectName, target?.orderNo,
    target?.matched_order, target?.match_basis, moduleLabel, refundText,
    row.reviewer, row.reason, incomingReason(row), row.serial, row.match_name, row.match_note, row.difference_reason,
    resultLabel, incomingPayerSummary(row), ...incomingMatchSteps(row),
    row.image, row.overwritten_by, recognitionIssue(row), ...(row.original_cells || []),
    ...receiptDetails(row).flatMap(item => [item.label, item.value]),
  ]
  return matchesSearchFields(fields.map(value => normalize(value).replace(/\s/g, '')), normalize(keyword))
}
