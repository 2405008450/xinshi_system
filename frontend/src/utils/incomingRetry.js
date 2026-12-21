import {automaticAccounts, reviewVersion} from './incomingAccounts.js'
import {canQueryMatch, incomingUrl} from './incomingMatchQueue.js'

export function canRetry(row) {
  return canQueryMatch(row) && !row.recheck_conflict && !row.manual_input &&
    automaticAccounts.includes(row.account)
}

export const retryPayload = row => ({
  action:'retry', version:reviewVersion(row), retry_fingerprint:row.fingerprint
})

// 固定确认时的范围。列表刷新、排序、勾选、翻页均不能把其他流水加入本次操作。
export function retrySnapshot(rows) {
  const jobs=new Map()
  for(const row of rows){
    if(!canRetry(row))continue
    const path=incomingUrl(row)
    if(!jobs.has(path))jobs.set(path,{path,payload:retryPayload(row),account:row.account,
      label:[row.payer,row.at?.slice(0,10),row.currency||'CNY',row.amount,'原表第 '+row.line+' 行'].filter(Boolean).join(' · ')})
  }
  return [...jobs.values()]
}

export async function runRetries(jobs,post,progress,stopped,describe){
  for(const job of jobs){
    if(stopped())break
    try{
      const result=await post(job.path,job.payload,{timeout:120000,retry:false})
      progress(result.target&&!result.reason?'matched':'pending',job)
    }catch(error){
      const status=error.response?.status
      progress('failed',job,describe(error))
      // 超时、网络异常或服务异常时无法确定是否已写入，不盲目继续或重发。
      if(![404,409,422].includes(status))break
    }
  }
}
