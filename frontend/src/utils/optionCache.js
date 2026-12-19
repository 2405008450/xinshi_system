const optionCache = new Map()
const owner = () => typeof localStorage === 'undefined' ? '' : JSON.stringify(['user_id', 'user_permissions', 'user_roles'].map(key => localStorage.getItem(key)))
if (typeof window !== 'undefined') window.addEventListener('auth-session-clearing', () => invalidateOptionCache())

const canceled = () => Object.assign(new Error('请求已取消'), { code: 'ERR_CANCELED' })
function waitForOptions(promise, signal, onCancel) {
  if (!signal) return promise
  if (signal.aborted) return Promise.reject(canceled())
  // 多个窗口共享加载；关闭一个窗口只取消该订阅，不取消其他窗口的请求。
  return new Promise((resolve, reject) => {
    const abort = () => { cleanup(); onCancel?.(); reject(canceled()) }
    const cleanup = () => signal.removeEventListener('abort', abort)
    signal.addEventListener('abort', abort, { once: true })
    promise.then(value => { cleanup(); resolve(value) }, error => { cleanup(); reject(error) })
  })
}

function subscribe(key, entry, signal) {
  if (!entry.controller) return waitForOptions(entry.promise, signal)
  entry.subscribers++
  return waitForOptions(entry.promise, signal, () => {
    if (--entry.subscribers > 0) return
    if (optionCache.get(key) === entry) optionCache.delete(key)
    entry.controller.abort()
  })
}

export const getCachedOptions = async (key, loader, { ttlMs = 60_000, signal, cancelWhenUnused = false } = {}) => {
  if (signal?.aborted) throw canceled()
  key = `${key}|${owner()}`
  const now = Date.now()
  const cached = optionCache.get(key)
  if (cached?.value && cached.expiresAt > now) return waitForOptions(Promise.resolve(cached.value), signal)
  if (cached?.promise) return subscribe(key, cached, signal)

  // 带筛选条件的缓存键会随查询增多，顺便清理已过期的选项。
  for (const [id, entry] of optionCache) {
    if (!entry.promise && entry.expiresAt <= now) optionCache.delete(id)
  }
  const controller = cancelWhenUnused ? new AbortController() : null
  const promise = Promise.resolve()
    .then(() => {
      if (controller?.signal.aborted) throw canceled()
      return controller ? loader(controller.signal) : loader()
    })
    .then((value) => {
      if (optionCache.get(key)?.promise === promise) optionCache.set(key, { value, expiresAt: Date.now() + ttlMs })
      return value
    })
    .catch((error) => {
      if (optionCache.get(key)?.promise === promise) optionCache.delete(key)
      throw error
    })
  const entry = { promise, controller, subscribers: 0 }
  optionCache.set(key, entry)
  return subscribe(key, entry, signal)
}

export const invalidateOptionCache = (prefix = '') => {
  for (const key of optionCache.keys()) {
    if (!prefix || key.startsWith(prefix)) optionCache.delete(key)
  }
}
