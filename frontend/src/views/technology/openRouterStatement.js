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
export function buildOpenRouterSyncPayload(data, existingTopups = []) {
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

  const byokCombined = []
  for (const r of sorted) {
    const totalCost = Math.round((r.byok_usage / 1e6) * 10000) / 10000
    if (totalCost <= 0 && !r.byok_request_count) continue
    byokCombined.push({
      month: r.month,
      project: 'OpenRouter BYOK',
      model: 'BYOK 合计',
      input_tokens: null,
      output_tokens: null,
      requests: r.byok_request_count,
      cost: totalCost,
      currency: 'USD',
      source: 'CSV',
      note: 'OpenRouter BYOK 合计，按模型归属供应商，不扣平台余额'
    })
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
  return { usage, topups, byokCombined }
}

export function byokProvider(model) {
  if (/\bgpt/i.test(model)) return 'Azure'
  if (/\b(gemini|vertex|ai[ -]?studio)\b/i.test(model)) return 'Google'
  if (/\bdeepseek\b/i.test(model)) return 'DeepSeek'
  return '其他'
}

// 统计卡片使用独立标识，编辑、导入仍使用原接口 ID。
export function apiCardView(endpoints, reportingUsage) {
  const groups = new Map()
  const usage = reportingUsage.map(row => {
    if (!row.byokProvider) return row
    const { endpoint_id: source, byokProvider: provider, month } = row
    if (!groups.has(source)) groups.set(source, { providers: new Map(), months: new Set() })
    const { providers, months } = groups.get(source)
    months.add(month)
    const id = source + ':byok:' + provider
    if (!providers.has(provider)) providers.set(provider, { id, provider, last_month: month })
    const card = providers.get(provider)
    if (month > card.last_month) card.last_month = month
    return { ...row, endpoint_id: id }
  })
  const cards = endpoints.flatMap(e => {
    const group = groups.get(e.id)
    if (!group) return [e]
    const split = [...group.providers.values()].map(card => ({
      ...card, name: card.provider + ' BYOK', channel: 'BYOK', status: e.status,
      sourceEndpoint: e, coveredMonths: group.months, billing_mode: e.billing_mode,
      projects: ({ Google: 'Vertex AI、AI Studio', Azure: 'GPT' })[card.provider] || card.provider,
      notes: card.provider === 'Google' ? 'Gemini OpenRouter' : 'OpenRouter'
    }))
    const remaining = usage.filter(u => u.endpoint_id === e.id)
    if (remaining.length) split.push({ ...e, name: 'BYOK（未拆分）', last_month: remaining.map(u => u.month).sort().at(-1) })
    return split
  })
  return { cards, usage }
}

// 模型报表的 request_count 包含非 BYOK 请求，只读 byok_request_count。
export function readByokModels(statement, files) {
  const months = new Map(statement.rows.map(r => [r.month, new Map()]))
  const fields = new Set()
  for (const file of files) {
    const { header, rows } = parseDelimited(file)
    const field = header[2]
    check(header[0] === 'date__month' && header[1] === 'model' &&
      ['byok_usage','byok_request_count'].includes(field) && !fields.has(field), '请提供按 Model 导出的 BYOK Usage 和 BYOK Requests')
    fields.add(field)
    for (const [day, model, value] of rows) {
      const month = date(day).slice(0,7)
      const group = months.get(month)
      check(group && day.endsWith('-01') && model, '模型月份或名称无效')
      const item = group.get(model) || { month, model, provider: byokProvider(model) }
      check(!(field in item), month + ' 模型重复：' + model)
      item[field] = number(value, field === 'byok_usage' ? 6 : 0)
      group.set(model, item)
    }
  }
  check(fields.size === 2)
  const result = []
  for (const r of statement.rows) {
    const items = [...months.get(r.month).values()].filter(i => i.byok_usage || i.byok_request_count)
    const sum = key => items.reduce((s,i) => s + i[key], 0)
    check(sum('byok_usage') === r.byok_usage && sum('byok_request_count') === r.byok_request_count,
      r.month + ' BYOK 模型与月度合计不符，请检查遗漏模型和统计区间')
    result.push(...items)
  }
  return result
}

export function groupByok(items, field) {
  const groups = new Map()
  for (const item of items) {
    const name = item[field]
    const g = groups.get(name) || { name, amount: 0, requests: 0 }
    g.amount += item.byok_usage
    g.requests += item.byok_request_count
    groups.set(name, g)
  }
  return [...groups.values()].sort((a,b) => b.amount - a.amount)
}

export function loadOpenRouterSnapshot(owner) {
  const raw = owner && localStorage.getItem('xinshi.openrouter.statement.v1.' + owner)
  if (!raw) return null
  const files = JSON.parse(raw)
  const data = readStatement(files.slice(0,8))
  if (files.length > 8) data.models = readByokModels(data, files.slice(8))
  return data
}

// 仅在合并账单与快照逐月吻合时替换展示，原始行仍供编辑和同步使用。
export function expandByok(usage, endpoints, models) {
  if (!models?.length) return usage
  const ids = new Set(endpoints.filter(e => e.name === 'OpenRouter BYOK（Vertex / Azure）' && e.provider === 'OpenRouter').map(e => e.id))
  return usage.flatMap(row => {
    if (!ids.has(row.endpoint_id) || !['Gemini / GPT (BYOK)', 'BYOK 合计'].includes(row.model) || row.currency !== 'USD' ||
        row.input_tokens != null || row.output_tokens != null) return [row]
    const items = models.filter(i => i.month === row.month)
    const amount = items.reduce((s,i) => s + i.byok_usage, 0)
    if (!items.length || row.cost == null || Math.round(amount / 100) !== Math.round(row.cost * 10000) ||
        items.reduce((s,i) => s + i.byok_request_count, 0) !== row.requests) return [row]
    // 企业账单保留四位小数，最多 0.00005 美元的尾差归到最大项，避免抹掉小额模型。
    const largest = items.reduce((a,b) => a.byok_usage >= b.byok_usage ? a : b)
    const difference = Math.round(row.cost * 1e6) - amount
    return items.map(i => {
      return { ...row, byokProvider: i.provider, project: i.provider + ' (BYOK)', model: i.model,
        cost: (i.byok_usage + (i === largest ? difference : 0)) / 1e6, requests: i.byok_request_count }
    })
  })
}
