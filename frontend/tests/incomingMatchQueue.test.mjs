import test from 'node:test'
import assert from 'node:assert/strict'
import { setImmediate as tick } from 'node:timers/promises'
import { canQueryMatch, createIncomingMatchQueue, entryKey } from '../src/utils/incomingMatchQueue.js'

const row = {
  account:'gz_gf', receipt:'receipt', image:'image', line:2, fingerprint:'demo',
  extracted_at:'2026-12-19T01:08:00+08:00', edited_at:'2026-12-19T01:10:00+08:00',
}

test('同一流水在银行、汇总、跨页全选之间共用一次只读候选查询，主动重查会更新结果', async () => {
  let calls=0
  const queue=createIncomingMatchQueue(async (url,body,config)=>{
    assert.equal(url,'/finance-payment-screenshots/gz_gf/receipt/incoming/image/2')
    assert.deepEqual(body,{version:row.edited_at,match_name:'',action:'options',candidate_page:{mode:'gap'},include_paid:true})
    assert.ok(config.signal)
    return {options:[++calls]}
  })
  queue.enqueue(row)
  queue.enqueue({...row})
  queue.enqueue(row,true)
  assert.equal(queue.get(row).pending,true)
  await tick()
  queue.enqueue(row)
  assert.deepEqual(queue.get(row).data.options,[1])
  queue.enqueue(row,true)
  await tick()
  assert.deepEqual(queue.get(row).data.options,[2])
})

test('只查询能直接使用的原流水，订正、再次提取和核对后旧候选失效', () => {
  assert.ok(canQueryMatch(row))
  for(const patch of [{target:{}},{fingerprint:''},{excluded:true},{archived_override:true},{duplicate_payment:{}},{duplicate_of:{}}]){
    assert.equal(canQueryMatch({...row,...patch}),false)
  }
  for(const patch of [{line:3},{fingerprint:'other'},{reviewed_at:'2026-12-19T03:20:00+08:00'},{extracted_at:'2026-12-19T03:20:00+08:00'}]){
    assert.notEqual(entryKey(row),entryKey({...row,...patch}))
  }
})

test('确认第一笔后另两笔仍能查看，只有包含刚收款单元的候选需要重查', async () => {
  const calls=[]
  const rows=[row,{...row,line:3},{...row,line:4}]
  const queue=createIncomingMatchQueue(async url=>{
    const line=Number(url.split('/').pop())
    calls.push(line)
    return {options:[{key:line===4?'B':'A'}]}
  })
  rows.forEach(r=>queue.enqueue(r,true))
  await tick()
  calls.length=0
  queue.refresh([{...row,target:{key:'A'}},...rows.slice(1)],'A')
  assert.equal(queue.get(row),undefined)
  assert.equal(queue.get(rows[1]).pending,true)
  assert.equal(queue.get(rows[2]).data.options[0].key,'B')
  await tick()
  assert.deepEqual(calls,[3])
  assert.equal(queue.get(rows[1]).data.options[0].key,'A')
  calls.length=0
  queue.refresh([{...rows[1],excluded:true},rows[2]])
  await tick()
  assert.deepEqual(calls,[4])
})

test('后台并发有上限，单笔错误可查可重试，清理时取消运行和排队项，迟到的响应不能回填', async () => {
  const pending=[]
  const queue=createIncomingMatchQueue((url,_,{signal})=>new Promise((resolve,reject)=>pending.push({url,resolve,reject,signal})))
  for(let line=2;line<=6;line++)queue.enqueue({...row,line})
  assert.equal(pending.length,2)
  pending[0].reject(new Error('未查到'))
  await tick()
  assert.equal(queue.get(row).error.message,'未查到')
  assert.equal(pending.length,3)
  queue.enqueue(row,true)
  pending[1].resolve([])
  await tick()
  assert.ok(pending[3].url.endsWith('/2'))
  queue.reset()
  assert.ok(pending[2].signal.aborted && pending[3].signal.aborted)
  queue.enqueue(row)
  pending[3].resolve(['旧结果'])
  pending[2].resolve([])
  await tick()
  assert.equal(queue.get(row).pending,true)
  assert.equal(pending.length,5)
  pending[4].resolve(['新结果'])
  await tick()
  assert.deepEqual(queue.get(row).data,['新结果'])
})
