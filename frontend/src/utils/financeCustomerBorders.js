// 只按客户 ID 判断分组，同名客户和未关联客户不会误合并。
export const financeCustomerId = row => row?.customerId || row?.client_id || row?.clientId || null

export function financeCustomerCellBorder(rows, index, rowspan = 1) {
  const end = Math.min(index + Math.max(1, Number(rowspan) || 1) - 1, rows.length - 1)
  const current = financeCustomerId(rows[end]), next = financeCustomerId(rows[end + 1])
  // 合并单元格以其实际末行判断，客户简称等跨行字段的组尾也必须是实线。
  const internal = current && next && String(current) === String(next)
  return internal ? {
    borderBottom: '1px solid transparent',
    backgroundImage: 'repeating-linear-gradient(to right, #cbd5e1 0 4px, transparent 4px 16px)',
    backgroundSize: '100% 1px', backgroundPosition: 'left bottom', backgroundRepeat: 'no-repeat',
  } : { borderBottom: '1px solid #cbd5e1', backgroundImage: 'none' }
}
