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

import { compact, shiftMonth, sampleText, isOfficial, syncTrendWindow } from '../src/views/technology/aiUsage.js'

test('趋势窗口稳定性：窗口内切月不漂移，超界时再平移并受上限约束', () => {
  assert.equal(syncTrendWindow('2026-09', '2026-12', '2026-12'), '2026-12')
  assert.equal(syncTrendWindow('2026-07', '2026-12', '2026-12'), '2026-12')
  assert.equal(syncTrendWindow('2026-06', '2026-12', '2026-12'), '2026-11')
  assert.equal(syncTrendWindow('2025-12', '2026-12', '2026-12'), '2026-05')
  assert.equal(syncTrendWindow('2026-11', '2026-08', '2026-12'), '2026-11')
})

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
    ['暂停', '2026-04-15', 'Pro Plus'], ['恢复', '2026-07-15', 'Pro'], ['暂停', '2026-09-15', 'Pro']
  ])
  const plans = monthlyPlans([], events.map((e, i) => ({ ...e, id: i })), '2026-06')
  assert.ok(plans.find(r => r.month === '2026-05').paused)
  assert.deepEqual(plans.find(r => r.month === '2026-03').plans, ['Pro Plus'])
})

import { activeInMonth } from '../src/views/technology/aiUsage.js'

test('订阅期间：开始~结束月份计入预估，未来与停订后不计', () => {
  const a = { start_date: '2025-12-31', end_date: null, status: '使用中' }
  assert.ok(activeInMonth(a, '2025-12', '2026-12'))
  assert.ok(!activeInMonth(a, '2025-11', '2026-12'))
  assert.ok(!activeInMonth(a, '2027-01', '2026-12'))
  const ended = { start_date: '2025-12-31', end_date: '2026-06-30', status: '已停用' }
  assert.ok(activeInMonth(ended, '2026-06', '2026-12'))
  assert.ok(!activeInMonth(ended, '2026-07', '2026-12'))
  const noStart = { start_date: null, end_date: null, status: '使用中' }
  assert.ok(activeInMonth(noStart, '2026-12', '2026-12') && !activeInMonth(noStart, '2026-11', '2026-12'))
  const stoppedNoEnd = { start_date: '2026-01-01', end_date: null, status: '已停用' }
  assert.ok(activeInMonth(stoppedNoEnd, '2026-11', '2026-12') && !activeInMonth(stoppedNoEnd, '2026-12', '2026-12'))
})

import { parseBillTable } from '../src/views/technology/aiUsage.js'

const chatgptTable = `消费明细（按时间顺序）
账单日期\t订阅套餐\t扣款金额\t订单号\t原定下次续期\t变更性质
2026-05-09\tChatGPT Plus（月度）\t$21.94（含税 $1.95）\tMX9S5M7TGF\t2026-06-09\t
首次订阅 

Apple
+ 1

2026-06-18\tChatGPT Pro 5x（月度）\t$100.00\tMX9S9ZMZYH\t2026-07-18\t
开启 Pro 5x 

Apple

2026-06-22\tChatGPT Pro 20x（月度）\t$200.00\tMX9SB8G9J6\t2026-07-22\t
4 天后升档至 20x 

Apple

2026-07-21\tChatGPT Pro 5x（月度）\t$100.00\tMX9SG8L2WZ\t2026-08-22\t
降档续期为 5x 

Apple

2026-08-21\tChatGPT Pro 5x（月度）\t$100.00\tMX9SKJ1BX9\t2026-09-22\t
正常续期 

Apple

2026-08-28\tChatGPT Pro 20x（月度）\t$200.00\tMX9SL4XLMG\t2026-09-28\t
7 天后升档至 20x 

Apple

2026-09-27\tChatGPT Pro 20x（月度）\t$200.00\tMX9SQD4YKD\t2026-10-28\t
正常续期 

Apple

2026-10-27\tChatGPT Pro 100（月度）\t$100.00\tMX9SVM5LZZ\t2026-11-28\t
降档为 Pro 100（原 5x 档） 

Apple

2026-11-11\tChatGPT Pro 200（月度）\t$200.00\tMX9SX8T8WY\t2026-12-11\t
15 天后升档至 Pro 200 

Apple

2026-12-05\tChatGPT Pro 500（月度）\t$500.00\tMX9SZY5644\t2027-01-05\t
提前升档至 Pro 500 

Apple

套餐变更与关键事件记录
2026-05-09 至 05-11（Plus 订阅与取消）：5 月 9 日首次订阅 ChatGPT Plus。

OpenAI
+ 2`

test('消费明细表：读取日期、金额、订单号与变更说明，并逐笔推导升降档和断订', () => {
  const rows = parseBillTable(chatgptTable)
  assert.equal(rows.length, 10)
  assert.deepEqual(rows[0], { title: 'ChatGPT Plus（月度）', bill_date: '2026-05-09', month: '2026-05', status: '已付', invoice_no: 'MX9S5M7TGF', amount: 21.94, currency: 'USD', kind: '订阅', plan_name: 'ChatGPT Plus', note: '含税 $1.95；首次订阅' })
  assert.equal(rows[9].note, '提前升档至 Pro 500')
  assert.equal(rows[9].plan_name, 'ChatGPT Pro 500')
  const events = deriveTimeline(rows, { today: '2026-12-17' })
  assert.deepEqual(events.map(e => [e.event, e.effective_date, e.from_plan, e.to_plan]), [
    ['开始订阅', '2026-05-09', '', 'ChatGPT Plus'],
    ['暂停', '2026-06-09', 'ChatGPT Plus', 'ChatGPT Plus'],
    ['恢复', '2026-06-18', 'ChatGPT Plus', 'ChatGPT Pro 5x'],
    ['调整', '2026-06-22', 'ChatGPT Pro 5x', 'ChatGPT Pro 20x'],
    ['调整', '2026-07-21', 'ChatGPT Pro 20x', 'ChatGPT Pro 5x'],
    ['调整', '2026-08-28', 'ChatGPT Pro 5x', 'ChatGPT Pro 20x'],
    ['调整', '2026-10-27', 'ChatGPT Pro 20x', 'ChatGPT Pro 100'],
    ['调整', '2026-11-11', 'ChatGPT Pro 100', 'ChatGPT Pro 200'],
    ['调整', '2026-12-05', 'ChatGPT Pro 200', 'ChatGPT Pro 500']
  ])
  assert.equal(parseBillText(chatgptTable).length, 10)
})

import { prorationRefunds } from '../src/views/technology/aiUsage.js'

test('升级折算退款：周期内升档按未使用天数退回原套餐费用，降级与续期不退', () => {
  const rows = parseBillTable(chatgptTable)
  const refunds = prorationRefunds(rows)
  assert.deepEqual(refunds.map(r => [r.bill_date, r.plan_name, r.used, r.total, r.amount]), [
    ['2026-06-22', 'ChatGPT Pro 5x', 4, 30, 86.67],
    ['2026-08-28', 'ChatGPT Pro 5x', 7, 31, 77.42],
    ['2026-11-11', 'ChatGPT Pro 100', 15, 31, 51.61],
    ['2026-12-05', 'ChatGPT Pro 200', 24, 30, 40]
  ])
  assert.match(refunds[0].note, /MX9S9ZMZYH/)
  // 已登记过的折算退款会被标记为重复
  const again = prorationRefunds(rows, { existing: [...rows, { ...refunds[0] }] })
  assert.ok(again[0].duplicate && !again[1].duplicate)
})

import { convertAmount, convertedMoneyList } from '../src/views/technology/aiUsage.js'

test('汇率换算：同币种不折算，支持手动微调汇率后合并多币种金额', () => {
  const rates = { CNY: 1, USD: 7.2, HKD: 0.9 }
  assert.equal(convertAmount(100, 'USD', 'USD', rates), 100)
  assert.equal(convertAmount(10, 'USD', 'CNY', rates), 72)
  assert.equal(convertAmount(90, 'CNY', 'HKD', rates), 100)
  assert.equal(convertedMoneyList([{ amount: 10, currency: 'USD' }, { amount: 28, currency: 'CNY' }], 'CNY', rates), '¥100.00')
  assert.equal(convertedMoneyList([{ amount: 10, currency: 'USD' }, { amount: 28, currency: 'CNY' }], '', rates), '$10.00 + ¥28.00')
})

import { applyFocus, toggleFocus, hasFocus, metricOf, sumMetric, focusSummary } from '../src/views/technology/aiUsage.js'

test('联动聚焦：多维度 AND、同值再点取消、except 保持自身列表完整', () => {
  const rows = [
    { month: '2026-11', provider: 'OpenRouter', resource: 'r1', project: 'A', channel: '官方', total: 100, cost: 1, currency: 'USD', requests: 5 },
    { month: '2026-12', provider: 'Azure', resource: 'r2', project: 'A', channel: '中转', total: null, cost: 10, currency: 'USD', requests: 2 },
    { month: '2026-12', provider: 'Azure', resource: 'r2', project: 'B', channel: '中转', total: null, cost: 4, currency: 'USD', requests: null }
  ]
  let focus = { provider: '', resource: '', project: '', channel: '' }
  assert.ok(!hasFocus(focus))
  assert.equal(applyFocus(rows, focus).length, 3)
  focus = toggleFocus(focus, 'resource', 'r2')
  assert.equal(applyFocus(rows, focus).length, 2)
  focus = toggleFocus(focus, 'project', 'A')
  assert.deepEqual(applyFocus(rows, focus).map(r => r.project), ['A'])
  assert.equal(applyFocus(rows, focus, ['resource']).length, 2)
  focus = toggleFocus(focus, 'resource', 'r2')
  assert.equal(focus.resource, '')
  assert.equal(metricOf(rows[1], 'token'), null)
  assert.equal(metricOf(rows[1], 'cost', 'CNY', { CNY: 1, USD: 7 }), 70)
  assert.equal(sumMetric(rows, 'token'), 100)
  assert.equal(sumMetric(rows.slice(1), 'token'), null)
  const s = focusSummary(rows.slice(1), { currency: 'USD', rates: { CNY: 1, USD: 7 } })
  assert.equal(s.tokens, null)
  assert.deepEqual(s.costs, [{ currency: 'USD', amount: 14 }])
  assert.equal(s.requests, 2)
  assert.equal(s.span, 1)
  const all = focusSummary(rows, {})
  assert.equal(all.first, '2026-11')
  assert.equal(all.span, 2)
  assert.equal(all.avgTokens, 50)
})
