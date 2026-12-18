import { parseDelimited } from './aiApiImport.js'

const metrics = ['credits_usage', 'byok_usage', 'byok_request_count', 'tokens_prompt', 'tokens_completion', 'total_usage']
function check(ok, message = '文件内容不完整或格式错误') {
  if (!ok) throw new Error(message)
}
function number(value, precision = 0) {
  check(/^\d+(\.\d+)?$/.test(value) && (value.split('.')[1]?.length || 0) <= precision)
  const n = Math.round(Number(value) * 10 ** precision)
  check(Number.isSafeInteger(n))
  return n
}
function date(s) {
  check(/^\d{4}-\d{2}-\d{2}$/.test(s) && Number.isFinite(Date.parse(s + 'T00:00:00Z')) &&
    new Date(s + 'T00:00:00Z').toISOString().slice(0, 10) === s)
  return s
}

// 货币以百万分之一美元核对。总用量只用于校验，不作为另一笔费用。
export function readStatement(files) {
  const months = new Map(), seen = new Set(), transactions = []
  let asOf, balance
  check(files.length === 8, '请同时选择六份月度指标、充值明细和余额 CSV')
  for (const file of files) {
    const { header, rows } = parseDelimited(file)
    const key = header[1]
    check(rows.length && !seen.has(key), '文件为空或指标重复')
    seen.add(key)
    if (header.join() === 'as_of,balance_usd') {
      check(rows.length === 1)
      asOf = date(rows[0][0])
      balance = number(rows[0][1], 6)
    } else if (header.join() === 'date,source_time,topup_usd') {
      for (const [day, time, amount] of rows) {
        check(/^([01]\d|2[0-3]):[0-5]\d$/.test(time))
        transactions.push({ day: date(day), time, amount: number(amount, 6) })
      }
    } else {
      check(metrics.includes(key) && header[0] === 'date__month' && header[2] === 'request_count')
      for (const [day, value, count] of rows) {
        const month = date(day).slice(0, 7)
        const requests = number(count)
        const row = months.get(month) || { month, requests }
        check(day.endsWith('-01') && !(key in row) && requests === row.requests, month + ' 月份重复或请求数不一致')
        row[key] = number(value, key.endsWith('_usage') ? 6 : 0)
        months.set(month, row)
      }
    }
  }
  check(asOf && transactions.length && transactions.every(t => t.day <= asOf))
  const rows = [...months.values()].sort((a,b) => b.month.localeCompare(a.month))
  for (const r of rows) {
    check(r.month <= asOf.slice(0, 7) && metrics.every(k => k in r), r.month + ' 指标缺失或超出对账日期')
    check(r.credits_usage + r.byok_usage === r.total_usage && r.byok_request_count <= r.requests, r.month + ' 金额或请求数不平，请重新导出')
    r.platformRequests = r.requests - r.byok_request_count
  }
  const sum = key => rows.reduce((s,r) => s + r[key], 0)
  const funded = transactions.reduce((s,t) => s + t.amount, 0)
  return { rows, asOf, transactions, funded, balance, credits: sum('credits_usage'), byok: sum('byok_usage'),
    platformRequests: sum('platformRequests'), byokRequests: sum('byok_request_count'),
    input: sum('tokens_prompt'), output: sum('tokens_completion'), difference: balance - funded + sum('credits_usage') }
}

// 把 OpenRouter 对账快照转换成可入库的 API 月度用量与充值记录（费用仅取 Credits Usage，不含 BYOK）。
export function buildOpenRouterSyncPayload(data, existingTopups = []) {
  const usage = [...data.rows]
    .sort((a, b) => a.month.localeCompare(b.month))
    .map(r => ({
      month: r.month,
      project: 'OpenRouter 平台',
      model: '',
      input_tokens: r.tokens_prompt,
      output_tokens: r.tokens_completion,
      requests: r.platformRequests,
      cost: Math.round((r.credits_usage / 1e6) * 10000) / 10000,
      currency: 'USD',
      source: 'CSV',
      note: `OpenRouter 对账同步（总请求 ${r.requests}，其中 BYOK ${r.byok_request_count}）`.slice(0, 255)
    }))

  const seen = new Set(existingTopups.map(t => `${t.topup_date}|${Number(t.amount).toFixed(2)}|${t.note || ''}`))
  const topups = []
  for (const t of data.transactions) {
    const amount = Math.round((t.amount / 1e6) * 100) / 100
    const note = `OpenRouter 充值 ${t.time}`
    const key = `${t.day}|${amount.toFixed(2)}|${note}`
    if (seen.has(key)) continue
    seen.add(key)
    topups.push({
      topup_date: t.day,
      kind: '充值',
      amount,
      currency: 'USD',
      expires_on: null,
      note
    })
  }
  return { usage, topups }
}
