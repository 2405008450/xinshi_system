// Cache keys contain no credentials. The login token is only used in memory to derive a session key.
const encoder = new TextEncoder()
const maxAge = 24 * 3600 * 1000
let opened, epoch = 0
const stats = { requests: 0, sends: 0, sendMs: 0, previews: 0, previewHits: 0, images: 0, imageHits: 0, errors: 0 }
export function chatMetrics() {
  return { ...stats, averageSendMs: stats.sends ? Math.round(stats.sendMs / stats.sends) : null,
    previewHitRate: stats.previewHits / (stats.previews || 1), imageHitRate: stats.imageHits / (stats.images || 1) }
}
export function trackChatRequest(config) {
  if (!/^\/(project-chat|chat)\//.test(config.url)) return
  stats.requests++
  if (config.method === 'post' && config.url.endsWith('/messages')) config.chatStarted = performance.now()
}
export function trackChatResponse(config) {
  if (config?.chatStarted == null) return
  stats.sends++
  stats.sendMs += performance.now() - config.chatStarted
}
function database() {
  if (!opened) opened = new Promise((resolve, reject) => {
    const request = indexedDB.open('xinshi-chat-local', 1)
    request.onupgradeneeded = () => request.result.createObjectStore('entries').createIndex('age', 'at')
    request.onerror = () => reject(request.error)
    request.onsuccess = () => {
      const db = request.result
      db.onversionchange = () => { db.close(); opened = undefined }
      resolve(db)
    }
  })
  return opened
}
async function transaction(mode, run) {
  const db = await database()
  return new Promise((resolve, reject) => {
    const tx = db.transaction('entries', mode)
    tx.onabort = () => reject(tx.error)
    const request = run(tx.objectStore('entries'))
    tx.oncomplete = () => resolve(request?.result)
  })
}
function identity() {
  try {
    const token = localStorage.getItem('token'), user = localStorage.getItem('user_id')
    if (token && user && globalThis.crypto?.subtle && globalThis.indexedDB) return { token, user, epoch }
  } catch { /* storage disabled */ }
}
function valid(session) {
  const current = identity()
  return current && session.epoch === epoch && session.token === current.token && session.user === current.user
}
async function keyFor(session) {
  const hash = await crypto.subtle.digest('SHA-256', encoder.encode('chat-v1:' + session.token))
  return crypto.subtle.importKey('raw', hash, 'AES-GCM', false, ['encrypt', 'decrypt'])
}
async function read(session, id) {
  const entry = await transaction('readonly', store => store.get(id))
  if (!entry || Date.now() - entry.at > maxAge) return
  const data = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: entry.iv, additionalData: encoder.encode(id) }, await keyFor(session), entry.data)
  if (valid(session)) return { data, type: entry.type }
}
async function write(session, id, bytes, type = '') {
  if (bytes.byteLength > 2 * 1024 * 1024) return
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const data = await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: encoder.encode(id) }, await keyFor(session), bytes)
  await transaction('readwrite', store => {
    if (!valid(session)) return
    store.put({ at: Date.now(), data, iv, type }, id)
    // Key-only cursor avoids copying image data during eviction.
    store.count().onsuccess = count => {
      let extra = count.target.result - 128
      store.index('age').openKeyCursor().onsuccess = event => {
        const cursor = event.target.result
        if (!cursor || (extra <= 0 && Date.now() - cursor.key <= maxAge)) return
        store.delete(cursor.primaryKey)
        extra--
        cursor.continue()
      }
    }
  })
}
function failed() { stats.errors++ }
export function clearChatLocal() {
  epoch++
  if (globalThis.indexedDB) void transaction('readwrite', store => store.clear()).catch(failed)
}
if (typeof window !== 'undefined') {
  window.xinshiChatMetrics = chatMetrics
  window.addEventListener('auth-session-clearing', clearChatLocal)
  window.addEventListener('chat-conversation-access-denied', clearChatLocal)
}
export function previewRows(messages) {
  return messages.filter(m => m.id && !m.optimisticStatus && !m.deletedAt && !m.recalledAt)
    .slice(-50).map(({ id, senderName, content, createdAt }) => ({ id, senderName, content, createdAt }))
}
export async function loadPreview(scope) {
  const session = identity()
  if (!session) return []
  stats.previews++
  try {
    const result = await read(session, session.user + ':room:' + scope)
    if (result) {
      const rows = JSON.parse(new TextDecoder().decode(result.data))
      if (Array.isArray(rows) && rows.length) { stats.previewHits++; return rows }
    }
  } catch { failed() }
  return []
}
// Serialize snapshot writes so a slow encryption cannot overwrite a later recall.
let writes = Promise.resolve()
export function invalidatePreview(scope) {
  const session = identity()
  if (!session) return
  writes = writes.then(() => transaction('readwrite', store =>
    store.delete(session.user + ':room:' + scope))).catch(failed)
}
export function savePreview(scope, rows) {
  const session = identity()
  if (!session) return
  const bytes = encoder.encode(JSON.stringify(rows))
  writes = writes.then(() => write(session, session.user + ':room:' + scope, bytes)).catch(failed)
  return writes
}
export async function cachedChatImage(key, fetchBlob) {
  const session = identity()
  if (!session) return fetchBlob()
  const id = session.user + ':image:' + key
  stats.images++
  try {
    const hit = await Promise.race([read(session, id), new Promise(resolve => setTimeout(resolve, 100))])
    if (hit) { stats.imageHits++; return new Blob([hit.data], { type: hit.type }) }
  } catch { failed() }
  const blob = await fetchBlob()
  if (blob?.type?.startsWith('image/') && blob.size <= 2 * 1024 * 1024 && !blob.attachmentName) {
    void blob.arrayBuffer().then(bytes => write(session, id, bytes, blob.type)).catch(failed)
  }
  return blob
}
