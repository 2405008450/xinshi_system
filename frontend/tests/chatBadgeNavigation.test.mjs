import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {firstUnreadMentionSession,unreadMentionPreview} from '../src/utils/chatSessionList.js'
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
test('消息入口及分组红数保留进账子会话根消息与具体提及编号',()=>{
  const finance={key:'discussion:finance',projectType:'discussion',projectId:'finance',folder:'f',
    mentionUnread:2,threadMentionUnread:2,threadRootId:'151',threadNoticeId:'reply-notice'}
  const h=harness([finance])
  h.context.projectMine={};h.context.projectMenuVisible={}
  const select=workspace.match(/function selectPane\(key\) \{[\s\S]*?\n\}/)[0]
  runInNewContext(functions+'\n'+select+'\nbadgeClick("messages")',h.context)
  h.openFolderUnread('f')
  const targets=h.events.filter(([name])=>name==='locate-mention')
  assert.equal(targets.length,2)
  for(const [,target] of targets){
    assert.equal(target.messageId,'151')
    assert.equal(target.locateThreadNoticeId,'reply-notice')
  }
})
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

test('点击会话红色数字或提及预览优先打开有个人提及的子订单，不显示无关最新消息',()=>{
 const parent={key:'annotation:parent',mentionUnread:1,mentionAllUnread:1,mentionMessageIds:['broadcast']}
 const preview={id:'personal',senderName:'甲',preview:'请确认'}
 const child={key:'annotation:child',projectId:'child',subtitle:'AP-001.1',mentionUnread:2,mentionAllUnread:1,
   firstPersonalMentionId:'personal',mentionMessageIds:['all','personal'],unreadMentionPreview:preview,lastMessage:{id:'later',preview:'@其他人'}}
 const session={...parent,mentionUnread:3,variants:[parent,child]}
 const events=[]
 const open=runInNewContext(workspace.match(/function openSessionMention\(session\) \{[\s\S]*?\n\}/)[0]+';openSessionMention',
   {firstUnreadMentionSession,emit:(...args)=>events.push(args)})
 open(session)
 assert.equal(events[0][0],'locate-mention')
 assert.equal(events[0][1].projectId,'child')
 assert.equal(events[0][1].messageId,'personal')
 assert.deepEqual(unreadMentionPreview(session),{order:'AP-001.1',message:preview,personal:true})
 child.mentionMessageIds=['all'];child.mentionUnread=1
 assert.equal(unreadMentionPreview(session).message,undefined)
 assert.equal(unreadMentionPreview(session).personal,false)
 open({mentionUnread:1,opened:true})
 assert.equal(events[1][0],'select')
})

test('近期、收藏、全部和我的项目仅在未读时显示提及入口，已读后不额外拼接标签',()=>{
 const history=readFileSync(new URL('../src/components/chat/ChatSessionHistory.vue',import.meta.url),'utf8')
 for(const [source,count] of [[workspace,2],[history,1]]){
  assert.equal(source.match(/<ChatUnreadMentionPreview v-if="session.mentionUnread/g)?.length,count)
  assert.equal(source.match(/<button type="button" @click.stop="[^"]+" v-else-if="session.mentionUnread"/g)?.length,count)
  assert.doesNotMatch(source,/!session\.mentionUnread && session\.lastMessage\??\.mentionsMe/)
 }
 const read={key:'a',mentionUnread:0,mentionMessageIds:[],lastMessage:{id:'m',mentionsMe:true}}
 assert.equal(unreadMentionPreview(read).message,undefined)
})

test('合并订单的标为已读按实际订单提交，失败保留提醒，成功立即更新且不影响新消息',async()=>{
 const dock=readFileSync(new URL('../src/components/chat/ProjectChatDock.vue',import.meta.url),'utf8')
 const store=readFileSync(new URL('../src/composables/useAnnotationFollowed.js',import.meta.url),'utf8')
 const {settleMentionReply}=await import('../src/utils/chatMentionReply.js')
 const row=(id,ids)=>({key:'annotation:'+id,projectId:id,projectType:'annotation',subtitle:id,
   mentionMessageIds:ids,mentionUnread:ids.length,unread:ids.length,lastMessage:{id:ids[0]}})
 const parent=row('parent',[]),child=row('child',['old']),failed=row('fail',['failed']),pending=row('pending',['before'])
 const sessions={value:[parent,child,failed,row('pending',['new','before'])]}
 const calls=[],errors=[],manual=[]
 const ctx={sessions,mentionTotal:{value:4},total:{value:4},followed:sessions,
   catalogUserId:'me',localStorage:{getItem:()=>'me'},settledReplies:new Map(),settleMentionReply,
   useProjectChatDock:()=>({state:{windows:[]}}),refresh(){},
   chatRequest:async(path,options)=>{
     calls.push(path)
     assert.equal(options.data.markRead,true)
     if(path.includes('/fail/'))throw Error('保存失败')
     return {}
   },
   setManualUnread:(target,flag)=>manual.push([target.key,flag]),
   ElMessage:{success:()=>assert.fail('不能提示全部成功'),error:message=>errors.push(message)}}
 const code=store.match(/function applySessions\([\s\S]*?\n\}/)[0]+'\n'+store.match(/function updatePreferences\([\s\S]*?\n\}/)[0]+
   '\nconst updateSessionPreferences=updatePreferences\n'+dock.match(/async function markSessionRead\([\s\S]*?\n\}/)[0]
 const mark=runInNewContext(code+'\nmarkSessionRead',ctx)
 await mark({...parent,mentionUnread:3,variants:[parent,child,failed,pending]})
 assert.deepEqual(calls,['child','fail','pending'].map(id=>'sessions/annotation/'+id+'/preferences'))
 assert.deepEqual(Array.from(sessions.value,r=>r.mentionUnread),[0,0,1,1])
 assert.deepEqual(Array.from(sessions.value[3].mentionMessageIds),['new'])
 assert.equal(ctx.mentionTotal.value,2)
 assert.match(errors[0],/fail.*保存失败/)
 assert.equal(manual.some(([key])=>key===failed.key),false)
})

test('全部已读仅在服务端授权且确认后提交，失败、取消、切换账号均不清除会话',async()=>{
 assert.match(workspace, /v-if="canReadAllSessions"[^>]*@click="readAllSessions"/)
 const code=workspace.match(/async function readAllSessions\(event\) \{[\s\S]*?\n\}/)[0]
 for(const mode of ['allowed','denied','cancel','change','error']){
  const events=[],calls=[],readingAll={value:false}
  let owner='original'
  const read=runInNewContext(code+';readAllSessions',{
   props:{canReadAllSessions:mode!=='denied'},readingAll,localStorage:{getItem:()=>owner},chatOverlayZIndex:()=>10,
   ElMessageBox:{async confirm(){if(mode==='cancel')throw 'cancel';if(mode==='change')owner='other'}},
   chatRequest:async(path,{method})=>{calls.push([path,method]);if(mode==='error')throw Error('失败')},
   emit:name=>events.push(name),searchRevision:{value:0},ElMessage:{success(){},error(){events.push('error')}}
  })
  await read({currentTarget:{}})
  assert.deepEqual(calls,['allowed','error'].includes(mode)?[['sessions/read-all','post']]:[])
  assert.deepEqual(events,mode==='allowed'?['sessions-read']:mode==='error'?['error']:[])
  assert.equal(readingAll.value,false)
 }
})
