export const commonEmoji = [
  ['😀', '开心'], ['😄', '大笑'], ['😂', '笑哭'], ['🤣', '笑翻了'], ['😊', '微笑'], ['😅', '尴尬'],
  ['🥰', '喜欢'], ['😍', '心动'], ['😉', '眨眼'], ['🤭', '偷笑'], ['🙃', '倒过来笑'], ['😎', '酷'],
  ['🤔', '思考'], ['🤨', '疑惑'], ['😮', '惊讶'], ['😱', '震惊'], ['🤯', '脑袋炸了'], ['😴', '困了'],
  ['🥺', '委屈'], ['😭', '大哭'], ['😤', '气鼓鼓'], ['😡', '生气'], ['😫', '抓狂'], ['😇', '无辜'],
  ['👍', '赞'], ['👌', '没问题'], ['🙏', '感谢'], ['🤝', '握手'], ['❤️', '爱心'], ['🎉', '庆祝'],
].map(([text, label]) => ({ text, label }))

// 正文保留可读、可检索的表情和短句。只有整条消息匹配时才展示对应插画。
function sticker(symbol, label, fur, face, prop) {
  return { text: symbol + ' ' + label, label, fur, face, prop }
}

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

const stickers = new Map(chatEmojiGroups.slice(1).flatMap(group => group.items.map(item => [item.text, item])))
export const chatStickerFor = content => typeof content === 'string' ? stickers.get(content.trim()) : undefined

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
