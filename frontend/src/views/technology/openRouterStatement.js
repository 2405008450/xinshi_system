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

// 把 OpenRouter 对账快照转换成可入库的 API 月度用量、BYOK 费用与充值记录。
// Token 仅挂在平台侧（避免翻倍），BYOK 记录费用与 BYOK 请求数，归入后付费接口（不扣 OpenRouter 预充值余额）。
export function buildOpenRouterSyncPayload(data, existingTopups = [], { vertexRatio = 50 } = {}) {
  const sorted = [...data.rows].sort((a, b) => a.month.localeCompare(b.month))
  const usage = sorted.map(r => ({
    month: r.month,
    project: 'OpenRouter 平台',
    model: '',
    input_tokens: r.tokens_prompt,
    output_tokens: r.tokens_completion,
    requests: r.platformRequests,
    cost: Math.round((r.credits_usage / 1e6) * 10000) / 10000,
    currency: 'USD',
    source: 'CSV',
    note: `OpenRouter 平台扣款（非 BYOK 请求 ${r.platformRequests}，Token 含两类请求）`.slice(0, 255)
  }))

  const ratio = Math.min(100, Math.max(0, Number(vertexRatio) || 0)) / 100
  const byokCombined = []
  const byokVertex = []
  const byokAzure = []
  for (const r of sorted) {
    const totalCost = Math.round((r.byok_usage / 1e6) * 10000) / 10000
    if (totalCost <= 0 && !r.byok_request_count) continue
    byokCombined.push({
      month: r.month,
      project: 'Vertex (Gemini) / Azure (GPT)',
      model: 'Gemini / GPT (BYOK)',
      input_tokens: null,
      output_tokens: null,
      requests: r.byok_request_count,
      cost: totalCost,
      currency: 'USD',
      source: 'CSV',
      note: 'OpenRouter BYOK 汇总（含 Vertex Gemini 与 Azure GPT，后付费不扣 OpenRouter 余额）'
    })
    const vCost = Math.round(totalCost * ratio * 10000) / 10000
    const aCost = Math.round((totalCost - vCost) * 10000) / 10000
    const vReq = Math.round(r.byok_request_count * ratio)
    const aReq = r.byok_request_count - vReq
    if (vCost > 0 || vReq > 0) {
      byokVertex.push({
        month: r.month, project: 'Vertex AI (Gemini)', model: 'Gemini 系 (BYOK)',
        input_tokens: null, output_tokens: null, requests: vReq, cost: vCost, currency: 'USD', source: 'CSV',
        note: `OpenRouter BYOK 按 ${Math.round(ratio * 100)}% 拆分（Google Vertex AI · Gemini 系）`
      })
    }
    if (aCost > 0 || aReq > 0) {
      byokAzure.push({
        month: r.month, project: 'Azure OpenAI (GPT)', model: 'GPT 系 (BYOK)',
        input_tokens: null, output_tokens: null, requests: aReq, cost: aCost, currency: 'USD', source: 'CSV',
        note: `OpenRouter BYOK 按 ${Math.round((1 - ratio) * 100)}% 拆分（Azure OpenAI · GPT 系）`
      })
    }
  }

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
  return { usage, topups, byokCombined, byokVertex, byokAzure }
}
