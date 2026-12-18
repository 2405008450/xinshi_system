import {formatFinanceAmount} from './financeAmountDisplay.js'

// 仅在显示位数舍掉了有效数字时补原值。不能把四舍五入后的 0 用作结清依据。
export function formatFinanceGap(value, module, client, kind='total', label='实际差额') {
  const shown = formatFinanceAmount(value, module, null, '-', kind, client)
  if (shown === '-' || value == null) return shown
  const raw = String(value).trim()
  const decimal = raw.match(/^[+-]?\d*\.(\d+)$/)
  const places = shown.split('.')[1]?.length || 0
  const rounded = decimal ? /[1-9]/.test(decimal[1].slice(places)) : Number(shown) !== Number(raw)
  return rounded ? `${shown}（${label} ${raw}）` : shown
}

export function formatFinanceGapMoney(values, module, empty='待补', client=null, kind='total', label='实际差额') {
  return Object.entries(values || {}).filter(([, amount]) => amount != null && amount !== '')
    .map(([code, amount]) => code+' '+formatFinanceGap(amount, module, client, kind, label)).join(' / ') || empty
}
