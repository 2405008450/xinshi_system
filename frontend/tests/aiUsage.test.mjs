import test from 'node:test'
import assert from 'node:assert/strict'
import { parseUsage, summarize, breakdown, headers } from '../src/views/technology/aiUsage.js'

const line = '2026-12\tOpenAI\tAPI\t接口一\t中转站 A\t项目一'

test('同一接口按项目拆分，已有总量不会重复加算', () => {
  const rows = parseUsage([headers.join('\t'), line + '\t5\t8\t13', line.replace('项目一', '项目二') + '\t3\t0'].join('\r\n'))
  assert.deepEqual(summarize(rows), { input: 8, output: 8, total: 16, missing: 0 })
  assert.equal(breakdown(rows, 'resource').length, 1)
  assert.deepEqual(breakdown(rows, 'project').map(item => item.total), [13, 3])
  assert.equal(breakdown(rows, 'channel')[0].total, 16)
})

test('未知、零和只有总量的记录分别处理', () => {
  const rows = parseUsage([line, line.replace('12', '11') + '\t0\t0', line.replace('12', '10') + '\t\t\t42'].join('\n'))
  assert.equal(summarize([]).total, null)
  assert.equal(summarize([rows[0]]).total, null)
  assert.equal(summarize([rows[1]]).total, 0)
  assert.deepEqual(summarize(rows), { input: null, output: null, total: 42, missing: 1 })
})

test('拦截重复、无效月份、不完整或冲突的计数', () => {
  for (const value of [line + '\n' + line, line.replace('12', '13'), line + '\t-1\t3',
    line + '\t1', line + '\t1\t2\t4', line + '\t1.5\t2', line + '\t9007199254740991\t2']) {
    assert.throws(() => parseUsage(value), /第 \d+ 行/)
  }
})

import { compact, shiftMonth, sampleText, isOfficial } from '../src/views/technology/aiUsage.js'

test('紧凑格式、跨年月份与渠道识别', () => {
  assert.equal(compact(null), '—')
  assert.equal(compact(950), '950')
  assert.equal(compact(1_250_000), '1.25M')
  assert.equal(compact(420_000_000), '420M')
  assert.equal(shiftMonth('2026-01', -1), '2025-12')
  assert.equal(shiftMonth('2026-12', 1), '2027-01')
  assert.ok(isOfficial('官方') && !isOfficial('中转站 A'))
})

test('示例数据可以被解析且覆盖六个月', () => {
  const rows = parseUsage(sampleText('2026-12'))
  assert.equal(new Set(rows.map(r => r.month)).size, 6)
  assert.ok(rows.every(r => r.total > 0))
})

import { money, moneyList, sumByCurrency } from '../src/views/technology/aiUsage.js'

test('月费按币种分别汇总，未填写的不计入', () => {
  const list = sumByCurrency([{ amount: 20, currency: 'USD' }, { amount: 0.1, currency: 'USD' }, { amount: 0.2, currency: 'USD' }, { amount: 99, currency: 'CNY' }, { amount: null, currency: 'EUR' }])
  assert.deepEqual(list[0], { currency: 'CNY', amount: 99 })
  assert.equal(list.find(i => i.currency === 'USD').amount, 20.3)
  assert.equal(list.length, 2)
  assert.equal(money(1234.5, 'USD'), '$1,234.50')
  assert.equal(moneyList([]), '—')
})

import { monthlyPlans, signedAmount } from '../src/views/technology/aiUsage.js'

test('月度套餐：有账单取账单套餐，无账单按变更推算，退款冲减', () => {
  const changes = [
    { id: 1, effective_date: '2026-08-01', from_plan: '', to_plan: 'Cursor Pro' },
    { id: 2, effective_date: '2026-10-12', from_plan: 'Cursor Pro', to_plan: 'Cursor Pro Plus' }
  ]
  const bills = [
    { month: '2026-10', plan_name: 'Cursor Pro', kind: '订阅', amount: 20, currency: 'USD', status: '已付' },
    { month: '2026-10', plan_name: 'Cursor Pro Plus', kind: '升级补差', amount: 40, currency: 'USD', status: '未结' },
    { month: '2026-10', plan_name: 'Cursor Pro', kind: '退款', amount: 5, currency: 'USD', status: '已付' }
  ]
  const rows = monthlyPlans(bills, changes, '2026-12')
  assert.deepEqual(rows.map(r => r.month), ['2026-12', '2026-11', '2026-10', '2026-09', '2026-08'])
  assert.deepEqual(rows[0].plans, ['Cursor Pro Plus']); assert.ok(rows[0].inferred)
  assert.deepEqual(rows[2].plans, ['Cursor Pro', 'Cursor Pro Plus'])
  assert.equal(rows[2].totals[0].amount, 55); assert.equal(rows[2].unpaid, 1); assert.equal(rows[2].changes.length, 1)
  assert.deepEqual(rows[3].plans, ['Cursor Pro'])
  assert.equal(signedAmount({ kind: '退款', amount: 3 }), -3)
})

import { parseBillText, scheduleBills, deriveTimeline, addMonths } from '../src/views/technology/aiUsage.js'

const cursorPage = `Cursor Pro
已付
XPOKBCOR-0015
$20.00 USD
无可用到期日
3 token-based usage calls to non-max-claude-fable-5-thinking-high
已付
XPOKBCOR-0011
$1.62 USD
无可用到期日
Cursor Pro\t已付\tXPOKBCOR-0010\t$20.00 USD
Cursor Pro Plus
已付
XPOKBCOR-0005
$60.00 USD
Cursor Pro
已付
XPOKBCOR-0002
$20.00 USD
Trial period for Cursor Pro
已付
$0.00 USD`

test('解析账单页面复制的文本并按月推算日期', () => {
  const parsed = parseBillText(cursorPage)
  assert.equal(parsed.length, 6)
  assert.deepEqual(parsed.map(r => r.kind), ['订阅', '按量计费', '订阅', '订阅', '订阅', '试用'])
  assert.equal(parsed[1].amount, 1.62)
  assert.equal(parsed[2].invoice_no, 'XPOKBCOR-0010')
  assert.equal(parsed[5].plan_name, 'Cursor Pro')
  const oldestFirst = parsed.reverse()
  const scheduled = scheduleBills(oldestFirst, 1, '2025-12-31')
  assert.deepEqual(scheduled.map(r => r.bill_date), ['2025-12-31', '2025-12-31', '2026-01-31', '2026-02-28', '2026-02-28', '2026-03-31'])
  // 断订后从某一行重新推算
  const resumed = scheduleBills(scheduled, 3, '2026-07-05')
  assert.deepEqual(resumed.map(r => r.month), ['2025-12', '2025-12', '2026-01', '2026-07', '2026-07', '2026-08'])
  assert.equal(addMonths('2024-01-31', 1), '2024-02-29')
})

test('按账单推导套餐历史：升级、断订、恢复', () => {
  const b = (month, plan, amount, kind = '订阅') => ({ month, bill_date: month + '-15', plan_name: plan, amount, currency: 'USD', kind })
  const events = deriveTimeline([
    b('2025-12', 'Pro', 20), b('2026-01', 'Pro', 20), b('2026-02', 'Pro Plus', 60), b('2026-02', 'x', 1.6, '按量计费'),
    b('2026-03', 'Pro Plus', 60), b('2026-07', 'Pro', 20), b('2026-08', 'Pro', 20)
  ], { today: '2026-12' })
  assert.deepEqual(events.map(e => [e.event, e.effective_date, e.to_plan]), [
    ['开始订阅', '2025-12-15', 'Pro'], ['调整', '2026-02-15', 'Pro Plus'],
    ['暂停', '2026-04-01', 'Pro Plus'], ['恢复', '2026-07-15', 'Pro'], ['暂停', '2026-09-01', 'Pro']
  ])
  const plans = monthlyPlans([], events.map((e, i) => ({ ...e, id: i })), '2026-06')
  assert.ok(plans.find(r => r.month === '2026-05').paused)
  assert.deepEqual(plans.find(r => r.month === '2026-03').plans, ['Pro Plus'])
})
