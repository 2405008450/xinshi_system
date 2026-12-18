import { nextTick, onBeforeUnmount, watch } from 'vue'

// 持续跟随最新消息，覆盖图片异步加载、编辑器展开及窗口大小变化。
export function useChatAutoScroll(getViewport, isActive) {
  let viewport, resizeObserver, following = true, lastTop = 0, locked = false
  const nearEnd = () => viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < 4
  const scrollToBottom = () => {
    if (!following || locked || !viewport || !isActive() || !viewport.clientHeight) return false
    viewport.scrollTop = viewport.scrollHeight
    lastTop = viewport.scrollTop
    return true
  }
  const pause = () => { following = false }
  const setLocateLock = (active) => {
    locked = !!active
    if (locked) following = false
    else if (viewport) lastTop = viewport.scrollTop
  }
  const onScroll = () => {
    if (!isActive()) return
    const top = viewport.scrollTop
    if (locked) {
      following = false
      lastTop = top
      return
    }
    // 高度变化产生的滚动事件不能取消跟随；用户向上滚动才暂停。
    if (top < lastTop && !nearEnd()) following = false
    else if (top > lastTop && nearEnd()) following = true
    lastTop = top
  }
  // 消息到达后、Vue 更新 DOM 前再判断。后台刷新不能解除定位锁或沿用发请求时的位置。
  const canFollow = () => !locked && !!viewport?.clientHeight && isActive() && nearEnd()
    && (following || viewport.scrollHeight <= viewport.clientHeight)
  const follow = async () => {
    if (!canFollow()) return false
    const current = viewport, top = current.scrollTop
    following = true
    await nextTick()
    if (viewport !== current) return false
    if (current.scrollTop < top && !nearEnd()) pause()
    return scrollToBottom()
  }
  const disconnect = () => {
    resizeObserver?.disconnect()
    viewport?.removeEventListener('scroll', onScroll)
    viewport = null
  }
  watch(getViewport, element => {
    disconnect()
    viewport = element
    if (!viewport) return
    lastTop = viewport.scrollTop
    viewport.addEventListener('scroll', onScroll, { passive: true })
    resizeObserver = new ResizeObserver(() => {
      if (viewport !== element || !following || locked || !isActive()) return
      // 拖动滚动条时，尺寸通知可能早于 scroll 事件。
      if (viewport.scrollTop < lastTop && !nearEnd()) pause()
      else scrollToBottom()
    })
    resizeObserver.observe(viewport)
    if (viewport.firstElementChild) resizeObserver.observe(viewport.firstElementChild)
  }, { immediate: true, flush: 'post' })
  onBeforeUnmount(disconnect)
  return {
    pause,
    setLocateLock,
    canFollow,
    follow,
    bottom: async () => { locked = false; following = true; await nextTick(); scrollToBottom() },
  }
}
