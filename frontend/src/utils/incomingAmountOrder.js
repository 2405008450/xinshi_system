// gap 在付款登记中指登记金额差距，在普通结算单元中指待收差距。
export function compareIncomingAmounts(a, b, mode) {
  if (mode !== 'net' && mode !== 'gap') return 0
  const distance = item => mode === 'net'
    ? Number(item.net_gap ?? (item.registration ? Infinity : item.gap))
    : Number(item.due_gap ?? item.gap)
  const left = distance(a), right = distance(b)
  return left === right ? 0 : left - right
}
