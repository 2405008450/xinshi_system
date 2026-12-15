import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const source=readFileSync(new URL('../src/views/project/translation/ProjectDetails.vue',import.meta.url),'utf8')
const code=source.slice(source.indexOf('const subOrderLoads = new Map()'),source.indexOf('watch(visibleSubOrderColumnKeys,'))
function setup() {
  const row={id:'parent',listProjection:true}, calls=[],pending=[]
  const state={requestSequence:1,requestController:new AbortController(),localStorage:{getItem:()=> 'qa'},
    visibleSubOrderColumnKeys:{value:['status']},tableData:{value:[row]},
    readCertificateRows:load=>load(),canReadProjectFiles:false,isCertificateClient:()=>false,
    getLocalizedErrorMessage:()=> '失败',
    getProjectListChildren:(id,fields,config)=>{
      calls.push({id,fields,config});return new Promise((resolve,reject)=>pending.push({resolve,reject}))
    }}
  return {state,row,calls,pending,load:runInNewContext(`${code};ensureListSubOrders`,state)}
}
test('只在展开时请求，同一字段组合并发去重，重复展开复用本次明细',async()=>{
  const h=setup()
  assert.equal(h.calls.length,0)
  const first=h.load(h.row),second=h.load(h.row)
  assert.equal(h.calls.length,1);assert.equal(h.row.subOrdersLoading,true)
  h.pending[0].resolve([{id:'child'}]);await Promise.all([first,second])
  assert.equal(h.row.subOrders[0].id,'child');assert.equal(h.row.subOrdersLoading,false)
  await h.load(h.row);assert.equal(h.calls.length,1)
})
test('补取新列时旧字段响应不能覆盖新明细',async()=>{
  const h=setup(), first=h.load(h.row)
  h.state.visibleSubOrderColumnKeys.value=['status','languagePair']
  const second=h.load(h.row)
  h.pending[1].resolve([{id:'new',languagePair:'中文→英语'}]);await second
  h.pending[0].resolve([{id:'old'}]);await first
  assert.equal(h.row.subOrders[0].id,'new')
  assert.notEqual(h.calls[0].fields,h.calls[1].fields)
})
test('翻页或主列表刷新后旧子订单响应不写回新列表',async()=>{
  const h=setup(), task=h.load(h.row)
  h.state.requestSequence++
  h.pending[0].resolve([{id:'old'}]);await task
  assert.equal(h.row.subOrders,undefined)
})
test('过期字段请求失败不覆盖当前成功状态',async()=>{
  const h=setup(), first=h.load(h.row)
  h.state.visibleSubOrderColumnKeys.value=['languagePair']
  const second=h.load(h.row)
  h.pending[1].resolve([{id:'new'}]);await second
  h.pending[0].reject(new Error('old'));await first
  assert.equal(h.row.subOrdersError,'')
})
