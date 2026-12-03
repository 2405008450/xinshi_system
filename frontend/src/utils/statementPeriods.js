export function statementPeriods(board){
 const saved=board.billingPeriods||board.billing_periods||board.statement?.billing_periods
 const months=board.statement?.months||board.billing_months||board.months||[]
 const pairs=saved?.length?saved:months.map(month=>({month,period_number:board.periodNumber??board.period_number??board.status_period_number??null}))
 return [...new Map(pairs.map(pair=>{const item={month:pair.month,periodNumber:pair.periodNumber??pair.period_number??null};return [item.month+':'+item.periodNumber,item]})).values()].sort((a,b)=>a.month.localeCompare(b.month)||(a.periodNumber||0)-(b.periodNumber||0))
}
export function statementPeriodLabel(board){return statementPeriods(board).map(item=>`${item.month} · ${item.periodNumber?`第 ${item.periodNumber} 期`:'未分账期'}`).join('、')||'未登记账期'}
export function statementMergePrompt(boards){
 const label=statementPeriodLabel({billingPeriods:boards.flatMap(statementPeriods)})
 return `是否将 ${label} 的对账单合并为同一份对账单？合并后生成一份覆盖上述月份／账期的对账单，原单自动废除并保留历史。各项目的第一账期固定保留，第二账期也保持原值，金额只计算一次。`
}
