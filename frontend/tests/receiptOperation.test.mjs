import test from 'node:test'
import assert from 'node:assert/strict'
import {recoverReceipt,uncertainResponse} from '../src/utils/receiptOperation.js'

const saved={state:'saved',results:{img:{rows:[[]]},_events:[{operation_id:'new',image:'img'}]}}
const recover=(read,active=()=>true)=>recoverReceipt(read,'new','img',active,async()=>{})

test('超时后只读轮询，直到当前截图本次结果已保存',async()=>{
  let calls=0
  const result=await recover(async()=>++calls===1?{state:'pending'}:saved)
  assert.equal(result,saved.results)
  assert.equal(calls,2)
  assert.ok(uncertainResponse({response:{status:504}}))
  assert.ok(uncertainResponse({code:'ECONNABORTED'}))
  assert.ok(!uncertainResponse({response:{status:409}}))
})
test('旧记录、其他截图和登录切换不能判为成功',async()=>{
  for(const event of [{operation_id:'old',image:'img'},{operation_id:'new',image:'other'}]){
    assert.equal(await recover(async()=>({...saved,results:{...saved.results,_events:[event]}})),undefined)
  }
  let active=true
  assert.equal(await recover(async()=>{active=false;return saved},()=>active),undefined)
})
test('权限错误停止回查，服务端提取失败保留实际错误',async()=>{
  let calls=0
  assert.equal(await recover(async()=>{calls++;throw {response:{status:403}}}),undefined)
  assert.equal(calls,1)
  await assert.rejects(recover(async()=>({state:'failed',error:'无法识别'})),/无法识别/)
})
