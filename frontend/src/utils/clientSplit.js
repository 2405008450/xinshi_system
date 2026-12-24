import { draftHash } from './autoDraftStore.js'

export function copySplitNames(source) {
  return {
    client_name: source.client_name || '',
    client_short_name: source.client_short_name || '',
    english_name: source.english_name || '',
    english_short_name: source.english_short_name || '',
  }
}

export function isChangedName(value, original) {
  const normalize = text => (text || '').replace(/\s/g, '').toLowerCase()
  return !!normalize(value) && normalize(value) !== normalize(original)
}

// 左右只决定显示位置，客户归属由用户逐条指定。
export function splitColumns(items) {
  const half = Math.ceil(items.length / 2)
  return [items.slice(0, half), items.slice(half)]
}

export function splitGroups(items) {
  const groups = new Map()
  for (const item of items) {
    if (!item.group) continue
    if (!groups.has(item.group)) groups.set(item.group, [])
    groups.get(item.group).push(item.key)
  }
  return groups
}

export function partitionSplitItems(items, assignments) {
  const pending = [], original = [], created = []
  for (const item of items) {
    const side = assignments[item.key]
    if (side === 1 || side === 'both') original.push(item)
    if (side === 2 || side === 'both') created.push(item)
    if (side !== 1 && side !== 2 && side !== 'both') pending.push(item)
  }
  return { pending, original, created, complete: !pending.length && created.length > 0 }
}

// 只计算下一次选择，等用户确认后才写入整个联动组。拖到已选的一侧不撤销。
export function nextSplitChoice(item, current, side, dragging = false) {
  if (current === side || current === 'both') {
    if (dragging) return current
    return current === 'both' ? (side === 1 ? 2 : 1) : null
  }
  return current && ['copy', 'reference'].includes(item.share_mode) ? 'both' : side
}

export function assignSplitItem(assignments, groups, item, side) {
  for (const key of groups.get(item.group) || [item.key]) {
    if (side === 1 || side === 2 || side === 'both') assignments[key] = side
    else delete assignments[key]
  }
}

export function splitItemStamp(item) {
  return draftHash([item.section, item.label, item.value, item.group, item.share_mode, !!item.original_only])
}

export function restoreSplitAssignments(items, saved) {
  const result = {}
  const changedGroups = new Set()
  for (const item of items) {
    const entry = saved[item.key]
    const choice = entry?.[0]
    const shared = choice === 'both' && ['copy', 'reference'].includes(item.share_mode)
    const allowed = choice === 1 || (!item.original_only && (choice === 2 || shared))
    if (allowed && entry[1] === splitItemStamp(item)) {
      result[item.key] = choice
    } else if (item.group) changedGroups.add(item.group)
  }
  for (const item of items) {
    if (changedGroups.has(item.group)) delete result[item.key]
  }
  return result
}
