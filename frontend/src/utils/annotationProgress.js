const progressTimestamp = (row) => `${row.effectiveOn || ''}|${row.changedAt || ''}`

export const groupProjectProgressRows = (rows = [], currentStatus = '') => {
  const isProgressRow = (row) => row.entryKind
    ? row.entryKind === 'progress'
    : row.fromStatus === row.toStatus
  const statusRows = rows.filter((row) => !isProgressRow(row))
  const groups = statusRows.map((row) => ({
    key: `stage:${row.id}`,
    id: row.id,
    status: row.toStatus,
    fromStatus: row.fromStatus,
    effectiveOn: row.effectiveOn,
    changedAt: row.changedAt,
    changedByName: row.changedByName,
    synthetic: false,
    children: row.changeNote || row.noteDeleted
      ? [{ ...row, key: `status-note:${row.id}`, kind: 'status-note' }]
      : [],
  }))
  const syntheticByStatus = new Map()

  rows.filter(isProgressRow).forEach((row) => {
    const candidates = groups
      .filter((group) => group.status === row.toStatus && String(group.effectiveOn || '') <= String(row.effectiveOn || ''))
      .sort((left, right) => progressTimestamp(right).localeCompare(progressTimestamp(left)))
    // 回填到同一生效时间时，旧进度仍属于其录入时已存在的节点。
    const latest = candidates[0]
    let parent = candidates.find(group => group.effectiveOn === latest.effectiveOn
      && group.changedAt && row.changedAt && group.changedAt <= row.changedAt) || latest
    if (!parent) {
      parent = syntheticByStatus.get(row.toStatus)
      if (!parent) {
        parent = {
          key: `synthetic:${row.toStatus}`,
          status: row.toStatus,
          fromStatus: null,
          effectiveOn: row.effectiveOn,
          changedAt: row.changedAt,
          changedByName: null,
          synthetic: true,
          children: [],
        }
        syntheticByStatus.set(row.toStatus, parent)
        groups.push(parent)
      } else if (progressTimestamp(row) > progressTimestamp(parent)) {
        parent.effectiveOn = row.effectiveOn
        parent.changedAt = row.changedAt
      }
    }
    if (row.changeNote || row.isDeleted) {
      parent.children.push({ ...row, key: `progress:${row.id}`, kind: 'progress' })
    }
  })

  groups.forEach((group) => {
    group.children.sort((left, right) => progressTimestamp(right).localeCompare(progressTimestamp(left)))
  })
  groups.sort((left, right) => progressTimestamp(right).localeCompare(progressTimestamp(left)))
  const currentGroup = groups.find((group) => group.status === currentStatus)
  if (currentGroup) currentGroup.isCurrent = true
  return groups
}

export const groupAnnotationProgressRows = groupProjectProgressRows
