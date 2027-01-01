import {serviceFeePayload} from '../src/utils/additionalServiceFees.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import {ref} from 'vue'
const source=readFileSync(new URL('../src/views/project/translation/CustomerFinance.vue',import.meta.url),'utf8')

test('已保存的母订单和子订单均调用同一个价格与付款编辑入口',async()=>{
  for(const child of [false,true]){
    const calls=[],parent={id:'root'},target=child?{id:'child'}:parent
    const ctx={isCertificateClient:()=>false,openEditor:async row=>{calls.push(row);return true},documentParent:ref(null),projectFormTarget:ref(null)}
    vm.createContext(ctx)
    vm.runInContext(source.slice(source.indexOf('async function openForForm('),source.indexOf('async function saveLocalFinance()')),ctx)
    await ctx.openForForm(target,parent)
    assert.equal(calls.length,1)
    assert.equal(calls[0].id,target.id)
    assert.equal(calls[0].rootId,'root')
    assert.equal(ctx.projectFormTarget.value.id,target.id)
  }
})

test('新增项目保存后补存客户说明和参考价，使用新生成收费项ID',async()=>{
  const target={},pendingFormFinance=new WeakMap(),calls=[]
  pendingFormFinance.set(target,{pricingMode:'metric',prices:[{amount:0.2,referenceId:'reference'}],customerExplanation:'给客户的说明'})
  const ctx={serviceFeePayload,notifyCustomerFinanceHistory:()=>{},pendingFormFinance,getCustomerFinanceProject:async()=>({version:'v1',item:{id:'new-root',prices:[{id:'new-charge'}],children:[]}}),ratePayload:row=>row,saveCustomerFinanceTable:async(id,data)=>calls.push({id,data})}
  vm.createContext(ctx)
  vm.runInContext(source.slice(source.indexOf('async function persistForForm('),source.indexOf('async function openForForm(')),ctx)
  await ctx.persistForForm(target,{id:'new-root'})
  assert.equal(calls[0].id,'new-root')
  assert.equal(calls[0].data.customer_explanation,'给客户的说明')
  assert.equal(calls[0].data.prices[0].id,'new-charge')
  assert.equal(calls[0].data.prices[0].referenceId,'reference')
  assert.equal(pendingFormFinance.has(target),false)
})


const readView=path=>readFileSync(new URL('../src/'+path,import.meta.url),'utf8')
const business=readView('views/project/BusinessFinance.vue')
function businessEntry(module,api,listed=[]){
  const ctx=vm.createContext({ref,module:ref(module),api,rows:ref(listed),flattenFinance:items=>items,
    inlineRates:{commit:async row=>{assert.ok(row.payload)},stateFor:()=>({})},
    actionRow:ref(null),allowClose:async()=>true,AbortController,opened:[],
    populateEditor:row=>ctx.opened.push(row)})
  const section=(start,end)=>business.slice(business.indexOf(start),business.indexOf(end,business.indexOf(start)))
  vm.runInContext(section('async function open(action','const salaryGroupVisible')+
    section('let editRequest','onBeforeUnmount(cancelEditRequest)')+
    section('async function switchDispatchOrder','function populateEditor'),ctx)
  return ctx
}

test('连续打开同一订单只请求一次，切换订单后忽略过期响应',async()=>{
  const pending=[]
  const ctx=businessEntry('annotation',{get:(path,{signal})=>new Promise(resolve=>pending.push({path,signal,resolve}))})
  const a=ctx.edit({id:'first'})
  await ctx.edit({id:'first'})
  assert.equal(pending.length,1)
  assert.equal(pending[0].signal.aborted,false)
  const b=ctx.edit({id:'second'})
  assert.ok(pending[0].signal.aborted)
  pending[1].resolve({id:'second'})
  pending[0].resolve({id:'first'})
  await Promise.all([a,b])
  assert.deepEqual(ctx.opened,[{id:'second'}])
})

for(const module of ['annotation','recruitment']){
  test(module+' 的财务表及外部入口都以相同订单的最新详情打开，新增草稿保持本地',async()=>{
    const listed={id:'saved',payload:{rates:[]},revision:1,settlement_mode:'monthly'}
    const latest={...listed,revision:2}
    const api={get:async path=>{assert.equal(path,'/business-finance/'+module+'/project/saved');return latest}}
    const table=businessEntry(module,api,[listed]),external=businessEntry(module,api)
    await table.open('edit',listed)
    await external.open('edit',{id:'saved'})
    assert.equal(table.opened[0],latest)
    assert.equal(external.opened[0],latest)
    const draft={payload:{rates:[]}}
    await external.open('edit',draft)
    assert.equal(external.opened[1],draft)
  })
}

test('招聘外派按指定子单读取，取消放弃未保存的修改时保持当前单据',async()=>{
  const ctx=businessEntry('recruitment',{get:async path=>({id:path.split('/').pop()})})
  await ctx.switchDispatchOrder('child')
  ctx.allowClose=async()=>false
  await ctx.switchDispatchOrder('parent')
  assert.deepEqual(ctx.opened,[{id:'child'}])
  ctx.allowClose=async()=>true
  await ctx.switchDispatchOrder('parent')
  assert.equal(ctx.opened[1].id,'parent')
})

test('口译只有新建时暂存，已有项目直接走财务详情保存',()=>{
  const view=readView('views/project/interpretation/InterpretationProjectDetails.vue')
  const entries=view.match(/<InterpretationFinanceEditor[^>]+\/>/g)
  assert.equal(entries.length,2)
  for(const entry of entries){
    assert.ok(entry.includes(':defer-save="!form.id"'))
    assert.ok(entry.includes(':pending="form.id ? null : form.financeDraft"'))
  }
  assert.ok(view.includes('!form.id && form.financeDraft'))
})

test('已保存笔译项目的证件类型、工作量及价格不受项目编辑草稿覆盖',async()=>{
  const ctx=vm.createContext({openEditor:async()=>true,isCertificateClient:()=>true,documentParent:ref(null),projectFormTarget:ref(null)})
  vm.runInContext(source.slice(source.indexOf('async function openForForm('),source.indexOf('async function saveLocalFinance()')),ctx)
  const target={id:'saved',wordCountMatrix:{pending:true}}
  await ctx.openForForm(target,target,'身份证')
  assert.equal(ctx.projectFormTarget.value.id,'saved')
})
