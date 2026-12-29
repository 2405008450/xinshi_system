export function reviewFields(row,index) {
  const paths = new Set(row.review_fields)
  const add = key => paths.add('transactions['+index+'].'+key)
  if (!row.payer?.account_name) add('payer.account_name')
  if (!row.payer?.amount && !row.transaction_amount) add('transaction_amount')
  if (!row.currency && !(row.payer?.amount && row.payer.currency)) add('currency')
  if (!row.timestamp) {
    if (!row.transaction_date) add('transaction_date')
    if (!row.transaction_time) add('transaction_time')
  }
  return [...paths]
}

export function proofStatus(job) {
  if (!job || job.loading) return {text:'加载提取记录中…',tone:'info'}
  if (job.busy) return {text:job.waiting?'排队中':'正在提取',tone:'primary'}
  if (job.loadError) return {text:'历史结果加载失败',tone:'danger'}
  if (job.cancelled) return {text:'已取消',tone:'info'}
  if (job.error) return {text:'提取失败',tone:'danger'}
  const rows = job.result?.transactions
  if (!rows) return {text:'尚未提取',tone:'info'}
  if (!rows.length) return {text:'未识别到交易',tone:'danger'}
  const count = rows.reduce((sum,row,i)=>sum+reviewFields(row,i).length,0)
  return count ? {text:'部分提取成功（'+count+' 项待核实）',tone:'warning'}
    : {text:'提取成功',tone:'success'}
}

export function proofDuration(ms) {
  if (!Number.isFinite(ms)) return '未记录'
  return ms<1000 ? ms+' 毫秒' : (ms/1000).toFixed(1)+' 秒'
}
