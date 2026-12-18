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

// Generation returns the exact current boards, including in-place additions.
export function generatedStatementIds(result, previousIds = [], targetId = null) {
  const active = (result.documents || []).filter(board => board.status === 'active')
  if (Array.isArray(result.generated_board_ids)) {
    const requested = new Set(result.generated_board_ids)
    return active.filter(board => requested.has(board.id)).map(board => board.id)
  }
  const previous = new Set(previousIds)
  return active.filter(board => !previous.has(board.id) || board.id === targetId).map(board => board.id)
}

function historyDisplayKey(versionId,boardId) {
  return `${versionId}:${boardId}`
}

export function historicalStatementDisplayed(versionId,board,historyKeys,currentIds) {
  return historyKeys.includes(historyDisplayKey(versionId,board.id)) ||
    (board.status==='active' && currentIds.includes(board.id))
}

// 同一次生成可能同时归档旧单、生成新单。只有单份版本可以省略单据选择。
export function selectHistoricalStatement(version,boardId) {
  const documents=version.documents || []
  const board=boardId ? documents.find(item=>item.id===boardId) : documents.length===1 && documents[0]
  return board?.id ? {...version,documents:[board]} : null
}

export function appendHistoricalStatements(existing, version) {
  const board=selectHistoricalStatement(version)?.documents[0]
  if(!board)return existing
  const displayKey=historyDisplayKey(version.id,board.id)
  if(existing.some(item=>item.displayKey===displayKey))return existing
  return [...existing,{...JSON.parse(JSON.stringify(board)),displayKey,versionId:version.id,versionLabel:version.revision ?? version.id,status:board.status || 'void'}]
}

export function refreshHistoricalStatementStatuses(boards, documents = []) {
  const current = new Map(documents.map(board => [board.id, board]))
  return boards.map(board => {
    const live = current.get(board.id)
    if (!live) return board
    const sameVersion = !live.active_history_id || live.active_history_id === board.versionId
    return {...board,status:live.status === 'active' && sameVersion ? 'active' : 'void'}
  })
}
