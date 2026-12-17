import { Node } from '@tiptap/core'
import { h, render } from 'vue'
import { customEmojiPattern } from './chatEmojiTokens.js'

// 编辑时把每个表情视为一个整体。对外仍是文字节点，兼容旧草稿、历史消息和正文校验。
const name = 'chatCustomEmoji'
export function toEmojiNodes(node) {
  if (node?.content) return { ...node, content: node.content.flatMap(toEmojiNodes) }
  if (node?.type !== 'text' || !node.text.includes('[表情#')) return node
  const parts = []
  let offset = 0
  for (const match of node.text.matchAll(customEmojiPattern)) {
    if (match.index > offset) parts.push({ ...node, text: node.text.slice(offset, match.index) })
    parts.push({ type: name, attrs: { id: match[1] }, ...(node.marks && { marks: node.marks }) })
    offset = match.index + match[0].length
  }
  if (offset < node.text.length) parts.push({ ...node, text: node.text.slice(offset) })
  return parts
}

const token = node => '[表情#' + node.attrs.id + ']'
export function fromEmojiNodes(node) {
  if (node?.content) return { ...node, content: node.content.map(fromEmojiNodes) }
  if (node?.type !== name) return node
  return { type: 'text', text: token(node), ...(node.marks && { marks: node.marks }) }
}

export function createEmojiNode(ImageComponent) {
  return Node.create({
    name, group: 'inline', inline: true, atom: true,
    addAttributes: () => ({ id: { default: null } }),
    renderText: ({ node }) => token(node),
    renderHTML: () => ['span', '[表情]'],
    addNodeView: () => ({ node }) => {
      const dom = document.createElement('span')
      dom.contentEditable = 'false'
      render(h(ImageComponent, { id: node.attrs.id, small: true }), dom)
      return { dom, destroy: () => render(null, dom) }
    },
  })
}
