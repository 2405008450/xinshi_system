import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'

const read = path => readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8')

test('跨端提及在发送人列表首次加载期间到达，加载完成后合并补查未读数', async t => {
  const events = new Map(), requests = []
  const source = read('composables/useChatMentionSenders.js').replace(/^import .*$/gm, '').replace('export function', 'function')
  const state = runInNewContext(source + '\nuseChatMentionSenders({value:true})', {
    ref: value => ({ value }), onMounted: fn => fn(), onBeforeUnmount: fn => t.after(fn),
    watch() {}, setInterval() {}, clearInterval() {}, AbortController,
    localStorage: { getItem: () => 'tester' },
    chatLoadDeadline: run => run(),
    chatRequest: () => new Promise(resolve => requests.push(resolve)),
    createCoalescedRefresh: run => ({ schedule: run, stop() {} }),
    subscribe(type, fn) { events.set(type, fn); return () => events.delete(type) },
  })
  events.get('chat_mention_notification')({ notificationId: 'remote-id' })
  events.get('chat_mention_changed')()
  assert.equal(requests.length, 1)
  requests[0]({ items: [], total: 0, unreadTotal: 0 })
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(requests.length, 2)
  requests[1]({ items: [{ name: '测试', unreadCount: 1 }], total: 1, unreadTotal: 1 })
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(state.unreadTotal.value, 1)
  assert.equal(state.items.value[0].unreadCount, 1)
})

test('useChatMentions 透传 sender_id 参数并返回聚合提及人列表', () => {
  const composable = read('composables/useChatMentions.js')
  assert.match(composable, /sender_id:\s*filters\.value\.senderId\s*\|\|\s*undefined/)
  assert.match(composable, /if\s*\(Array\.isArray\(data\.senders\)\)\s*senders\.value\s*=\s*data\.senders/)
  assert.match(composable, /return\s*\{\s*items,\s*senders,/)
})

test('会话面板在注册分组提及人的监听前初始化会话模式', () => {
  const workspace = read('components/chat/ChatWorkspace.vue')
  // Vue 注册监听时会立即读取启用条件，此时会话模式必须已有初始值。
  assert.match(workspace, /const annotationMode = ref\('group'\)[\s\S]*?const scopedMentionSenders = useChatMentionSenders\(/)
})

test('@我 收件箱、分组内 @我 与分组筛选支持按具体提及人下钻，且不在会话分组树多造一级假分组', () => {
  const inbox = read('components/chat/ChatMentionInbox.vue')
  const tree = read('components/chat/ChatSessionFolderTree.vue')
  const workspace = read('components/chat/ChatWorkspace.vue')

  assert.match(inbox, /按提及发送人筛选/)
  assert.match(inbox, /senderNames/)
  assert.doesNotMatch(tree, /__mention_senders__/)
  assert.doesNotMatch(tree, /@我 · 按提及人/)
  assert.match(workspace, /useChatMentionSenders/)
  assert.match(workspace, /filterMentionExpanded/)
  assert.match(workspace, /scopedMentionSenders/)
  assert.match(workspace, /senderId:\s*selectedMentionSender\.value\s*\|\|\s*undefined/)
})
