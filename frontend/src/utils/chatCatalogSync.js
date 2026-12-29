// Keep the authoritative snapshot separate from optimistic edits and scoped updates.
export function decodeCatalog(data, previous) {
  const blocks = previous ? previous.blocks.slice() : []
  for (const [index, packed] of data.blocks) {
    blocks[index] = packed.map(([schema, ...values]) =>
      Object.fromEntries(Object.entries(data.schemas[schema]).map(([key, i]) => [key, values[i]])))
  }
  const meta = data.meta ?? previous?.meta
  const offsets = Array(32).fill(0)
  const items = Array.from(meta.order, char => {
    const slot = parseInt(char, 32)
    const row = blocks[slot]?.[offsets[slot]++]
    if (!row) throw new Error('会话目录增量不完整')
    return row
  })
  return {
    snapshot: { versions: data.versions, blocks, meta },
    catalog: JSON.parse(JSON.stringify({ ...meta, items })),
  }
}
