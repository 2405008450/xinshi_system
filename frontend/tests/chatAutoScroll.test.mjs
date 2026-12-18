import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { createRenderer, nextTick, shallowRef } from 'vue'

// 使用真实 Vue 生命周期，尺寸变化及滚动事件由测试控制。
const source = readFileSync(new URL('../src/composables/useChatAutoScroll.js', import.meta.url), 'utf8')
const vueUrl = new URL('../node_modules/vue/dist/vue.runtime.esm-bundler.js', import.meta.url).href
const { useChatAutoScroll } = await import(`data:text/javascript,${encodeURIComponent(source.replace("from 'vue'", `from '${vueUrl}'`))}`)
const renderer = createRenderer({ createComment: () => ({}), insert() {}, remove() {}, parentNode() {}, nextSibling() {} })

function setup() {
  let resize, disconnected = false, listener, api, top = 0
  globalThis.ResizeObserver = class {
    constructor(callback) { resize = callback }
    observe() {}
    disconnect() { disconnected = true }
  }
  const element = { clientHeight: 200, scrollHeight: 1000, firstElementChild: {}, addEventListener: (_, fn) => { listener = fn }, removeEventListener: () => { listener = null } }
  Object.defineProperty(element, 'scrollTop', { get: () => top, set: value => { top = Math.max(0, Math.min(value, element.scrollHeight - element.clientHeight)) } })
  const viewport = shallowRef(element), active = shallowRef(true)
  const app = renderer.createApp({ setup() { api = useChatAutoScroll(() => viewport.value, () => active.value); return () => null } })
  app.mount({})
  return { element, active, api, resize: () => resize(), scroll: value => { element.scrollTop = value; listener() }, unmount: () => app.unmount(), disconnected: () => disconnected, listener: () => listener }
}

test('首次打开、图片延迟增高及输入区改变高度后持续定位到底部', async () => {
  const s = setup()
  try {
    await s.api.bottom(); assert.equal(s.element.scrollTop, 800)
    s.element.scrollHeight = 1700; s.resize(); assert.equal(s.element.scrollTop, 1500)
    s.element.clientHeight = 100; s.resize(); assert.equal(s.element.scrollTop, 1600)
  } finally { s.unmount() }
})

test('上翻历史时不打断，手动回到底部后恢复跟随', async () => {
  const s = setup()
  try {
    await s.api.bottom(); s.scroll(300)
    s.element.scrollHeight = 1500; s.resize(); assert.equal(s.element.scrollTop, 300)
    s.scroll(1300); s.element.scrollHeight = 1800; s.resize(); assert.equal(s.element.scrollTop, 1600)
  } finally { s.unmount() }
})

test('定位历史及加载更早消息时暂停，返回最新后恢复', async () => {
  const s = setup()
  try {
    await s.api.bottom(); s.api.pause(); s.scroll(800)
    s.element.scrollHeight = 1800; s.resize(); assert.equal(s.element.scrollTop, 800)
    await s.api.bottom(); assert.equal(s.element.scrollTop, 1600)
  } finally { s.unmount() }
})

test('隐藏窗口不滚动，恢复可见后的布局变化继续定位', async () => {
  const s = setup()
  try {
    await s.api.bottom(); s.active.value = false
    s.element.scrollHeight = 1600; s.resize(); assert.equal(s.element.scrollTop, 800)
    s.active.value = true; s.resize(); assert.equal(s.element.scrollTop, 1400)
  } finally { s.unmount() }
})

test('卸载清理尺寸监听和滚动事件', async () => {
  const s = setup(); await nextTick(); s.unmount()
  assert.equal(s.disconnected(), true); assert.equal(s.listener(), null)
})

test('后台结果到达时已上翻，即使距底部仅 10px 也不拉回', async () => {
  const s = setup()
  try {
    await s.api.bottom()
    s.scroll(790)
    assert.equal(await s.api.follow(), false)
    s.element.scrollHeight += 50
    s.resize()
    assert.equal(s.element.scrollTop, 790)
    s.scroll(850)
    const follow = s.api.follow()
    s.element.scrollHeight += 100
    assert.equal(await follow, true)
    assert.equal(s.element.scrollTop, 950)
  } finally { s.unmount() }
})

test('滚动事件尚未发出，图片增高或已排队的更新也不能覆盖用户移动', async () => {
  for (const resizeFirst of [true, false]) {
    const s = setup()
    try {
      await s.api.bottom()
      const pending = s.api.follow()
      s.element.scrollTop = 175
      s.element.scrollHeight = 1200
      if (resizeFirst) s.resize()
      assert.equal(await pending, false)
      s.resize()
      assert.equal(s.element.scrollTop, 175)
    } finally { s.unmount() }
  }
})

test('后台更新不解除定位锁，也不在卸载后继续滚动', async () => {
  const s = setup()
  await s.api.bottom()
  const pending = s.api.follow()
  s.api.setLocateLock(true)
  assert.equal(await pending, false)
  assert.equal(await s.api.follow(), false)
  await s.api.bottom()
  const detached = s.api.follow()
  s.unmount()
  s.element.scrollHeight = 1600
  assert.equal(await detached, false)
  assert.equal(s.element.scrollTop, 800)
})

for (const [name, start, end, method] of [
  ['ChatConversation', 'async function sync()', 'async function returnLatest()', 'sync'],
  ['DiscussionConversation', 'async function goBottom()', 'async function loadEarlier()', 'refresh'],
]) {
  test(`${name} 请求发出后用户上翻，空刷新和有新消息都保留阅读位置`, async () => {
    const file = readFileSync(new URL(`../src/components/chat/${name}.vue`, import.meta.url), 'utf8')
    const functions = file.slice(file.indexOf(start), file.indexOf(end))
    const s = setup()
    try {
      for (const hasNew of [false, true]) {
        await s.api.bottom()
        const first = { id: '1', sequenceNo: 1 }, second = { id: '2', sequenceNo: 2 }
        const messages = shallowRef([first]), pendingNew = shallowRef(0), error = shallowRef('')
        let resolve
        const request = () => new Promise(done => { resolve = done })
        const refresh = runInNewContext(`
          let requestVersion = 0, controller, searchTimer, refreshLoadedMessages = false, syncedSequence = 1
          ${functions}
          ${method}
        `, {
          AbortController, window: { setTimeout, clearTimeout }, props: { active: true, projectId: 'room' },
          disposed: false, initialized: true, generation: 1, loading: shallowRef(false), loadingEarlier: shallowRef(false),
          base: 'room', viewingHistory: shallowRef(false), searchFiltering: shallowRef(false), storageReady: shallowRef(true),
          keyword: shallowRef(''), favoritesOnly: shallowRef(false), searchParams: () => ({}),
          messages, error, pendingNew, request, chatRequest: request, autoScroll: s.api,
          messageFreshness: { begin: () => () => {} }, canRefresh: () => true, emit() {}, resumeQueue() {},
          isOptimisticMessage: () => false, lastRealMessageId: () => messages.value.at(-1)?.id,
          merge(items) { if (items.includes(second)) messages.value.push(second) },
        })
        const pending = refresh()
        s.scroll(175)
        const items = method === 'refresh' ? [first] : []
        if (hasNew) items.push(second)
        resolve({ items, hasMore: false })
        await pending
        assert.equal(error.value, '')
        assert.equal(s.element.scrollTop, 175)
        assert.equal(Boolean(pendingNew.value), hasNew)
      }
    } finally { s.unmount() }
  })
}
