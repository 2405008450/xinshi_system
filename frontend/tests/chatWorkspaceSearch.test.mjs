import { compareMentionSessions } from '../src/utils/chatMentionSort.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { matchesSearch } from '../src/utils/searchMatching.js'
import { matchesGroupKeyword, groupSessionList, mentionUnreadCount, firstUnreadMentionSession, compareSessionActivity, compareRecentSessionActivity } from '../src/utils/chatSessionList.js'

const source = readFileSync(new URL('../src/components/chat/ChatWorkspace.vue', import.meta.url), 'utf8')
const expression = "const hiddenGroups = {value:{hides:()=>false,ids:new Set()}}, matchedKeys = {value:null}, personalFollowingFolderId = 'personal-following', privateFolder = {value:null}, sessionScope = {value:'all'};\n" + source.slice(source.indexOf('const visibleSessions ='), source.indexOf('\nfunction syncActiveConversation'))

test('点击会话分组标题回到全分组近期群聊，清除关键词和标注筛选但不切换当前聊天',()=>{
 const code=source.slice(source.indexOf('function selectAnnotationMode(mode)'),source.indexOf('function selectFolder(id)'))
 const context={pendingContextFolder:'old',privateFolder:{value:{id:'personal'}},pane:{value:'messages'},annotationMode:{value:'mention'},sessionScope:{value:'favorites'},searchMode:{value:'messages'},tab:{value:'unread'},selectedFolder:{value:'annotation'},keyword:{value:'旧搜索'},selectedMentionSender:{value:'sender'},scopedSendersExpanded:{value:true},sessionPage:{value:4},sessionList:{value:{scrollTop:200}},nextTick:fn=>fn(),applyKeyword:()=>{context.appliedKeyword=''},emit:(event,data)=>context.events.push({event,data}),events:[]}
 runInNewContext(code+';showAllRecentGroups()',context)
 assert.equal(context.annotationMode.value,'group')
 assert.equal(context.sessionScope.value,'recent')
 assert.equal(context.searchMode.value,'sessions')
 assert.equal(context.tab.value,'all')
 assert.equal(context.selectedFolder.value,'')
 assert.equal(context.privateFolder.value,null)
 assert.equal(context.keyword.value,'')
 assert.equal(context.appliedKeyword,'')
 assert.equal(context.pendingContextFolder,'')
 assert.equal(context.sessionPage.value,1)
 assert.equal(context.sessionList.value.scrollTop,0)
 assert.equal(context.events.length,1)
 assert.equal(context.events[0].event,'annotation-filters')
 assert.equal(context.events[0].data.mine,false)
 assert.equal(context.events[0].data.statuses.length,0)
})

test('从聊天记录或私聊切到近期群聊与收藏夹，恢复会话分页并保留关键词', () => {
  const switchScope = source.slice(source.indexOf('function scrollSessionListToTop()'), source.indexOf('const sessionPage='))
  for (const mode of ['messages', 'direct']) {
    for (const scope of ['recent', 'favorites']) {
      const context = {
        scope, searchMode: { value: mode }, sessionScope: { value: 'all' }, tab: { value: 'all' },
        annotationMode: { value: mode === 'direct' ? 'direct' : 'group' }, selectedFolder: { value: 'old' },
        privateFolder: { value: null }, sessionList: { value: { scrollTop: 250 } },
        keyword: { value: '测试群' }, appliedKeyword: { value: '测试群' },
      }
      runInNewContext(switchScope + ';setSessionScope(scope)', context)
      assert.equal(context.searchMode.value, 'sessions')
      assert.equal(context.annotationMode.value, 'group')
      assert.equal(context.sessionScope.value, scope)
      assert.equal(context.sessionList.value.scrollTop, 0)
      assert.equal(context.keyword.value, '测试群')
      assert.equal(context.appliedKeyword.value, '测试群')
    }
  }
})

test('近期群聊和收藏夹独立按每页 10、20、50 条切片，末页只显示剩余会话', () => {
  const pages = source.match(/^const paged(?:Favorite)?Sessions\s*=.*$/gm)
  const rows = Array.from({ length: 121 }, (_, index) => index)
  for (const [size, otherSize] of [[10, 20], [20, 50], [50, 10]]) {
    const [recent, favorites] = runInNewContext(pages.join('\n') + ';[pagedSessions, pagedFavoriteSessions]', {
      computed: fn => fn(), visibleSessions: { value: rows }, favoriteSessions: { value: rows.slice(0, 61) },
      sessionPage: { value: 2 }, sessionPageSize: { value: otherSize },
      favoritePage: { value: 2 }, favoritePageSize: { value: size },
    })
    assert.deepEqual(recent, rows.slice(otherSize, otherSize * 2))
    assert.deepEqual(favorites, rows.slice(size, Math.min(61, size * 2)))
  }
})

test('列表保留置顶顺序，消息入口清除筛选并打开最新未读提及', () => {
  const sessions = [
    { key: 'read', projectType: 'annotation', pinned: true, unread: 5, mentionUnread: 0, lastMessage: { createdAt: 100 } },
    { key: 'mention-old', latestMentionAt:'2026-10-28T10:00:00+08:00', projectType: 'annotation', mentionUnread: 2, mentionMessageIds: ['old-message'], lastMessage: { createdAt: 10 } },
    { key: 'mention-new', latestMentionAt:'2026-10-28T11:00:00+08:00', projectType: 'annotation', mentionUnread: 1, mentionMessageIds: ['new-message'], lastMessage: { createdAt: 20 } },
  ]
  const pane = { value: 'settings' }, selectedFolder = { value: 'old-folder' }, tab = { value: 'starred' }
  const annotationMode = { value: 'direct' }, keyword = { value: '旧搜索' }, appliedKeyword = { value: '旧搜索' }, events = []
  const sessionList = { value: { scrollTop: 250 } }
  const handler = source.slice(source.indexOf('function openUnreadMentionConversations()'), source.indexOf('function openMobileSessions'))
  const result = runInNewContext(expression + ';' + handler + ';openUnreadMentionConversations();visibleSessions.value.map(row => row.key)', {
    props: { sessions, narrow: false, sidebarOpen: true }, annotationFiltersActive: { value: false }, computed: fn => ({ get value() { return fn() } }),
    pane, selectedFolder, tab, annotationMode, keyword, appliedKeyword, sessionList, nextTick: fn => fn(),
    applyKeyword: () => { appliedKeyword.value = keyword.value }, folderNodes: { value: [] }, annotationMentionView: { value: false },
    compareMentionSessions, mentionSort:{value:"time_desc"}, compareSessionActivity, compareRecentSessionActivity, allMentionSessions: { value: sessions }, matchesSearch, groupSessionList, firstUnreadMentionSession, sessionStamp: value => Number(value), sessionMatchesFolder: () => true,
    emit: (event, target) => events.push({ event, target }),
  })
  assert.deepEqual(Array.from(result), ['read', 'mention-new', 'mention-old'])
  assert.equal(events.length, 1)
  assert.equal(events[0].event, 'locate-mention')
  assert.equal(events[0].target.key, 'mention-new')
  assert.equal(events[0].target.messageId, 'new-message')
  assert.equal(pane.value, 'messages')
  assert.equal(selectedFolder.value, '')
  assert.equal(appliedKeyword.value, '')
  assert.equal(sessionList.value.scrollTop, 0)
})

test('顶部聊天和左侧消息入口共用打开未读会话逻辑，无未读时仅切换消息面板', () => {
  const select = source.slice(source.indexOf('function selectPane(key)'), source.indexOf('const typeLabel'))
  const header = source.match(/function showHeaderMessages\(event\) \{[^\n]+/)[0]
  let opened = 0
  const pane = { value: 'settings' }, mentionTotal = { value: 2 }
  const context = { pane, mentionTotal, projectMine: { value: false }, projectMenuVisible: { value: false }, openUnreadMentionConversations: () => { opened++ } }
  runInNewContext(select + ';' + header + ';selectPane("messages");showHeaderMessages({detail:{mentions:true}})', context)
  assert.equal(opened, 2)
  mentionTotal.value = 0
  runInNewContext(select + ';' + header + ';selectPane("messages");showHeaderMessages({detail:{mentions:false}})', context)
  assert.equal(opened, 2)
  assert.equal(pane.value, 'messages')
})
function search(folder, keyword, mode='group') {
  const sessions = [
    { key: 'a', projectType: 'annotation', title: 'AABB', folder: 'annotation' },
    { key: 'b', projectType: 'discussion', title: 'AAA BBB', folder: 'resource' },
    { key: 'c', projectType: 'annotation', title: 'only AA', folder: 'annotation' },
    { key: 'd', projectType: 'direct', title: 'AABB', folder: '' },
  ]
  return runInNewContext(expression + '; visibleSessions.value.map(row => row.key)', {
    props: { sessions, searchSessions: [] }, allMentionSessions: { value: sessions }, annotationFiltersActive: { value: false }, computed: fn => ({ value: fn() }), annotationMode: { value: mode },
    selectedFolder: { value: folder }, folderNodes: { value: [] }, tab: { value: 'all' }, annotationMentionView: { value: false },
    appliedKeyword: { value: keyword }, matchesGroupKeyword, compareSessionActivity, compareRecentSessionActivity, matchesSearch, groupSessionList, sessionStamp: () => 0,
    sessionMatchesFolder: (session, id) => !id || session.folder === id,
  })
}
test('群聊关键词跨分组 AND 搜索但排除私聊；清空后恢复当前分组', () => {
  assert.deepEqual(Array.from(search('annotation', 'AA BB')), ['a', 'b'])
  assert.deepEqual(Array.from(search('resource', 'AA BB')), ['a', 'b'])
  assert.deepEqual(Array.from(search('', 'AA BB')), ['a', 'b'])
  assert.deepEqual(Array.from(search('annotation', '')), ['a', 'c'])
  assert.deepEqual(Array.from(search('', 'AA BB', 'direct')), ['d'])
  assert.deepEqual(Array.from(search('', '', 'direct')), ['d'])
})

test('近期群聊包含置顶会话但不优先排列；私聊列表保留原置顶规则',()=>{
 const sessions=[{key:'group:p',projectType:'discussion',pinned:true},{key:'group:n',projectType:'discussion'},{key:'direct:p',projectType:'direct',pinned:true}]
 const mode={value:'group'}
 const context={props:{sessions,searchSessions:[]},allMentionSessions:{value:sessions},annotationFiltersActive:{value:false},computed:fn=>({get value(){return fn()}}),annotationMode:mode,selectedFolder:{value:''},folderNodes:{value:[]},tab:{value:'all'},annotationMentionView:{value:false},appliedKeyword:{value:''},compareSessionActivity, compareRecentSessionActivity,matchesSearch,groupSessionList,sessionMatchesFolder:()=>true}
 const recentExpression=expression.replace("sessionScope = {value:'all'}","sessionScope = {value:'recent'}")
 const keys=()=>Array.from(runInNewContext(recentExpression+';visibleSessions.value.map(row=>row.key)',{...context}))
 assert.deepEqual(keys(),['group:n','group:p'])
 sessions[0].pinned=false
 assert.deepEqual(keys(),['group:n','group:p'])
 mode.value='direct'
 assert.deepEqual(keys(),['direct:p'])
})

test('通讯录发消息后切换消息单聊，清空原分组和搜索，仅显示单聊联系人', () => {
  const handler = source.match(/function contactOpened\(\) \{[\s\S]*?\n\}/)[0]
  for (const previousTab of ['all', 'unread', 'mention', 'direct']) {
    const events = [], context = {
      pane: { value: 'contacts' }, tab: { value: previousTab }, annotationMode: { value: 'group' },
      selectedFolder: { value: 'annotation' }, keyword: { value: '旧搜索' }, appliedKeyword: { value: '旧搜索' },
      applyKeyword: () => { context.appliedKeyword.value = context.keyword.value }, emit: name => events.push(name),
      props: { sessions: [
        { key: 'group', projectType: 'annotation', title: '项目群' },
        { key: 'room', projectType: 'discussion', title: '讨论' },
        { key: 'direct:1', projectType: 'direct', title: '联系人甲' },
        { key: 'direct:2', projectType: 'direct', title: '联系人乙' },
      ] },
      annotationFiltersActive: { value: false }, computed: fn => ({ value: fn() }), annotationMentionView: { value: false }, folderNodes: { value: [] },
      compareSessionActivity, compareRecentSessionActivity, matchesSearch, groupSessionList, sessionStamp: () => 0, sessionMatchesFolder: () => false,
    }
    const result = runInNewContext(handler + '; contactOpened();\n' + expression + '; visibleSessions.value.map(row => row.key)', context)
    assert.equal(context.pane.value, 'messages')
    assert.equal(context.tab.value, 'direct')
    assert.equal(context.annotationMode.value, 'direct')
    assert.equal(context.selectedFolder.value, '')
    assert.equal(context.appliedKeyword.value, '')
    assert.deepEqual(Array.from(result), ['direct:1', 'direct:2'])
    assert.deepEqual(events, ['contact-opened'])
  }
})


test('消息数字入口跳到全局 @我，清除旧分组和搜索并展开窄屏列表', () => {
  const pane={value:'contacts'}, selectedFolder={value:'status:trial_preparation'}, tab={value:'unread'}, annotationMode={value:'group'}, keyword={value:'旧关键词'}
  let applied=false, expanded=false
  const fn=source.slice(source.indexOf('function showMentionInbox()'),source.indexOf('function openUnreadMentionConversations()'))
  runInNewContext(fn+';showMentionInbox()', {pane,selectedFolder,tab,annotationMode,keyword,mentionTotal:{value:2},applyKeyword:()=>{applied=true},props:{narrow:true,sidebarOpen:false},emit:()=>{expanded=true}})
  assert.equal(pane.value,'messages'); assert.equal(selectedFolder.value,''); assert.equal(tab.value,'mention')
  assert.equal(annotationMode.value,'mention'); assert.equal(keyword.value,''); assert.ok(applied && expanded)
})


test('消息导航数字只统计未读提及，普通未读不会冒充 @我，读完提及后数字归零', () => {
  const expression=source.slice(source.indexOf('const mentionTotal = computed'),source.indexOf('function showMentionInbox'))
  const total=sessions=>runInNewContext(expression+';messageBadgeTotal.value',{props:{sessions},allMentionSessions:{value:sessions},mentionUnreadCount,computed:fn=>({get value(){return fn()}})})
  assert.equal(total([{unread:1,mentionUnread:0}]),0)
  assert.equal(total([{unread:5,mentionUnread:2},{unread:3,mentionUnread:1}]),3)
  assert.equal(total([{unread:5,mentionUnread:0},{unread:3,mentionUnread:0}]),0)
})

test('群聊搜索在近期、收藏、最近关闭各自的列表中取交集，不加入历史目录的会话', () => {
  const row = (key,title,starred=false) => ({key,projectType:'translation',title,subtitle:'TP-123',starred})
  const sessions = [row('a','澳鹏项目',true),row('b','澳鹏项目二'),row('c','其他',true)]
  const props = { sessions, searchSessions:[row('d','澳鹏历史')], recentClosed:[row('e','澳鹏关闭'),row('f','其他关闭')] }
  const ctx = {
    props, computed:fn=>({value:fn()}), allMentionSessions:{value:sessions}, matchesGroupKeyword, matchesSearch,
    groupSessionList, compareSessionActivity, compareRecentSessionActivity, annotationMode:{value:'group'},
    appliedKeyword:{value:'tp 澳鹏'}, folderNodes:{value:[]}, selectedFolder:{value:''}, sessionMatchesFolder:()=>true,
    annotationMentionView:{value:false},tab:{value:'all'},annotationFiltersActive:{value:false},
  }
  const favorites = source.slice(source.indexOf('const favoriteSessions ='),source.indexOf('const pagedFavoriteSessions'))
  const closed = source.slice(source.indexOf('const recentInFolder ='),source.indexOf('const pagedRecentClosed'))
  const code = expression.replace("sessionScope = {value:'all'}","sessionScope = {value:'recent'}") +
    ';\n' + favorites + closed + ';[visibleSessions,favoriteSessions,recentInFolder].map(list=>list.value.map(row=>row.key).sort())'
  const result = () => JSON.parse(JSON.stringify(runInNewContext(code,{ ...ctx })))
  assert.deepEqual(result(), [['a','b'],['a'],['e']])
  ctx.appliedKeyword.value=''
  assert.deepEqual(result(), [['a','b','c'],['a','c'],['e','f']])
  assert.doesNotMatch(source.match(/<ChatSessionHistory v-if="[^"]+"/)[0], /appliedKeyword/)
})
