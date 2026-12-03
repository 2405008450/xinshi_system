import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import { CONVERSATION_NOTIFICATION_TYPES, isSystemNotification } from '../src/utils/notificationChannels.js'
function setup(config){
 const restore=typeof config==='function'?config:()=>{}
 if(typeof config==='function')config=undefined
 const requests=[],counts=[],options=[],timers=new Map(),watches=new Map(),events=new Map()
 let serial=0,mount,poll
 const source=readFileSync(new URL('../src/composables/useChatRequestNotifications.js',import.meta.url),'utf8').split('\n').filter(line => !line.startsWith('import ')).join('\n').replace('export function useChatRequestNotifications','function useChatRequestNotifications')+'\nuseChatRequestNotifications(config)'
 const feed=runInNewContext(source,{
  CONVERSATION_NOTIFICATION_TYPES,isSystemNotification,config,
  useFilterSession:(_scope,state)=>restore(state),
  ref:value=>({value}),reactive:value=>value,computed:fn=>({get value(){return fn()}}),
  onMounted:fn=>{mount=fn},onBeforeUnmount:()=>{},subscribe:(type,fn)=>{events.set(type,fn);return()=>{}},
  watch:(source,fn)=>watches.set(source,fn),
  createCoalescedRefresh:(run,{visible})=>({schedule:()=>visible()?run():Promise.resolve(),stop(){}}),
  createVisiblePolling:({task})=>{poll=task;return{start(){},stop(){}}},
  localStorage:{getItem:()=> 'qa-token'},AbortController,CustomEvent:class{},
  document:{visibilityState:'visible'},
  window:{dispatchEvent:()=>{},addEventListener:(type,fn)=>events.set(type,fn),setInterval:()=>1,clearInterval:()=>{}},
  setTimeout:fn=>{timers.set(++serial,fn);return serial},clearTimeout:id=>timers.delete(id),
  getNotificationPage:(params,config)=>new Promise(resolve=>requests.push({params,signal:config.signal,resolve})),
  getNotificationFilterOptions:async params=>{options.push(params);return{}},
  getUnreadNotificationCount:(params)=>{counts.push(params);return Promise.resolve({count:7})},markNotificationRead:async()=>({}),
 })
 return{feed,requests,counts,options,timers,mount,poll:()=>poll(),events,
  setActive:value=>{config.active.value=value;watches.get(config.active)(value)}}
}
const flush=async()=>{await Promise.resolve();await Promise.resolve();await Promise.resolve()}
test('组合筛选传给服务端，未读徽标查询不带搜索条件',async()=>{
 const {feed,requests,counts}=setup()
 feed.filters.keyword='Alpha RR-007';feed.filters.notificationType='chat_summary';feed.filters.readStatus='unread';feed.filters.senderUserId='sender';feed.filters.executionStatus='completed';feed.page.value=4
 const work=feed.query();assert.equal(requests[0].params.skip,0);assert.equal(requests[0].params.keyword,'Alpha RR-007');assert.equal(requests[0].params.read_status,'unread')
 assert.equal(counts[0].keyword,undefined);assert.equal(counts[0].notification_type,undefined)
 assert.equal(requests[0].params.sender_user_id,'sender');assert.equal(requests[0].params.execution_status,'completed')
 requests[0].resolve({items:[{id:'one'}],total:1});await work
 assert.equal(feed.total.value,1);assert.equal(feed.unread.value,7)
})

test('铃铛关闭时网络事件和轮询不会查询通知分页或筛选项',async()=>{
 const {requests,counts,options,mount,poll,events,setActive}=setup({channel:'system',active:{value:false},trackUnread:{value:false}})
 mount()
 poll()
 events.get('snapshot')()
 events.get('notification')({notification:{notification_type:'attendance_leave'}})
 events.get('focus')()
 assert.deepEqual([requests.length,options.length,counts.length],[0,0,0])
 setActive(true)
 assert.deepEqual([requests.length,options.length,counts.length],[1,1,0])
 setActive(false)
 assert.equal(requests[0].signal.aborted,true)
 events.get('business-notifications-changed')()
 poll()
 assert.deepEqual([requests.length,options.length,counts.length],[1,1,0])
 requests[0].resolve({items:[],total:0})
})

test('工作区展示其他页签时只校对通知角标',()=>{
 const {requests,counts,options,mount,poll}=setup({active:{value:false},trackUnread:{value:true}})
 mount()
 poll()
 assert.equal(requests.length,0)
 assert.equal(options.length,0)
 assert.equal(counts.length,2)
 assert.deepEqual(Array.from(counts[0].notification_types),[...CONVERSATION_NOTIFICATION_TYPES,'meeting_invitation','meeting_task'])
})

test('未读查询按账号和筛选范围合并在途请求',async()=>{
 let token='first'
 const requests=[]
 const source=readFileSync(new URL('../src/api/notifications.js',import.meta.url),'utf8').replace(/^import .*$/gm,'').replaceAll('export const','const')
 const count=runInNewContext(source+'\ngetUnreadNotificationCount',{
  api:{get:(_,config)=>new Promise(resolve=>requests.push({params:config.params,resolve}))},
  notificationAcknowledgements:{actor:()=> 'person'},
  localStorage:{getItem:()=>token},
 })
 const system=count({channel:'system'})
 assert.equal(count({channel:'system'}),system)
 const business=count({channel:'business'})
 token='second'
 const nextSession=count({channel:'system'})
 assert.equal(requests.length,3)
 requests.forEach(request=>request.resolve({count:1}))
 await Promise.all([system,business,nextSession])
 const nextPoll=count({channel:'system'})
 assert.equal(requests.length,4)
 requests[3].resolve({count:2})
 await nextPoll
})
test('输入400ms后查询，清空立即查询；取消旧请求并拒绝旧响应覆盖',async()=>{
 const {feed,requests,timers}=setup()
 const original=feed.refresh();feed.filters.keyword='new';feed.keywordInput()
 assert.equal(requests[0].signal.aborted,true);assert.equal(requests.length,1);assert.equal(timers.size,1)
 const callback=[...timers.values()][0];timers.clear();callback()
 assert.equal(requests.length,2);assert.equal(requests[1].params.keyword,'new')
 feed.filters.keyword='';feed.keywordInput();assert.equal(requests.length,3);assert.equal(requests[1].signal.aborted,true)
 requests[2].resolve({items:[{id:'latest'}],total:1});await flush()
 requests[0].resolve({items:[{id:'old'}],total:50});requests[1].resolve({items:[{id:'older'}],total:20});await original;await flush()
 assert.equal(feed.items.value[0].id,'latest');assert.equal(feed.total.value,1)
})
test('翻页保持筛选，重置清空全部条件并回到第一页',async()=>{
 const {feed,requests}=setup();feed.filters.keyword='编号';feed.filters.readStatus='read'
 const initial=feed.query();requests[0].resolve({items:[],total:90});await initial
 feed.page.value=2;const next=feed.pageChanged();assert.equal(requests[1].params.skip,feed.pageSize.value);assert.equal(requests[1].params.keyword,'编号')
 requests[1].resolve({items:[],total:90});await next
 const reset=feed.reset();assert.equal(requests[2].params.skip,0);assert.equal(requests[2].params.keyword,undefined);assert.equal(requests[2].params.read_status,'all')
 requests[2].resolve({items:[],total:0});await reset
})

test('返回通知界面后首次加载使用恢复的条件，而不是只回显输入框',async()=>{
 const {feed,requests}=setup(({filters,page})=>{filters.keyword='已保存分类';filters.category='invoice';page.value=2})
 const task=feed.refresh();assert.equal(requests[0].params.keyword,'已保存分类');assert.equal(requests[0].params.category,'invoice');assert.equal(requests[0].params.skip,feed.pageSize.value)
 requests[0].resolve({items:[],total:90});await task
})
