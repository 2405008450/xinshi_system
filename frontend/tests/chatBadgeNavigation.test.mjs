import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {firstUnreadMentionSession} from '../src/utils/chatSessionList.js'
import {compareMentionSessions} from '../src/utils/chatMentionSort.js'
const workspace=readFileSync(new URL('../src/components/chat/ChatWorkspace.vue',import.meta.url),'utf8')
const tree=readFileSync(new URL('../src/components/chat/ChatSessionFolderTree.vue',import.meta.url),'utf8')
const dispatch=tree.match(/function openUnread\(id\) \{[\s\S]*?\n\}/)[0]
const functions=[workspace.match(/function openFolderUnread\(id, sessions\) \{[\s\S]*?\n\}/)[0],workspace.match(/function openUnreadMentionConversations\(\) \{[\s\S]*?\n\}/)[0],workspace.match(/^function badgeClick.*$/m)[0]].join('\n')
function harness(sessions,hidden=[]){
  const events=[],ref=value=>({value}),context={pane:ref('notifications'),selectedFolder:ref(''),tab:ref('all'),annotationMode:ref('group'),keyword:ref('old'),props:{sessions,searchSessions:hidden,narrow:true,sidebarOpen:false},mentionTotal:ref(sessions.reduce((n,s)=>n+(s.mentionUnread||0),0)),applyKeyword(){},nextTick:fn=>fn(),sessionList:ref(null),emit:(...args)=>events.push(args),selectPane:key=>events.push(['pane',key]),firstUnreadMentionSession,compareMentionSessions}
  context.allMentionSessions={get value(){return [...sessions,...hidden]}}
  context.visibleSessions=ref([])
  context.selectFolder=id=>{context.selectedFolder.value=id}
  const api=runInNewContext(functions+';({openFolderUnread,badgeClick})',context)
  const mentionByFolder=new Map()
  for(const row of context.allMentionSessions.value){
    if(!row.mentionUnread)continue
    if(!mentionByFolder.has(row.folder))mentionByFolder.set(row.folder,new Map())
    mentionByFolder.get(row.folder).set(row.key,row)
  }
  const openFolderUnread=runInNewContext(dispatch+';openUnread',{
    folderStats:ref({mentionByFolder}),
    emit:(name,...args)=>{assert.equal(name,'unread');api.openFolderUnread(...args)}
  })
  return {...api,openFolderUnread,context,events}
}
test('分组红色数字定位子订单中的具体未读消息，排除其他分组',()=>{
  const parent={key:'annotation:parent',projectType:'annotation',subtitle:'AP-261027-001',folder:'annotation',mentionUnread:0}
  const child={key:'annotation:child',projectId:'child',projectType:'annotation',subtitle:'AP-261027-001.001',folder:'annotation',mentionUnread:2,mentionMessageIds:['exact-message']}
  const h=harness([parent,child,{key:'discussion:other',projectType:'discussion',folder:'resource',mentionUnread:1,mentionMessageIds:['wrong']}])
  h.openFolderUnread('annotation')
  const target=h.events.find(e=>e[0]==='locate-mention')[1]
  assert.equal(target.projectId,'child');assert.equal(target.messageId,'exact-message')
  assert.equal(h.context.selectedFolder.value,'annotation')
})
test('会话铃铛数字打开业务通知，消息提及保持独立',()=>{
  const h=harness([{key:'direct:d',mentionUnread:1}])
  h.badgeClick('notifications')
  assert.deepEqual(h.events,[['pane','notifications']])
})
test('顶部铃铛只承接系统业务通知',async()=>{
  const bell=readFileSync(new URL('../src/components/NotificationBell.vue',import.meta.url),'utf8')
  assert.doesNotMatch(bell,/openMentionBadge|useAnnotationFollowed/)
  assert.match(bell,/channel: 'system'/)
})


test('已关闭但仍有未读提及的会话也能通过数字准确恢复和定位',()=>{
  const h=harness([],[{key:'annotation:closed',projectId:'closed',projectType:'annotation',folder:'annotation',mentionUnread:1,mentionMessageIds:['closed-message']}])
  h.context.mentionTotal.value=1
  h.openFolderUnread('annotation')
  assert.equal(h.events.find(e=>e[0]==='locate-mention')[1].messageId,'closed-message')
  h.events.length=0;h.openFolderUnread('annotation')
  assert.equal(h.events.find(e=>e[0]==='locate-mention')[1].projectId,'closed')
})

test('分组数字忽略列表筛选，直达最近被提及的群，无消息编号时仍可打开',()=>{
  const h=harness([
    {key:'old',folder:'a',mentionUnread:3,latestMentionAt:'2026-12-01T12:00:00+08:00'},
    {key:'new',folder:'a',mentionUnread:1,latestMentionAt:'2026-12-02T12:00:00+08:00'},
    {key:'other',folder:'b',mentionUnread:1,opened:true}
  ])
  h.openFolderUnread('missing')
  h.openFolderUnread('a')
  h.openFolderUnread('b')
  assert.deepEqual(h.events.map(([name,row])=>[name,row.key]),[['open','new'],['select','other']])
  assert.equal(h.context.keyword.value,'')
  assert.equal(h.context.annotationMode.value,'group')
})
