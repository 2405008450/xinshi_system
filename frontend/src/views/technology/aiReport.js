// 费用汇总报告：合并订阅账单（含退款冲减）与 API 月度用量费用，按币种分别统计。纯函数，便于 node 测试。
import { shiftMonth } from './aiUsage.js'

const monthsBetween = (a, b) => {
  const [y1, m1] = a.split('-').map(Number), [y2, m2] = b.split('-').map(Number)
  return (y2 * 12 + m2) - (y1 * 12 + m1)
}
const round = v => Math.round(v * 100) / 100

// 把两类来源转成统一的费用条目。
export function costEntries({ bills = [], usage = [], accounts = [], endpoints = [] }) {
  const acc = new Map(accounts.map(a => [a.id, a]))
  const eps = new Map(endpoints.map(e => [e.id, e]))
  const out = []
  for (const b of bills) {
    const a = acc.get(b.account_id) || {}
    out.push({
      month: b.month, source: '订阅', kind: b.kind, currency: b.currency,
      amount: b.kind === '退款' ? -b.amount : b.amount,
      key: 'sub:' + b.account_id, name: a.plan_name || b.plan_name || '已删除账号', account: a.account || '',
      provider: a.provider || '未知', payer: a.payer_name || '未登记', project: ''
    })
  }
  for (const u of usage) {
    if (u.cost == null) continue
    const e = eps.get(u.endpoint_id) || {}
    out.push({
      month: u.month, source: 'API', kind: 'API', currency: u.currency, amount: u.cost,
      key: 'api:' + u.endpoint_id + (u.byokProvider ? ':' + u.byokProvider : ''), name: u.byokProvider ? u.project : e.name || '已删除接口', account: e.account || '',
      provider: u.byokProvider || e.provider || '未知', payer: e.payer_name || '未登记', project: u.project || '未分配'
    })
  }
  return out
}

function group(entries, keyOf, extra = () => ({})) {
  const map = new Map()
  for (const e of entries) {
    const k = keyOf(e)
    if (!map.has(k)) map.set(k, { key: k, total: 0, months: new Set(), first: e.month, last: e.month, ...extra(e) })
    const g = map.get(k)
    g.total += e.amount
    g.months.add(e.month)
    if (e.month < g.first) g.first = e.month
    if (e.month > g.last) g.last = e.month
  }
  return [...map.values()].map(g => ({ ...g, total: round(g.total), monthCount: g.months.size, months: undefined }))
    .sort((a, b) => b.total - a.total)
}

// range: 'all' 全部 | 'year' 今年 | '12m' 近 12 个月（含本月）
// convertAll: true 时把所有币种按 rates 折算为 currency 后合并统计；false 时只筛选 currency 原币种
import { DEFAULT_FX_RATES, convertAmount } from './aiUsage.js'

export function buildCostReport(sources, { currency = 'USD', now, range = 'all', convertAll = false, rates = DEFAULT_FX_RATES } = {}) {
  const all = costEntries(sources).filter(e => e.month <= now)
  const currencies = [...new Set(all.map(e => e.currency))].sort()
  const entriesAll = convertAll
    ? all.map(e => ({ ...e, amount: convertAmount(e.amount, e.currency, currency, rates), origCurrency: e.currency, currency }))
    : all.filter(e => e.currency === currency)
  const start = range === 'year' ? now.slice(0, 4) + '-01' : range === '12m' ? shiftMonth(now, -11) : null
  const entries = start ? entriesAll.filter(e => e.month >= start) : entriesAll
  const sum = list => round(list.reduce((n, e) => n + e.amount, 0))

  // 月度表：从范围内第一笔支出到本月，中间没有支出的月份也列出（便于看出断订）。
  const first = entries.reduce((m, e) => !m || e.month < m ? e.month : m, '')
  const months = []
  let cumulative = 0
  if (first) {
    for (let m = first; m <= now; m = shiftMonth(m, 1)) {
      const list = entries.filter(e => e.month === m)
      const sub = sum(list.filter(e => e.source === '订阅' && e.kind !== '退款'))
      const refund = sum(list.filter(e => e.kind === '退款'))
      const api = sum(list.filter(e => e.source === 'API'))
      const total = round(sub + refund + api)
      cumulative = round(cumulative + total)
      months.push({ month: m, sub, refund, api, total, cumulative })
    }
  }
  const total = sum(entries)
  const span = first ? monthsBetween(first, now) + 1 : 0
  const paidMonths = months.filter(m => m.total > 0).length
  // 近 3 个完整月：不含本月（本月可能还没扣完）。
  const lastFull = months.filter(m => m.month < now).slice(-3)
  const last3Avg = lastFull.length ? round(lastFull.reduce((n, m) => n + m.total, 0) / lastFull.length) : null
  const current = months.find(m => m.month === now)?.total ?? 0
  const peak = months.reduce((p, m) => !p || m.total > p.total ? m : p, null)

  const byProvider = group(entries, e => e.provider)
  const byItem = group(entries, e => e.key, e => ({ name: e.name, provider: e.provider, source: e.source, account: e.account }))
    .map(g => ({ ...g, avg: round(g.total / (monthsBetween(g.first, g.last) + 1)) }))
  const byPayer = group(entries, e => e.payer)
  const byProject = group(entries.filter(e => e.source === 'API'), e => e.project)
  const bySource = { sub: sum(entries.filter(e => e.source === '订阅' && e.kind !== '退款')), refund: sum(entries.filter(e => e.kind === '退款')), api: sum(entries.filter(e => e.source === 'API')) }

  return {
    currency, currencies, range, convertAll, first, span, paidMonths, total, current, peak, months, bySource,
    avgMonthly: span ? round(total / span) : null,
    avgPaidMonth: paidMonths ? round(total / paidMonths) : null,
    last3Avg, annualized: last3Avg == null ? null : round(last3Avg * 12),
    ytd: sum(entriesAll.filter(e => e.month >= now.slice(0, 4) + '-01')),
    lifetime: sum(entriesAll),
    byProvider, byItem, byPayer, byProject,
    otherCurrencies: convertAll ? [] : currencies.filter(c => c !== currency).map(c => ({ currency: c, amount: sum(all.filter(e => e.currency === c && (!start || e.month >= start))) }))
  }
}

export function reportCsv(report) {
  const head = ['月份', '订阅', '退款', 'API', '当月合计', '累计']
  const lines = report.months.map(m => [m.month, m.sub, m.refund, m.api, m.total, m.cumulative].join(','))
  return '\uFEFF' + [`币种,${report.currency}`, head.join(','), ...lines, `合计,${report.bySource.sub},${report.bySource.refund},${report.bySource.api},${report.total},`].join('\n')
}
