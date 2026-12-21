import test from 'node:test'
import assert from 'node:assert/strict'
import {
  createPaymentPlan, normalizePaymentPlan, paymentPlanAmountError, paymentPlanBalance,
  paymentPlanError, planForSave,
} from '../src/utils/settlementPaymentPlan.js'

const target = (amount, currency = 'CNY') => [{ currency, amount }]
const totals = target('6000.00')

test('付款计划选填，结算金额未确定、含多个币种时不能生成计划', () => {
  assert.equal(normalizePaymentPlan(undefined), null)
  assert.equal(planForSave(null, totals), null)
  assert.equal(paymentPlanError(null, []), '')
  for (const invalid of [null, [], target(0), target(''), target(-1), [...totals, ...target(100, 'USD')]]) {
    assert.equal(createPaymentPlan('once', invalid), null)
    assert.equal(createPaymentPlan('installments', invalid), null)
  }
})

test('一次性付款始终按实际应收的币种和金额更新，不带入实收字段', () => {
  const plan = createPaymentPlan('once', totals)
  assert.deepEqual(plan, {
    mode: 'once', currency: 'CNY', total: '6000.00', items: [{ stage: 'full', amount: '6000.00', timing: {} }],
  })
  assert.match(paymentPlanError(plan, totals), /付款时间/)
  plan.items[0].timing = { date:'2026-12-20' }
  const next = planForSave({ ...plan, actual_amount: 25 }, target(357.75, 'USD'))
  assert.deepEqual(next, {
    mode: 'once', currency: 'USD', total: '357.75', items: [{ stage: 'full', amount: '357.75', timing:{date:'2026-12-20'} }],
  })
  assert.equal(plan.items[0].amount, '6000.00')
  assert.equal(paymentPlanError(plan, totals), '')
  assert.match(paymentPlanError(plan, []), /单一币种/)
})

test('分期定金、尾款必填，按数组位置保留多次中期款和同金额期次', () => {
  const plan = createPaymentPlan('installments', totals)
  assert.deepEqual(plan.items.map(item => item.stage), ['deposit', 'final'])
  assert.match(paymentPlanError(plan, totals), /每期金额/)
  plan.items[0].amount = 1000
  plan.items[1].amount = 5000
  plan.items[0].timing = 'pending'
  assert.match(paymentPlanError(plan, totals), /付款时间/)
  plan.items[1].timing = { start:'2026-12-21', end:'2026-12-24' }
  assert.equal(paymentPlanError(plan, totals), '')
  plan.items.splice(1, 0, { stage: 'mid', amount: 500 }, { stage: 'mid', amount: 500 })
  assert.match(paymentPlanError(plan, totals), /合计/)
  assert.equal(paymentPlanBalance(plan, totals).difference, '-1000.00')
  plan.items[3].amount = '4000.00'
  assert.equal(paymentPlanError(plan, totals), '')
  assert.deepEqual(planForSave(plan, totals).items, [
    { stage: 'deposit', amount: '1000.00', timing:'pending' },
    { stage: 'mid', amount: '500.00', timing:'pending' },
    { stage: 'mid', amount: '500.00', timing:'pending' },
    { stage: 'final', amount: '4000.00', timing:{start:'2026-12-21',end:'2026-12-24'} },
  ])
  plan.items[0].stage = 'mid'
  assert.match(paymentPlanError(plan, totals), /定金/)
  plan.items[0].stage = 'deposit'
  plan.items[3].stage = 'full'
  assert.match(paymentPlanError(plan, totals), /尾款/)
})

test('分期合计按分比较，不依赖浏览器浮点运算和展示精度', () => {
  const plan = createPaymentPlan('installments', target('0.30'))
  plan.items.forEach(item=>item.timing='pending')
  plan.items[0].amount = 0.1
  plan.items[1].amount = 0.2
  assert.equal(paymentPlanError(plan, target('0.30')), '')
  assert.equal(paymentPlanBalance(plan, target('0.30')).sum, '0.30')
  plan.items[1].amount = '0.19'
  assert.equal(paymentPlanBalance(plan, target('0.30')).difference, '0.01')
  assert.match(paymentPlanError(plan, target('0.30')), /合计/)
  for (const invalid of [null, '', 0, -1, '0.001', '1000000000000.00', Infinity, NaN]) {
    assert.ok(paymentPlanAmountError(invalid))
  }
  assert.equal(paymentPlanAmountError('999999999999.99'), '')
})

test('每项分期都是正数，最多 98 笔中期款', () => {
  const plan = createPaymentPlan('installments', target(100))
  plan.items.forEach(item=>item.timing='pending')
  plan.items[0].amount = plan.items[1].amount = '1.00'
  plan.items.splice(1, 0, ...Array.from({ length: 98 }, () => ({ stage: 'mid', amount: 1 })))
  assert.equal(paymentPlanError(plan, target(100)), '')
  plan.items.splice(1, 0, { stage: 'mid', amount: 1 })
  assert.match(paymentPlanError(plan, target(100)), /98/)
})

test('应收更新后，原计划不改金额且提示调整，本次编辑的分期必须重新调平', () => {
  const plan = createPaymentPlan('installments', totals)
  plan.items[0].amount = '1000.00'
  plan.items.forEach(item=>item.timing='pending')
  plan.items[1].amount = '5000.00'
  const changed = target('6000.25')
  assert.deepEqual(planForSave(plan, changed), plan)
  assert.equal(paymentPlanError(plan, changed), '')
  assert.equal(paymentPlanBalance(plan, changed).stale, true)
  assert.equal(paymentPlanBalance(plan, changed).difference, '0.25')
  assert.equal(paymentPlanBalance(plan, target(6000, 'USD')).difference, null)
  assert.ok(paymentPlanError(plan, changed, true))
  plan.total = '6000.25'
  assert.match(paymentPlanError(plan, changed, true), /合计/)
  plan.items[1].amount = 5000.25
  assert.equal(paymentPlanError(plan, changed, true), '')
  assert.equal(paymentPlanBalance(plan, changed).stale, false)
})
