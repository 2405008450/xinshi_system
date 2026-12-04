// Historical rows may point to several current boards; return every active board once.
export function statementReturnIds(rows, historical = false) {
  return [...new Set(rows.filter(row => row.status === 'active').flatMap(row =>
    historical ? row.active_board_ids || [] : [row.id]).filter(Boolean))]
}

export function resolveStatementReturn(documents, ids) {
  const requested = [...new Set(Array.isArray(ids) ? ids : [ids])].filter(Boolean)
  const active = new Map(documents.filter(board => board.status === 'active').map(board => [board.id, board]))
  return requested.length && requested.every(id => active.has(id)) ? requested.map(id => active.get(id)) : []
}
