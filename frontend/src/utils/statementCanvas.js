// 历史快照和当前单据可能同号，布局按版本分别保存。
export const statementFrameKey = board => board.displayKey ? 'history:' + board.displayKey : 'current:' + board.id

export function canvasBoards(boards, history) {
  const live = new Map(boards.map(board => [board.id, board]))
  const snapshots = new Map()
  for (const board of history) {
    const current = live.get(board.id)
    if (current && (current.active_history_id === board.versionId ||
        (!current.active_history_id && board.status === 'active' && current.status === 'active'))) continue
    snapshots.set(board.displayKey, board)
  }
  return [...boards, ...snapshots.values()]
}

// 选择空位时考虑用户已经拖动、拉伸的单据，移入时不挤动原单。
export function freeStatementPosition(occupied, size, rowWidth, preferred) {
  const gap = 20
  const conflictsAt = (x, y, spacing) => occupied.filter(rect =>
    rect.x < x + size.width + spacing && x < rect.x + rect.width + spacing &&
    rect.y < y + size.height + spacing && y < rect.y + rect.height + spacing)
  if (preferred && !conflictsAt(preferred.x, preferred.y, 0).length) return preferred
  let x = 0, y = 0
  while (true) {
    const conflicts = conflictsAt(x, y, gap)
    if (!conflicts.length) return { x, y }
    x = Math.max(...conflicts.map(rect => rect.x + rect.width + gap))
    if (x + size.width > rowWidth) {
      x = 0
      y = Math.min(...occupied.map(rect => rect.y + rect.height + gap).filter(bottom => bottom > y))
    }
  }
}

export function relativeStatementPoint(event, element) {
  const bounds = element.getBoundingClientRect()
  // 同时包含系统界面缩放、画布缩放与滚动偏移。
  return {
    x: (event.clientX - bounds.left) * element.offsetWidth / bounds.width,
    y: (event.clientY - bounds.top) * element.offsetHeight / bounds.height,
  }
}
