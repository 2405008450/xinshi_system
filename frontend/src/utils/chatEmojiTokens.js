// 聊天输入区将完整的表情引用作为一个字符编辑，发送和保存草稿仍使用原文。
export const customEmojiPattern = /\[表情#([A-Za-z0-9_-]{22})\]/g
export const emojiMarker = '☻'
export function emojiPreview(value) {
  return value.replace(customEmojiPattern, '[表情]').replace(/\[表情#[A-Za-z0-9_-]{0,22}(?:…|\.\.\.)?$/, '[表情]')
}
