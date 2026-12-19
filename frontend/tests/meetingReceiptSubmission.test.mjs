import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

// 运行组件真实提交处理器，接口隔离，避免发送实际参会回执。
const source=readFileSync(new URL('../src/components/meetings/MeetingBoard.vue',import.meta.url),'utf8')
const handler=source.slice(source.indexOf('async function respond(){'),source.indexOf('async function markReceipts'))
function harness(validate=async()=>true,send=async()=>({id:'meeting',my_response:'declined',my_reason:'无需'})){
  const calls=[],messages=[],saved=[]
  const context={responding:{value:false},receiptError:{value:''},receiptForm:{value:{validate}},detail:{value:{id:'meeting',my_version:2}},response:{response:'declined',reason:'无需'},respondMeeting:async(...args)=>{calls.push(args);return send(...args)},acknowledgeUnsavedModel:model=>saved.push({...model}),ElMessage:{success:text=>messages.push(['success',text]),error:text=>messages.push(['error',text])},window:{dispatchEvent(){}},Event:class{},load(){}}
  context.submit=runInNewContext(`${handler};respond`,context)
  return {context,calls,messages,saved}
}
test('有效回执只提交一次，采用服务端结果并清除未保存标记',async()=>{
  const h=harness();await h.context.submit()
  assert.equal(h.calls.length,1);assert.equal(h.calls[0][1].version,2)
  assert.equal(h.saved.length,1);assert.equal(h.saved[0].reason,'无需')
  assert.equal(h.messages[0][0],'success');assert.equal(h.context.responding.value,false)
})
test('可以参加时说明选填，空白按未填写处理，补充说明随回执保存并回显',async()=>{
  for(const [input,expected] of [['',''],['  \n ',''],['  会提前准备资料\n线上参会  ','会提前准备资料\n线上参会']]){
    const h=harness(undefined,async(id,data)=>({id,my_response:data.response,my_reason:data.reason,my_version:3}))
    Object.assign(h.context.response,{response:'attending',reason:input})
    await h.context.submit()
    assert.equal(h.calls.length,1)
    assert.deepEqual({...h.calls[0][1]},{response:'attending',reason:expected,version:2})
    assert.equal(h.context.response.reason,expected)
    assert.equal(h.context.receiptError.value,'')
    assert.equal(h.saved[0].reason,expected)
  }
})
test('字段校验失败可见且保留填写内容，不发送请求',async()=>{
  const h=harness(async()=>{throw {reason:[{message:'请说明不能参加的事由'}]}})
  await h.context.submit();assert.equal(h.calls.length,0)
  assert.equal(h.context.receiptError.value,'请说明不能参加的事由')
  assert.equal(h.context.response.reason,'无需');assert.equal(h.saved.length,0)
})
test('校验返回false同样停止提交',async()=>{
  const h=harness(async()=>false);await h.context.submit()
  assert.equal(h.calls.length,0);assert.ok(h.context.receiptError.value)
})
test('接口版本冲突可见，失败不清除未保存标记',async()=>{
  const h=harness(undefined,async()=>{throw {detail:'回执已更新，请刷新后重试'}})
  await h.context.submit();assert.equal(h.context.receiptError.value,'回执已更新，请刷新后重试')
  assert.equal(h.saved.length,0);assert.equal(h.context.responding.value,false)
})
test('校验期间立即显示处理中，阻止连续点击重复请求',async()=>{
  let finish;const h=harness(()=>new Promise(resolve=>{finish=resolve}))
  const pending=h.context.submit();assert.equal(h.context.responding.value,true)
  await h.context.submit();finish(true);await pending;assert.equal(h.calls.length,1)
})
