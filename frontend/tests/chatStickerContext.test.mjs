import test from 'node:test'
import assert from 'node:assert/strict'
import { chatStickerContext } from '../src/utils/chatStickerContext.js'

test('贴图身份以所在消息为准，讨论群数字编号及引用分支的发送人都保留', () => {
  const original = { id: 123, senderUserId: 'alice' }
  const reply = { id: 456, sender_user_id: 'bob', parent: original }
  assert.deepEqual(chatStickerContext(original, 'discussion'), { messageId: '123', kind: 'discussion', senderId: 'alice' })
  assert.deepEqual(chatStickerContext(reply, 'discussion'), { messageId: '456', kind: 'discussion', senderId: 'bob' })
  for (const kind of ['annotation', 'translation', 'direct']) {
    assert.deepEqual(chatStickerContext({ id: 'msg', senderUserId: 'alice' }, kind), { messageId: 'msg', kind, senderId: 'alice' })
  }
})

test('临时或失败消息不提供可收藏的消息 ID，撤回后不再提供上下文', () => {
  for (const message of [{ id: 'optimistic:1' }, { id: 'try', optimisticStatus: 'failed' }, {}]) {
    assert.deepEqual(chatStickerContext({ ...message, senderUserId: 'me' }), { kind: 'project', senderId: 'me' })
  }
  assert.equal(chatStickerContext({ id: 'msg', recalledAt: 'recalled' }), undefined)
  assert.equal(chatStickerContext({ id: 'msg', recalled_at: 'recalled' }), undefined)
})
