import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {chatLoadDeadline} from '../src/utils/chatLoadDeadline.js'
import {chatTileLayout} from '../src/utils/chatTiling.js'

const source=readFileSync(new URL('../src/components/chat/ChatConversation.vue',import.meta.url),'utf8')
function startup(start){
 const initializing={value:false},error={value:''};let searches=0,groups=0,timers=0
 const functions=source.slice(source.indexOf('function retryLoad()'),source.indexOf('onMounted(async () =>'))
 const api=runInNewContext(`let initialized=false,startupPending,startupController,syncTimer,disposed=false;${functions};({retryLoad,initializeConversation})`,{
  initializing,error,catchUpUnread:false,props:{projectId:'demo'},isDirect:{value:false},AbortController,
  annotationChatRequest:start,chatLoadDeadline:(task,c)=>chatLoadDeadline(task,c,10),
  loadGroup:async()=>{groups++},search:async()=>{searches++},resolveReady(){},detail:e=>e.message,
  locate:async()=>{},sync(){},scheduleRead(){},setInterval(){timers++;return 1},
 })
 return {api,loading:initializing,error,counts:()=>({searches,groups,timers})}
}
test('初始化失败结束加载，重试重新初始化而不是直接查询消息',async()=>{
 let calls=0;const h=startup(async()=>{if(++calls===1)throw new Error('暂时繁忙')})
 await h.api.initializeConversation()
 assert.equal(h.loading.value,false);assert.equal(h.error.value,'暂时繁忙')
 assert.equal(h.counts().searches,0)
 await h.api.retryLoad()
 assert.equal(calls,2);assert.equal(h.loading.value,false)
 assert.deepEqual(h.counts(),{searches:1,groups:1,timers:1})
 await h.api.retryLoad();assert.equal(calls,2);assert.equal(h.counts().searches,2)
})
test('同窗重复初始化合并，挂起请求超时后可恢复',async()=>{
 const h=startup(()=>new Promise(()=>{}))
 const first=h.api.initializeConversation(),second=h.api.initializeConversation()
 assert.equal(first,second);await first
 assert.equal(h.loading.value,false);assert.match(h.error.value,/超时/)
})
test('宽屏小窗六列瘦长，两个副本不再横向撑满屏幕',()=>{
 const six=chatTileLayout(6,'small',2560,1200)
 assert.equal(six.columns,6);assert.equal(six.rows,1);assert.equal(six.maxWidth,420)
 const two=chatTileLayout(2,'small',1920,1080)
 assert.equal(two.columns,2);assert.equal(two.maxWidth,420)
 const narrow=chatTileLayout(6,'small',1280,720)
 assert.equal(narrow.columns,3);assert.equal(narrow.rows,2)
})

test('打开会话优先定位首条未读，无未读才滚到底部，指定目标不抢定位', async () => {
  const body = source.slice(source.indexOf('async function search('), source.indexOf('async function loadEarlier('))
  for (const [boundary, scrollToBottom, expected] of [['b', true, 'b'], [null, true, 'bottom'], [null, false, '']]) {
    const ref = value => ({value})
    let position = '', params
    const unreadBoundary = ref(null), error = ref('')
    const search = runInNewContext(body + ';search', {
      initialized:false, disposed:false, generation:0, searchController:null, searchTimer:null,
      clearTimeout, AbortController, props:{projectId:'room'}, messageFreshness:{begin:()=>()=>{}},
      loading:ref(false), viewingHistory:ref(false), timelineReady:ref(false), hasEarlier:ref(false),
      messages:ref([]), visibleMessages:new Map(), unreadBoundary, error, detail:e=>e.message,
      chatLoadDeadline:fn=>fn(), request:async (_id, _path, options)=>{
        params=options.params
        return {items:[{id:'a',sequenceNo:1},{id:'b',sequenceNo:2}],firstUnreadId:boundary}
      },
      autoScroll:{pause(){}}, loadOutboxMessages:()=>[], outboxScope:()=>null, merge(){},
      nextTick:async()=>{}, positionUnread:()=>{position=unreadBoundary.value},
      bottom:async()=>{position='bottom'},
    })
    await search({scrollToBottom})
    assert.equal(error.value,'')
    assert.equal(Boolean(params.open_unread),scrollToBottom)
    assert.equal(position,expected)
  }
})
