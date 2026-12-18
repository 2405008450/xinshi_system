import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { runInNewContext } from 'node:vm'
import { computed, effectScope, nextTick, reactive, shallowRef, watch } from 'vue'
import { watchLocateInterrupt } from '../src/utils/chatLocateInterrupt.js'
import { createChatMessageScroller } from '../src/utils/chatMessageScroll.js'

const source = readFileSync(new URL('../src/components/chat/DiscussionConversation.vue', import.meta.url), 'utf8')
const section = (start, end) => source.slice(source.indexOf(start), source.indexOf(end, source.indexOf(start)))
const activate = section('watch(() => props.active, active => {', 'async function refreshChangedMessage(')
const filter = section('watch([keyword, discussionFilterKey]', 'function normalizeLiveDiscussionMessage(')
const changeTarget = section('watch(() => [props.active, props.targetMessageId', 'const draft=')
const locate = section('onBeforeUnmount(() => {', 'defineExpose(')

function conversation(t, initialTarget = '', initialKeyword = '') {
  const requests = [], aligned = []
  const keyword = shallowRef(initialKeyword)
  const props = reactive({ active: true, targetMessageId: initialTarget, targetMessageSeq: 1 })
  const messages = shallowRef(initialTarget ? [] : [{ id: '1' }])
  const viewport = Object.assign(new EventTarget(), {
    clientHeight: 200, scrollHeight: 900, scrollTop: 40, clientLeft: 0, clientWidth: 300,
    getBoundingClientRect: () => ({ top: 0, left: 0, height: 200 }),
    querySelector(selector) {
      const row = messages.value.find(item => selector === `[data-message-id="${item.id}"]`)
      return row && {
        getBoundingClientRect: () => ({ top: 350 - viewport.scrollTop, height: 20 }),
        animate: () => aligned.push(row.id),
      }
    },
  })
  const list = shallowRef(initialTarget ? null : viewport)
  const scope = effectScope()
  let locked = false, unmount
  const setLocateLock = value => { locked = value }
  const env = {
    props, messages, list, nextTick, watch, watchLocateInterrupt, AbortController, clearTimeout, clearInterval,
    onBeforeUnmount: callback => { unmount = callback }, setInterval: () => 1,
    base: 'discussions/room', storageReady: shallowRef(!initialTarget), loading: shallowRef(false),
    keyword, setTimeout, discussionFilterKey: () => '', closeSearch: () => { keyword.value = '' },
    searchFiltering: computed(() => !!keyword.value), loadingEarlier: shallowRef(false), pendingNew: shallowRef(false),
    hasEarlier: shallowRef(false), error: shallowRef(''),
    messageFreshness: { begin: () => () => {}, isStale: () => false },
    messageRefresh: { stop() {} }, cleanup: [], atBottom: () => false, pruneMessageWindow() {},
    autoScroll: { pause() {}, setLocateLock },
    messageScroller: createChatMessageScroller({ settleMs: 0, onLockChange: setLocateLock }),
    emit() { list.value = viewport },
    merge(rows) { messages.value.push(...rows) },
    // 故意让请求在 abort 后仍可返回，模拟响应已进入任务队列的情况。
    chatRequest(path, { params, signal }) {
      return new Promise((resolve, reject) => requests.push({
        target: params.around, signal, reject,
        finish: () => resolve({ items: [{ id: params.around }], hasMore: true }),
      }))
    },
  }
  const api = scope.run(() => runInNewContext(`
    let pendingLocate, locatedTarget = '', disposed = false, pendingFilterReset = false
    let pollTimer, requestVersion = 0, controller, earlierController, optionsController, searchTimer
    ${locate}
    ${filter}
    ${activate}
    ${changeTarget}
    ;({ locate })
  `, env))
  t.after(() => { scope.stop(); unmount() })
  return { ...env, ...api, aligned, requests, viewport, locked: () => locked, unmount }
}

test('先定位 A 再定位 B，迟到的 A 不能合并旧消息、移走视口或释放 B 的定位锁', async t => {
  const h = conversation(t)
  const first = h.locate('2')
  const second = h.locate('3')
  assert.equal(h.requests[0].signal.aborted, true)
  h.requests[1].finish()
  await second
  h.requests[0].finish()
  await first
  assert.deepEqual(h.aligned, ['3'])
  assert.deepEqual(h.messages.value.map(row => row.id), ['1', '3'])
  assert.equal(h.locked(), true)
  h.messageScroller.stop()
  assert.equal(h.locked(), false)
})

test('首次加载尚无消息容器也能切换目标，旧请求失败不关闭新请求的加载提示', async t => {
  const h = conversation(t, '2')
  h.props.targetMessageId = '3'
  h.props.targetMessageSeq++
  await nextTick()
  assert.deepEqual(h.requests.map(r => r.target), ['2', '3'])
  h.requests[0].reject({ status: 403, message: '旧错误' })
  await nextTick()
  assert.equal(h.loading.value, true)
  assert.equal(h.locked(), true)
  assert.equal(h.error.value, '')
  h.requests[1].finish()
  await new Promise(setImmediate)
  assert.deepEqual(h.aligned, ['3'])
  assert.equal(h.loading.value, false)
  assert.equal(h.storageReady.value, true)
  assert.equal(h.hasEarlier.value, true)
})

test('等待请求时用户主动滚动，迟到的定位结果不能抢回滚动位置', async t => {
  const h = conversation(t)
  for (const [type, fields] of [
    ['wheel', { deltaY: -40 }], ['touchmove', {}],
    ['keydown', { key: 'PageDown' }], ['pointerdown', { button: 0, clientX: 308 }],
  ]) {
    const pending = h.locate('2')
    h.viewport.dispatchEvent(Object.assign(new Event(type), fields))
    const request = h.requests.at(-1)
    assert.equal(request.signal.aborted, true, type)
    assert.equal(h.locked(), false, type)
    request.finish()
    await pending
    assert.equal(h.viewport.scrollTop, 40, type)
  }
  assert.deepEqual(h.aligned, [])
})

test('布局滚动、点击正文、缩放和普通按键保留定位，连续定位本地消息也只滚到最后一个目标', async t => {
  const h = conversation(t)
  const pending = h.locate('2')
  h.viewport.dispatchEvent(new Event('scroll'))
  h.viewport.dispatchEvent(Object.assign(new Event('pointerdown'), { button: 0, clientX: 15 }))
  h.viewport.dispatchEvent(Object.assign(new Event('wheel'), { deltaY: 20, ctrlKey: true }))
  h.viewport.dispatchEvent(Object.assign(new Event('keydown'), { key: 'a' }))
  assert.equal(h.requests[0].signal.aborted, false)
  h.requests[0].finish()
  await pending
  await Promise.all([h.locate('2'), h.locate('1')])
  assert.deepEqual(h.aligned, ['2', '1'])
})

test('首屏定位时失焦取消请求，重新打开后重试同一目标，卸载后丢弃结果', async t => {
  const h = conversation(t, '2')
  h.props.active = false
  await nextTick()
  assert.equal(h.requests[0].signal.aborted, true)
  assert.equal(h.loading.value, false)
  assert.equal(h.locked(), false)
  h.props.active = true
  await nextTick()
  assert.deepEqual(h.requests.map(r => r.target), ['2', '2'])
  h.unmount()
  assert.equal(h.requests[1].signal.aborted, true)
  h.requests.forEach(request => request.finish())
  await new Promise(setImmediate)
  assert.deepEqual(h.aligned, [])
  assert.equal(h.loading.value, false)
  assert.equal(h.locked(), false)
})

test('退出搜索的同一帧内再次定位仍加载原文，新筛选生效则丢弃在途定位', async t => {
  const h = conversation(t, '', '原搜索')
  const first = h.locate('2')
  const second = h.locate('1')
  await new Promise(setImmediate)
  assert.deepEqual(h.requests.map(r => r.target), ['1'])
  h.requests[0].finish()
  await Promise.all([first, second])
  assert.deepEqual(h.aligned, ['1'])
  const pending = h.locate('3')
  h.keyword.value = '另一次搜索'
  await nextTick()
  assert.equal(h.requests[1].signal.aborted, true)
  h.requests[1].finish()
  await pending
  assert.deepEqual(h.aligned, ['1'])
  assert.equal(h.messages.value.length, 0)
})
