import { quotationMoney } from './quotation.js'
import { validPaymentPeriod } from './paymentTiming.js'

export const MAX_PLAN_ITEMS = 100

// 付款与银行核对以分为单位。展示位数只用于界面，不能改变计划金额。
function cents(value) {
  const match = /^0*(\d{1,12})(?:\.(\d{1,2})0*)?$/.exec(String(value ?? '').trim())
  if (!match) return null
  const result = BigInt(match[1]) * 100n + BigInt((match[2] || '').padEnd(2, '0'))
  return result > 0n ? result : null
}

function money(value) {
  const amount = cents(value)
  return amount == null ? value : quotationMoney(amount)
}

export function paymentPlanAmountError(value) {
  return cents(value) == null ? '请填写大于 0 的金额，整数最多 12 位，小数最多 2 位' : ''
}

export function paymentPlanTarget(totals) {
  if (totals?.length !== 1) return null
  const currency = String(totals[0]?.currency || '').trim().toUpperCase()
  const total = cents(totals[0]?.amount)
  return /^[A-Z]{3}$/.test(currency) && total != null ? { currency, total: quotationMoney(total) } : null
}

export function normalizePaymentPlan(plan) {
  if (!plan?.mode) return null
  return {
    mode: plan.mode,
    currency: String(plan.currency || '').trim().toUpperCase(),
    total: money(plan.total),
    items: (plan.items || []).map(({ stage, amount, timing }) => ({
      stage, amount: money(amount),
      timing: timing === undefined || timing === 'pending' ? 'pending' :
        Object.fromEntries(['date','time','start','end'].filter(k => timing?.[k]).map(k => [k,timing[k]])),
    })),
  }
}

export function createPaymentPlan(mode, totals) {
  const target = paymentPlanTarget(totals)
  if (!target || !mode) return null
  const items = mode === 'once'
    ? [{ stage: 'full', amount: target.total }]
    : [{ stage: 'deposit', amount: '' }, { stage: 'final', amount: '' }]
  return { mode, ...target, items: items.map(item => ({ ...item, timing: {} })) }
}

export function planForSave(plan, totals) {
  if (plan?.mode === 'once' && paymentPlanTarget(totals)) {
    const updated = createPaymentPlan('once', totals)
    updated.items[0].timing = normalizePaymentPlan(plan).items[0]?.timing ?? {}
    return updated
  }
  // 调价后保留已保存的分期和原总额，手动修改任一期时才改用新应收校验。
  return normalizePaymentPlan(plan)
}

export function paymentPlanBalance(plan, totals) {
  const target = paymentPlanTarget(totals)
  const sum = (plan?.items || []).reduce((total, item) => total + (cents(item.amount) ?? 0n), 0n)
  const sameCurrency = target && target.currency === plan?.currency
  const delta = sameCurrency ? cents(target.total) - sum : null
  return {
    target,
    sum: quotationMoney(sum),
    difference: delta == null ? null : quotationMoney(delta),
    stale: plan?.mode === 'installments' && (!sameCurrency || cents(plan.total) !== cents(target.total)),
  }
}

export function paymentPlanError(plan, totals, edited = false) {
  const draft = planForSave(plan, totals)
  if (!draft) return ''
  const { items, mode, total, currency } = draft
  const timingError = items.some(item => item.timing !== 'pending' && !validPaymentPeriod(item.timing))
    ? '请为每笔计划选择付款时间、付款区间或待定' : ''
  if (!/^[A-Z]{3}$/.test(currency) || cents(total) == null) return '请先确定结算单元的应收金额和币种'
  if (mode === 'once') {
    if (totals != null && !paymentPlanTarget(totals)) return '一次性付款需要单一币种且大于 0 的应收金额'
    return items.length === 1 && items[0].stage === 'full' && items[0].amount === total ? timingError : '一次性付款金额应等于应收总额'
  }
  if (mode !== 'installments' || items.length < 2 || items.length > MAX_PLAN_ITEMS ||
      items[0].stage !== 'deposit' || items.at(-1).stage !== 'final' ||
      items.slice(1, -1).some(item => item.stage !== 'mid')) return '请设置定金、最多 98 笔中期款和尾款'
  if (items.some(item => paymentPlanAmountError(item.amount))) return '请填写每期金额，金额必须大于 0 且最多保留两位小数'
  const { sum, stale } = paymentPlanBalance(draft, totals)
  if (edited && stale) return '请按当前应收金额和币种重新设置分期付款'
  return sum === total ? timingError : '分期付款合计必须等于结算单元应收总额'
}
