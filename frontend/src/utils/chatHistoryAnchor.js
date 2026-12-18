const noop = () => {}
const messages = '[data-message-id]'

// 在历史请求返回后、插入消息前调用。只补偿原消息相对视口的位移，
// 避免把同时追加的新消息高度、浏览器已自动补偿的距离算进去。
export function captureChatHistoryAnchor(viewport) {
  if (!viewport?.clientHeight || viewport.isConnected === false) return noop
  const top = viewport.getBoundingClientRect().top
  let anchor, offset
  for (const row of viewport.querySelectorAll(messages)) {
    const rect = row.getBoundingClientRect()
    if (!rect.height) continue
    anchor = row
    offset = rect.top - top
    // 优先第一条可见消息。只有日期或系统提示可见时，借用相邻消息。
    if (rect.bottom > top) break
  }
  if (!anchor) return noop
  const id = anchor.dataset.messageId
  return () => {
    if (!viewport.clientHeight || viewport.isConnected === false) return
    // 重绘后只认同一条消息，找不到就保留当前位置。
    const current = viewport.contains(anchor) && anchor.dataset.messageId === id
      ? anchor
      : Array.from(viewport.querySelectorAll(messages)).find(row => row.dataset.messageId === id)
    if (!current) return
    const rect = current.getBoundingClientRect()
    const delta = rect.top - viewport.getBoundingClientRect().top - offset
    if (rect.height && Math.abs(delta) > 0.5) viewport.scrollTop += delta
  }
}
