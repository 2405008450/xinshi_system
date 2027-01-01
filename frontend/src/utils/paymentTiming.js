import {businessDateTimeInputValue} from './dateTime.js'

export function paymentTiming(row) {
  const saved = row?.payment_timing ?? row?.paymentTiming
  if (saved) return saved
  const stamp = row?.payment_time ?? row?.paymentTime
  if (!stamp) return null
  const [date, time] = businessDateTimeInputValue(stamp).split(' ')
  return {date, time}
}

// 仅提交付款接口约定的字段，避免把项目选择器的展示属性传入严格校验的嵌套对象。
export function paymentTimingPayload(value) {
  if (!value || typeof value !== 'object') return value ?? {}
  const pick = (source, keys) => Object.fromEntries(keys.filter(k => Object.hasOwn(source,k)).map(k => [k,source[k]]))
  const period = ['date','time','start','end','payer','remark']
  const timing = pick(value,[...period,'transfer'])
  const via = timing.transfer
  if (via && typeof via === 'object') {
    timing.transfer = pick(via,[...period,'proofs','payer_account','operator_name','channel','project','method','recipient','name'])
    if (via.project && typeof via.project === 'object') {
      timing.transfer.project = pick(via.project,['module','project_id','order_no','client_name','project_name','received_at'])
    }
  }
  for (const part of [timing,timing.transfer]) {
    if (!part || typeof part !== 'object') continue
    for (const key of ['payer','remark']) {
      if (part[key] == null || part[key] === '') delete part[key]
    }
  }
  return timing
}

export function paymentTimingLabel(value) {
  if (!value) return ''
  const label = value.start ? [value.start,value.end].join(' 至 ') : [value.date,value.time].filter(Boolean).join(' ')
  const via = value.transfer
  if (via?.project) return `客户负责人付款 ${label} · ${via.channel}${via.payer_account?' · '+via.payer_account:''} · ${via.project.order_no} · 客户付款 ${paymentTimingLabel(via)} · ${via.method}`
  return via ? `${label} · 中转付款 ${paymentTimingLabel(via)} · ${via.method} · ${via.name}` : label
}

// 仅更新当前选择的时间模式，保留中转账户、凭证等非时间字段。
export function updatePaymentPeriod(value, fields) {
  const next = {...value, ...fields}
  if ('start' in fields || 'end' in fields) {
    next.date = next.time = null
  } else {
    next.start = next.end = null
  }
  return next
}

function validDay(day) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || day.startsWith('0000')) return false
  const stamp = Date.parse(day + 'T00:00:00Z')
  return Number.isFinite(stamp) && new Date(stamp).toISOString().slice(0,10) === day
}

export function paymentPeriodError(value) {
  if (value?.time && !value.date && !value.start && !value.end) return '已填写时间，请补填付款日期'
  if (value?.start || value?.end) {
    if (value.date || value.time) return '付款日期与付款区间同时存在，请重新选择当前日期或区间'
    if (!validDay(value.start) || !validDay(value.end)) return '请选择完整有效的开始日期和结束日期'
    return value.start > value.end ? '结束日期不能早于开始日期' : ''
  }
  if (!validDay(value?.date)) return '请选择有效的付款日期'
  return value.time && !/^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,6})?)?$/.test(value.time)
    ? '时分秒格式不正确，请重新选择时间或清空选填时间' : ''
}

export function validPaymentPeriod(value) {
  return !paymentPeriodError(value)
}

// 两段付款均为香港本地日历值。只有客户最早付款时间晚于负责人最晚转款时间才提示。
export function customerPaidAfterTransfer(timing) {
  const customer=timing?.transfer
  if (!customer || !validPaymentPeriod(customer) || !validPaymentPeriod(timing)) return false
  const first=customer.date || customer.start
  const last=timing.date || timing.end
  if (first!==last) return first>last
  if (!customer.time || !timing.time) return false
  // HH:mm、HH:mm:ss 和后台返回的微秒精度统一比较。
  const clock=value=>value.replace(/[:.]/g,'').padEnd(12,'0')
  return clock(customer.time)>clock(timing.time)
}
