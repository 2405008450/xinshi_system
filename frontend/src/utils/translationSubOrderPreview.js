// 同名文件订单及其方向子订单是不同业务对象，按编号层级展示，不按文件名去重。
export function translationSubOrderPreview(rows, {compare, limit = 10, allRows = rows} = {}) {
  const byNumber = new Map((rows || []).map(row => [row.subOrderNo, {...row, previewChildren: []}]))
  const allByNumber = new Map((allRows || []).map(row => [row.subOrderNo, row]))
  const roots = []
  for (const row of byNumber.values()) {
    const number = String(row.subOrderNo || '')
    const parent = byNumber.get(number.slice(0, number.lastIndexOf('.')))
    if (parent) parent.previewChildren.push(row)
    else roots.push(row)
    row.previewLevel = Math.max(1, number.split('.').length - 1)
    const originalParent = allByNumber.get(number.slice(0, number.lastIndexOf('.')))
    const isDirection = row.wordCountParentOrderNo || originalParent && !originalParent.folderInfo && originalParent.subProjectName === row.subProjectName
    row.previewKind = row.folderInfo ? '文件夹' : isDirection ? '方向子订单' : '文件订单'
  }
  const sort = compare || ((a, b) => String(a.subOrderNo).localeCompare(String(b.subOrderNo), undefined, {numeric: true}))
  let remaining = limit
  function trim(nodes) {
    const result = []
    for (const row of nodes.sort(sort)) {
      if (remaining <= 0) break
      remaining--
      const children = trim(row.previewChildren)
      result.push({...row, previewChildren: children})
    }
    return result
  }
  return trim(roots)
}
