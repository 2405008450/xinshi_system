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
    if (side === 1) original.push(item)
    else if (side === 2) created.push(item)
    else pending.push(item)
  }
  return { pending, original, created, complete: !pending.length && created.length > 0 }
}

export function assignSplitItem(assignments, groups, item, side) {
  for (const key of groups.get(item.group) || [item.key]) {
    if (side === 1 || side === 2) assignments[key] = side
    else delete assignments[key]
  }
}
