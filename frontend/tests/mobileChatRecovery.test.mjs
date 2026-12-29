import { chatLoadDeadline } from '../src/utils/chatLoadDeadline.js'
import { decodeCatalog } from '../src/utils/chatCatalogSync.js'
import { CHAT_NOTIFICATION_TYPES, CONVERSATION_NOTIFICATION_TYPES } from '../src/utils/notificationChannels.js'
import { createChatNotificationFeed, isPersistentChatNotification, isVisibleConversation } from '../src/utils/chatNotificationPolicy.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { computed, ref } from 'vue'
import { createCoalescedRefresh } from '../src/utils/coalescedRefresh.js'
import { settleMentionReply } from '../src/utils/chatMentionReply.js'
import { isChatNotification, isChatMentionNotification, isChatAttentionNotification } from '../src/utils/notificationChannels.js'

function events(extra = {}) {
  const handlers = new Map()
  return Object.assign({
    addEventListener(type, fn) { if (!handlers.has(type)) handlers.set(type, new Set()); handlers.get(type).add(fn) },
    removeEventListener(type, fn) { handlers.get(type)?.delete(fn) },
    fire(type, extra = {}) { for (const fn of handlers.get(type) || []) fn({ type, ...extra }) },
  }, extra)
}
function harness() {
  let now = 1000, nextTimer = 0
  const intervals = new Map(), timeouts = new Map(), sockets = [], storage = new Map([['token', 'test-only']])
  const window = events({
    setTimeout(fn) { const id = ++nextTimer; timeouts.set(id, fn); return id },
    clearTimeout(id) { timeouts.delete(id) },
    setInterval(fn) { const id = ++nextTimer; intervals.set(id, fn); return id },
    clearInterval(id) { intervals.delete(id) },
  })
  const document = events({ visibilityState: 'visible' })
  class Socket {
    static CONNECTING = 0; static OPEN = 1; static CLOSED = 3
    readyState = 0; sent = []
    open() { this.readyState = 1; this.onopen?.() }
    message(payload) { this.onmessage?.({ data: JSON.stringify(payload) }) }
    send(value) { this.sent.push(value) }
    close() { this.readyState = 3; this.onclose?.() }
  }
  const source = readFileSync(new URL('../src/utils/realtimeSocket.js', import.meta.url), 'utf8')
  const api = runInNewContext(source.replace(/^import .*\r?\n/gm, '').replaceAll('export const ', 'const ') + '\n;({ensureConnected,closeSocket,subscribe,watchAnnotationChat})', {
    window, document, localStorage: { getItem: key => storage.get(key) }, WebSocket: Socket,
    Date: { now: () => now }, console,
    createNotificationSocket() { const socket = new Socket(); sockets.push(socket); return socket },
  })
  return { ...api, sockets, document, window, storage, advance(ms) { now += ms },
    heartbeat() { for (const fn of [...intervals.values()]) fn() } }
}

test('手机恢复后重建假 OPEN 连接，恢复项目订阅并忽略旧连接事件', () => {
  const h = harness(), foreground = [], messages = []
  h.subscribe('foreground', item => foreground.push(item))
  h.subscribe('notification', item => messages.push(item))
  h.watchAnnotationChat('project-a'); const first = h.sockets[0]; first.open()
  h.document.visibilityState = 'hidden'; h.document.fire('visibilitychange')
  assert.equal(foreground.length, 0)
  h.advance(60000); h.document.visibilityState = 'visible'; h.document.fire('visibilitychange')
  assert.equal(h.sockets.length, 2)
  assert.equal(first.readyState, 3)
  assert.equal(foreground.length, 1)
  h.sockets[1].open()
  assert.ok(h.sockets[1].sent.some(value => JSON.parse(value).projectId === 'project-a'))
  first.message({ type: 'notification', id: 'stale' })
  assert.equal(messages.length, 0)
  h.sockets[1].message({ type: 'notification', id: 'current' })
  assert.equal(messages.length, 1)
})

test('短暂切换仍补查未读，连续前台事件合并，网络恢复强制重连', () => {
  const h = harness(); let resumes = 0
  h.subscribe('foreground', () => resumes++)
  h.ensureConnected().open()
  h.advance(2000); h.window.fire('focus'); h.window.fire('pageshow')
  assert.equal(resumes, 1)
  assert.equal(h.sockets.length, 1)
  h.advance(1000); h.window.fire('online')
  assert.equal(h.sockets.length, 2)
  assert.equal(resumes, 2)
})

test('心跳超时重连，pong 延续存活，挂起的 CONNECTING 连接恢复后重建', () => {
  const h = harness(); h.ensureConnected().open()
  h.advance(50000); h.sockets[0].message({ type: 'pong' }); h.heartbeat()
  assert.equal(h.sockets.length, 1)
  h.advance(80000); h.heartbeat()
  assert.equal(h.sockets.length, 2)
  h.advance(16000); h.window.fire('focus')
  assert.equal(h.sockets.length, 3)
})

test('后台定时器未触发时仍响应服务端心跳，旧连接不能续报在线', () => {
  const h = harness(); h.ensureConnected().open()
  const first = h.sockets[0]
  h.advance(60000)
  first.message({ type: 'ping' })
  assert.deepEqual(first.sent.filter(value => value === 'ping'), ['ping'])
  h.heartbeat()
  assert.equal(h.sockets.length, 1)
  h.window.fire('online'); h.sockets[1].open()
  first.message({ type: 'ping' })
  assert.deepEqual(first.sent.filter(value => value === 'ping'), ['ping', 'ping'])
  h.sockets[1].message({ type: 'ping' })
  assert.deepEqual(h.sockets[1].sent.filter(value => value === 'ping'), ['ping'])
})

test('退出登录后前台事件不复活连接，再次登录可恢复监听', () => {
  const h = harness(); h.ensureConnected().open(); h.closeSocket()
  h.advance(100000); h.window.fire('online'); h.document.fire('resume')
  assert.equal(h.sockets.length, 1)
  h.storage.delete('token'); h.ensureConnected()
  assert.equal(h.sockets.length, 1)
  h.storage.set('token', 'second-login'); h.ensureConnected().open()
  h.advance(1000); h.window.fire('online')
  assert.equal(h.sockets.length, 3)
})

test('短暂后台返回也立即换连接，网络恢复不被 focus 合并吞掉', () => {
  const h = harness(); h.ensureConnected().open()
  h.window.fire('focus')
  h.window.fire('online')
  assert.equal(h.sockets.length, 2)
  h.sockets[1].open()
  h.document.visibilityState = 'hidden'; h.document.fire('visibilitychange')
  h.advance(100); h.document.visibilityState = 'visible'; h.document.fire('visibilitychange')
  assert.equal(h.sockets.length, 3)
})

const flush = async () => { for (let i = 0; i < 10; i++) await Promise.resolve() }
function lifecycle() {
  const mounts = [], unmounts = [], subscribers = new Map(), requests = []
  return {
    mounts, unmounts, subscribers, requests, chatLoadDeadline, settleMentionReply,
    onMounted: fn => mounts.push(fn), onBeforeUnmount: fn => unmounts.push(fn),
    localStorage: { getItem: key => ({ token: 'test-only', user_id: 'actor' })[key] },
    window: { setInterval: () => 1, clearInterval() {}, setTimeout() {}, clearTimeout() {} }, AbortController, console,
    subscribe(type, fn) { subscribers.set(type, fn); return () => subscribers.delete(type) },
    request(options) { return new Promise(resolve => requests.push({ ...options, resolve })) },
  }
}

test('增量校准保持顺序、移除失权会话，并隔离本地修改', () => {
  const schemas = [{ key: 0, lastMessage: 1 }]
  const first = decodeCatalog({ versions: 'a', meta: { order: 'v0v' }, schemas,
    blocks: [[0, [[0, 'b', null]]], [31, [[0, 'a', { preview: 'original' }], [0, 'c', null]]]] })
  first.catalog.items[0].lastMessage.preview = 'edited'
  const next = decodeCatalog({ versions: 'b', meta: { order: 'vv' }, schemas: [], blocks: [[0, []]] }, first.snapshot)
  assert.deepEqual(next.catalog.items.map(row => row.key), ['a', 'c'])
  assert.equal(next.catalog.items[0].lastMessage.preview, 'original')
  assert.throws(() => decodeCatalog({ versions: 'b', meta: { order: 'v' }, blocks: [] }))
})

test('新消息只合并更新受影响的会话，连接恢复按版本校准', async () => {
  const h = lifecycle(), timers = new Map()
  let time = 0, timerId = 0, poll, pollInterval, topics = 0
  const requests = []
  const projectId = 'aeabc012-3456-789a-bcde-123456789001'
  const key = 'discussion:' + projectId
  const unchanged = { key: 'annotation:unchanged', kind: 'annotation', unread: 7, mentionUnread: 1 }
  const initial = { key, kind: 'discussion', unread: 1, mentionUnread: 0 }
  const updated = { ...initial, unread: 3, mentionUnread: 2, lastMessage: { preview: '新消息' } }
  const document = { visibilityState: 'visible' }
  const clock = {
    now: () => time,
    setTimer(fn, delay) { timers.set(++timerId, { fn, at: time + delay }); return timerId },
    clearTimer(id) { timers.delete(id) },
  }
  const advance = async ms => {
    time += ms
    for (const [id, timer] of [...timers]) if (timer.at <= time) { timers.delete(id); void timer.fn() }
    await flush()
  }
  const source = readFileSync(new URL('../src/composables/useAnnotationFollowed.js', import.meta.url), 'utf8')
  const useStore = runInNewContext(source.replace(/^import .*\r?\n/gm, '').replaceAll('export function ', 'function ') + '\n;useAnnotationFollowed', {
    ...h, ref, computed, document, decodeCatalog, Date: { now: () => 100000 + time },
    Math: Object.assign(Object.create(Math), { random: () => 0.5 }),
    window: { ...h.window, setTimeout: clock.setTimer, clearTimeout: clock.clearTimer,
      setInterval(fn, interval) { poll = fn; pollInterval = interval; return 1 } },
    createCoalescedRefresh: (run, options) => createCoalescedRefresh(run, { ...options, ...clock }),
    chatRequest: async (path, options) => {
      requests.push({ path, options })
      if (path === 'sessions/updates') return { items: [updated] }
      const first = !options.params.versions
      return { sync: 'blocks1', versions: first ? 'initial' : 'next',
        meta: { order: '01', mentionTotal: first ? 1 : 3 },
        schemas: [{ key: 0, kind: 1, unread: 2, mentionUnread: 3, lastMessage: 4 }],
        blocks: first ? [[0, [[0, ...Object.values(unchanged)]]], [1, [[0, ...Object.values(initial)]]]]
          : [[1, [[0, ...Object.values(updated)]]]] }
    },
    isChatNotification, CONVERSATION_NOTIFICATION_TYPES,
    ensureConnected() {}, applySessionCategories() {},
    useChatTopics: () => ({ refresh: async () => { topics++ } }),
    useProjectChatDock: () => ({ state: { windows: [] } }), refreshOpenAnnotationStatuses: async () => {},
  })
  const store = useStore(); h.mounts.forEach(fn => fn()); await advance(2200); await advance(0)
  assert.equal(requests.length, 1); assert.equal(topics, 1)
  assert.ok(pollInterval >= 60000 && pollInterval < 75000)
  poll(); await advance(400); assert.equal(requests.length, 1)
  for (let count = 0; count < 20; count++) {
    h.subscribers.get('chat_message')({ projectType: 'discussion', projectId })
    h.subscribers.get('chat_remote_message_changed')({ kind: 'message', projectType: 'discussion', projectId })
    h.subscribers.get('chat_sessions_changed')({ kind: 'read', projectType: 'discussion', projectId })
    h.subscribers.get('notification')({ notification: {
      notification_type: 'discussion_chat', related_project_type: 'discussion', related_entity_id: projectId,
    } })
  }
  await advance(1999); assert.equal(requests.length, 1)
  await advance(1); assert.equal(requests.length, 2)
  assert.equal(requests[1].path, 'sessions/updates')
  assert.equal(requests[1].options.params.keys, key)
  assert.equal(store.sessions.value.find(row => row.key === key).lastMessage.preview, '新消息')
  assert.equal(store.sessions.value.find(row => row.key === unchanged.key).unread, 7)
  assert.equal(store.mentionTotal.value, 3)
  h.subscribers.get('notification')({ notification: { notification_type: 'workflow' } })
  await advance(3000); assert.equal(requests.length, 2)
  h.subscribers.get('chat_realtime_recovered')()
  await advance(1400); assert.equal(requests.length, 3)
  assert.equal(requests[2].path, 'sessions')
  assert.equal(requests[2].options.params.versions, 'initial')
  assert.equal(store.sessions.value.find(row => row.key === unchanged.key).unread, 7)
  assert.equal(store.sessions.value.find(row => row.key === key).unread, 3)
  h.subscribers.get('chat_mention_changed')({ relayed: true })
  await advance(3000); assert.equal(requests.length, 4)
  document.visibilityState = 'hidden'
  await advance(70000); poll(); await advance(400); assert.equal(requests.length, 4)
  assert.equal(topics, 1)
  h.unmounts.forEach(fn => fn())
})

test('前台恢复立即补查会话，旧挂起请求迟到也不能覆盖新未读数', async () => {
  const h = lifecycle()
  let time = 0, timerId = 0
  const timers = new Map()
  const clock = {
    now: () => time,
    setTimer: (fn, delay) => { timers.set(++timerId, { fn, at: time + delay }); return timerId },
    clearTimer: id => timers.delete(id),
  }
  const advance = async ms => {
    time += ms
    for (const [id, timer] of [...timers]) if (timer.at <= time) { timers.delete(id); void timer.fn() }
    await flush()
  }
  const source = readFileSync(new URL('../src/composables/useAnnotationFollowed.js', import.meta.url), 'utf8')
  const useStore = runInNewContext(source.replace(/^import .*\r?\n/gm, '').replaceAll('export function ', 'function ') + '\n;useAnnotationFollowed', {
    ...h, ref, computed, chatRequest: (_path, options) => h.request(options),
    Math: Object.assign(Object.create(Math), { random: () => 0.5 }),
    Date: { now: () => 100000 + time },
    window: { ...h.window, setTimeout: clock.setTimer, clearTimeout: clock.clearTimer },
    document: { visibilityState: 'visible' },
    createCoalescedRefresh: (run, options) => createCoalescedRefresh(run, { ...options, ...clock }),
    ensureConnected() {}, applySessionCategories() {},
    useChatTopics: () => ({ refresh: async () => {} }), useProjectChatDock: () => ({ state: { windows: [] } }),
    refreshOpenAnnotationStatuses: async () => {},
  })
  const store = useStore(); h.mounts.forEach(fn => fn())
  await advance(2200); await advance(0)
  assert.equal(h.requests.length, 1)
  h.subscribers.get('foreground')()
  h.subscribers.get('connected')()
  assert.equal(h.requests.length, 1)
  await advance(400)
  assert.equal(h.requests.length, 2)
  assert.equal(h.requests[0].signal.aborted, true)
  h.requests[1].resolve({ items: [{ key: 'new', kind: 'annotation', mentionUnread: 4 }], mentionTotal: 4 })
  await flush()
  assert.equal(store.mentionTotal.value, 4)
  h.requests[0].resolve({ items: [], mentionTotal: 0 }); await flush()
  assert.equal(store.mentionTotal.value, 4)
  store.refresh(); await advance(3000); assert.equal(h.requests.length, 3)
  h.subscribers.get('foreground')()
  h.subscribers.get('connected')()
  await advance(400)
  assert.equal(h.requests.length, 4)
  assert.equal(h.requests[2].signal.aborted, true)
  h.unmounts.forEach(fn => fn())
  h.requests[3].resolve({ items: [], mentionTotal: 99 }); await flush()
  assert.equal(store.mentionTotal.value, 0)
})

test('会话接口暂时繁忙时保留未读数，遵循节流补查且仅重试一次', async () => {
  const h = lifecycle(), timers = new Map()
  let time = 0, nextTimer = 0, requests = 0
  let response = { items: [{ key: 'room', kind: 'annotation', unread: 3 }], mentionTotal: 2 }
  const clock = {
    now: () => time,
    setTimer(fn, delay) { timers.set(++nextTimer, { fn, at: time + delay }); return nextTimer },
    clearTimer(id) { timers.delete(id) },
  }
  const advance = async ms => {
    time += ms
    for (const [id, timer] of [...timers]) if (timer.at <= time) { timers.delete(id); void timer.fn() }
    await flush()
  }
  const source = readFileSync(new URL('../src/composables/useAnnotationFollowed.js', import.meta.url), 'utf8')
  const useStore = runInNewContext(source.replace(/^import .*\r?\n/gm, '').replaceAll('export function ', 'function ') + '\n;useAnnotationFollowed', {
    ...h, ref, computed,
    Date: { now: () => time + 1 },
    Math: Object.assign(Object.create(Math), { random: () => 0.5 }),
    window: { ...h.window, setTimeout: clock.setTimer, clearTimeout: clock.clearTimer },
    document: { visibilityState: 'visible' },
    createCoalescedRefresh: (run, options) => createCoalescedRefresh(run, { ...options, ...clock }),
    chatRequest: async () => { requests++; if (response instanceof Error) throw response; return response },
    ensureConnected() {}, applySessionCategories() {},
    useChatTopics: () => ({ refresh: async () => {} }), useProjectChatDock: () => ({ state: { windows: [] } }),
    refreshOpenAnnotationStatuses: async () => { throw new Error('项目信息请求失败') },
  })
  const store = useStore(); h.mounts.forEach(fn => fn()); await advance(2200); await advance(0)
  assert.equal(store.mentionTotal.value, 2)
  const busy = Object.assign(new Error('服务繁忙'), { response: { status: 503, headers: { 'retry-after': '2' } } })
  response = busy; void store.refresh(); await advance(3000)
  assert.equal(store.mentionTotal.value, 2); assert.equal(store.error.value, '')
  assert.equal([...timers.values()][0].at, time + 2000)
  response = { items: [], mentionTotal: 0 }
  await advance(2000); assert.equal(requests, 2)
  await advance(1400); assert.equal(requests, 3)
  assert.equal(store.mentionTotal.value, 0); assert.equal(store.error.value, '')
  response = busy; void store.refresh(); await advance(3000)
  await advance(2000); await advance(1400)
  assert.equal(requests, 5); assert.equal(store.error.value, '会话目录加载失败，请重试')
  assert.equal(timers.size, 0)
  response = { items: [], mentionTotal: 4 }
  void store.refresh(); await advance(3000)
  response = Object.assign(new Error('超过并发限制'), { response: { status: 429, headers: { 'retry-after': '3' } } })
  void store.refresh(); await advance(3000)
  assert.equal([...timers.values()][0].at, time + 4500)
  await advance(4500)
  assert.equal(store.mentionTotal.value, 4); assert.equal(store.error.value, '')
  await advance(60000)
  void store.refresh(); await advance(1400); await advance(4500)
  assert.equal(store.error.value, '会话目录加载失败，请重试')
  // 卸载同时取消待执行的补查，不能在退出后继续请求。
  void store.refresh(); await advance(3000); assert.equal(timers.size, 1)
  h.unmounts.forEach(fn => fn()); assert.equal(timers.size, 0)
})

test('恢复补查未读提醒，忽略旧响应并避免实时事件和补查重复弹窗', async () => {
  const h = lifecycle(), displayed = []
  const source = readFileSync(new URL('../src/composables/useChatNotifications.js', import.meta.url), 'utf8')
  const useNotifications = runInNewContext(source.replace(/^import .*\r?\n/gm, '').replaceAll('export function ', 'function ') + '\n;useChatNotifications', {
    CHAT_NOTIFICATION_TYPES, CONVERSATION_NOTIFICATION_TYPES, createChatNotificationFeed, isPersistentChatNotification, isVisibleConversation,
    isChatWindowVisible: () => false, document: { visibilityState: 'hidden', hasFocus: () => false },
    createVisiblePolling: () => ({ start() {}, stop() {}, trigger() {} }),
    createCoalescedRefresh,
    ...h, h: (...args) => args, ElMessage: { info() {}, error() {} },
    ElNotification: options => { displayed.push(options); return { close() {} } },
    getNotifications: (params, options) => params.channel === 'business' ? Promise.resolve([]) : h.request({ params, ...options }),
    useProjectChatDock: () => ({ openChat() {} }), showDesktopNotification: item => { displayed.push(item); return true },
    isChatNotification, isChatMentionNotification, isChatAttentionNotification,
    notificationAcknowledgements:{has:()=>false,acknowledge:()=>{},subscribe:()=>()=>{}},
  })
  useNotifications(); h.mounts.forEach(fn => fn())
  await flush()
  h.subscribers.get('foreground')()
  await flush()
  assert.equal(h.requests[0].signal.aborted, true)
  assert.equal(h.requests[1].params.unread_only, true)
  const item = { id: 'mention-1', notification_type: 'annotation_project_chat_mention', is_read: false }
  h.requests[1].resolve([item]); await flush()
  assert.equal(displayed.length, 1)
  h.requests[0].resolve([{ ...item, id: 'obsolete' }]); await flush()
  assert.equal(displayed.length, 1)
  h.subscribers.get('notification')({ notification: item })
  assert.equal(displayed.length, 1)
  h.unmounts.forEach(fn => fn())
})

test('群聊事件风暴合并为一次目录刷新，后台暂停，前台立即补查', async () => {
  const h = lifecycle(), timers = new Map(), document = { visibilityState: 'visible' }
  let nextTimer = 0, topics = 0
  let time = 0
  h.window.setTimeout = (fn, delay) => { timers.set(++nextTimer, { fn, delay }); return nextTimer }
  h.window.clearTimeout = id => timers.delete(id)
  const advance = async ms => {
    time += ms
    for (const [id, timer] of [...timers]) if (timer.delay <= ms) { timers.delete(id); void timer.fn() }
    await flush()
  }
  const source = readFileSync(new URL('../src/composables/useAnnotationFollowed.js', import.meta.url), 'utf8')
  const useStore = runInNewContext(source.replace(/^import .*\r?\n/gm, '').replaceAll('export function ', 'function ') + '\n;useAnnotationFollowed', {
    Math: Object.assign(Object.create(Math), { random: () => 0.5 }),
    Date: { now: () => 100000 + time },
    ...h, document, ref, computed, chatRequest: (_path, options) => h.request(options),
    createCoalescedRefresh: (run, options) => createCoalescedRefresh(run, {
      ...options, now: () => time, setTimer: h.window.setTimeout, clearTimer: h.window.clearTimeout,
    }),
    isChatNotification, CONVERSATION_NOTIFICATION_TYPES,
    ensureConnected() {}, applySessionCategories() {},
    useChatTopics: () => ({ refresh: async () => { topics++ } }),
    useProjectChatDock: () => ({ state: { windows: [] } }), refreshOpenAnnotationStatuses: async () => {},
  })
  const store = useStore(); h.mounts.forEach(fn => fn()); await advance(2200); await advance(0)
  h.requests[0].resolve({ items: [] }); await flush()
  for (let i = 0; i < 60; i++) {
    h.subscribers.get('notification')({})
    h.subscribers.get('chat_sessions_changed')({})
  }
  assert.equal(h.requests.length, 1)
  assert.equal(timers.size, 1)
  await advance(3000)
  assert.equal(h.requests.length, 2)
  h.requests[1].resolve({ items: [] }); await flush()
  assert.equal(topics, 1)
  document.visibilityState = 'hidden'
  await store.refresh()
  assert.equal(h.requests.length, 2)
  await advance(180000)
  document.visibilityState = 'visible'; h.subscribers.get('foreground')()
  await advance(1400)
  assert.equal(h.requests.length, 3)
  h.unmounts.forEach(fn => fn())
  assert.equal(timers.size, 0)
})


test('引用回复保留未展示会话的提及总数，迟到目录不恢复已回复提醒', async () => {
  const h = lifecycle()
  const room = { key: 'discussion:demo', kind: 'discussion', unread: 9, mentionUnread: 2, mentionMessageIds: ['a', 'b'] }
  let response = { items: [room], mentionTotal: 5 }
  const source = readFileSync(new URL('../src/composables/useAnnotationFollowed.js', import.meta.url), 'utf8')
  const api = runInNewContext(source.replace(/^import .*\r?\n/gm, '').replaceAll('export function ', 'function ') + '\n;({useAnnotationFollowed,settleRepliedMention})', {
    ...h, ref, computed, document: { visibilityState: 'visible' },
    createCoalescedRefresh: run => ({ schedule: () => run(), stop() {} }),
    chatRequest: async () => response, ensureConnected() {}, applySessionCategories() {},
    useChatTopics: () => ({ refresh: async () => {} }), useProjectChatDock: () => ({ state: { windows: [] } }),
    refreshOpenAnnotationStatuses: async () => {},
  })
  const store = api.useAnnotationFollowed(); h.mounts.forEach(fn => fn())
  await store.refresh(); await flush()
  assert.equal(store.mentionTotal.value, 5)
  api.settleRepliedMention('discussion', 'demo', 'a')
  assert.equal(store.mentionTotal.value, 4)
  api.settleRepliedMention('discussion', 'demo', 'a')
  assert.equal(store.mentionTotal.value, 4)
  await store.refresh(); await flush()
  assert.equal(store.mentionTotal.value, 4)
  assert.equal(store.sessions.value[0].unread, 9)
  assert.deepEqual([...store.sessions.value[0].mentionMessageIds], ['b'])
  response = { items: [{ ...room, mentionUnread: 1, mentionMessageIds: ['b'] }], mentionTotal: 4 }
  await store.refresh(); await flush()
  assert.equal(store.mentionTotal.value, 4)
  h.unmounts.forEach(fn => fn())
})
