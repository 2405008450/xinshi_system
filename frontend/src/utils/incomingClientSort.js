const normalize = value => Array.from(String(value || '').normalize('NFKC').replace(/\s+/gu, '').toLowerCase())

// 与客户近似查询一致，普通户名按原顺序重合的字符数除以较长名称的长度。
function overlap(source, target) {
  const lengths = new Uint32Array(source.length + 1)
  for (const char of target) {
    let previous = 0
    for (let i = 0; i < source.length; i++) {
      const old = lengths[i + 1]
      lengths[i + 1] = source[i] === char ? previous + 1 : Math.max(old, lengths[i])
      previous = old
    }
  }
  return lengths[source.length]
}

export function clientNameOrder(payer) {
  const source = normalize(payer)
  const visible = source.filter(c => c !== '*')
  const masked = visible.length !== source.length
  const cache = new Map()
  function score(row) {
    if (!visible.length) return 0
    if (row.mask_priority) return 1
    const name = row.clientName
    if (!cache.has(name)) {
      const target = normalize(name)
      const length = Math.max(source.length, target.length)
      const matched = overlap(visible, target)
      if (masked) {
        // 星号占一位。可见字符逐位一致优先，其次比较字符顺序和长度。
        const aligned = source.filter((c, i) => c !== '*' && target[i] === c).length
        cache.set(name, (aligned + matched) / (2 * (visible.length + Math.abs(source.length - target.length))))
      } else {
        cache.set(name, matched / length)
      }
    }
    return cache.get(name)
  }
  return (a, b) => score(b) - score(a)
}
