import {businessDateTimeInputValue} from './dateTime.js'

export function paymentTiming(row) {
  const saved = row?.payment_timing ?? row?.paymentTiming
  if (saved) return saved
  const stamp = row?.payment_time ?? row?.paymentTime
  if (!stamp) return null
  const [date, time] = businessDateTimeInputValue(stamp).split(' ')
  return {date, time}
}

export function paymentTimingLabel(value) {
  if (!value) return ''
  const label = value.start ? [value.start,value.end].join(' 至 ') : [value.date,value.time].filter(Boolean).join(' ')
  const via = value.transfer
  if (via?.project) return `客户负责人付款 ${label} · ${via.channel}${via.payer_account?' · '+via.payer_account:''} · ${via.project.order_no} · 客户付款 ${paymentTimingLabel(via)} · ${via.method}`
  return via ? `${label} · 中转付款 ${paymentTimingLabel(via)} · ${via.method} · ${via.name}` : label
}

export function validPaymentPeriod(value) {
  return !!(value?.date || (value?.start && value.end && value.start <= value.end))
}
