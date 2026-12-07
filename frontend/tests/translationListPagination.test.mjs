import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const source=readFileSync(new URL('../src/views/project/translation/ProjectDetails.vue',import.meta.url),'utf8')
const code=source.slice(source.indexOf('let searchTimer = null'),source.indexOf('const hasActiveListFilters ='))
function setup(load, page=1, cache=null) {
  const calls=[],state={
    props:{editorOnly:false},loading:{value:false},listRefreshing:{value:false},
    pagination:{page,limit:20,total:2000},tableData:{value:[{id:'previous'}]},
    sortMode:{value:'order_no_desc'},buildFilterParams:()=>({keyword:'1119-011'}),
    listFields:{value:'orderNo,sourceFileName'},isProjectExpanded:()=>false,ensureListSubOrders:()=>{},
    listResultTicket:(_key,params)=>({read:()=>cache,write:()=>{}}),
    getProjectPage:(params,config)=>{calls.push({...params});return load(params,config)},
    normalizeProject:row=>row,linkSavedCollection:(_raw,rows)=>rows,
    getSubOrderCount:()=>0,defaultExpandSubOrders:{value:false},expandedProjectIds:{value:[]},
    ElMessage:{error:message=>{throw new Error(message)}},getLocalizedErrorMessage:()=>'',AbortController,
  }
  state.syncPagination=(current,total)=>Object.assign(state.pagination,{page:current,total})
  return {...state,calls,fetch:runInNewContext(`${code};fetchData`,state)}
}
test('第50页缩小为一条记录后，使用相同条件回到第1页获取结果', async () => {
  const h=setup(async params=>params.skip?{items:[],total:1}:{items:[{id:'match'}],total:1},50)
  await h.fetch()
  assert.deepEqual(h.calls.map(row=>row.skip),[980,0])
  assert.equal(h.calls[0].keyword,h.calls[1].keyword)
  assert.equal(h.pagination.page,1);assert.equal(h.pagination.total,1)
  assert.equal(h.tableData.value[0].id,'match')
})
test('后续页空结果即使统计暂未收敛，也回到首个有效页面', async () => {
  const h=setup(async params=>({items:params.skip?[]:[{id:'first'}],total:100}),3)
  await h.fetch()
  assert.equal(h.pagination.page,1);assert.equal(h.tableData.value[0].id,'first')
})
test('上一请求迟到不会覆盖最新列表与总数', async () => {
  const pending=[]
  const h=setup(()=>new Promise(resolve=>pending.push(resolve)))
  const first=h.fetch(),second=h.fetch()
  pending[1]({items:[{id:'new'}],total:1});await second
  pending[0]({items:[{id:'old'}],total:1000});await first
  assert.equal(h.tableData.value[0].id,'new');assert.equal(h.pagination.total,1)
})

test('字段组合进入缓存参数，切换字段后旧响应不能覆盖新列数据', async () => {
  const pending=[]
  const h=setup(()=>new Promise(resolve=>pending.push(resolve)))
  const first=h.fetch()
  h.listFields.value='clientFeedback,orderNo'
  const second=h.fetch()
  assert.notEqual(h.calls[0].fields,h.calls[1].fields)
  pending[1]({items:[{id:'same',clientFeedback:'最新反馈'}],total:1});await second
  pending[0]({items:[{id:'same'}],total:1});await first
  assert.equal(h.tableData.value[0].clientFeedback,'最新反馈')
})
