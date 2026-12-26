import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { ref, shallowRef, computed, reactive, nextTick } from 'vue'

const source = readFileSync(new URL('../src/components/chat/FinanceThreadPane.vue', import.meta.url), 'utf8')
const script = source.split('<script setup>')[1].split('</script>')[0].replace(/^import .+$/gm, '')

function harness(standalone) {
  const data = ['1','2'].map(id => ({
    id, client_id: 'ref'+id, receipt: 'same', payer: '同名',
    messages: [{id, text:'消息'+id, author_id:'other'}],
  }))
  const requests = []
  let finish
  const api = {
    get: async () => structuredClone(data),
    put: async (url,ids) => {
      requests.push({url,ids})
      for(const t of data)for(const m of t.messages)if(ids.includes(m.notice_id))m.unread_mention=false
    },
    post: async (url, payload) => {
      requests.push({url,payload})
      await new Promise(resolve => { finish=resolve })
      data.find(t=>t.id===payload.root_id).messages.push({id:payload.client_id,text:payload.text, author_id:'me'})
    },
  }
  const noop = ()=>{}
  const pane = runInNewContext(script + '\n;({load,enqueue,toggle,opened,current,editorEvents,draft,switching,paneCollapsed,headerCollapsed,headerCompact,log,readVisible,unreadTotal,jumpUnread,highlight})', {
    ref, shallowRef, computed, reactive, nextTick, watch:noop, onBeforeUnmount:noop,
    api, defineProps:()=>({active:true, room:'finance',standalone}), defineEmits:()=>noop,
    subscribe:noop, useDesktopPresence:()=>({}), localStorage:{getItem:()=>'me'},
    window:{addEventListener:noop,innerHeight:500,innerWidth:600},document:{addEventListener:noop,hidden:false}, setTimeout:noop, clearTimeout:noop, setInterval:noop, AbortController,
    newClientId:()=>'test-id', mentionSelection:()=>({mentionedUserIds:[]}),
    ElMessage:{error:assert.fail,warning:assert.fail}, getLocalizedErrorMessage:e=>e.message,
  })
  return {...pane, requests, finish:()=>finish(), data}
}

test('红数跨子会话汇总，折叠不清除，只扣减可见消息并定位剩余提及',async()=>{
  const pane=harness()
  const mention=id=>({id,notice_id:'n'+id,mentioned:true,unread_mention:true})
  pane.data[0].messages.push(mention('a'),mention('b'))
  pane.data[1].messages.push(mention('c'))
  await pane.load()
  assert.equal(pane.unreadTotal.value,3)
  const article=(message,top)=>({dataset:{message},getBoundingClientRect:()=>({top,bottom:top+50,height:50})})
  pane.log.value={clientHeight:100,getBoundingClientRect:()=>({left:0,right:200,top:0,bottom:100}),
    children:[article('a',0),article('b',95)]}
  pane.paneCollapsed.value=true
  await pane.readVisible()
  assert.equal(pane.requests.length,0)
  pane.paneCollapsed.value=false
  await pane.readVisible()
  assert.equal(pane.requests[0].ids.join(','),'na')
  assert.equal(pane.unreadTotal.value,2)
  pane.jumpUnread()
  await pane.load()
  assert.equal(pane.highlight.value,'b')
  pane.log.value.children=[article('b',0)]
  await pane.readVisible()
  assert.equal(pane.unreadTotal.value,1)
  pane.jumpUnread()
  await pane.load()
  assert.equal(pane.current.value.id,'2')
  assert.equal(pane.highlight.value,'c')
  pane.log.value.children=[article('c',0)]
  await pane.readVisible()
  assert.equal(pane.unreadTotal.value,0)
})

test('顶部收起不折叠消息区，切换后显示当前户名，取消选择后恢复列表',async()=>{
  const pane=harness()
  pane.data[1].payer='客户乙'
  pane.enqueue('1')
  await pane.load()
  pane.editorEvents.value['update:modelValue']('未发送')
  pane.headerCollapsed.value=true
  assert.equal(pane.headerCompact.value,true)
  assert.equal(pane.paneCollapsed.value,false)
  assert.equal(pane.draft.value.text,'未发送')
  pane.enqueue('2')
  await pane.load()
  assert.equal(pane.current.value.payer,'客户乙')
  assert.equal(pane.headerCompact.value,true)
  pane.toggle(pane.current.value)
  assert.equal(pane.headerCompact.value,false)
})

test('整体折叠后自动刷新保留选择和草稿，主动定位才展开',async()=>{
  const pane=harness()
  pane.enqueue('1')
  await pane.load()
  pane.editorEvents.value['update:modelValue']('草稿')
  pane.paneCollapsed.value=true
  pane.data[1].messages[0].mentioned=true
  pane.enqueue('2','',true)
  await pane.load()
  assert.equal(pane.paneCollapsed.value,true)
  assert.equal(pane.opened.value.length,2)
  assert.equal(pane.current.value.id,'1')
  assert.equal(pane.draft.value.text,'草稿')
  pane.enqueue('2')
  await pane.load()
  assert.equal(pane.paneCollapsed.value,false)
  assert.equal(pane.current.value.id,'2')
})

test('同一凭证的两个子会话独立输入，A 发送后切换 B，回包仅清理 A 并显示在 A',async()=>{
  const pane=harness()
  pane.enqueue('1')
  await pane.load()
  const editorA=pane.editorEvents.value
  editorA['update:modelValue']('只发给 A')
  const sending=editorA.send()
  pane.enqueue('2')
  await pane.load()
  const editorB=pane.editorEvents.value
  assert.equal(pane.draft.value.text,'')
  editorB['update:modelValue']('B 的草稿')
  editorA.selection({selectedUsers:[{name:'迟到的选择'}]})
  await editorA.send()
  assert.equal(pane.draft.value.users.length,0)
  assert.equal(pane.requests.length,1)
  assert.equal(pane.requests[0].url,'/incoming-threads/finance/ref1/reply')
  assert.equal(pane.requests[0].payload.root_id,'1')
  pane.finish()
  await sending
  await pane.load()
  assert.equal(pane.current.value.id,'2')
  assert.equal(pane.draft.value.text,'B 的草稿')
  assert.equal(pane.current.value.messages.length,1)
  pane.toggle(pane.opened.value.find(t=>t.id==='1'))
  assert.equal(pane.current.value.messages.at(-1).text,'只发给 A')
  assert.equal(pane.draft.value.text,'')
})

test('切换中禁发，旧跳转和新到的自动提醒不覆盖手选子会话',async()=>{
  const pane=harness()
  for(const id of ['1','2']){pane.enqueue(id);await pane.load()}
  pane.editorEvents.value['update:modelValue']('第二笔')
  pane.enqueue('1')
  const loading=pane.load()
  assert.equal(pane.switching.value,true)
  pane.editorEvents.value.send()
  assert.equal(pane.requests.length,0)
  pane.toggle(pane.opened.value[0])
  pane.toggle(pane.opened.value[1])
  await loading
  pane.data[0].messages[0].mentioned=true
  pane.enqueue('ref1','',true)
  await pane.load()
  assert.equal(pane.current.value.id,'2')
  assert.equal(pane.draft.value.text,'第二笔')
})

test('独立窗口的凭证、根消息和子会话标识必须一致',async()=>{
  for(const ref of ['ref1','ref2']){
    const pane=harness({uid:'same',message:'1',ref})
    pane.enqueue('1')
    await pane.load()
    assert.equal(pane.current.value?.id,ref==='ref1'?'1':undefined)
  }
})
