export const tileLimit = mode => mode === 'medium' ? 3 : 6

export function chatTileLayout(count, mode, width, height) {
  const gap = 10, availableWidth = Math.max(1, width - 20), availableHeight = Math.max(1, height - 70)
  const minimumWidth = mode === 'medium' ? 520 : 280
  const maxWidth = mode === 'medium' ? 640 : 420
  const capacity = Math.max(1, Math.min(mode === 'medium' ? 3 : 6, Math.floor((availableWidth + gap) / (minimumWidth + gap))))
  const rows = Math.ceil(Math.max(1, count) / capacity)
  // 宽屏六个小窗一排；窄屏均衡分行，避免单个窗口撑满整屏。
  const columns = Math.ceil(Math.max(1, count) / rows)
  const rowHeight = Math.max(1, Math.floor((availableHeight - gap * (rows - 1)) / rows))
  return { columns, rows, rowHeight, maxWidth }
}
