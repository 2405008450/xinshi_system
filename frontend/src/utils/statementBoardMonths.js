export function statementBoardMonths(board) {
  const months=board.statement?.months?.length?board.statement.months:board.billing_months||[]
  return [...new Set([...months,
    ...(board.period_month ? [board.period_month] : [])])].filter(Boolean).sort()
}

export function statementBoardMatchesMonths(board, months) {
  return !months?.length || statementBoardMonths(board).some(month => months.includes(month))
}

export function matchesClientStatementSection(board, scope = 'standard') {
  // 旧单据可能没有范围标记，沿用接口按项目归属筛选的结果。
  return board.status !== 'void' && (!board.settlement_scope || board.settlement_scope === scope)
}

export function pendingStatementTasksInScope(tasks, {months, periodNumber, subClientId, settlementScope}) {
  return (tasks || []).filter(task => months?.includes(task.month) &&
    (!periodNumber || task.period_number === periodNumber) &&
    (!subClientId || settlementScope === 'special' || task.sub_client_id === subClientId))
}
