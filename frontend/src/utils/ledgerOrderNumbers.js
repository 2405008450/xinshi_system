// 结算汇总行显示实际项目订单号，不把对账单编号当作订单号。
export function ledgerOrderNumbers(row={}) {
  const members=row.ledgerOrders?.length?row.ledgerOrders:row.items?.length?row.items:[row]
  return [...new Set(members.map(item=>String(item.orderNo||item.order_no||'').trim()).filter(Boolean))]
}
