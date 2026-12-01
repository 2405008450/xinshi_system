export const tileLimit = mode => mode === 'medium' ? 3 : 6

export function chatTileLayout(count, mode, width, height) {
  const gap = 10, availableWidth = Math.max(1, width - 20), availableHeight = Math.max(1, height - 70)
  const minimumWidth = mode === 'medium' ? 520 : 320
  const columns = Math.max(1, Math.min(count || 1, 3, Math.floor((availableWidth + gap) / (minimumWidth + gap))))
  const rows = Math.ceil(Math.max(1, count) / columns)
  // 各行平分当前视口，消息由每个窗口内部滚动，不再用400px下限撑高平铺区。
  const rowHeight = Math.max(1, Math.floor((availableHeight - gap * (rows - 1)) / rows))
  return { columns, rows, rowHeight }
}
