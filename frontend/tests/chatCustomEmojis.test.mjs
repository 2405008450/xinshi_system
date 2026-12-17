import test from 'node:test'
import assert from 'node:assert/strict'
import { registerHooks } from 'node:module'
import { effectScope } from 'vue'

const hooks = registerHooks({
  resolve(name, context, next) {
    if (name === '@/api/projectChat') {
      const source = 'export const chatRequest = (...args) => globalThis.mockChatRequest(...args)'
      return { url: 'data:text/javascript,' + encodeURIComponent(source), shortCircuit: true }
    }
    return next(name, context)
  },
})
const { collectChatEmoji, readChatEmoji, useChatCustomEmojis } = await import('../src/composables/useChatCustomEmojis.js')
hooks.deregister()

function start(t, request) {
  const scope = effectScope()
  globalThis.window = new EventTarget()
  globalThis.localStorage = { getItem: () => 'me' }
  globalThis.mockChatRequest = request
  t.after(() => {
    scope.stop()
    delete globalThis.window
    delete globalThis.localStorage
    delete globalThis.mockChatRequest
  })
  return scope.run(useChatCustomEmojis)
}

test('收藏满额仍可上传到 3 张，10 KB 可用，超过 1 字节直接拦截，删除可再添加', async t => {
  const rows = [1, 2, 3].map(id => ({ id: String(id), source: 'saved' }))
  let posts = 0
  const library = start(t, async (url, options) => {
    if (options.method === 'post') {
      assert.equal(options.data.get('file').size, 10240)
      rows.push({ id: 'u' + ++posts, source: 'upload' })
    } else if (options.method === 'delete') {
      assert.equal(url, 'emojis/u1')
      rows.splice(3, 1)
    } else return { items: [...rows] }
  })
  await library.load()
  const file = size => new File([new Uint8Array(size)], 'cat.png', { type: 'image/png' })
  assert.equal(await library.upload(file(10241)), false)
  assert.match(library.error.value, /10 KB/)
  assert.equal(await library.upload(file(0)), false)
  assert.equal(await library.upload(new File(['x'], 'x.svg', { type: 'image/svg+xml' })), false)
  for (let i = 0; i < 3; i++) assert.ok(await library.upload(file(10240)))
  assert.equal(await library.upload(file(10240)), false)
  assert.equal(posts, 3)
  assert.equal(library.items.value.length, 6)
  assert.equal(await library.remove('missing'), false)
  assert.ok(await library.remove('u1'))
  assert.equal(library.items.value.length, 5)
  assert.ok(await library.upload(file(10240)))
  assert.equal(library.items.value.length, 6)
})

test('仅收藏别人发的消息，图片请求按原消息分开，拒绝超出限制的图片', async t => {
  const calls = []
  start(t, async (url, options = {}) => {
    calls.push({ url, ...options })
    if (options.responseType === 'blob') {
      return new Blob([new Uint8Array(options.params?.chat_message_id === '3' ? 10241 : 10240)], { type: 'image/png' })
    }
    return { items: [] }
  })
  const message = { kind: 'discussion', senderId: 'me', messageId: 1 }
  await assert.rejects(collectChatEmoji(message, '短句'), /其他人/)
  assert.equal(calls.length, 0)
  assert.equal(await collectChatEmoji({ ...message, senderId: 'other' }, '短句'), true)
  assert.deepEqual(calls[0].data, { messageId: '1', chatKind: 'discussion', text: '短句' })
  const read = mid => readChatEmoji('abc', mid, 'discussion')
  const [first, second] = await Promise.all([read('1'), read('1'), read('2')])
  assert.equal(first, second)
  assert.deepEqual(calls.filter(c => c.params).map(c => c.params.chat_message_id), ['1', '2'])
  await assert.rejects(read('3'), /无法读取/)
})

test('退出后列表清空，延迟响应不能恢复上一账号的表情', async t => {
  const requests = []
  const library = start(t, (_, { signal }) => new Promise(resolve => requests.push({ signal, resolve })))
  const old = library.load(), latest = library.load()
  assert.equal(requests[0].signal.aborted, true)
  requests[1].resolve({ items: [{ id: 'new' }] })
  await latest
  assert.equal(library.items.value[0].id, 'new')
  window.dispatchEvent(new Event('auth-session-clearing'))
  requests[0].resolve({ items: [{ id: 'old' }] })
  await old
  assert.deepEqual(library.items.value, [])
})
