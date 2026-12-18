import test from 'node:test'
import assert from 'node:assert/strict'
import { buildCostReport, reportCsv } from '../src/views/technology/aiReport.js'

const accounts = [{ id: 'a1', provider: 'OpenAI', plan_name: 'ChatGPT Pro', account: 'x@y', payer_name: '运坚' }, { id: 'a2', provider: 'Google', plan_name: 'One', payer_name: '' }]
const endpoints = [{ id: 'e1', provider: 'OpenRouter', name: 'OR 主 Key', payer_name: '运坚' }]
const bills = [
  { account_id: 'a1', month: '2026-05', kind: '订阅', amount: 20, currency: 'USD' },
  { account_id: 'a1', month: '2026-08', kind: '订阅', amount: 100, currency: 'USD' },
  { account_id: 'a1', month: '2026-08', kind: '退款', amount: 30, currency: 'USD' },
  { account_id: 'a2', month: '2026-11', kind: '订阅', amount: 99, currency: 'CNY' },
  { account_id: 'a1', month: '2027-01', kind: '订阅', amount: 999, currency: 'USD' }
]
const usage = [
  { endpoint_id: 'e1', month: '2026-08', project: '翻译', cost: 10, currency: 'USD' },
  { endpoint_id: 'e1', month: '2026-09', project: '', cost: null, currency: 'USD' },
  { endpoint_id: 'e1', month: '2026-10', project: '标注', cost: 5, currency: 'USD' }
]

test('费用汇总：累计、月均、近三月、退款冲减、按币种分开、未来月份不计', () => {
  const r = buildCostReport({ bills, usage, accounts, endpoints }, { currency: 'USD', now: '2026-10' })
  assert.equal(r.total, 105)
  assert.equal(r.first, '2026-05')
  assert.equal(r.span, 6)
  assert.equal(r.avgMonthly, 17.5)
  assert.equal(r.paidMonths, 3)
  assert.deepEqual(r.months.map(m => m.total), [20, 0, 0, 80, 0, 5])
  assert.equal(r.months.at(-1).cumulative, 105)
  assert.equal(r.last3Avg, 26.67) // 7、8、9 月
  assert.deepEqual(r.bySource, { sub: 120, refund: -30, api: 15 })
  assert.equal(r.byItem[0].name, 'ChatGPT Pro')
  assert.equal(r.byItem[0].avg, 22.5) // 90 / 4 个月（5~8 月）
  assert.deepEqual(r.byProject.map(p => [p.key, p.total]), [['翻译', 10], ['标注', 5]])
  assert.deepEqual(r.currencies, ['USD'])
  const cny = buildCostReport({ bills, usage, accounts, endpoints }, { currency: 'CNY', now: '2026-12' })
  assert.equal(cny.total, 99)
  assert.equal(cny.byPayer[0].key, '未登记')
  const year = buildCostReport({ bills, usage, accounts, endpoints }, { currency: 'USD', now: '2026-10', range: '12m' })
  assert.equal(year.total, 105)
  assert.match(reportCsv(r), /2026-08,100,-30,10,80,100/)
})

test('费用汇总开启统一币种折算：把 USD 与 CNY 按设定汇率合并为 CNY', () => {
  const rates = { CNY: 1, USD: 7.2 }
  const r = buildCostReport({ bills, usage, accounts, endpoints }, { currency: 'CNY', now: '2026-12', convertAll: true, rates })
  // USD 105 * 7.2 = 756，加 CNY 99 = 855
  assert.equal(r.total, 855)
  assert.equal(r.otherCurrencies.length, 0)
  assert.ok(r.convertAll)
})
