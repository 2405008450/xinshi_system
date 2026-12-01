import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import {reconcileReportDrafts} from '../src/utils/workReportDraftSync.js'

test('云端版本冲突可安全恢复：共同版本合并、取消不丢、期间再编辑阻止旧结果写入',async()=>{
 const row=(key,text=key)=>({progress_content:text,display_metadata:{_feedback_key:key}})
 const payload=items=>({report_date:'2026-12-01',items,unfinished_tasks:[]})
 const initial=payload([row('base')]),local=payload([row('base'),row('local')])
 let server={payload:initial,revision:1},posts=0
 const store=new Map()
 globalThis.localStorage={getItem:key=>key==='user_id'?'owner':store.get(key)||null,setItem:(key,value)=>store.set(key,value),removeItem:key=>store.delete(key)}
 globalThis.__conflictHarness={setTimeout:()=>1,clearTimeout:()=>{},api:{
  get:async()=>structuredClone(server),
  post:async(_url,{drafts})=>{posts++;return drafts.map(entry=>{if(entry.revision!==server.revision)return {...entry,conflict:true,revision:server.revision};server={payload:entry.payload,revision:server.revision+1};return {...entry,revision:server.revision}})}
 }}
 let source=await readFile(new URL('../src/utils/cloudDrafts.js',import.meta.url),'utf8')
 source=source.replace("import {reactive} from 'vue'",'const reactive=value=>value').replace("import api from '@/api/index'",'const {api,setTimeout,clearTimeout}=globalThis.__conflictHarness').replace("'./autoDraftStore.js'",JSON.stringify(new URL('../src/utils/autoDraftStore.js',import.meta.url).href))
 try{
  const queue=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))
  await queue.readCloudDraft('work-report','2026-12-01')
  server={payload:payload([row('base'),row('remote')]),revision:2}
  await assert.rejects(queue.saveCloudDraft('work-report','2026-12-01',local),/另一窗口/)
  queue.queueCloudDraft('work-report','2026-12-01',local)
  assert.equal(queue.cloudDraftStatus('work-report','2026-12-01').state,'conflict')
  await assert.rejects(queue.recoverCloudDraft('work-report','2026-12-01',()=>{throw new Error('cancel')}),/cancel/)
  assert.equal(posts,1)
  const merged=await queue.recoverCloudDraft('work-report','2026-12-01',({base,local,remote})=>{
   assert.deepEqual(base,initial)
   return reconcileReportDrafts(base,local,remote).draft
  })
  assert.deepEqual(merged.items,[row('base'),row('local'),row('remote')])
  assert.deepEqual(server.payload,merged)
  assert.equal(queue.cloudDraftState.pending,0)
  assert.equal(queue.cloudDraftStatus('work-report','2026-12-01').error,'')
  server={payload:payload([row('base','另一处修改')]),revision:4}
  await assert.rejects(queue.saveCloudDraft('work-report','2026-12-01',payload([row('base','本机修改')])),/另一窗口/)
  const before=posts
  await assert.rejects(queue.recoverCloudDraft('work-report','2026-12-01',({local})=>{
   queue.queueCloudDraft('work-report','2026-12-01',payload([row('base','核对时又编辑')]))
   return local
  }),/又有变化/)
  assert.equal(posts,before)
  server={payload:null,revision:5}
  await assert.rejects(queue.recoverCloudDraft('work-report','2026-12-01',()=>assert.fail('不能复活已清除草稿')),/草稿已清除/)
  assert.equal(posts,before)
 }finally{delete globalThis.__conflictHarness;delete globalThis.localStorage}
})

test('尚未读取云端版本时主动清空，也会清除已有草稿而不是误报冲突',async()=>{
 const storage=new Map(),writes=[];let failWrites=false,server={payload:{form:{projectName:'已保存项目旧草稿'}},revision:7,updated_at:null}
 globalThis.localStorage={getItem:key=>key==='user_id'?'owner':storage.get(key)||null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)}
 globalThis.__clearDraftHarness={api:{get:async()=>({...server}),post:async(_url,{drafts})=>{if(failWrites)throw new Error('offline');return drafts.map(draft=>{writes.push(draft);server={...server,payload:draft.payload,revision:server.revision+1};return {...draft,revision:server.revision,updated_at:null}})}},setTimeout:()=>1,clearTimeout:()=>{}}
 let source=await readFile(new URL('../src/utils/cloudDrafts.js',import.meta.url),'utf8')
 source=source.replace("import {reactive} from 'vue'",'const reactive=value=>value').replace("import api from '@/api/index'",'const {api,setTimeout,clearTimeout}=globalThis.__clearDraftHarness').replace("'./autoDraftStore.js'",JSON.stringify(new URL('../src/utils/autoDraftStore.js',import.meta.url).href))
 try{
  const queue=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))
  queue.clearCloudDraft('form:translation-project','create')
  await new Promise(resolve=>setImmediate(resolve))
  await queue.flushCloudDrafts()
  assert.equal(writes.length,1)
  assert.equal(writes[0].revision,7)
  assert.equal(writes[0].payload,null)
  assert.equal((await queue.readCloudDraft('form:translation-project','create')).payload,null)
  assert.equal(queue.cloudDraftState.error,'')
  // 删除同步失败时也要保留本机清除标记，不能重新恢复旧内容。
  server={payload:{form:{projectName:'离线时仍须清空'}},revision:7,updated_at:null};failWrites=true
  queue.clearCloudDraft('form:translation-project','offline-create')
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal((await queue.readCloudDraft('form:translation-project','offline-create')).payload,null)
  failWrites=false;await queue.flushCloudDrafts()
  assert.equal(server.payload,null)
  // 普通新内容仍保留冲突保护，只有主动清除允许删除旧草稿。
  server={payload:{form:{projectName:'另一窗口的内容'}},revision:9,updated_at:null}
  const before=writes.length
  queue.queueCloudDraft('form:translation-project','other-create',{form:{projectName:'本机新内容'}})
  await queue.flushCloudDrafts()
  assert.equal(writes.length,before)
  assert.equal(queue.cloudDraftStatus('form:translation-project','other-create').state,'conflict')
  await assert.rejects(queue.saveCloudDraft('form:translation-project','other-create',{form:{projectName:'本机新内容'}}),/另一份草稿/)
  await queue.readCloudDraft('work-report','manual-save')
  failWrites=true
  await assert.rejects(queue.saveCloudDraft('work-report','manual-save',{items:[{progress_content:'未选类型的草稿'}]}),/offline/)
  assert.equal(queue.cloudDraftState.pending,2)
  failWrites=false
  await queue.saveCloudDraft('work-report','manual-save',{items:[{progress_content:'未选类型的草稿'}]})
  assert.equal(server.payload.items[0].progress_content,'未选类型的草稿')
 }finally{delete globalThis.__clearDraftHarness;delete globalThis.localStorage}
})

test('云端合并队列去重、限制批次，慢请求中继续编辑不丢失且不并发',async()=>{
 const records=new Map(),timers=new Map(),sizes=[];let timerId=0,calls=0,active=0,maxActive=0,release
 const harness={setTimeout:(fn,delay)=>{timers.set(++timerId,{fn,delay});return timerId},clearTimeout:id=>timers.delete(id),api:{
  get:async(_url,{params})=>({...params,payload:null,revision:0,updated_at:null}),
  post:async(_url,{drafts})=>{calls++;sizes.push(drafts.length);active++;maxActive=Math.max(maxActive,active);await new Promise(done=>{release=done});const result=drafts.map(item=>{const old=records.get(item.key);const row={namespace:item.namespace,key:item.key,revision:(old?.revision||0)+1,updated_at:'2026-10-31T08:00:00+08:00'};records.set(item.key,{...row,payload:item.payload});return row});active--;return result}
 }}
 globalThis.__draftHarness=harness;globalThis.localStorage={getItem:()=> 'owner'}
 let source=await readFile(new URL('../src/utils/cloudDrafts.js',import.meta.url),'utf8')
 source=source.replace("import {reactive} from 'vue'",'const reactive=value=>value')
 source=source.replace("import api from '@/api/index'",'const {api,setTimeout,clearTimeout}=globalThis.__draftHarness')
 source=source.replace("'./autoDraftStore.js'",JSON.stringify(pathToFileURL(resolve('frontend/src/utils/autoDraftStore.js')).href))
 try{
  const queue=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))
  await queue.readCloudDraft('work-report','day')
  queue.queueCloudDraft('work-report','day',{content:'first'})
  queue.queueCloudDraft('work-report','day',{content:'first'})
  queue.queueCloudDraft('work-report','day',{content:'latest'})
  assert.equal(timers.size,1)
  assert.equal([...timers.values()][0].delay,3000)
  const first=queue.flushCloudDrafts();await Promise.resolve()
  assert.equal(calls,1)
  queue.queueCloudDraft('work-report','day',{content:'edited during request'})
  await queue.flushCloudDrafts();assert.equal(calls,1)
  const manualSave=queue.saveCloudDraft('work-report','day',{content:'edited during request'})
  release();await first
  await Promise.resolve();release();await manualSave
  assert.equal(maxActive,1)
  assert.equal(queue.cloudDraftRevision('work-report','day'),2)
  assert.equal(records.get('day').payload.content,'edited during request')
  assert.equal(queue.cloudDraftState.pending,0)
  queue.queueCloudDraft('work-report','day',{content:'edited during request'})
  await queue.flushCloudDrafts();assert.equal(calls,2)
  for(let index=0;index<25;index++){await queue.readCloudDraft('global',String(index));queue.queueCloudDraft('global',String(index),{content:index})}
  const third=queue.flushCloudDrafts();await Promise.resolve();release();await third
  assert.equal(sizes.at(-1),20);assert.equal(queue.cloudDraftState.pending,5)
  const fourth=queue.flushCloudDrafts();await Promise.resolve();release();await fourth
  assert.equal(sizes.at(-1),5);assert.equal(queue.cloudDraftState.pending,0);assert.equal(maxActive,1)
 }finally{delete globalThis.__draftHarness;delete globalThis.localStorage}
})
