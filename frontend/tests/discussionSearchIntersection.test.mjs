import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const source=readFileSync(new URL('../src/components/chat/DiscussionConversation.vue',import.meta.url),'utf8')
const params=source.slice(source.indexOf('function searchParams()'),source.indexOf('function resetSearchFilters()'))
const refresh=source.slice(source.indexOf('async function refresh('),source.indexOf('async function loadEarlier('))
function harness(request=async()=>({items:[{id:'2'}],hasMore:false})){
 const calls=[],value=v=>({value:v})
 const context={props:{active:true},disposed:false,searchTimer:undefined,controller:undefined,earlierController:undefined,requestVersion:0,pendingFilterReset:false,
  loading:value(false),loadingEarlier:value(false),keyword:value('现场'),favoritesOnly:value(true),searchKind:value('media'),searchSender:value('person-a'),searchDates:value(['2026-11-26','2026-11-27']),searchFormats:value(['bold']),searchFiltering:value(true),
  messages:value([{id:'1'}]),replyTo:value(null),pendingNew:value(false),storageReady:value(false),error:value(''),hasEarlier:value(false),
  AbortController,window:{setTimeout,clearTimeout},emit:()=>{},base:'discussions/room',atBottom:()=>true,goBottom:async()=>{},
  messageFreshness:{invalidate(){},begin:()=>()=>{}},cancelLocate:()=>{},messageScroller:{stop:()=>{},isLocating:()=>false},resumeQueue:()=>{},
  chatRequest:async(url,options)=>{calls.push({url,params:options.params});return request()},
 }
 context.merge=rows=>context.messages.value.push(...rows)
 context.lastRealMessageId=()=>context.messages.value.at(-1)?.id
 const api=runInNewContext(`${params}\n${refresh}\n;({refresh,searchParams})`,context)
 return {context,calls,...api}
}

test('一次查询同时携带类型、人员、起止日期、关键词、格式及收藏条件',async()=>{
 const h=harness();await h.refresh(true)
 assert.equal(h.context.error.value,'')
 assert.deepEqual(JSON.parse(JSON.stringify(h.calls[0].params)),{keyword:'现场',favorites_only:true,kind:'media',format_filters:'bold',sender_user_id:'person-a',start_date:'2026-11-26',end_date:'2026-11-27'})
 assert.deepEqual(Array.from(h.context.messages.value,row=>row.id),['2'])
})
test('条件已变化但响应刚到达时，不能追加旧条件结果',async()=>{
 let finish;const h=harness(()=>new Promise(resolve=>finish=resolve))
 const pending=h.refresh(true);h.context.searchSender.value='person-b';finish({items:[{id:'old-person'}]});await pending
 assert.equal(h.context.messages.value.length,0)
})
test('普通轮询不追加到筛选快照，手动查询仍能刷新当前组合条件',async()=>{
 const h=harness();await h.refresh();assert.equal(h.calls.length,0)
 await h.refresh(true);assert.equal(h.calls.length,1)
})
