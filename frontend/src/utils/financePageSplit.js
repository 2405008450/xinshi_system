// 财务项目接口会转换为驼峰，对账单及发票结算接口保留下划线字段。
export const financePageSplit = row => row?.pageSplit ?? row?.page_split
export const isSplitSource = row => financePageSplit(row)?.role === 'source'
export const isSplitSummary = row => financePageSplit(row)?.role === 'summary'
export const keepsSplitChildren = row => isSplitSource(row) || isSplitSummary(row)

export function financeSplitNotice(row) {
  const split = financePageSplit(row)
  if (split?.label) return split
  const projects = row?.projects ?? row?.audit_projects ?? row?.auditProjects ?? []
  const affected = projects.filter(project => financePageSplit(project)?.label)
  if (!affected.length) return financePageSplit(row?.unit) || null
  if (projects.length === 1) return financePageSplit(affected[0])
  return {role:'summary',label:`含拆页 · ${affected.length} 个项目的原单剩余部分与拆页子单分别计价`}
}

// 原文件本身是母订单时，顶层金额用于整单结算，计价界面只展示原文件剩余部分。
export const pricingAmounts = row => row?.pageSplitOwn ?? row?.page_split_own ?? row

export function aggregatesOrderPrices(row) {
  if (isSplitSource(row)) return false
  return Boolean(isSplitSummary(row) || row.priceAggregate || (row.hasChildren ?? row.children?.length))
}
