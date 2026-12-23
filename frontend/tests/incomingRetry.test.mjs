import test from 'node:test'
import assert from 'node:assert/strict'
import {automaticAccounts} from '../src/utils/incomingAccounts.js'
import {canRetry,retryPayload,retrySnapshot,runRetries} from '../src/utils/incomingRetry.js'

test('13个账户除系统成功及只读历史外均可再次自动核对',()=>{
 assert.equal(automaticAccounts.length,13)
 for(const account of automaticAccounts){
   for(const state of [{},{excluded:true},{legacy_project:true},{duplicate_of:'old'},{manual_input:true},{recheck_conflict:true},
     {target:{},reason:'需复核'},{target:{},reviewer:'核对人'},{target:{possible_deposit_refund:true}}]){
     assert.equal(canRetry({account,...state}),true)
   }
   assert.equal(canRetry({account,target:{},match_origin:'system'}),false)
   assert.equal(canRetry({account,archived_override:true}),false)
 }
})
const row={account:'gz_gf',receipt:'R',image:'I',line:2,fingerprint:'F',processed_at:'old'}
test('单笔再次核对只传当前流水版本，批量取全部筛选页并去重',()=>{
  assert.deepEqual(retryPayload(row),{action:'retry',version:'',retry_fingerprint:'F'})
  const rows=Array.from({length:43},(_,i)=>({...row,line:i+2,fingerprint:'F'+i}))
  const skipped=['target','archived_override']
  const jobs=retrySnapshot([...rows,...skipped.map((k,i)=>({...row,line:100+i,[k]:true})),row,{...row,line:200,fingerprint:''}])
  assert.equal(jobs.length,44)
  rows[0].fingerprint='changed'
  assert.equal(jobs[0].payload.retry_fingerprint,'F0')
})
test('逐笔串行，版本冲突跳过，网络错误停止且不重发',async()=>{
 const jobs=retrySnapshot([2,3,4,5,6].map(line=>({...row,line})))
 const seen=[],status=[]
 let active=0
 await runRetries(jobs,async(path,data,config)=>{
   assert.equal(active++,0)
   assert.equal(config.retry,false)
   assert.equal(data.action,'retry')
   await Promise.resolve()
   active--
   seen.push(path.split('/').at(-1))
   if(seen.length===2)throw {response:{status:409}}
   if(seen.length===4)throw new Error('timeout')
   return seen.length===1?{target:{}}:{reason:'未匹配'}
 },s=>status.push(s),()=>false,()=> '失败')
 assert.deepEqual(seen,['2','3','4','5'])
 assert.deepEqual(status,['matched','failed','pending','failed'])
})
test('停止后不再发下一笔',async()=>{
 let count=0
 await runRetries(retrySnapshot([row,{...row,line:3}]),async()=>{count++;return {}},()=>{},()=>count>0,String)
 assert.equal(count,1)
})
