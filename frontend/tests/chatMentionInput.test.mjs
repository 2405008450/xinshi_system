import test from 'node:test'
import assert from 'node:assert/strict'
import { getSchema } from '@tiptap/core'
import { TextSelection } from '@tiptap/pm/state'
import StarterKit from '@tiptap/starter-kit'
import { hasSelectedMention, mentionSelection, mentionTriggerAt, richMentionTrigger } from '../src/utils/chatMentionInput.js'
import { quoteSpeakerMention } from '../src/utils/quoteSpeakerMention.js'

test('聊天 @ 按光标所在位置打开选人，不拦截邮箱、重复符号及已结束的提及', () => {
  for (const text of ['@', '中文@', '＠', '😺@', '你好 ＠', '下一行\n@']) {
    assert.deepEqual(mentionTriggerAt(text, text.length), { start: text.length - 1, query: '' })
  }
  assert.deepEqual(mentionTriggerAt('请@小明，核对', 4), { start: 1, query: '小明' })
  for (const text of ['user@example.com', 'user_@', 'a+@', 'user＠', '@@', '@＠', '@小明 ', '@小明，', '@小明,', '邮件']) {
    assert.equal(mentionTriggerAt(text, text.length), null)
  }
})

test('富文本使用当前段落实际位置，保留前文及换行，跨加粗标记也能排除邮箱', () => {
  const schema = getSchema([StarterKit])
  const paragraph = (...content) => schema.node('paragraph', null, content)
  const doc = schema.node('doc', null, [
    paragraph(schema.text('ABC'), schema.text('@', [schema.mark('bold')])),
    paragraph(schema.text('请'), schema.text('＠', [schema.mark('bold')]), schema.text('核对')),
  ])
  assert.equal(richMentionTrigger(TextSelection.create(doc, 5)), -1)
  assert.equal(richMentionTrigger(TextSelection.create(doc, 9)), 8)
  assert.equal(richMentionTrigger(TextSelection.create(doc, 9, 10)), -1)
  assert.equal(richMentionTrigger(TextSelection.create(doc, 11)), -1)
})

test('选人后姓名紧接标点、换行或消息末尾仍发送提醒，删除或改成长名字不误发', () => {
  for (const suffix of ['', ' ', '。', '，请核对', '\n请核对', '😺', '@李四']) {
    assert.equal(hasSelectedMention('@张三' + suffix, '张三'), true)
  }
  assert.equal(hasSelectedMention('请@A+B（译员）！', 'A+B（译员）'), true)
  assert.equal(hasSelectedMention('@张三丰 @张三，收到', '张三'), true)
  for (const text of ['张三', '发给@张三丰', 'mail@张三.com', '@张三1', '@张三_2']) {
    assert.equal(hasSelectedMention(text, '张三'), false)
  }
  assert.equal(hasSelectedMention('@张三', undefined), false)
})

test('引用发言人后保留群组提醒且不把群组标识混入用户 ID', () => {
  const manager = { id: '__managers__', name: '所有项目经理+客户经理', managerGroup: true }
  const all = { id: '__all__', name: '所有人', all: true }
  const quoted = quoteSpeakerMention({
    content: '@所有人，@所有项目经理+客户经理', selectedUsers: [manager, all],
    message: { senderUserId: 'u' }, currentUserId: 'me', users: [{ id: 'u', name: '小明' }],
  })
  const selected = quoted.selectedUsers.filter(person => hasSelectedMention(quoted.content, person.name))
  assert.deepEqual(mentionSelection(selected), { mentionedUserIds: ['u'], mentionAll: true, mentionManagers: true })
  assert.deepEqual(mentionSelection([]), { mentionedUserIds: [], mentionAll: false, mentionManagers: false })
})
