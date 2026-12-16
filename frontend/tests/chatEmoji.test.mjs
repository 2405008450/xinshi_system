import test from 'node:test'
import assert from 'node:assert/strict'
import { chatEmojiGroups, chatStickerFor, insertChatEmoji } from '../src/utils/chatEmoji.js'
import { screenshotEditorText, updateScreenshotText } from '../src/utils/screenshotReferences.js'

test('常用、翻译梗、工作交流表情均有独立名称和可读正文，仅独立发送的行业短句显示插画', () => {
  assert.deepEqual(chatEmojiGroups.map(group => group.items.length), [30, 12, 9])
  const all = chatEmojiGroups.flatMap(group => group.items)
  assert.equal(new Set(all.map(item => item.text)).size, all.length)
  assert.equal(new Set(all.map(item => item.label)).size, all.length)
  for (const item of all) {
    assert.ok(item.text.isWellFormed())
    assert.equal(chatStickerFor(item.text), item.face ? item : undefined)
    assert.equal(chatStickerFor('收到 ' + item.text), undefined)
    assert.equal(chatStickerFor(item.text + item.text), undefined)
  }
  assert.ok(chatStickerFor('😵 甲方又改了'))
  assert.ok(chatStickerFor('📖 术语已统一'))
  assert.equal(chatStickerFor(null), undefined)
})

function textarea(t, value, selectionStart, selectionEnd = selectionStart) {
  if (!globalThis.InputEvent) {
    globalThis.InputEvent = class extends Event {
      constructor(type, options) { super(type, options); this.data = options.data }
    }
    t.after(() => { delete globalThis.InputEvent })
  }
  return Object.assign(new EventTarget(), {
    value, selectionStart, selectionEnd, maxLength: 10000,
    setRangeText(text, start, end) {
      this.value = this.value.slice(0, start) + text + this.value.slice(end)
      this.selectionStart = this.selectionEnd = start + text.length
    },
  })
}

test('光标替换及连续插入表情保留 @、附件和后续文字，触发正常输入事件', t => {
  const token = '![截图](screenshot://12345678-1234-1234-1234-123456789abc)'
  let content = '@甲 ' + token + '旧稿'
  const field = textarea(t, screenshotEditorText(content), 4, 5)
  let selection
  field.addEventListener('beforeinput', () => {
    selection = { value: field.value, start: field.selectionStart, end: field.selectionEnd }
  })
  field.addEventListener('input', () => { content = updateScreenshotText(content, field.value, selection) })
  assert.equal(insertChatEmoji(field, '😡'), 6)
  assert.equal(insertChatEmoji(field, '❤️'), 8)
  assert.equal(content, '@甲 ' + token + '😡❤️稿')
})

test('长度不足、只读、禁用或取消输入时不截断表情也不修改原文', t => {
  const field = textarea(t, '甲', 1)
  field.maxLength = 2
  assert.equal(insertChatEmoji(field, '😂'), 'tooLong')
  field.maxLength = 10000
  for (const key of ['readOnly', 'disabled']) {
    field[key] = true
    assert.equal(insertChatEmoji(field, '😂'), 'unavailable')
    field[key] = false
  }
  field.addEventListener('beforeinput', event => event.preventDefault())
  assert.equal(insertChatEmoji(field, '😂'), 'unavailable')
  assert.equal(field.value, '甲')
})
