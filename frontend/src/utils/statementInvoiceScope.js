// Keep a merged invoice intact, including boards that cover more than one month.
export function matchesStatementInvoiceUnit(unit, scope) {
  if (!scope.clientId || String(unit.client_id) !== String(scope.clientId)) return false
  const months = unit.ledger_months?.length ? unit.ledger_months : [unit.billing_month]
  if (scope.months.length && !months.some(month => scope.months.includes(month))) return false
  if (!scope.periodNumber) return true

  const board = unit.ledger_board_id && [unit, ...(unit.audit_projects || [])]
    .flatMap(project => project.statement_status || [])
    .find(status => status.board_id === unit.ledger_board_id)
  const period = board?.period_number ?? unit.special_document?.statement?.period_number
    ?? unit.settlement_period_number ?? unit.second_billing_period?.number ?? unit.first_billing_period?.number
  return Number(period) === Number(scope.periodNumber)
}
