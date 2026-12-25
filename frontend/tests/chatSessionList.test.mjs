import test from 'node:test'
import assert from 'node:assert/strict'
import { filterClosedSessions, groupSessionList, sessionListKey, sessionUnreadSignal, hasUnreadSession, firstUnreadMentionSession, compareSessionActivity, latestSessionMessageAt } from '../src/utils/chatSessionList.js'

test('内部财务群先定位主群未读，再按子会话根消息和提及编号定位',()=>{
  const row={mentionUnread:2,threadRootId:'42',threadNoticeId:'notice',mentionMessageIds:['13']}
  assert.equal(firstUnreadMentionSession([row]).messageId,'13')
  const target=firstUnreadMentionSession([{...row,mentionMessageIds:[]}])
  assert.equal(target.messageId,'42')
  assert.equal(target.locateThreadNoticeId,'notice')
})

test('未读筛选兼容字符串计数并包含仅有提及未读的会话',()=>{
 assert.equal(hasUnreadSession({unread:'0',mentionUnread:'0'}),false)
 assert.equal(hasUnreadSession({unread:'2'}),true)
 assert.equal(hasUnreadSession({unread:0,mentionUnread:1}),true)
 assert.equal(hasUnreadSession({}),false)
})

const row = (id, order, extra = {}) => ({ key: `annotation:${id}`, projectId: id, projectType: 'annotation', title: '同名项目', subtitle: order, ...extra })

test('笔译自动讨论关闭后移出个人列表，普通固定讨论仍保留；置顶会话始终保留在近期会话中',()=>{
 const sessions=[
   {key:'discussion:translation',projectType:'discussion',deletionProtected:true},
   {key:'discussion:pinned-translation',projectType:'discussion',deletionProtected:true,pinned:true},
   {key:'annotation:pinned-project',projectType:'annotation',subtitle:'AP-261202-001',pinned:true},
   {key:'discussion:resource',projectType:'discussion'},
 ]
 assert.deepEqual(
   filterClosedSessions(sessions,sessions.map(row=>row.key)).map(row=>row.key),
   ['discussion:pinned-translation','annotation:pinned-project','discussion:resource'],
 )
})

test('群聊与单聊均按最新消息倒序，未读提及及发送人不改变普通会话排序', () => {
  for (const projectType of ['annotation', 'discussion', 'direct', 'translation']) {
    const sessions = [
      { key:'old', projectType, mentionUnread:3, latestMentionAt:'2026-10-29T12:00:00+08:00', lastMessage:{createdAt:'2026-10-28T10:00:00+08:00',senderName:'自己'} },
      { key:'empty', projectType },
      { key:'new', projectType, lastMessage:{createdAt:'2026-10-28T03:00:00Z',senderName:'其他人'} },
    ]
    assert.deepEqual(sessions.sort(compareSessionActivity).map(s=>s.key), ['new','old','empty'])
    sessions.find(s=>s.key==='old').lastMessage.createdAt='2026-10-28T12:00:00+08:00'
    assert.equal(sessions.sort(compareSessionActivity)[0].key,'old')
  }
})

test('主子订单合并后按系列最新消息排序，不受当前选中的旧会话影响', () => {
  const parent=row('parent','AP-261022-001',{opened:true,lastMessage:{createdAt:'2026-10-28 09:00:00'}})
  const child=row('child','AP-261022-001.001',{lastMessage:{createdAt:'2026-10-28T13:00:00+08:00'}})
  const other=row('other','AP-261022-002',{lastMessage:{createdAt:'2026-10-28T12:00:00+08:00'}})
  const grouped=groupSessionList([parent,other,child],parent.key).sort(compareSessionActivity)
  assert.equal(grouped[0].key,parent.key)
  assert.equal(latestSessionMessageAt(grouped[0]),child.lastMessage.createdAt)
  assert.equal(grouped[0].lastMessage,parent.lastMessage)
})

test('手动置顶保留，同一消息时刻按稳定会话键排列，无效时间置后', () => {
  const sessions=[{key:'b',lastMessage:{createdAt:'2026-10-28T10:00:00+08:00'}},
    {key:'a',lastMessage:{createdAt:'2026-10-28T02:00:00Z'}},
    {key:'invalid',lastMessage:{createdAt:'invalid'}},{key:'pinned',pinned:true}]
  assert.deepEqual(sessions.sort(compareSessionActivity).map(s=>s.key),['pinned','a','b','invalid'])
})

test('自动打开未读提及时选择准确子订单和消息，不打开已读主订单', () => {
  const parent = row('parent', 'AP-261022-001', { opened: true, mentionUnread: 0 })
  const child = row('child', 'AP-261022-001.001', { mentionUnread: 2, mentionMessageIds: ['unread-message', 'another-message'] })
  const target = firstUnreadMentionSession(groupSessionList([parent, child], parent.key))
  assert.equal(target.key, child.key)
  assert.equal(target.messageId, 'unread-message')
  assert.equal(firstUnreadMentionSession([{ key: 'read', mentionUnread: 0 }]), null)
})

test('关闭主订单后目录刷新不会重新显示主订单或空白子订单，但保留其他已打开订单', () => {
  const parent = row('parent', 'AP-261007-001')
  const child = row('child', 'AP-261007-001.001')
  assert.deepEqual(filterClosedSessions([parent, child], [parent.key]), [])
  assert.deepEqual(filterClosedSessions([parent, { ...child, opened: true }], [parent.key]).map(item => item.key), [child.key])
})

test('关闭整个合并列表项后全部入口移出，重新打开子订单只恢复子订单', () => {
  const parent = row('parent', 'AP-261007-001', { opened: true })
  const child = row('child', 'AP-261007-001.001', { lastMessage: { preview: '历史消息' } })
  const catalog = [parent, child]
  const [group] = groupSessionList(catalog, parent.key)
  assert.deepEqual(group.catalogKeys, [parent.key, child.key])
  assert.deepEqual(filterClosedSessions(catalog, group.catalogKeys), [])
  assert.deepEqual(filterClosedSessions([parent, { ...child, opened: true }], [parent.key]).map(item => item.key), [child.key])
})

test('同一主订单及两级子订单只占一行，保留各自订单入口和当前打开会话', () => {
  const parent = row('parent', 'AP-261007-001', { opened: true, unread: 2 })
  const child = row('child', 'AP-261007-001.001', { opened: true, unread: 3, mentionUnread: 1 })
  const grandchild = row('grandchild', 'AP-261007-001.001.001', { lastMessage: { preview: '三级订单已有消息' } })
  const rows = groupSessionList([parent, child, grandchild, child], child.key)
  assert.equal(rows.length, 1)
  assert.equal(rows[0].key, child.key)
  assert.equal(rows[0].opened, true)
  assert.equal(rows[0].unread, 5)
  assert.equal(rows[0].mentionUnread, 1)
  assert.deepEqual(rows[0].variants.map(item => item.projectId), ['parent', 'child', 'grandchild'])
})

test('只发起主订单聊天时，自动关注的子订单不进入切换列表', () => {
  const parent = row('parent', 'AP-261007-001', { opened: true })
  const child = row('child', 'AP-261007-001.001', { following: true })
  const [group] = groupSessionList([child, parent], parent.key)
  assert.equal(group.key, parent.key)
  assert.deepEqual(group.variants.map(item => item.key), [parent.key])
})

test('只发起子订单聊天时，不带出主订单和兄弟订单；切换其他项目后仍选中已发起的子订单', () => {
  const parent = row('parent', 'AP-261007-001', { following: true })
  const child = row('child', 'AP-261007-001.001', { opened: true })
  const sibling = row('sibling', 'AP-261007-001.002', { following: true })
  for (const activeKey of [child.key, 'annotation:other']) {
    const [group] = groupSessionList([parent, sibling, child], activeKey)
    assert.equal(group.key, child.key)
    assert.deepEqual(group.variants.map(item => item.key), [child.key])
  }
})

test('各自有历史消息的订单保留切换入口，当前订单不混入其他订单的消息预览', () => {
  const parent = row('parent', 'AP-261007-001', { lastMessage: { preview: '主订单消息' } })
  const child = row('child', 'AP-261007-001.001', { opened: true })
  const [group] = groupSessionList([parent, child], child.key)
  assert.equal(group.variants.length, 2)
  assert.equal(group.lastMessage, undefined)
})

test('尚未发起的系列只保留主订单入口，不随目录排序带出子订单', () => {
  const parent = row('parent', 'AP-261007-001')
  const child = row('child', 'AP-261007-001.001')
  const [group] = groupSessionList([child, parent])
  assert.equal(group.key, parent.key)
  assert.deepEqual(group.variants.map(item => item.key), [parent.key])
})

test('同名的不同主订单、私聊和讨论不能合并，无法识别的编号按会话身份保留', () => {
  const rows = [row('a', 'AP-261007-001'), row('b', 'AP-261007-002'), row('legacy', '历史编号'), row('legacy2', '历史编号'),
    { key: 'direct:a', projectType: 'direct', subtitle: 'AP-261007-001' },
    { key: 'discussion:a', projectType: 'discussion', subtitle: 'AP-261007-001' }]
  assert.equal(groupSessionList(rows).length, rows.length)
  assert.notEqual(sessionListKey(rows[0]), sessionListKey(rows[1]))
})

test('只有子订单在筛选结果中时仍可查看，未打开的入口保留 open 行为', () => {
  const child = row('child', 'AP-261007-001.002', { opened: false })
  const grouped = groupSessionList([child], 'annotation:outside')
  assert.equal(grouped[0].key, child.key)
  assert.equal(grouped[0].opened, false)
  assert.equal(grouped[0].variants.length, 1)
})


test('普通未读只提供圆点信号，@未读单独保留数字，混合消息两种提示可同时呈现', () => {
  assert.deepEqual(sessionUnreadSignal({unread:9,mentionUnread:0}),{mentions:0,ordinary:true})
  assert.deepEqual(sessionUnreadSignal({unread:3,mentionUnread:3}),{mentions:3,ordinary:false})
  assert.deepEqual(sessionUnreadSignal({unread:9,mentionUnread:2}),{mentions:2,ordinary:true})
  assert.deepEqual(sessionUnreadSignal({unread:0,mentionUnread:0}),{mentions:0,ordinary:false})
})
