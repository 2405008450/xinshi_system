import {isFixedStatementRow} from './statementFormatting.js'

const empty=value=>value==null||String(value).trim()===''

// 只能根据当前单据判断缺项，不能据此断言实时项目数据也缺失。
export function statementPendingRows(statement={}){
 return (statement.rows||[]).filter(row=>empty(row.subtotal)&&row.counted_in_total!==false&&!row.ordinary_parent_reference&&!row.direction_parent_summary).map(row=>{
  const missing=[]
  if(isFixedStatementRow(row))missing.push('本单固定金额未登记')
  else if(String(row.basis||'').startsWith('订单汇总'))missing.push('本单汇总金额未完整登记，请核对子订单')
  else{
   if(empty(row.unit_price))missing.push('本单单价未登记')
   if(empty(row.quantity))missing.push('本单所选计价口径的工作量未登记')
  }
  return {orderNo:row.order_no||'未标注订单号',reason:missing.join('；')||'本单金额仍为空，可能尚未更新单据快照或金额被手工清空'}
 })
}

export const statementPendingChecks=[
 '口径不一致：有数量仍可能待补。请核对客户统计／我司统计，以及字数／中朝字数／字符数等是否与计价口径一致；不同栏位不会自动混加。',
 '旧单据快照：项目已补齐，不代表已保存的对账单会自动更新。请核对当前项目与本单内容。',
 '母子结构变化：生成后新增或拆分了子订单，单内可能仍保留旧母订单行。请核对母子行及计费范围，避免重复计费；更新账户／印章不会处理这些金额。',
]
