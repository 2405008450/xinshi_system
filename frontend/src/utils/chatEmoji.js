import { customEmojiPattern } from './chatEmojiTokens.js'

// 正文保留可读、可检索的表情和短句，展示时才替换成插画。
function sticker(symbol, label, fur, face, prop = face) {
  return { text: symbol + ' ' + label, label, fur, face, prop }
}

function reaction(symbol, name, label, fur, face) {
  return { ...sticker(symbol, label, fur, face, 'reaction'), name }
}

export const commonEmoji = [
  reaction('😀', '开心', '开心到起飞', 'orange', 'joy'),
  reaction('😄', '大笑', '哈哈哈哈喵', 'cream', 'laugh'),
  reaction('😂', '笑哭', '笑出两行泪', 'orange', 'tears'),
  reaction('🤣', '笑翻了', '笑到打滚', 'lilac', 'roll'),
  reaction('😊', '微笑', '保持微笑', 'mint', 'smile'),
  reaction('😅', '尴尬', '脚趾抠地', 'slate', 'awkward'),
  reaction('🥰', '喜欢', '好喜欢喵', 'cream', 'adore'),
  reaction('😍', '心动', '心动暴击', 'rose', 'smitten'),
  reaction('😉', '眨眼', '给你个眼神', 'orange', 'wink'),
  reaction('🤭', '偷笑', '噗，没忍住', 'lilac', 'giggle'),
  reaction('🙃', '倒过来笑', '换个角度笑', 'cream', 'flip'),
  reaction('😎', '酷', '被自己帅到', 'slate', 'cool'),
  reaction('🤔', '思考', '容喵想想', 'cream', 'think'),
  reaction('🤨', '疑惑', '喵喵喵？', 'mint', 'confused'),
  reaction('😮', '惊讶', '还有这事？', 'orange', 'surprise'),
  reaction('😱', '震惊', '下巴掉了', 'slate', 'shock'),
  reaction('🤯', '脑袋炸了', '脑瓜炸了', 'rose', 'boom'),
  reaction('😴', '困了', '眼皮打架中', 'lilac', 'sleepy'),
  reaction('🥺', '委屈', '委屈成团', 'cream', 'plead'),
  reaction('😭', '大哭', '哭成喷泉', 'slate', 'sob'),
  reaction('😤', '气鼓鼓', '气成河豚', 'orange', 'puff'),
  reaction('😡', '生气', '气到炸毛', 'coral', 'angry'),
  reaction('😫', '抓狂', '谁动了终稿', 'lilac', 'panic'),
  reaction('😇', '无辜', '真不是我喵', 'cream', 'angel'),
  reaction('👍', '赞', '给你点个爪', 'orange', 'thumb'),
  reaction('👌', '没问题', '包在喵身上', 'mint', 'ok'),
  reaction('🙏', '感谢', '谢过大佬', 'cream', 'thanks'),
  reaction('🤝', '握手', '合作愉快喵', 'slate', 'shake'),
  reaction('❤️', '爱心', '接住小心心', 'rose', 'heart'),
  reaction('🎉', '庆祝', '开罐头庆祝', 'orange', 'party'),
  sticker('🙇', '鞠躬闪了腰', 'orange', 'bow'),
  sticker('🧎', '丝滑下跪', 'cream', 'kneel'),
]

export const chatEmojiGroups = [
  { label: '常用', items: commonEmoji },
  { label: '翻译梗', items: [
    sticker('😵', '甲方又改了', 'orange', 'dizzy', 'edits'),
    sticker('🗂️', '定稿_v8_真最终版', 'slate', 'panic', 'stack'),
    sticker('🤔', '这个词得看上下文', 'cream', 'doubt', 'lens'),
    sticker('🙀', '原文呢？', 'lilac', 'panic', 'question'),
    sticker('🤖', '机翻说它尽力了', 'mint', 'robot', 'error'),
    sticker('😼', 'CAT 是我本喵', 'orange', 'cool', 'sparkle'),
    sticker('🫠', '信达雅，先活着', 'cream', 'tired', 'sweat'),
    sticker('🎧', '同传耳朵冒烟了', 'rose', 'dizzy', 'steam'),
    sticker('☕', '咖啡续译', 'slate', 'tired', 'coffee'),
    sticker('⏰', '还有三分钟交稿', 'mint', 'panic', 'clock'),
    sticker('🤏', '只改了“一点点”', 'rose', 'wink', 'edits'),
    sticker('💤', '梦里还在对齐', 'lilac', 'sleep', 'sleep'),
  ] },
  { label: '工作交流', items: [
    sticker('📥', '已收稿', 'mint', 'smile', 'mail'),
    sticker('✍️', '翻译中', 'orange', 'focus', 'pencil'),
    sticker('📖', '术语已统一', 'slate', 'happy', 'book'),
    sticker('🎧', '口译就位', 'lilac', 'wink', 'headset'),
    sticker('🎙️', '请说慢一点', 'cream', 'plead', 'mic'),
    sticker('📝', '校对中', 'mint', 'focus', 'check'),
    sticker('🔍', '请核对原文', 'rose', 'focus', 'lens'),
    sticker('📤', '已交稿', 'orange', 'happy', 'fly'),
    sticker('💖', '辛苦啦', 'cream', 'love', 'heart'),
  ] },
]

const stickers = new Map(chatEmojiGroups.flatMap(group => group.items.map(item => [item.text, item])))
const customSticker = new RegExp(customEmojiPattern.source)
const stickerPattern = new RegExp([
  customSticker.source,
  ...[...stickers.keys()].map(text => text.replace(/[.*+?^$()|[\]{}\\]/g, '\\$&')),
].join('|'), 'gu')

export function chatStickerFor(content) {
  if (typeof content !== 'string') return
  const text = content.trim()
  const builtin = stickers.get(text)
  if (builtin) return builtin
  const match = customSticker.exec(text)
  if (match && match[0] === text) return { text, customId: match[1], label: '自定义表情' }
}

// 使用原文的 UTF-16 偏移，与输入框、样式及提及的文字位置一致。
export function chatStickerMatches(text) {
  if (typeof text !== 'string' || !text) return []
  return Array.from(text.matchAll(stickerPattern), match => ({
    start: match.index,
    end: match.index + match[0].length,
    sticker: chatStickerFor(match[0]),
  }))
}

// 在完整正文中定位，避免同一张贴图被加粗、变色等格式拆开。
export function chatStickerRuns(runs) {
  const text = runs.map(run => run.text).join('')
  const matches = chatStickerMatches(text)
  if (!matches.length) return runs

  const result = []
  let offset = 0, cursor = 0, index = 0
  for (const run of runs) {
    offset += run.text.length
    while (index < matches.length && matches[index].start < offset) {
      const { start, end, sticker } = matches[index++]
      if (cursor < start) result.push({ ...run, text: text.slice(cursor, start) })
      result.push({ sticker })
      cursor = end
    }
    if (cursor < offset) {
      result.push({ ...run, text: text.slice(cursor, offset) })
      cursor = offset
    }
  }
  return result
}

// 与正常键入走同一条 beforeinput/input 链路，截图输入框会据此把可见位置映射回附件引用。
export function insertChatEmoji(field, text) {
  if (!field || field.disabled || field.readOnly || !text) return 'unavailable'
  const { selectionStart: start, selectionEnd: end, value, maxLength } = field
  if (maxLength >= 0 && value.length - (end - start) + text.length > maxLength) return 'tooLong'
  const options = { bubbles: true, inputType: 'insertText', data: text }
  if (!field.dispatchEvent(new InputEvent('beforeinput', { ...options, cancelable: true }))) return 'unavailable'
  field.setRangeText(text, start, end, 'end')
  field.dispatchEvent(new InputEvent('input', options))
  return start + text.length
}
