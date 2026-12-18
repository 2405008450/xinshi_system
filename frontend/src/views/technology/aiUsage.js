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
    cost: sumByCurrency(items.filter(row => row.cost != null), row => row.cost),
    requests: items.some(row => row.requests != null) ? items.reduce((n, row) => n + (row.requests || 0), 0) : null,
    projectList: [...new Set(items.map(row => row.project || '未分配'))],
    resourceCount: new Set(items.map(row => row.resource)).size,
    projects: [...new Set(items.map(row => row.project || '未分配'))].join('、')
  })).sort((a, b) => (b.total ?? -1) - (a.total ?? -1))
}

const brand = { OpenAI: '#10A37F', Claude: '#D97757', Google: '#4285F4', 'Grok Build': '#52525B', Kiro: '#8B5CF6', OpenRouter: '#6366F1', 'Google Vertex AI': '#1A73E8', 'Azure OpenAI': '#0078D4' }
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

// 保持 6 个月趋势窗口稳定：选中月份仍在当前窗口内时不移动窗口，超出窗口时再平移并限制不超过 maxMonth。
export function syncTrendWindow(selectedMonth, currentEnd, maxMonth) {
  const cap = maxMonth && selectedMonth > maxMonth ? selectedMonth : maxMonth
  const end = currentEnd || cap || selectedMonth
  const start = shiftMonth(end, -5)
  if (selectedMonth >= start && selectedMonth <= end) return end
  if (selectedMonth > end) return cap && selectedMonth > cap ? selectedMonth : selectedMonth
  // 选中了早于窗口起点的月份：将窗口左端对齐到 selectedMonth，但不超过 cap
  const candidate = shiftMonth(selectedMonth, 5)
  return cap && candidate > cap ? cap : candidate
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
    // 模型费用可能低于一美分，保留六位原币精度到最终显示。
    totals[currency] = Math.round(((totals[currency] || 0) + Number(amount)) * 1e6) / 1e6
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
// 带日期列的表格（如「账单日期 / 订阅套餐 / 扣款金额 / 订单号 / 变更性质」）优先按表格解析，并保留日期。
export function parseBillText(text) {
  const table = parseBillTable(text)
  if (table) return table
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

// 根据账单推导套餐历史：开始订阅、套餐调整、断订（暂停）与恢复。
// 逐笔比较：同月内的升降档也能保留；下一笔晚于上一笔的有效期（月付 1 个月 / 年付 12 个月）超过 3 天即视为断订。
export function deriveTimeline(bills, { cycle = '月付', today } = {}) {
  const span = cycle === '年付' ? 12 : 1
  const dateOf = b => b.bill_date || b.month + '-01'
  const sorted = [...bills].filter(b => PLAN_KINDS.includes(b.kind) && b.plan_name).sort((a, b) => dateOf(a).localeCompare(dateOf(b)))
  const events = []
  const base = { from_cycle: cycle, to_cycle: cycle }
  const why = b => b.note ? `按账单：${b.note}`.slice(0, 500) : '按账单推算'
  let prev = null
  for (const b of sorted) {
    const date = dateOf(b)
    const fee = b.kind === '订阅' ? b.amount : prev?.fee ?? null
    if (!prev) {
      events.push({ ...base, event: '开始订阅', effective_date: date, from_plan: '', to_plan: b.plan_name, from_fee: null, to_fee: fee, currency: b.currency, from_cycle: '', note: why(b) })
    } else {
      const paidThrough = addMonths(prev.date, span)
      if (date > addDays(paidThrough, 3)) {
        events.push({ ...base, event: '暂停', effective_date: paidThrough, from_plan: prev.plan, to_plan: prev.plan, from_fee: prev.fee, to_fee: prev.fee, currency: prev.currency, note: `按账单推算，${prev.date} 的账单到期后未续费` })
        events.push({ ...base, event: '恢复', effective_date: date, from_plan: prev.plan, to_plan: b.plan_name, from_fee: prev.fee, to_fee: fee, currency: b.currency, note: why(b) })
      } else if (b.plan_name !== prev.plan) {
        events.push({ ...base, event: '调整', effective_date: date, from_plan: prev.plan, to_plan: b.plan_name, from_fee: prev.fee, to_fee: fee, currency: b.currency, note: why(b) })
      }
    }
    prev = { date, plan: b.plan_name, fee, currency: b.currency }
  }
  if (prev && today) {
    const end = today.length === 7 ? today + '-31' : today
    const paidThrough = addMonths(prev.date, span)
    if (end > addDays(paidThrough, 3)) {
      events.push({ ...base, event: '暂停', effective_date: paidThrough, from_plan: prev.plan, to_plan: prev.plan, from_fee: prev.fee, to_fee: prev.fee, currency: prev.currency, note: '按账单推算，之后未再扣费' })
    }
  }
  return events
}

export function addDays(isoDate, n) {
  const d = new Date(isoDate + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

const DATE_CELL = /^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?$/
const CITATION = /^(\+\s*\d+|[A-Za-z][A-Za-z0-9 .&-]{0,24})$/
const normDate = s => { const m = s.trim().match(DATE_CELL); return m ? `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}` : null }

// 解析带表头的消费明细表：每行以日期开头、制表符分隔；单元格换行的内容并入备注，引用来源标记（如 Apple、+ 1）忽略。
export function parseBillTable(text) {
  const lines = text.split(/\r?\n/)
  const headerIndex = lines.findIndex(l => l.includes('\t') && /日期|date/i.test(l) && /金额|amount|扣款|费用/i.test(l))
  if (headerIndex < 0) return null
  const head = lines[headerIndex].split('\t').map(s => s.trim())
  const find = re => head.findIndex(h => re.test(h))
  const col = {
    date: find(/账单日期|扣款日期|支付日期|^日期$|date/i),
    plan: find(/套餐|套件|项目|商品|plan|product|description/i),
    amount: find(/金额|amount|扣款|费用|total/i),
    invoice: find(/订单号|发票|账单号|单号|invoice|order/i),
    status: find(/状态|status/i),
    note: find(/性质|备注|说明|变更|note|remark/i)
  }
  if (col.date < 0 || col.amount < 0) return null
  const rows = []
  let cur = null
  let closed = false
  for (const raw of lines.slice(headerIndex + 1)) {
    const line = raw.trim()
    const cells = raw.split('\t')
    const date = cells.length > 2 ? normDate(cells[col.date] || '') : null
    if (date) {
      const pick = i => i >= 0 ? (cells[i] || '').trim() : ''
      const amountText = pick(col.amount)
      const am = amountText.match(/(US\$|HK\$|\$|¥|￥|€)?\s*([\d,]+(?:\.\d+)?)\s*(USD|CNY|RMB|HKD|EUR|JPY)?/i)
      if (!am) continue
      const extra = amountText.replace(am[0], '').replace(/^[\s（(]+|[\s）)]+$/g, '')
      cur = {
        title: pick(col.plan), bill_date: date, month: date.slice(0, 7), status: STATUS[pick(col.status).toLowerCase()] || '已付',
        invoice_no: pick(col.invoice).slice(0, 100), amount: Number(am[2].replace(/,/g, '')),
        currency: (am[3] || SYMBOL_CURRENCY[am[1]] || 'USD').toUpperCase().replace('RMB', 'CNY'),
        notes: [extra, pick(col.note)].filter(Boolean)
      }
      rows.push(cur)
      closed = false
      continue
    }
    if (!cur || closed || !line) continue
    if (CITATION.test(line)) { closed = true; continue }
    cur.notes.push(line)
  }
  if (!rows.length) return null
  return rows.map(({ notes, ...r }) => {
    const kind = guessKind(r.title)
    const plan = r.title.replace(/\s*[（(](月度|年度|月付|年付|monthly|annual|yearly)[）)]\s*$/i, '')
    return { ...r, kind, plan_name: plan.slice(0, 100), note: notes.join('；').slice(0, 255) }
  })
}

// 按香港时间取当前月份。
export const currentMonth = () => new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 7)

// 判断账号在某个月是否处于订阅期间：开始日期所在月 ~ 结束日期所在月（未填结束日期表示仍在订阅）。
// 未填开始日期的只按当前月计；已停用但没有结束日期的，当前月及以后不计。
export function activeInMonth(account, month, now = currentMonth()) {
  if (month > now) return false
  const start = account.start_date?.slice(0, 7)
  const end = account.end_date?.slice(0, 7)
  if (end && month > end) return false
  if (start) {
    if (month < start) return false
    return account.status === '使用中' || !!end || month < now
  }
  return account.status === '使用中' && month === now
}

const dayDiff = (a, b) => Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / 86400e3)

// 升级折算退款：周期内升到更贵的套餐时，原套餐按未使用天数平均折算退回（Apple / OpenAI 的升级规则）。
// 只看「订阅」账单：下一笔套餐不同、金额更高、且发生在上一笔的有效期内。降级或续期不退款。
// existing 为已有账单，用于跳过已经登记过的折算退款（同一扣费日、备注里带原单号或同金额）。
export function prorationRefunds(bills, { cycle = '月付', existing = bills } = {}) {
  const span = cycle === '年付' ? 12 : 1
  const subs = bills.filter(b => b.kind === '订阅' && b.bill_date && b.amount > 0).sort((a, b) => a.bill_date.localeCompare(b.bill_date))
  const refunds = []
  for (let i = 1; i < subs.length; i++) {
    const prev = subs[i - 1], next = subs[i]
    if (next.plan_name === prev.plan_name || next.amount <= prev.amount) continue
    const end = addMonths(prev.bill_date, span)
    const total = dayDiff(prev.bill_date, end)
    const used = dayDiff(prev.bill_date, next.bill_date)
    if (used >= total || total <= 0) continue
    const amount = Math.round(prev.amount * (total - used) / total * 100) / 100
    if (amount <= 0) continue
    const ref = prev.invoice_no ? `原单 ${prev.invoice_no}` : `原扣费 ${prev.bill_date}`
    const duplicate = existing.some(b => b.kind === '退款' && b.bill_date === next.bill_date && ((prev.invoice_no && (b.note || '').includes(prev.invoice_no)) || Math.abs(b.amount - amount) < 0.01))
    refunds.push({
      bill_date: next.bill_date, month: next.bill_date.slice(0, 7), plan_name: prev.plan_name, kind: '退款', status: '已付',
      invoice_no: '', amount, currency: prev.currency,
      note: `升级至 ${next.plan_name} 折算退款：${prev.plan_name} 已用 ${used}/${total} 天，按${ref} ${prev.amount} ${prev.currency} 折算`.slice(0, 255),
      used, total, from: prev, to: next, duplicate
    })
  }
  return refunds
}

// 参考汇率：1 单位外币兑人民币（CNY）
export const DEFAULT_FX_RATES = { CNY: 1, USD: 7.25, HKD: 0.93, EUR: 7.85, JPY: 0.048 }
export const FX_CURRENCIES = ['USD', 'HKD', 'EUR', 'JPY']

export function convertAmount(amount, fromCurrency, toCurrency, rates = DEFAULT_FX_RATES) {
  if (amount == null) return null
  const n = Number(amount)
  if (!toCurrency || !fromCurrency || fromCurrency === toCurrency) return n
  const fromRate = Number(rates?.[fromCurrency] ?? DEFAULT_FX_RATES[fromCurrency])
  const toRate = Number(rates?.[toCurrency] ?? DEFAULT_FX_RATES[toCurrency])
  if (!fromRate || !toRate) return n
  return n * fromRate / toRate
}

export function sumConverted(items, targetCurrency, rates = DEFAULT_FX_RATES, amountOf = item => item.amount, currencyOf = item => item.currency) {
  if (!targetCurrency) return sumByCurrency(items, amountOf, currencyOf)
  let total = 0
  let has = false
  for (const item of items) {
    const raw = amountOf(item)
    if (raw == null) continue
    total += convertAmount(raw, currencyOf(item), targetCurrency, rates)
    has = true
  }
  return has ? [{ currency: targetCurrency, amount: Math.round(total * 100) / 100 }] : []
}

export function convertedMoneyList(list, targetCurrency, rates = DEFAULT_FX_RATES) {
  if (!list.length) return '—'
  if (!targetCurrency) return moneyList(list)
  return moneyList(sumConverted(list, targetCurrency, rates))
}

// ---------- 联动聚焦（点击即筛选，再点恢复） ----------
export const FOCUS_KEYS = ['provider', 'resource', 'project', 'channel']

// focus 中非空的维度按 AND 组合；except 指定的维度不参与（用于让被聚焦的列表自身保持完整）。
export function applyFocus(rows, focus, except = []) {
  const active = Object.entries(focus || {}).filter(([k, v]) => v && !except.includes(k))
  if (!active.length) return rows
  return rows.filter(r => active.every(([k, v]) => (r[k] || '') === v))
}

export function toggleFocus(focus, key, value) {
  return { ...focus, [key]: focus[key] === value ? '' : value }
}

export const hasFocus = focus => Object.values(focus || {}).some(Boolean)

// 按指标取值：token 取 total（无则 null）；cost 取费用并折算到目标币种（无目标币种时按原币）。
export function metricOf(row, metric, currency, rates = DEFAULT_FX_RATES) {
  if (metric === 'cost') {
    if (row.cost == null) return null
    return currency ? convertAmount(row.cost, row.currency, currency, rates) : row.cost
  }
  return row.total ?? null
}

export function sumMetric(rows, metric, currency, rates) {
  let total = 0, has = false
  for (const r of rows) {
    const v = metricOf(r, metric, currency, rates)
    if (v == null) continue
    total += v
    has = true
  }
  return has ? Math.round(total * 100) / 100 : null
}

// 某个聚焦范围在全部月份上的累计统计。
export function focusSummary(rows, { currency, rates } = {}) {
  const months = [...new Set(rows.map(r => r.month))].sort()
  const tokenRows = rows.filter(r => r.total != null)
  const tokens = tokenRows.length ? tokenRows.reduce((n, r) => n + r.total, 0) : null
  const costs = currency ? sumConverted(rows.filter(r => r.cost != null), currency, rates, r => r.cost) : sumByCurrency(rows.filter(r => r.cost != null), r => r.cost)
  const reqRows = rows.filter(r => r.requests != null)
  const first = months[0] || '', last = months.at(-1) || ''
  const span = first ? (Number(last.slice(0, 4)) * 12 + Number(last.slice(5))) - (Number(first.slice(0, 4)) * 12 + Number(first.slice(5))) + 1 : 0
  return {
    tokens, costs, first, last, span, monthCount: months.length,
    requests: reqRows.length ? reqRows.reduce((n, r) => n + r.requests, 0) : null,
    avgTokens: tokens != null && span ? Math.round(tokens / span) : null,
    avgCosts: costs.map(c => ({ currency: c.currency, amount: span ? Math.round(c.amount / span * 100) / 100 : 0 }))
  }
}
