export const CHAT_FIRST_SCREEN_MEASURE = 'chat:first-screen'

export function createChatFirstScreenTracker(getWindowList) {
  let stop = () => {}
  let activeKey

  function start(key, kind, startedAt) {
    stop()
    const list = getWindowList()
    if (!list || !key || !kind) return
    activeKey = key
    const selector = `[data-chat-key="${CSS.escape(key)}"] [data-chat-first-screen]`
    const alreadyRendered = Boolean(list.querySelector(selector))
    let firstFrame, secondFrame
    const observer = new MutationObserver(check)
    const timeout = setTimeout(() => stop(), 20000)
    stop = () => {
      observer.disconnect()
      cancelAnimationFrame(firstFrame)
      cancelAnimationFrame(secondFrame)
      clearTimeout(timeout)
      activeKey = undefined
    }

    function visibleTimeline() {
      return document.visibilityState === 'visible' && list.querySelector(selector)?.getClientRects().length
    }

    function check() {
      if (firstFrame || secondFrame || !visibleTimeline()) return
      // 第二个绘制帧前记录，让首屏 DOM 完成布局并获得一次绘制机会。
      firstFrame = requestAnimationFrame(() => {
        firstFrame = undefined
        secondFrame = requestAnimationFrame(() => {
          secondFrame = undefined
          if (!visibleTimeline()) return
          if (performance.getEntriesByName(CHAT_FIRST_SCREEN_MEASURE).length >= 100) {
            performance.clearMeasures(CHAT_FIRST_SCREEN_MEASURE)
          }
          performance.measure(CHAT_FIRST_SCREEN_MEASURE, { start: startedAt, detail: { kind, cached: alreadyRendered } })
          stop()
        })
      })
    }

    observer.observe(list, { childList: true, subtree: true, attributes: true,
      attributeFilter: ['data-chat-first-screen', 'style', 'hidden'] })
    check()
  }

  return { start, cancelUnless: key => { if (key !== activeKey) stop() }, cancel: () => stop() }
}
