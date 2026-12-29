import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import * as scope from '../src/utils/autoDraftScope.js'
import * as store from '../src/utils/autoDraftStore.js'
import { withoutBusinessNumbers } from '../src/utils/businessNumberLeases.js'

test('不同上级的子单、三级订单、子客户和技术子任务分别保存', () => {
  for (const key of ['parentProjectId','parentSubOrderId','parentId','parent_client_id','parent_sub_client_id','parent_id']) {
    const a = { id:'', [key]:'A' }, b = { ...a, [key]:'B' }
    assert.notEqual(scope.draftScope(null,null,a), scope.draftScope(null,null,b))
    const info = { id:'draft', identity:'new' }
    assert.equal(scope.matchesDraft(info, {...info,data:a}, b), false)
    assert.equal(scope.matchesDraft(info, {...info,data:a}, a), true)
    assert.equal(scope.matchesDraft(info, {...info,data:{}}, a), false)
  }
})

test('独立控件按项目或显式作用域隔离，普通无上下文表单保留原键', () => {
  const project = id => scope.draftScope(null,{ parent:{props:{project:{id}}} })
  const explicit = id => scope.draftScope({ closest:()=>({getAttribute:()=>id}) })
  assert.notEqual(project('A'),project('B'))
  assert.notEqual(explicit('A'),explicit('B'))
  assert.equal(scope.draftScope(null,null,{name:''}), '')
})

// 运行实际恢复和写入流程，隔离浏览器存储与云端请求。
function harness() {
  const source = readFileSync(new URL('../src/utils/autoDrafts.js',import.meta.url),'utf8')
  const memory = new Map([['user_id','alice']]), requests = []
  const localStorage = {getItem:key=>memory.get(key), setItem:(key,value)=>memory.set(key,value)}
  const api = runInNewContext(source.replace(/^import .*$/gm,'').replace(/^export /gm,'') +
    '\n;({entries,context,recoverEntry,restoreAutoDraft,currentStore,flush})', {
    ...scope,...store,withoutBusinessNumbers,localStorage,performance,
    reactive:value=>value, setTimeout:()=>0, clearTimeout:()=>{}, queueCloudDraft:()=>{},
    readCloudDraft:()=>new Promise(resolve=>requests.push(resolve)),
    document:{title:'小量新增'},location:{pathname:'/translation-details',hash:''},
  })
  const model = {id:'',parentProjectId:'A',subOrderNo:'A.001',customerRequirementProfessional:'A要求'}
  const entry = { kind:'form', owner:'alice', vm:{
    $el:{nodeType:1,isConnected:true,getClientRects:()=>[1],closest:()=>null},
    $props:{model},$attrs:{},$options:{name:'AppForm'},
  }}
  api.entries.add(entry)
  return {api,entry,model,requests,memory}
}

test('同一弹窗切换母单，旧云端响应、旧键和伪装成新键的异单内容均不恢复', async () => {
  const {api,entry,model,requests} = harness()
  const first = {...api.context(entry),data:{...model}}
  const pending = api.recoverEntry(entry)
  Object.assign(model,{parentProjectId:'B',subOrderNo:'B.001',customerRequirementProfessional:'B要求'})
  const second = api.context(entry)
  const next = api.recoverEntry(entry)
  requests[0]({payload:first})
  requests[1]({payload:{...second,data:first.data}})
  await Promise.all([pending,next])
  assert.equal(api.currentStore().get(second.id),undefined)
  api.currentStore().save(first)
  assert.equal(api.restoreAutoDraft(first.id),false)
  api.currentStore().save({...second,data:first.data})
  assert.equal(api.restoreAutoDraft(second.id),false)
  assert.equal(model.customerRequirementProfessional,'B要求')
  assert.equal(model.parentProjectId,'B')
})

test('本单恢复保留最新预留编号，延迟写入不会污染下一单', () => {
  const {api,entry,model} = harness()
  const info = api.context(entry)
  api.currentStore().save({...info,data:{...model,subOrderNo:'A.099',customerRequirementProfessional:'本单草稿'}})
  assert.equal(api.restoreAutoDraft(info.id),true)
  assert.equal(model.subOrderNo,'A.001')
  assert.equal(model.customerRequirementProfessional,'本单草稿')
  entry.contextId=info.id
  model.parentProjectId='B'
  api.flush()
  assert.equal(api.currentStore().get(api.context(entry).id),undefined)
})

test('账号切换后不接收前一账号的云端响应',async()=>{
  const {api,entry,model,requests,memory}=harness()
  const pending=api.recoverEntry(entry)
  memory.set('user_id','bob')
  entry.owner='bob'
  requests[0]({payload:{...api.context(entry),data:{...model,customerRequirementProfessional:'旧账号'}}})
  await pending
  assert.equal(model.customerRequirementProfessional,'A要求')
})

test('A → B → A 时只接受最后一次同单云端请求，错误的本机草稿不阻塞恢复', async () => {
  const {api,entry,model,requests}=harness()
  const info=api.context(entry)
  api.currentStore().save({...info,data:{...model,parentProjectId:'B'}})
  const first=api.recoverEntry(entry)
  model.parentProjectId='B'
  const second=api.recoverEntry(entry)
  model.parentProjectId='A'
  const third=api.recoverEntry(entry)
  const remote = text => ({payload:{...info,data:{...model,customerRequirementProfessional:text}}})
  requests[0](remote('过期响应'))
  requests[1]({})
  await Promise.all([first,second])
  assert.equal(model.customerRequirementProfessional,'A要求')
  requests[2](remote('当前草稿'))
  await third
  assert.equal(model.customerRequirementProfessional,'当前草稿')
})
