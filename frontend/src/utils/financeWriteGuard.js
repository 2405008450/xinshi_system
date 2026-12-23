// 同一页面的重复点击共享结果。版本、订单、用户或内容不同的请求不能合并。
export function createFinanceWriteGuard(send, read, currentUser) {
  const pending = new Map()
  return function write(method, id, data) {
    const user = currentUser()
    const key = JSON.stringify([user, method, id, data])
    if (pending.has(key)) return pending.get(key)
    const task = send(method, id, data, { timeout: 30000, retry: false })
      .catch(async error => {
        const uncertain = error.response
          ? [502, 504].includes(error.response.status)
          : ['ECONNABORTED', 'ETIMEDOUT', 'ERR_NETWORK'].includes(error.code)
        if (!uncertain || currentUser() !== user) throw error
        // 断线后只做一次只读核验。版本变化本身不能证明这次写入成功。
        let latest
        try {
          latest = await read(id, { timeout: 10000, retry: false })
        } catch { /* 保留原始写入错误 */ }
        if (currentUser() !== user) throw error
        const changed = latest?.version != null && latest.version !== data.version
        const result = new Error(changed
          ? '保存响应中断，服务器数据已有变化。请先核对最新数据，避免重复提交。'
          : '未能确认保存结果，请稍后核对服务器数据再重试。', { cause: error })
        if (changed && method === 'patch') result.financeSnapshot = latest
        throw result
      })
      .finally(() => pending.delete(key))
    pending.set(key, task)
    return task
  }
}
