import { h, render } from 'vue'
import { Plugin } from '@tiptap/pm/state'
import { Decoration, DecorationSet } from '@tiptap/pm/view'
import { chatStickerMatches } from './chatEmoji.js'

function stickerWidget(position, sticker, ChatSticker) {
  return Decoration.widget(position, () => {
    const wrapper = document.createElement('span')
    render(h(ChatSticker, { sticker, small: true }), wrapper)
    return wrapper
  }, {
    key: sticker.text,
    marks: [],
    destroy: wrapper => render(null, wrapper),
  })
}

// 只装饰只读视图，保留原始正文、格式和复制时使用的文档内容。
export function createChatStickerPlugin(ChatSticker) {
  function decorations({ doc }) {
    const result = []
    doc.descendants((node, pos) => {
      if (!node.isTextblock) return
      // 合并被加粗等标记拆开的文字。换行等内联节点占一位，保留文档偏移并阻断跨行匹配。
      const text = node.textBetween(0, node.content.size, '', '\uFFFC')
      for (const { start, end, sticker } of chatStickerMatches(text)) {
        const from = pos + 1 + start
        result.push(stickerWidget(from, sticker, ChatSticker))
        result.push(Decoration.inline(from, pos + 1 + end, { style: 'display: none' }))
      }
      return false
    })
    return DecorationSet.create(doc, result)
  }
  return new Plugin({ props: { decorations } })
}
