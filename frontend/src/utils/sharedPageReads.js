// 只共享在途的普通 JSON 读取。每个调用仍单独运行 Axios 的转换、取消、保存同步和错误处理。
// 通知读取是幂等 JSON 查询，允许复用同一时间窗内的在途请求，避免铃铛、通知面板和重连补查同时打到后端。
const bypass = /^\/?(?:auth|chat|saved-data-sync|project-status-sync|discussion-chat|annotation-chat|editor-screenshots|health)(?:\/|\?|$)|\/(?:export|download|stream|preview-file|token|captcha|next-number|lease|heartbeat|read-receipt)(?:\/|\?|$)/i
const listeners = new Set()
export function invalidatePageReads() {
  for (const reset of listeners) reset()
}
export function onPageInvalidated(reset) {
  listeners.add(reset)
  return () => listeners.delete(reset)
}
if (typeof window !== 'undefined') window.addEventListener('auth-session-clearing', invalidatePageReads)

function eligible(c) {
  const notificationParams = /^\/?notifications(?:\/|\?|$)/.test(c.url) &&
    c.paramsSerializer?.indexes === null && Object.keys(c.paramsSerializer).length === 1
  return c.method === 'get' && !c.data && !c.auth && !c.cancelToken && !c.onDownloadProgress &&
    !c.onUploadProgress && !c.refreshingScreenshotGrant && c.shareRead !== false &&
    (!c.paramsSerializer || notificationParams) && !c.__retryCount && (!c.responseType || c.responseType === 'json') &&
    !bypass.test(c.url) && !c.headers?.['X-Request-ID']
}

export function createSharedPageReads(send, uri, canceled) {
  const pending = new Map()
  const clear = () => pending.clear()
  const dispose = onPageInvalidated(clear)
  function request(c) {
    if (!eligible(c)) {
      if (c.method !== 'get' && !c.savedSyncReplay) clear()
      return send(c)
    }
    if (c.signal?.aborted) return Promise.reject(canceled(c))
    const key = JSON.stringify([uri(c), c.headers, c.timeout, c.timeoutErrorMessage, c.withCredentials, c.responseType,
      c.retry, c.savedSyncReplay, c.responseEncoding, c.transitional])
    let job = pending.get(key)
    if (job && job.validate !== c.validateStatus) return send(c)
    if (!job) {
      const controller = new AbortController()
      job = { controller, users: 0, validate: c.validateStatus }
      pending.set(key, job)
      job.promise = Promise.resolve().then(() => {
        if (controller.signal.aborted) throw canceled(c)
        return send({ ...c, signal: controller.signal })
      }).finally(() => {
        if (pending.get(key) === job) pending.delete(key)
      })
    }
    job.users++
    return new Promise((resolve, reject) => {
      let done = false
      function release() {
        done = true
        c.signal?.removeEventListener('abort', abort)
        job.users--
      }
      function abort() {
        if (done) return
        release()
        if (!job.users) {
          if (pending.get(key) === job) pending.delete(key)
          job.controller.abort()
        }
        reject(canceled(c))
      }
      function copyResponse(response) {
        const data = response.data
        // 浏览器通常返回尚未解析的 JSON 文本；已解析对象不能被两个表单共享。
        return { ...response, config: c, headers: { ...response.headers },
          data: data && typeof data === 'object' ? structuredClone(data) : data }
      }
      c.signal?.addEventListener('abort', abort, { once: true })
      job.promise.then(response => {
        if (done) return
        release()
        resolve(copyResponse(response))
      }, error => {
        if (done) return
        release()
        const copy = Object.assign(Object.create(Object.getPrototypeOf(error)), error,
          { message: error.message, stack: error.stack, config: c })
        if (error.response) copy.response = copyResponse(error.response)
        reject(copy)
      }).catch(reject)
    })
  }
  return { request, dispose }
}
