import test from 'node:test'
import assert from 'node:assert/strict'
import { settleMentionReply } from '../src/utils/chatMentionReply.js'

test('成功回复仅消除对应提及，重复结算不多减，其他消息保持未读', () => {
  const session = { mentionUnread: 2, mentionAllUnread: 0, mentionMessageIds: ['a', 'b'], unread: 5 }
  const updated = settleMentionReply(session, 'a')
  assert.deepEqual(updated.mentionMessageIds, ['b'])
  assert.equal(updated.mentionUnread, 1)
  assert.equal(updated.unread, 5)
  assert.equal(settleMentionReply(updated, 'a'), updated)
  assert.equal(session.mentionUnread, 2)
})

test('最后一条提及回复后数字归零；非提及回复不清除其他提醒', () => {
  const session = { mentionUnread: 1, mentionAllUnread: 1, mentionMessageIds: [42] }
  assert.equal(settleMentionReply(session, 'other'), session)
  const updated = settleMentionReply(session, '42')
  assert.equal(updated.mentionUnread, 0)
  assert.equal(updated.mentionAllUnread, 0)
})

test('个人提及与全体提及混合时分别扣除', () => {
  const session = { mentionUnread: 3, mentionAllUnread: 1, mentionMessageIds: ['a', 'b', 'c'] }
  assert.equal(settleMentionReply(session, 'a', true).mentionAllUnread, 0)
  assert.equal(settleMentionReply(session, 'b', false).mentionAllUnread, 1)
})
