import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { createCoalescedRefresh } from '../src/utils/coalescedRefresh.js'

const source=readFileSync(new URL('../src/composables/useChatMessageInteractions.js',import.meta.url),'utf8').replace(/^import .*\r?\n/gm,'').replace('export function','function')
function harness({available=true,failViews=false,waitForView}={}){
  const settled=[],calls=[],timers=new Map(),mounted=[],disposed=[],active={value:true}
  let observer,sequence=0,focused=true
  const document={visibilityState:'visible',hasFocus:()=>focused,addEventListener(){},removeEventListener(){}}
  const window={addEventListener(){},removeEventListener(){}}
  const setTimer = fn => { const id = ++sequence; timers.set(id, fn); return id }
  const api=runInNewContext(source+`;useChatMessageInteractions(options)`,{
    options:{projectId:{value:'project'},projectType:{value:'annotation'},messages:{value:[{id:'visible'},{id:'hidden'}]},active},
    computed:fn=>({get value(){return fn()}}),reactive:value=>value,ref:value=>({value}),watch(){},onMounted:fn=>mounted.push(fn),onBeforeUnmount:fn=>disposed.push(fn),
    document,window,AbortController,performance:{now:()=>1000},subscribe:()=>()=>{},
    setTimeout:setTimer,clearTimeout:id=>timers.delete(id),setInterval:()=>1,clearInterval(){},
    createCoalescedRefresh: (task, options) => createCoalescedRefresh(task, {
      ...options, setTimer: callback => setTimer(function refresh() { return callback() }),
      clearTimer: id => timers.delete(id),
    }),
    IntersectionObserver:class{constructor(callback,options){observer={callback,options}}observe(){}unobserve(){}disconnect(){}},
    settleViewedMessages:(kind,id,rows)=>settled.push({kind,id,rows}),
    chatRequest:async(path,options)=>{calls.push({path,options});if(waitForView&&path.endsWith('message-views'))await waitForView();if(failViews&&path.endsWith('message-views'))throw Error('failed');return path.endsWith('message-stats')?{viewsAvailable:available,items:[]}:{}},
  })
  mounted.forEach(fn=>fn())
  const run=async name=>{for(const [id,fn] of timers){if(fn.name===name){timers.delete(id);await fn();return}}}
  const expose=(id,ratio)=>observer.callback([{target:{dataset:{interactionMessageId:id}},isIntersecting:ratio>0,intersectionRatio:ratio}])
  return{api,calls,settled,observer,active,document,run,expose,setFocus:value=>{focused=value},dispose:()=>disposed.forEach(fn=>fn())}
}

test('逐条回执只记录实际可见、前台聚焦的消息，屏幕外和平铺滚动区域不能误报',async()=>{
  const h=harness()
  assert.equal(h.observer.options.root,null)
  h.expose('visible',.8);h.expose('hidden',.3)
  await h.run('refresh')
  const summary = h.calls.find(call=>call.path.endsWith('message-stats'))
  assert.deepEqual(Array.from(summary.options.data.messageIds),['visible'])
  assert.equal(summary.options.data.includeReaders,false)
  h.setFocus(false);await h.run('flush')
  assert.equal(h.calls.filter(call=>call.path.endsWith('message-views')).length,0)
  h.setFocus(true);h.expose('visible',.8);await h.run('flush')
  const reads=h.calls.filter(call=>call.path.endsWith('message-views'))
  assert.equal(reads.length,1)
  assert.deepEqual(Array.from(reads[0].options.data.messageIds),['visible'])
  h.expose('visible',.8);await h.run('flush')
  assert.equal(h.calls.filter(call=>call.path.endsWith('message-views')).length,1)
  await h.run('refresh')
  assert.equal(h.calls.filter(call=>call.path.endsWith('message-stats')).length,1)
  await h.api.loadReaders('visible')
  const detail = h.calls.at(-1)
  assert.deepEqual(Array.from(detail.options.data.messageIds),['visible'])
  assert.notEqual(detail.options.data.includeReaders,false)
  h.dispose()
})

test('未启用回执表或窗口不活跃时不会写入阅读回执',async()=>{
  for(const available of [false,true]){
    const h=harness({available})
    h.expose('visible',1);await h.run('refresh')
    if(available)h.active.value=false
    await h.run('flush')
    assert.equal(h.calls.filter(call=>call.path.endsWith('message-views')).length,0)
    h.dispose()
  }
})


test('回执保存成功才立即清除已读消息对应的红色提醒，失败和屏幕外消息保留',async()=>{
 for(const failViews of [false,true]){
  const h=harness({failViews})
  h.expose('visible',1);h.expose('hidden',0)
  await h.run('refresh');await h.run('flush')
  assert.equal(h.settled.length,failViews?0:1)
  if(!failViews){assert.equal(h.settled[0].kind,'annotation');assert.deepEqual(Array.from(h.settled[0].rows,row=>row.id),['visible'])}
  h.dispose()
 }
})

test('回执返回前关闭会话，成功后仍清除原会话对应提醒',async()=>{
 let finish
 const h=harness({waitForView:()=>new Promise(resolve=>{finish=resolve})})
 h.expose('visible',1);await h.run('refresh')
 const pending=h.run('flush')
 h.dispose();finish();await pending
 assert.equal(h.settled[0].id,'project')
 assert.deepEqual(Array.from(h.settled[0].rows,row=>row.id),['visible'])
})

test('提交期间新进入视口的提及在上一次回执完成后补报',async()=>{
 let finish
 const h=harness({waitForView:()=>finish?null:new Promise(resolve=>{finish=resolve})})
 h.expose('visible',1);await h.run('refresh')
 const pending=h.run('flush')
 h.expose('hidden',1);await h.run('flush')
 finish();await pending;await h.run('flush')
 assert.deepEqual(h.settled.map(item=>item.rows[0].id),['visible','hidden'])
 h.dispose()
})

test('长消息占满聊天区可记录回执，只露出边缘的长消息不算已读',async()=>{
 const h=harness()
 const entry=(id,height)=>({
  target:{dataset:{interactionMessageId:id},closest:()=>({clientHeight:400})},
  isIntersecting:true,intersectionRatio:height/1500,
  boundingClientRect:{height:1500,width:500},intersectionRect:{height,width:500}
 })
 h.observer.callback([entry('visible',400),entry('hidden',65)])
 await h.run('refresh');await h.run('flush')
 assert.deepEqual(Array.from(h.settled[0].rows,row=>row.id),['visible'])
 h.dispose()
})
