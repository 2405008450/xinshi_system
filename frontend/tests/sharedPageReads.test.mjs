import {test} from 'node:test'
import assert from 'node:assert/strict'
import {createSharedPageReads,invalidatePageReads} from '../src/utils/sharedPageReads.js'
import {createFinanceOrderViews} from '../src/utils/financeOrderViews.js'

const config=(extra={})=>({method:'get',url:'/projects',headers:{Authorization:'a'},...extra})
function setup(t){
  const calls=[]
  const reads=createSharedPageReads(c=>new Promise((resolve,reject)=>calls.push({c,resolve,reject})),
    c=>c.url+'?'+new URLSearchParams(c.params),()=>new Error('已取消'))
  t.after(reads.dispose)
  return {read:reads.request,calls}
}
test('同一查询共享在途请求，响应、表单对象和后续刷新相互独立',async t=>{
  const {read,calls}=setup(t)
  const first=config(),second=config()
  const a=read(first),b=read(second)
  await Promise.resolve()
  assert.equal(calls.length,1)
  calls[0].resolve({data:{items:[{key:1}]}})
  const [x,y]=await Promise.all([a,b])
  assert.equal(x.config,first)
  assert.equal(y.config,second)
  x.data.items[0].key=2
  assert.equal(y.data.items[0].key,1)
  const refresh=read(first)
  await Promise.resolve()
  assert.equal(calls.length,2)
  calls[1].resolve({data:'new'})
  await refresh
})
test('通知列表相同查询共享在途请求', async t => {
  const {read,calls}=setup(t)
  const a=read(config({url:'/notifications/',paramsSerializer:{indexes:null},params:{channel:'system',limit:10}}))
  const b=read(config({url:'/notifications/',paramsSerializer:{indexes:null},params:{channel:'system',limit:10}}))
  const other=read(config({url:'/notifications/',paramsSerializer:{indexes:null},params:{channel:'business',limit:10}}))
  await Promise.resolve()
  assert.equal(calls.length,2)
  for(const call of calls) call.resolve({data:[]})
  await Promise.all([a,b,other])
})
test('一个窗口退出不取消其他窗口，最后一个退出即中止底层请求',async t=>{
  const {read,calls}=setup(t)
  const a=new AbortController(),b=new AbortController()
  const first=read(config({signal:a.signal})), second=read(config({signal:b.signal}))
  await Promise.resolve()
  a.abort()
  await assert.rejects(first,/已取消/)
  assert.equal(calls[0].c.signal.aborted,false)
  b.abort()
  await assert.rejects(second,/已取消/)
  assert.equal(calls[0].c.signal.aborted,true)
  calls[0].resolve({data:'ignored'})
})
test('用户、参数、超时、保存前后、文件和写入请求不合并',async t=>{
  const {read,calls}=setup(t)
  const work=[read(config()),read(config({headers:{Authorization:'b'}})),read(config({params:{page:2}})),read(config({timeout:500}))]
  invalidatePageReads()
  work.push(read(config()),read(config({responseType:'blob'})),read(config({responseType:'blob'})),
    read(config({method:'post'})),read(config({method:'post'})))
  await Promise.resolve()
  assert.equal(calls.length,work.length)
  calls.forEach(c=>c.resolve({data:'ok'}))
  await Promise.all(work)
})
test('共享请求失败后每个订阅者收到独立错误，下一次可重试',async t=>{
  const {read,calls}=setup(t)
  const a=config(),b=config()
  const p=Promise.allSettled([read(a),read(b)])
  await Promise.resolve()
  calls[0].reject(Object.assign(new Error('offline'),{response:{status:503,data:{detail:'busy'}}}))
  const [x,y]=await p
  assert.notEqual(x.reason,y.reason)
  assert.equal(x.reason.config,a)
  assert.equal(y.reason.response.config,b)
  const retry=read(a)
  await Promise.resolve()
  calls[1].resolve({data:'ok'})
  assert.equal((await retry).data,'ok')
})
test('行内箭头和全部展开复用完整分支，不拼接被分页截断的子订单',t=>{
  globalThis.localStorage={getItem:()=>null}
  t.after(()=>delete globalThis.localStorage)
  const views=createFinanceOrderViews()
  const q={skip:0,limit:10,paginate_children:false,count_parent_orders:false}
  const all={...q,paginate_children:true,count_parent_orders:true,expand_all_orders:true}
  const one={...all,expand_all_orders:false,order_expansion_ids:['a']}
  const roots=['a','b'].map(id=>({id,childOrderCount:2,children:[]}))
  const page={items:roots,total:2}
  views.begin(q,false).save(page)
  assert.equal(views.begin(one,true).data,undefined)
  const items=roots.map(row=>({...row,children:[1,2].map(n=>({id:row.id+n,childOrderCount:0}))}))
  views.begin(all,true).save({paginationUnit:'child_orders',items,total:6})
  const partial=views.begin(one,true).data
  assert.equal(partial.total,4)
  assert.deepEqual(partial.items.map(x=>x.pageIndex),[1,4])
  assert.deepEqual(partial.items[0].children.map(x=>x.id),['a1','a2'])
  assert.equal(partial.items[1].children.length,0)
  assert.equal(views.begin({...all,order_expansion_ids:['b']},true).data.total,4)
  assert.equal(views.begin(q,true).data,page)
  views.begin(q,false).save(page)
  views.begin(all,true).save({paginationUnit:'child_orders',items:[{...items[0],children:items[0].children.slice(0,1)}]})
  assert.equal(views.begin(one,true).data,undefined)
})
test('切换母子订单复用当前窗口同条件同页，刷新、切换用户、权限和筛选后作废',t=>{
  const owner={user_id:'a'}
  globalThis.localStorage={getItem:k=>owner[k]}
  t.after(()=>delete globalThis.localStorage)
  const views=createFinanceOrderViews()
  const q={skip:0,limit:10,paginate_children:false,only_mine:true}
  const open={...q,paginate_children:true,expand_all_orders:true}
  views.begin(q,false).save('parents')
  views.begin(open,true).save('children')
  assert.equal(views.begin(q,true).data,'parents')
  assert.equal(views.begin(open,true).data,'children')
  assert.equal(views.begin({...open,skip:10},true).data,undefined)
  assert.equal(views.begin({...open,order_expansion_ids:['a']},true).data,undefined)
  const next=views.begin({...q,skip:10},false,true)
  assert.equal(next.same,true)
  assert.equal(views.begin(q,false,true).data,undefined)
  assert.equal(views.begin({...q,keyword:'new'},false,true).same,false)
  views.reset()
  assert.equal(views.begin(q,false,true).same,false)
  const late=views.begin(q,true)
  views.reset()
  late.save('old')
  assert.equal(views.begin(q,true).data,undefined)
  for(const change of [()=>{owner.user_id='b'},()=>{owner.user_roles='different'},()=>{q.keyword='changed'}]){
    views.begin(q,true).save('old')
    change()
    assert.equal(views.begin(q,true).data,undefined)
  }
  views.begin(q,true).save('old')
  assert.equal(views.begin(q,false).data,undefined)
})
