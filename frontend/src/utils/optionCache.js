const optionCache = new Map()
const owner = () => typeof localStorage === 'undefined' ? '' : JSON.stringify(['user_id', 'user_permissions', 'user_roles'].map(key => localStorage.getItem(key)))
if (typeof window !== 'undefined') window.addEventListener('auth-session-clearing', () => invalidateOptionCache())

function waitForOptions(promise, signal) {
  if (!signal) return promise
  const canceled = () => Object.assign(new Error('请求已取消'), { code: 'ERR_CANCELED' })
  if (signal.aborted) return Promise.reject(canceled())
  // 多个窗口共享加载；关闭一个窗口只取消该订阅，不取消其他窗口的请求。
  return new Promise((resolve, reject) => {
    const abort = () => { cleanup(); reject(canceled()) }
    const cleanup = () => signal.removeEventListener('abort', abort)
    signal.addEventListener('abort', abort, { once: true })
    promise.then(value => { cleanup(); resolve(value) }, error => { cleanup(); reject(error) })
  })
}

export const getCachedOptions = async (key, loader, { ttlMs = 60_000, signal } = {}) => {
  key = `${key}|${owner()}`
  const now = Date.now()
  const cached = optionCache.get(key)
  if (cached?.value && cached.expiresAt > now) return waitForOptions(Promise.resolve(cached.value), signal)
  if (cached?.promise) return waitForOptions(cached.promise, signal)

  const promise = Promise.resolve()
    .then(loader)
    .then((value) => {
      if (optionCache.get(key)?.promise === promise) optionCache.set(key, { value, expiresAt: Date.now() + ttlMs })
      return value
    })
    .catch((error) => {
      if (optionCache.get(key)?.promise === promise) optionCache.delete(key)
      throw error
    })
  optionCache.set(key, { promise, expiresAt: now + ttlMs })
  return waitForOptions(promise, signal)
}

export const invalidateOptionCache = (prefix = '') => {
  for (const key of optionCache.keys()) {
    if (!prefix || key.startsWith(prefix)) optionCache.delete(key)
  }
}
