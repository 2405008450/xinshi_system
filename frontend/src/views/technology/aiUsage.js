export const headers = ['月份', '服务商', '类型', '套餐或接口名称', '渠道', '项目', '输入 Token', '输出 Token', '总 Token']
export const providers = ['OpenAI', 'Claude', 'Google', 'Grok Build', 'Kiro']

// 每行对应一个月内一个资源分配给一个项目的用量。留空表示未知。
export function parseUsage(text) {
  const seen = new Set()
  const rows = []
  let cumulative = 0
  text.split(/\r?\n/).forEach((line, index) => {
    if (!line.trim()) return
    const cells = line.split('\t').map(value => value.trim())
    if (!rows.length && cells.join('\t') === headers.join('\t')) return
    function fail(message) { throw new Error(`第 ${index + 1} 行，${message}`) }
    if (cells.length > headers.length) fail('列数过多，请按模板粘贴')
    const [month, provider, type, name, channel, project = ''] = cells
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) fail('月份请使用 YYYY-MM')
    if (!provider || !name || !channel) fail('请填写服务商、套餐或接口名称和渠道')
    if (!['订阅', 'API'].includes(type)) fail('类型请填写订阅或 API')
    const resource = JSON.stringify([provider, type, name, channel])
    const key = JSON.stringify([month, resource, project])
    if (seen.has(key)) fail('同月同一资源和项目重复，请先合并')
    seen.add(key)
    function count(i) {
      if (!cells[i]) return null
      const value = Number(cells[i])
      if (!/^\d+$/.test(cells[i]) || !Number.isSafeInteger(value)) fail(headers[i] + ' 请填非负整数')
      return value
    }
    const input = count(6), output = count(7)
    let total = count(8)
    if ((input == null) !== (output == null)) fail('请同时填写输入和输出，或只填总量')
    if (input != null) {
      if (total != null && total !== input + output) fail('总量与输入、输出之和不符')
      total = input + output
    }
    cumulative += total ?? 0
    if (!Number.isSafeInteger(cumulative)) fail('Token 数超出安全整数范围')
    rows.push({ month, provider, type, name, channel, project, resource, input, output, total })
  })
  if (!rows.length) throw new Error('请粘贴至少一行数据')
  return rows
}

export function summarize(rows) {
  const known = rows.filter(row => row.total != null)
  const sum = key => known.length && known.every(row => row[key] != null)
    ? known.reduce((n, row) => n + row[key], 0) : null
  return { input: sum('input'), output: sum('output'), total: sum('total'), missing: rows.length - known.length }
}

export function breakdown(rows, field) {
  const groups = new Map()
  for (const row of rows) {
    const key = row[field]
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key).push(row)
  }
  return Array.from(groups, ([key, items]) => ({
    key, ...summarize(items), source: items[0], count: items.length,
    projectList: [...new Set(items.map(row => row.project || '未分配'))],
    resourceCount: new Set(items.map(row => row.resource)).size,
    projects: [...new Set(items.map(row => row.project || '未分配'))].join('、')
  })).sort((a, b) => (b.total ?? -1) - (a.total ?? -1))
}

const brand = { OpenAI: '#10A37F', Claude: '#D97757', Google: '#4285F4', 'Grok Build': '#52525B', Kiro: '#8B5CF6' }
const fallback = ['#0EA5E9', '#F59E0B', '#EC4899', '#14B8A6', '#6366F1', '#84CC16']
export function providerColor(name = '') {
  if (brand[name]) return brand[name]
  let h = 0
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return fallback[h % fallback.length]
}

export const isOfficial = channel => /官方|official/i.test(channel || '')

export function compact(value) {
  if (value == null) return '—'
  const units = [[1e12, 'T'], [1e9, 'B'], [1e6, 'M'], [1e3, 'K']]
  for (const [base, unit] of units) {
    if (value >= base) {
      const n = value / base
      const text = n >= 100 ? n.toFixed(0) : n >= 10 ? n.toFixed(1) : n.toFixed(2)
      return (text.includes('.') ? text.replace(/\.?0+$/, '') : text) + unit
    }
  }
  return String(value)
}

export function shiftMonth(month, offset) {
  const [y, m] = month.split('-').map(Number)
  const n = y * 12 + m - 1 + offset
  return Math.floor(n / 12) + '-' + String(n % 12 + 1).padStart(2, '0')
}

// 仅用于展示界面效果的示例数据，页面会明确标注“示例”。
export function sampleText(endMonth) {
  const plans = [
    ['OpenAI', '订阅', 'ChatGPT Team', '官方', ['内部办公'], 38e6, 0],
    ['OpenAI', 'API', 'GPT API', '官方', ['翻译引擎', '客服助手'], 420e6, 0.28],
    ['Claude', '订阅', 'Claude Max', '官方', ['研发编码'], 160e6, 0.2],
    ['Claude', 'API', 'Claude Sonnet API', '中转站 A', ['翻译引擎', '文档审校'], 310e6, 0.24],
    ['Google', 'API', 'Gemini API', '官方', ['标注预处理'], 260e6, 0.15],
    ['Google', '订阅', 'Gemini Business', '官方', ['内部办公'], 22e6, 0],
    ['Grok Build', '订阅', 'Grok Build', '官方', ['研发编码'], 54e6, 0.22],
    ['Kiro', '订阅', 'Kiro Pro', '官方', ['研发编码'], 70e6, 0.25]
  ]
  const lines = []
  for (let i = 5; i >= 0; i--) {
    const month = shiftMonth(endMonth, -i)
    plans.forEach(([provider, type, name, channel, projects, base, outRatio], p) => {
      projects.forEach((project, j) => {
        const wave = 1 + 0.13 * (5 - i) + 0.09 * Math.sin(i * 1.7 + p + j)
        const total = Math.round(base * wave * (j ? 0.38 : 0.62 + (projects.length === 1 ? 0.38 : 0)))
        const cells = [month, provider, type, name, channel, project]
        if (outRatio) {
          const output = Math.round(total * outRatio)
          cells.push(total - output, output, total)
        } else cells.push('', '', total)
        lines.push(cells.join('\t'))
      })
    })
  }
  return [headers.join('\t'), ...lines].join('\n')
}

const SYMBOL = { USD: '$', CNY: '¥', HKD: 'HK$', EUR: '€', JPY: 'JP¥' }

export function money(amount, currency = 'USD') {
  if (amount == null) return '—'
  const digits = currency === 'JPY' ? 0 : 2
  return (SYMBOL[currency] || currency + ' ') + Number(amount).toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

// 不同币种不能直接相加，按币种分别汇总。
export function sumByCurrency(items, amountOf = item => item.amount, currencyOf = item => item.currency) {
  const totals = {}
  for (const item of items) {
    const amount = amountOf(item)
    if (amount == null) continue
    const currency = currencyOf(item)
    totals[currency] = Math.round(((totals[currency] || 0) + Number(amount)) * 100) / 100
  }
  return Object.entries(totals).sort((a, b) => b[1] - a[1]).map(([currency, amount]) => ({ currency, amount }))
}

export const moneyList = list => list.length ? list.map(item => money(item.amount, item.currency)).join(' + ') : '—'

// 退款按负数计入合计。
export const signedAmount = bill => bill.kind === '退款' ? -bill.amount : bill.amount

const PLAN_KINDS = ['订阅', '试用', '升级补差']

// 推算每个月用的套餐：优先取当月账单里的套餐名；没有账单时按套餐变更记录推算，处于「暂停」期间的月份标记为停订。
export function monthlyPlans(bills, changes, endMonth, limit = 36) {
  const months = [...bills.map(b => b.month), ...changes.map(c => c.effective_date.slice(0, 7))]
  if (!months.length) return []
  const start = months.reduce((a, b) => a < b ? a : b)
  const ordered = [...changes].sort((a, b) => a.effective_date.localeCompare(b.effective_date))
  const rows = []
  for (let m = endMonth, i = 0; m >= start && i < limit; m = shiftMonth(m, -1), i++) {
    const list = bills.filter(b => b.month === m)
    const billed = [...new Set(list.filter(b => PLAN_KINDS.includes(b.kind) && b.plan_name).map(b => b.plan_name))]
    const changed = ordered.filter(c => c.effective_date.slice(0, 7) === m)
    const effective = ordered.filter(c => c.effective_date <= m + '-31').pop()
    const paused = !billed.length && effective?.event === '暂停'
    rows.push({
      month: m,
      plans: billed.length ? billed : effective && !paused ? [effective.to_plan] : [],
      inferred: !billed.length && !!effective && !paused,
      paused,
      changes: changed,
      totals: sumByCurrency(list, signedAmount),
      unpaid: list.filter(b => b.status === '未结').length,
      count: list.length
    })
  }
  return rows
}

// 在日期上加减整月，月末日期自动落到目标月最后一天（如 12-31 + 2 个月 = 02-28）。
export function addMonths(isoDate, n) {
  const [y, m, d] = isoDate.split('-').map(Number)
  const total = y * 12 + (m - 1) + n
  const year = Math.floor(total / 12), month = total % 12 + 1
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate()
  return `${year}-${String(month).padStart(2, '0')}-${String(Math.min(d, last)).padStart(2, '0')}`
}

const AMOUNT = /^(-)?\s*(US\$|HK\$|\$|¥|￥|€|£)?\s*([\d,]+(?:\.\d+)?)\s*(USD|CNY|RMB|HKD|EUR|JPY)?$/i
const INVOICE = /^[A-Z0-9][A-Z0-9_]*-[A-Z0-9-]*\d{2,}$/i
const STATUS = { '已付': '已付', 'paid': '已付', '未结': '未结', 'open': '未结', 'unpaid': '未结', 'due': '未结', '待付': '未结' }
const NOISE = /^(无可用到期日|no due date|…|\.\.\.|›|>|查看|下载|download|view|发票|invoice|receipt)$/i
const SYMBOL_CURRENCY = { 'US$': 'USD', $: 'USD', 'HK$': 'HKD', '¥': 'CNY', '￥': 'CNY', '€': 'EUR', '£': 'GBP' }

export function guessKind(title) {
  if (/trial|试用/i.test(title)) return '试用'
  if (/refund|退款|credit note/i.test(title)) return '退款'
  if (/usage|token|calls?\b|按量|overage|metered/i.test(title)) return '按量计费'
  if (/prorat|upgrade|补差|升级/i.test(title)) return '升级补差'
  return '订阅'
}

// 解析从服务商账单页面复制的文本（如 Cursor、OpenAI 的历史账单），按原顺序返回。
export function parseBillText(text) {
  const tokens = text.split(/\r?\n|\t/).map(s => s.replace(/\s+/g, ' ').trim()).filter(Boolean)
  const rows = []
  let cur = null
  const flush = () => { if (cur && cur.amount != null) rows.push(cur); cur = null }
  for (const token of tokens) {
    if (NOISE.test(token)) continue
    const amount = token.match(AMOUNT)
    if (amount && cur && cur.amount == null && /[\d]/.test(token) && (amount[2] || amount[4] || /\./.test(token))) {
      cur.amount = Number(amount[3].replace(/,/g, ''))
      cur.currency = (amount[4] || SYMBOL_CURRENCY[amount[2]] || 'USD').toUpperCase().replace('RMB', 'CNY')
      continue
    }
    if (/^(USD|CNY|HKD|EUR|JPY)$/i.test(token) && cur) { cur.currency = token.toUpperCase(); continue }
    const status = STATUS[token.toLowerCase()]
    if (status && cur) { cur.status = status; continue }
    if (INVOICE.test(token) && cur && !cur.invoice_no) { cur.invoice_no = token; continue }
    flush()
    cur = { title: token, status: '已付', invoice_no: '', amount: null, currency: 'USD' }
  }
  flush()
  return rows.map(r => {
    const kind = guessKind(r.title)
    const plan = kind === '试用' ? r.title.replace(/^(free\s+)?trial( period)?( for)?\s*/i, '') || r.title : r.title
    return { ...r, kind, plan_name: plan.slice(0, 100), note: '' }
  })
}

// 账单按时间排序（最早在前）后，从第 index 行起按月递推扣费日期：
// 「订阅」逐月 +1，其他类型（按量、补差、退款）跟随前一笔订阅所在的日期；index 之前的非订阅行取基准日期。
export function scheduleBills(rows, index, isoDate) {
  const out = rows.map(r => ({ ...r }))
  let anchor = isoDate
  let step = -1
  for (let i = index; i < out.length; i++) {
    // 始终从基准日期累加，避免 31 日经过 2 月后被截成 28 日。
    if (out[i].kind === '订阅') anchor = addMonths(isoDate, Math.max(0, ++step))
    out[i].bill_date = anchor
    out[i].month = anchor.slice(0, 7)
  }
  for (let i = index - 1; i >= 0 && !out[i].bill_date; i--) {
    out[i].bill_date = isoDate
    out[i].month = isoDate.slice(0, 7)
  }
  return out
}

// 根据账单推导套餐历史：开始订阅、套餐调整、断订（暂停）与恢复。gapMonths 为允许的最大账单间隔。
export function deriveTimeline(bills, { cycle = '月付', today } = {}) {
  const gap = cycle === '年付' ? 12 : 1
  const byMonth = new Map()
  const sorted = [...bills].filter(b => PLAN_KINDS.includes(b.kind) && b.plan_name)
    .sort((a, b) => (a.bill_date || a.month + '-01').localeCompare(b.bill_date || b.month + '-01'))
  for (const b of sorted) {
    const entry = byMonth.get(b.month) || { month: b.month, date: b.bill_date || b.month + '-01', plan: b.plan_name, fee: null, currency: b.currency }
    entry.plan = b.plan_name
    if (b.kind === '订阅') { entry.fee = b.amount; entry.currency = b.currency }
    byMonth.set(b.month, entry)
  }
  const months = [...byMonth.values()]
  const events = []
  let prev = null
  for (const m of months) {
    if (!prev) {
      events.push({ event: '开始订阅', effective_date: m.date, from_plan: '', to_plan: m.plan, from_fee: null, to_fee: m.fee, currency: m.currency, from_cycle: '', to_cycle: cycle, note: '按账单推算' })
    } else {
      const missing = monthsBetween(prev.month, m.month) - 1
      if (missing >= gap) {
        events.push({ event: '暂停', effective_date: addMonths(prev.month + '-01', gap), from_plan: prev.plan, to_plan: prev.plan, from_fee: prev.fee, to_fee: prev.fee, currency: prev.currency, from_cycle: cycle, to_cycle: cycle, note: `按账单推算，断订 ${missing} 个月` })
        events.push({ event: '恢复', effective_date: m.date, from_plan: prev.plan, to_plan: m.plan, from_fee: prev.fee, to_fee: m.fee, currency: m.currency, from_cycle: cycle, to_cycle: cycle, note: '按账单推算' })
      } else if (m.plan !== prev.plan) {
        events.push({ event: '调整', effective_date: m.date, from_plan: prev.plan, to_plan: m.plan, from_fee: prev.fee, to_fee: m.fee ?? prev.fee, currency: m.currency, from_cycle: cycle, to_cycle: cycle, note: '按账单推算' })
      }
    }
    prev = { ...m, fee: m.fee ?? prev?.fee ?? null }
  }
  if (prev && today && monthsBetween(prev.month, today) - 1 >= gap) {
    events.push({ event: '暂停', effective_date: addMonths(prev.month + '-01', gap), from_plan: prev.plan, to_plan: prev.plan, from_fee: prev.fee, to_fee: prev.fee, currency: prev.currency, from_cycle: cycle, to_cycle: cycle, note: '按账单推算，之后未再扣费' })
  }
  return events
}

function monthsBetween(a, b) {
  const [y1, m1] = a.split('-').map(Number), [y2, m2] = b.split('-').map(Number)
  return (y2 * 12 + m2) - (y1 * 12 + m1)
}
