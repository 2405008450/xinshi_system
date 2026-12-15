import { test } from 'node:test'
import assert from 'node:assert/strict'
import { previewRows, cachedChatImage, loadPreview, chatMetrics, trackChatRequest, trackChatResponse } from '../src/utils/chatLocal.js'
import { isStaleSnapshot } from '../src/utils/chatOptimistic.js'
import { networkRetryUntil, replayNetworkQueue, upsertOutboxMessage, removeOutboxMessage } from '../src/utils/chatOutbox.js'

test('只预览最近 50 条可见消息，排除敏感载荷和撤回记录', () => {
  const rows = Array.from({ length: 55 }, (_, id) => ({ id: String(id), content: '示例', metadata: { secret: true } }))
  const result = previewRows([...rows, { id: 'a', recalledAt: 'x' }, { id: 'b', deletedAt: 'x' }, { id: 'c', optimisticStatus: 'sending' }])
  assert.equal(result.length, 50)
  assert.equal(result[0].id, '5')
  assert.equal(result.at(-1).id, '54')
  assert.equal('metadata' in result[0], false)
})
test('无浏览器存储时仍可请求图片，耗时统计不保存请求内容', async () => {
  assert.deepEqual(await loadPreview('a'), [])
  assert.equal(await cachedChatImage('a', () => 42), 42)
  const config = { method: 'post', url: '/chat/direct/sample/messages' }
  trackChatRequest(config)
  trackChatResponse(config)
  assert.equal(chatMetrics().sends, 1)
  assert.equal(JSON.stringify(chatMetrics()).includes('sample'), false)
})
test('断网队列按原顺序补发，排除过期、校验失败和其他会话', async () => {
  const data = new Map()
  globalThis.localStorage = { getItem: k => data.get(k), setItem: (k,v) => data.set(k,v), removeItem: k => data.delete(k) }
  const scope = { userId: 'a', projectType: 'direct', projectId: 'b' }
  const until = networkRetryUntil({ code: 'ERR_NETWORK' })
  assert.ok(until > Date.now())
  assert.equal(networkRetryUntil({ code: 'ERR_NETWORK', response: { status: 403 } }), 0)
  assert.equal(networkRetryUntil({ code: 'ERR_CANCELED' }), 0)
  for (const [id, deadline] of [['1',until],['2',0],['3',Date.now()-10],['4',until]]) {
    upsertOutboxMessage(scope, { id: 'optimistic:'+id, clientMessageId: id, optimisticPayload: {content:'x'}, networkRetryUntil: deadline })
  }
  const sent = []
  const deliver = item => { sent.push(item.clientMessageId); removeOutboxMessage(scope, item.id) }
  await replayNetworkQueue({...scope,userId:'c'}, () => true, deliver)
  await replayNetworkQueue(scope, () => false, deliver)
  assert.deepEqual(sent, [])
  await replayNetworkQueue(scope, () => true, deliver)
  await replayNetworkQueue(scope, () => true, deliver)
  assert.deepEqual(sent, ['1','4'])
  delete globalThis.localStorage
})

test('已撤回消息不能被较晚到达的旧快照恢复', () => {
  const recalled = { id: '1', recalledAt: '2026-10-09T17:18:43+08:00' }
  const original = { id: '1', content: '原消息' }
  assert.equal(isStaleSnapshot(recalled, original), true)
  assert.equal(isStaleSnapshot(original, recalled), false)
})
