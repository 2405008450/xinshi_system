import { shallowReactive } from 'vue'
import { reviewVersion } from './incomingAccounts.js'

export const incomingUrl = row =>
  ['/finance-payment-screenshots', row.account, row.receipt, 'incoming', row.image, row.line].join('/')

export const entryKey = row =>
  [incomingUrl(row), row.extracted_at, row.processed_at, reviewVersion(row), row.fingerprint].join('/')

export const canQueryMatch = row => Boolean(row.fingerprint && !row.legacy_project && !row.target &&
  !row.archived_override && !row.excluded && !row.duplicate_payment && !row.duplicate_of)

// 同一窗口的账户、进账汇总、核对汇总共用请求。只查候选，不走重试入账接口。
export function createIncomingMatchQueue(request) {
  const results = shallowReactive(new Map())
  const waiting = []
  const requested = new Set()
  let running = 0

  async function run(job) {
    running++
    const { key, row, controller } = job
    try {
      const data = await request(incomingUrl(row), {
        action: 'options', candidate_page: {mode:'gap'}, version: reviewVersion(row), match_name: '', include_paid: true,
      }, { signal: controller.signal, timeout: 120000, skipDraftSubmit: true })
      if (results.get(key) === job) results.set(key, { data })
    } catch (error) {
      if (results.get(key) === job) results.set(key, { error })
    } finally {
      running--
      drain()
    }
  }

  function drain() {
    while (running < 2 && waiting.length) void run(waiting.shift())
  }

  function enqueue(row, manual = false) {
    if (!canQueryMatch(row)) return
    const key = entryKey(row)
    if (manual) requested.add(key)
    const existing = results.get(key)
    if (existing && (!manual || existing.pending)) return
    const job = { key, row, pending: true, controller: new AbortController() }
    results.set(key, job)
    if (manual) waiting.unshift(job)
    else waiting.push(job)
    drain()
  }

  function reset() {
    waiting.length = 0
    for (const result of results.values()) result.controller?.abort()
    results.clear()
    requested.clear()
  }

  // 逐笔确认后列表会刷新。同批其余流水保留查询入口，涉及刚收款的单元须重新查余额和可用期次。
  function refresh(rows, changedUnit) {
    const available = new Map(rows.filter(canQueryMatch).map(row => [entryKey(row), row]))
    const keep = []
    const repeat = []
    for (const [key, result] of results) {
      const row = available.get(key)
      if (!row) continue
      if (requested.has(key)) repeat.push(row)
      if (!changedUnit || !result.data) continue
      const data = result.data
      const groups = Array.isArray(data) ? [data] :
        [data.options, data.direct, data.paid, data.unpaid, data.foreign, data.unpriced]
      if (!data.candidate_page && !groups.some(group => Array.isArray(group) && group.some(unit => unit.key === changedUnit))) keep.push([key, result])
    }
    reset()
    for (const [key, result] of keep) results.set(key, result)
    for (const row of repeat) {
      requested.add(entryKey(row))
      enqueue(row)
    }
  }

  return { enqueue, reset, refresh, get: row => results.get(entryKey(row)) }
}
