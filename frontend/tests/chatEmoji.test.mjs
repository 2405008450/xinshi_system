import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { getSchema } from '@tiptap/core'
import StarterKit from '@tiptap/starter-kit'
import { createChatStickerPlugin } from '../src/utils/chatStickerDecorations.js'
import { createEmojiNode, fromEmojiNodes, toEmojiNodes } from '../src/utils/chatRichEmoji.js'
import { createAuthenticatedImage } from '../src/utils/richTextImages.js'
import { chatEmojiGroups, chatStickerFor, chatStickerMatches, chatStickerRuns, insertChatEmoji } from '../src/utils/chatEmoji.js'
import { screenshotEditorText, updateScreenshotText, editorSelection, screenshotPreview, editScreenshotText, insertScreenshot } from '../src/utils/screenshotReferences.js'

test('单独发送的贴图显示大图，混合正文中的完整贴图均能按原文位置识别', () => {
  assert.deepEqual(chatEmojiGroups.map(group => group.items.length), [32, 12, 9])
  const all = chatEmojiGroups.flatMap(group => group.items)
  const allowed = JSON.parse(readFileSync(new URL('../../chat_builtin_emojis.json', import.meta.url), 'utf8'))
  assert.deepEqual(allowed, all.map(item => item.text))
  assert.equal(new Set(all.map(item => item.text)).size, all.length)
  assert.equal(new Set(all.map(item => item.label)).size, all.length)
  for (const item of all) {
    assert.ok(item.text.isWellFormed())
    assert.equal(chatStickerFor(item.text), item.face ? item : undefined)
    assert.equal(chatStickerFor('收到 ' + item.text), undefined)
    assert.equal(chatStickerFor(item.text + item.text), undefined)
    const prefix = '👌收到 '
    assert.deepEqual(chatStickerMatches(prefix + item.text + '！'), item.face
      ? [{ start: prefix.length, end: prefix.length + item.text.length, sticker: item }]
      : [])
  }
  assert.ok(chatStickerFor('😵 甲方又改了'))
  assert.ok(chatStickerFor('📖 术语已统一'))
  assert.equal(chatStickerFor(null), undefined)
})

test('常用区保留原来的表情顺序，32 项都能显示小猫，单独键入符号仍显示原文', () => {
  const common = chatEmojiGroups[0].items
  const reactions = common.slice(0, 30)
  const symbols = '😀 😄 😂 🤣 😊 😅 🥰 😍 😉 🤭 🙃 😎 🤔 🤨 😮 😱 🤯 😴 🥺 😭 😤 😡 😫 😇 👍 👌 🙏 🤝 ❤️ 🎉'.split(' ')
  assert.deepEqual(reactions.map(item => item.name), [
    '开心', '大笑', '笑哭', '笑翻了', '微笑', '尴尬',
    '喜欢', '心动', '眨眼', '偷笑', '倒过来笑', '酷',
    '思考', '疑惑', '惊讶', '震惊', '脑袋炸了', '困了',
    '委屈', '大哭', '气鼓鼓', '生气', '抓狂', '无辜',
    '赞', '没问题', '感谢', '握手', '爱心', '庆祝',
  ])
  assert.ok(common.every(item => item.face && item.fur && item.label.trim()))
  assert.equal(new Set(reactions.map(item => item.face)).size, 30)
  for (const [index, item] of reactions.entries()) {
    assert.equal(item.prop, 'reaction')
    assert.equal(item.text, symbols[index] + ' ' + item.label)
    assert.equal(chatStickerFor(symbols[index]), undefined)
  }
  assert.deepEqual(chatStickerMatches(symbols.join('')), [])
})

test('自定义表情混排、跨段、截断预览和不合法编号', () => {
  const id = '-_0123456789ABCDEFGHIQ'
  const text = '[表情#' + id + ']'
  const sticker = { text, customId: id, label: '自定义表情' }
  const cat = chatEmojiGroups[0].items[1]
  assert.deepEqual(chatStickerFor(text), sticker)
  assert.deepEqual(chatStickerRuns([{ text: '谢谢' + text.slice(0, 6) }, { text: text.slice(6) + cat.text + '！' }]), [
    { text: '谢谢' }, { sticker }, { sticker: cat }, { text: '！' },
  ])
  assert.deepEqual(chatStickerMatches('[表情#abc][表情#' + id + 'X]'), [])
  assert.equal(screenshotPreview('收到' + text + text), '收到[表情][表情]')
  assert.equal(screenshotPreview('谢谢' + text.slice(0, 20) + '…'), '谢谢[表情]')
})

test('聊天输入区单字符编辑自定义表情，删除相邻表情不串位，混合截图与提及仍保留原始引用', () => {
  const a = '[表情#' + 'A'.repeat(22) + ']', b = '[表情#' + 'B'.repeat(22) + ']'
  const raw = '甲' + a + b + '乙'
  assert.equal(screenshotEditorText(raw), raw)
  const value = screenshotEditorText(raw, true)
  assert.equal(value, '甲☻☻乙')
  for (const [inputType, remaining] of [['deleteContentBackward', b], ['deleteContentForward', a]]) {
    const selection = editorSelection({ target: { value, selectionStart: 2, selectionEnd: 2 }, inputType })
    assert.equal(updateScreenshotText(raw, '甲☻乙', selection, true), '甲' + remaining + '乙')
  }
  const reference = 'screenshot://11111111-2222-3333-4444-555555555555'
  const next = insertScreenshot(raw, reference, 2, 2, true)
  assert.equal(screenshotEditorText(next, true), '甲☻▧☻乙')
  assert.equal(editScreenshotText(next, 4, 5, '@小明 ', true), '甲' + a + '![截图](' + reference + ')' + b + '@小明 ')
})

test('富文本编辑中的自定义表情是一个可删除的节点，保存时还原正文和文字样式', () => {
  const token = '[表情#' + 'A'.repeat(22) + ']'
  const schema = getSchema([StarterKit, createEmojiNode({})])
  const marks = [{ type: 'bold' }]
  const doc = { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: '前' + token + token + '后', marks }] }] }
  const editable = schema.nodeFromJSON(toEmojiNodes(doc))
  assert.equal(editable.firstChild.content.size, 4)
  assert.equal(editable.firstChild.child(1).isAtom, true)
  const saved = fromEmojiNodes(editable.toJSON())
  assert.equal(saved.content[0].content.map(part => part.text).join(''), doc.content[0].content[0].text)
  assert.ok(saved.content[0].content.every(part => part.type === 'text' && part.marks[0].type === 'bold'))
})

test('常用猫与同符号的翻译梗可连续混排，原有文字和独立表情不变', () => {
  const common = chatEmojiGroups[0].items
  const thinking = common.find(item => item.name === '思考')
  const laughing = common.find(item => item.name === '笑哭')
  const context = chatStickerFor('🤔 这个词得看上下文')
  const text = '🤔想想' + thinking.text + context.text + laughing.text + '😂'
  assert.deepEqual(chatStickerRuns([{ text }]), [
    { text: '🤔想想' }, { sticker: thinking }, { sticker: context }, { sticker: laughing }, { text: '😂' },
  ])
})

test('常用里的鞠躬和下跪可单独或连续发送，普通符号仍按原样显示', () => {
  const common = chatEmojiGroups[0].items
  const bow = common.find(item => item.label.includes('鞠躬'))
  const kneel = common.find(item => item.label.includes('下跪'))
  assert.equal(bow.face, 'bow')
  assert.equal(kneel.face, 'kneel')
  assert.equal(chatStickerFor(bow.text), bow)
  assert.equal(chatStickerFor(kneel.text), kneel)
  assert.deepEqual(chatStickerRuns([{ text: '谢谢' + bow.text + kneel.text + '😂' }]), [
    { text: '谢谢' }, { sticker: bow }, { sticker: kneel }, { text: '😂' },
  ])
  assert.deepEqual(chatStickerMatches('🙇🧎 鞠躬和下跪'), [])
})

test('旧消息加上文字仍能显示小猫，连续多张、换行及同图标的不同短句保留原顺序', () => {
  const sleep = chatStickerFor('💤 梦里还在对齐')
  assert.deepEqual(chatStickerRuns([{ text: '💤 梦里还在对齐 加上文字表情就没有了？' }]), [
    { sticker: sleep }, { text: ' 加上文字表情就没有了？' },
  ])
  const items = [sleep, sleep, chatStickerFor('🎧 同传耳朵冒烟了'), chatStickerFor('🎧 口译就位')]
  const text = '前😂\n' + items.map(item => item.text).join('') + '后'
  assert.deepEqual(chatStickerRuns([{ text }]), [
    { text: '前😂\n' }, ...items.map(sticker => ({ sticker })), { text: '后' },
  ])
  const normal = [{ text: '💤 梦里还在\n对齐、梦里还在对齐、💤、💤 梦里还在对' }]
  assert.equal(chatStickerRuns(normal), normal)
  assert.deepEqual(chatStickerMatches(null), [])
})

test('短句跨越多段文字样式只生成一张贴图，前后样式和 @ 高亮不受影响', () => {
  const style = { fontWeight: '700' }
  const runs = [
    { text: '看这里💤 梦', style }, { text: '里还' }, { text: '在对齐，', style },
    { text: '@小明', highlight: true }, { text: '📖 术语已统一。' },
  ]
  const result = chatStickerRuns(runs)
  assert.deepEqual(result, [
    { text: '看这里', style }, { sticker: chatStickerFor('💤 梦里还在对齐') },
    { text: '，', style }, { text: '@小明', highlight: true },
    { sticker: chatStickerFor('📖 术语已统一') }, { text: '。' },
  ])
  assert.equal(result.map(run => run.sticker?.text ?? run.text).join(''), '看这里💤 梦里还在对齐，@小明📖 术语已统一。')
})

test('富文本只装饰完整贴图，不跨换行或图片匹配，也不修改文档', () => {
  const schema = getSchema([StarterKit, createAuthenticatedImage(() => {})])
  const paragraph = (...content) => schema.node('paragraph', null, content)
  const angry = chatEmojiGroups[0].items.find(item => item.name === '生气')
  const doc = schema.node('doc', null, [
    paragraph(schema.text('😡😡 '), schema.text(angry.label, [schema.mark('bold')]), schema.text('😂')),
    paragraph(schema.text('@小明💤 梦里'), schema.text('还在对齐', [schema.mark('bold')]), schema.text('后文')),
    paragraph(schema.text('💤 梦里'), schema.node('hardBreak'), schema.text('还在对齐📖 术语已统一')),
    paragraph(schema.text('💤 梦里')),
    schema.node('image', { src: 'screenshot://12345678-1234-1234-1234-123456789abc' }),
    paragraph(schema.text('还在对齐')),
  ])
  const original = doc.toJSON()
  const plugin = createChatStickerPlugin({})
  const decorations = plugin.props.decorations({ doc }).find()
  const widgets = decorations.filter(item => item.from === item.to)
  const hidden = decorations.filter(item => item.from !== item.to)
  const expected = [angry.text, '💤 梦里还在对齐', '📖 术语已统一']
  assert.deepEqual(widgets.map(item => item.spec.key), expected)
  assert.deepEqual(hidden.map(item => doc.textBetween(item.from, item.to)), expected)
  assert.deepEqual(widgets.map(item => item.from), hidden.map(item => item.from))
  assert.deepEqual(doc.toJSON(), original)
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
