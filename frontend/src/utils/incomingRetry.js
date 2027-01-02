import {automaticAccounts, reviewVersion} from './incomingAccounts.js'
import {incomingUrl} from './incomingMatchQueue.js'

export function canRetry(row) {
  if(row.archived_override || !automaticAccounts.includes(row.account))return false
  const manual=row.match_origin==='manual'||row.reviewer||row.resolution?.includes('人工核对')
  return !row.target || Boolean(row.reason || manual || row.target.possible_deposit_refund ||
    row.excluded || row.legacy_project)
}

export const retryPayload = row => ({
  action:'retry', version:reviewVersion(row), retry_fingerprint:row.fingerprint||''
})

// 固定确认时的范围。列表刷新、排序、勾选、翻页均不能把其他流水加入本次操作。
export function retrySnapshot(rows) {
  const jobs=new Map()
  for(const row of rows){
    if(!canRetry(row))continue
    const path=incomingUrl(row)
    if(!jobs.has(path))jobs.set(path,{path,payload:retryPayload(row),account:row.account,
      label:[row.payer,row.at?.slice(0,10),row.currency||'CNY',row.amount,row.transaction_no?'截图第'+row.transaction_no+'笔':''].filter(Boolean).join(' · ')})
  }
  return [...jobs.values()]
}

export async function runRetries(jobs,post,progress,stopped,describe){
  const batchId=jobs.length>1?globalThis.crypto?.randomUUID?.():null
  for(const job of jobs){
    if(stopped())break
    try{
      const result=await post(job.path,job.payload,{timeout:300000,retry:false,
        ...(batchId?{params:{batch_id:batchId}}:{})})
      if(result.retry_only)progress('compared',job,result.retry_summary)
      else progress(result.target&&!result.reason?'matched':'pending',job)
    }catch(error){
      const status=error.response?.status
      progress('failed',job,describe(error))
      // 超时、网络异常或服务异常时无法确定是否已写入，不盲目继续或重发。
      if(![404,409,422].includes(status))break
    }
  }
}
