const scrollKeys = ['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' ']
const events = ['wheel', 'touchmove', 'pointerdown', 'keydown']

// 仅在等待定位请求时监听主动滚动。图片加载、列表回流等产生的 scroll 不代表用户取消。
export function watchLocateInterrupt(viewport, cancel, signal) {
  if (!viewport?.addEventListener || signal?.aborted) return () => {}
  // Element Plus 的滑块和加载遮罩在滚动区域外层。
  const root = viewport.parentElement?.classList?.contains('el-scrollbar') ? viewport.parentElement : viewport

  function stop() {
    for (const type of events) root.removeEventListener(type, onInput, { capture: true })
    signal?.removeEventListener('abort', stop)
  }
  function onInput(event) {
    if (event.defaultPrevented || viewport.scrollHeight <= viewport.clientHeight) return
    if (event.type === 'wheel' && (event.ctrlKey || event.deltaY === 0)) return
    if (event.type === 'keydown') {
      if (!scrollKeys.includes(event.key) || event.target?.isContentEditable ||
          event.target?.closest?.('input, textarea, select, button, [role="button"]')) return
    }
    if (event.type === 'pointerdown') {
      // 只在纵向滚动条上按下时取消，避免点选消息正文也打断定位。
      if (event.button !== 0) return
      if (event.target === viewport) {
        const left = viewport.getBoundingClientRect().left + viewport.clientLeft
        if (event.clientX < left + viewport.clientWidth) return
      } else if (root === viewport || event.target?.closest?.('.el-scrollbar__bar')?.parentElement !== root) return
    }
    stop()
    cancel()
  }

  for (const type of events) root.addEventListener(type, onInput, { passive: true, capture: true })
  signal?.addEventListener('abort', stop, { once: true })
  return stop
}
