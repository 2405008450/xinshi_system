import test from 'node:test'
import { groupConsecutiveMentions, mentionHistoryRanges } from '../src/utils/chatMentionSort.js'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'

const source = readFileSync(new URL('../src/composables/useChatMentions.js', import.meta.url), 'utf8')

function harness() {
  const mounted = [], unmounted = [], watches = [], requests = [], events = new Map(), timers = new Map()
  let serial = 0, poll, pollDelay
  const context = {
    mentionHistoryRanges,
    chatLoadDeadline:task=>task(),
    ref: value => ({ value }),
    watch: (target, callback) => watches.push({ target, callback }),
    onMounted: callback => mounted.push(callback), onBeforeUnmount: callback => unmounted.push(callback),
    subscribe: (name, callback) => { events.set(name, callback); return () => events.delete(name) },
    localStorage: { getItem: () => 'test-user' }, AbortController,
    setTimeout: callback => { const id = ++serial; timers.set(id, callback); return id },
    clearTimeout: id => timers.delete(id),
    setInterval: (fn, ms) => { poll = fn; pollDelay = ms; return ++serial },
    clearInterval: () => { poll = null },
    chatRequest: (path, options) => new Promise((resolve, reject) => requests.push({ path, ...options, resolve, reject })),
  }
  runInNewContext(source.replace(/^import .+\r?\n/gm, '').replace('export function', 'function'), context)
  const keyword = { value: '' }, active = { value: true }, filters = { value: {} }
  const state = context.useChatMentions(keyword, active, filters)
  const change = async (target, value) => {
    target.value = value
    watches.find(item => item.target === target).callback(value)
    await settle()
  }
  return { state, requests, events, keyword, active, filters, change, mount: () => mounted.forEach(fn => fn()),
    poll: () => poll?.(), get pollDelay() { return pollDelay },
    stop: () => unmounted.forEach(fn => fn()), fire: () => { const callbacks = [...timers.values()]; timers.clear(); callbacks.forEach(fn => fn()) } }
}
const settle = async () => { for (let i = 0; i < 5; i++) await Promise.resolve() }
const data = (items, more = false, total = items.length) => ({ items, total, hasMore: more, nextBefore: more ? items.at(-1).sequenceNo : null })
const message = seq => ({ messageId: `m${seq}`, sequenceNo: seq })

test('按会话每 15 秒静默刷新，空列表和继续加载按钮不闪动，后台失败保留上次结果', async t => {
  const h = harness()
  t.after(h.stop)
  h.filters.value = { sort: 'session_desc', mentionKind: 'personal' }
  h.mount()
  assert.equal(h.pollDelay, 15000)
  assert.equal(h.state.loading.value, true)
  h.requests[0].resolve(data([]))
  await settle()
  h.poll(); h.fire()
  assert.equal(h.state.loading.value, false)
  assert.equal(h.requests[1].params.history_range, 'today')
  h.events.get('chat_mention_changed')(); h.fire()
  assert.equal(h.requests.length, 2)
  h.requests[1].resolve(data([message(5)]))
  await settle()
  h.fire()
  assert.equal(h.state.loading.value, false)
  h.requests[2].reject({ detail: '网络暂时断开' })
  await settle()
  assert.equal(h.state.error.value, '')
  assert.equal(h.state.total.value, 1)
  assert.equal(h.state.items.value[0].messageId, 'm5')
  h.events.get('foreground')()
  assert.equal(h.state.loading.value, false)
  await h.change(h.filters, { ...h.filters.value, historyRange: 'yesterday' })
  assert.equal(h.requests[3].signal.aborted, true)
  assert.equal(h.state.loading.value, true)
  h.requests[4].resolve(data([message(5), message(3)]))
  await settle()
  assert.equal(h.state.loading.value, false)
  assert.equal(h.state.total.value, 2)
})

test('静默更新期间可手动加载更多，恢复事件不打断用户正在追加的页', async t => {
  const h = harness()
  t.after(h.stop)
  h.mount()
  h.requests[0].resolve(data([message(4)], true, 2))
  await settle()
  h.events.get('chat_mentions_refresh')()
  assert.equal(h.state.loading.value, false)
  const more = h.state.loadMore()
  assert.equal(h.requests[1].signal.aborted, true)
  assert.equal(h.requests[2].params.before, 4)
  assert.equal(h.state.loading.value, true)
  h.events.get('foreground')()
  assert.equal(h.requests[2].signal.aborted, false)
  h.requests[2].resolve(data([message(3)], false, 2))
  await more
  h.requests[1].resolve(data([]))
  await settle()
  assert.deepEqual(Array.from(h.state.items.value, row => row.messageId), ['m4', 'm3'])
  assert.equal(h.state.loading.value, false)
})

test('按会话跨页追加时同一会话只出现一次，切回按时间清空游标且保留发送人', async t => {
  const h = harness()
  t.after(h.stop)
  const filters = { sort: 'session_desc', mentionKind: 'personal', senderNames: ['甲'] }
  const row = (seq, key) => ({ ...message(seq), key })
  h.filters.value = filters
  h.mount()
  h.requests[0].resolve({ ...data([row(9, 'a'), row(5, 'a')], true, 4), nextBefore: 'v3.page2' })
  await settle()
  const more = h.state.loadMore()
  assert.equal(h.requests[1].params.sort, 'session_desc')
  assert.equal(h.requests[0].params.history_range, 'today')
  assert.equal(h.requests[1].params.history_range, 'today')
  assert.equal(h.requests[1].params.before, 'v3.page2')
  h.requests[1].resolve(data([row(1, 'a'), row(8, 'b')], false, 4))
  await more
  const groups = groupConsecutiveMentions(h.state.items.value)
  assert.deepEqual(groups.map(group => group.map(item => item.sequenceNo)), [[9, 5, 1], [8]])
  assert.equal(h.state.total.value, 4)
  await h.change(h.filters, { ...filters, sort: 'time_desc' })
  assert.equal(h.requests[2].params.before, null)
  assert.equal(h.requests[2].params.sort, 'time_desc')
  assert.equal(h.requests[2].params.history_range, undefined)
  assert.equal(h.requests[2].params.sender_names, JSON.stringify(['甲']))
  h.requests[2].resolve(data([row(9, 'a'), row(8, 'b'), row(5, 'a'), row(1, 'a')]))
  await settle()
  assert.deepEqual(groupConsecutiveMentions(h.state.items.value).map(group => group.length), [1, 1, 2])
})

test('扩大按会话范围会重排组内历史，补齐被旧消息挤到下一页的当天提及', async t => {
  const h = harness()
  t.after(h.stop)
  const filters = { sort: 'session_desc', mentionKind: 'personal', includeSenders: true }
  const today = [{ ...message(100), key: 'a' }, { ...message(99), key: 'b' }]
  h.filters.value = filters
  h.mount()
  h.requests[0].resolve(data(today))
  await settle()
  await h.change(h.filters, { ...filters, historyRange: 'yesterday' })
  assert.equal(h.requests[1].params.before, null)
  assert.equal(h.requests[1].params.history_range, 'yesterday')
  assert.equal(h.state.items.value.length, 2)
  const history = Array.from({ length: 49 }, (_, i) => ({ ...message(98 - i), key: 'a' }))
  h.requests[1].resolve(data([today[0], ...history], true, 52))
  await settle()
  assert.equal(h.requests[2].params.before, 50)
  assert.equal(h.requests[2].params.history_range, 'yesterday')
  h.requests[2].resolve(data([today[1], { ...message(1), key: 'b' }], false, 52))
  await settle()
  assert.deepEqual(groupConsecutiveMentions(h.state.items.value).map(group => group.length), [50, 2])
  assert.equal(h.state.total.value, 52)
  assert.equal(h.state.hasMore.value, false)
})

test('按会话快速切换范围只采用最终结果，刷新和发送人统计沿用范围，缩小范围清除历史游标', async t => {
  const h = harness()
  t.after(h.stop)
  const filters = { sort: 'session_desc', mentionKind: 'personal', senderNames: ['甲'], includeSenders: true }
  h.keyword.value = '确认'
  h.filters.value = filters
  h.mount()
  for (const historyRange of ['week', 'month', 'all']) {
    await h.change(h.filters, { ...filters, historyRange })
    const { params } = h.requests.at(-1)
    assert.equal(h.requests.at(-2).signal.aborted, true)
    assert.equal(params.history_range, historyRange)
    assert.equal(params.keyword, '确认')
    assert.equal(params.include_senders, true)
    assert.equal(params.sender_names, '["甲"]')
    assert.equal(params.before, null)
  }
  h.requests[3].resolve({ ...data([message(5)], true, 6), senders: [{ name: '甲', count: 6 }] })
  h.requests[2].resolve(data([message(1)]))
  await settle()
  assert.equal(h.state.total.value, 6)
  assert.equal(h.state.senders.value[0].count, 6)
  h.events.get('foreground')()
  assert.equal(h.requests[4].params.history_range, 'all')
  await h.change(h.filters, { ...filters, historyRange: 'today' })
  assert.equal(h.requests[5].params.before, null)
  assert.equal(h.state.items.value.length, 0)
  assert.equal(h.state.hasMore.value, false)
  h.requests[5].resolve(data([]))
  await settle()
  assert.equal(h.state.total.value, 0)
})

for (const event of ['foreground', 'chat_mentions_refresh']) test(`${event} 取消挂起提及查询并补查，迟到旧结果不能覆盖新提及`,async()=>{
 const h=harness();h.mount()
 h.events.get(event)();await settle()
 assert.equal(h.requests[0].signal.aborted,true)
 h.requests[1].resolve(data([message(2)]));await settle()
 h.requests[0].resolve(data([message(1)]));await settle()
 assert.deepEqual(Array.from(h.state.items.value,row=>row.messageId),['m2'])
 h.stop()
})

test('状态与关键词共同分页，切换状态取消旧请求，返回全局提及移除状态限制', async () => {
  const h = harness(); h.keyword.value = '确认'
  h.filters.value = { projectType: 'annotation', projectStatus: 'trial_in_progress' }; h.mount()
  h.requests[0].resolve(data([message(80)], true, 2)); await settle()
  const more = h.state.loadMore()
  assert.equal(h.requests[1].params.project_type, 'annotation')
  assert.equal(h.requests[1].params.project_status, 'trial_in_progress')
  assert.equal(h.requests[1].params.keyword, '确认')
  assert.equal(h.requests[1].params.before, 80)
  await h.change(h.filters, { projectType: 'annotation', projectStatus: 'client_feedback' })
  assert.equal(h.requests[1].signal.aborted, true)
  assert.equal(h.requests[2].params.before, null)
  assert.equal(h.state.total.value, 0)
  h.requests[2].resolve(data([message(50)])); await settle()
  h.requests[1].resolve(data([message(79)])); await more
  assert.deepEqual(Array.from(h.state.items.value, row => row.messageId), ['m50'])
  await h.change(h.filters, {})
  assert.equal(h.requests[3].params.project_type, undefined)
  assert.equal(h.requests[3].params.project_status, undefined)
  h.requests[3].resolve(data([message(90), message(50)])); await settle()
  assert.equal(h.state.total.value, 2)
  h.stop()
})

test('历史提及搜索取消前一请求，迟到响应不能覆盖最新结果', async () => {
  const h = harness(); h.mount()
  await h.change(h.keyword, '旧消息')
  assert.equal(h.requests[0].signal.aborted, true)
  await h.change(h.keyword, '新消息')
  assert.equal(h.requests[1].signal.aborted, true)
  h.requests[2].resolve(data([message(3)])); await settle()
  h.requests[1].resolve(data([message(1)])); h.requests[0].resolve(data([message(0)])); await settle()
  assert.deepEqual(Array.from(h.state.items.value, row => row.messageId), ['m3'])
  assert.equal(h.state.total.value, 1)
  assert.equal(h.requests[2].params.keyword, '新消息')
  await h.change(h.keyword, '')
  assert.equal(h.requests.length, 4)
  assert.equal(h.requests[3].params.before, null)
  h.stop()
})

test('加载更多沿用同一筛选和游标，重复消息去重，离开面板取消请求', async () => {
  const h = harness(); h.keyword.value = '确认'; h.mount()
  h.requests[0].resolve(data([message(8), message(7)], true, 4)); await settle()
  const pending = h.state.loadMore()
  assert.equal(h.requests[1].params.before, 7)
  assert.equal(h.requests[1].params.keyword, '确认')
  h.requests[1].resolve(data([message(7), message(6)], false, 4)); await pending
  assert.deepEqual(Array.from(h.state.items.value, row => row.messageId), ['m8', 'm7', 'm6'])
  assert.equal(h.state.hasMore.value, false)
  const reload = h.state.reload()
  await h.change(h.active, false)
  assert.equal(h.requests[2].signal.aborted, true)
  h.requests[2].resolve(data([message(100)])); await reload
  assert.equal(h.state.items.value.length, 0)
  assert.equal(h.state.loading.value, false)
  h.stop(); assert.equal(h.events.size, 0)
})

test('实时刷新保留已展开的历史范围，并移除撤回消息', async () => {
  const h = harness(); h.mount()
  const first = Array.from({ length: 50 }, (_, i) => message(100 - i))
  h.requests[0].resolve(data(first, true, 60)); await settle()
  const more = h.state.loadMore()
  h.requests[1].resolve(data(Array.from({ length: 10 }, (_, i) => message(50 - i)), false, 60)); await more
  h.events.get('chat_mention_changed')(); h.fire()
  // 撤回第 100 条后，新消息 101 补入第一页，旧的第二页仍需刷新。
  h.requests[2].resolve(data([message(101), ...first.slice(1)], true, 60)); await settle()
  assert.equal(h.requests[3].params.before, 51)
  h.requests[3].resolve(data(Array.from({ length: 10 }, (_, i) => message(50 - i)), false, 60)); await settle()
  assert.equal(h.state.items.value.length, 60)
  assert.equal(h.state.items.value[0].messageId, 'm101')
  assert.equal(h.state.items.value.some(row => row.messageId === 'm100'), false)
  h.stop()
})

test('失败不吞掉错误，重试可恢复历史提及列表', async () => {
  const h = harness(); h.mount()
  h.requests[0].reject({ detail: '暂时无法加载' }); await settle()
  assert.equal(h.state.error.value, '暂时无法加载')
  assert.equal(h.state.loading.value, false)
  const retry = h.state.reload()
  h.requests[1].resolve(data([message(1)])); await retry
  assert.equal(h.state.error.value, '')
  assert.equal(h.state.items.value.length, 1)
  h.stop()
})

test('多选发送人作为同一条件传递，切换时取消旧请求并重置分页',async()=>{
 const h=harness();h.mount();h.requests[0].resolve(data([message(1)]));await settle()
 await h.change(h.filters,{senderNames:['甲','乙'],includeSenders:true})
 assert.equal(h.requests[1].params.sender_names,JSON.stringify(['甲','乙']))
 assert.equal(h.requests[1].params.before,null)
 await h.change(h.filters,{senderNames:['乙'],includeSenders:true})
 assert.equal(h.requests[1].signal.aborted,true)
 h.requests[2].resolve(data([message(2)]));await settle()
 h.requests[1].resolve(data([message(3)]));await settle()
 assert.deepEqual(Array.from(h.state.items.value,row=>row.messageId),['m2']);h.stop()
})
