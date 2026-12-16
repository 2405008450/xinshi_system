const CONTEXT_FRESH_MS = 45000
const entries = new Map()
let owner

export function invalidateChatProjectContexts() {
  entries.clear()
}

export function loadChatProjectContext(key, load) {
  const userId = localStorage.getItem('user_id')
  if (!userId) return load()
  if (owner !== userId) { owner = userId; entries.clear() }
  const current = entries.get(key)
  if (current && (current.expires === undefined || current.expires > performance.now())) return current.result
  const entry = {}
  entry.result = Promise.resolve().then(load).then(data => {
    entry.expires = performance.now() + CONTEXT_FRESH_MS
    return data
  }).catch(error => {
    if (entries.get(key) === entry) entries.delete(key)
    throw error
  })
  entries.delete(key)
  if (entries.size >= 100) entries.delete(entries.keys().next().value)
  entries.set(key, entry)
  return entry.result
}
