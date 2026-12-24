import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { chatRequest } from '@/api/projectChat'
import { subscribe } from '@/utils/realtimeSocket'
import { createCoalescedRefresh } from '@/utils/coalescedRefresh'
import {settleViewedMessages} from './useAnnotationFollowed'

const STATS_STALE_MS = 45000
const STATS_BATCH_SIZE = 24

export function useChatMessageInteractions({ projectId, projectType, messages, active }) {
  const stats = reactive({}), viewsAvailable = ref(null), error = ref('')
  const base = computed(() => `conversations/${projectType.value}/${projectId.value}`)
  const elements = new Map(), visible = new Set(), recorded = new Set()
  const checkedAt = new Map(), invalidated = new Set()
  let observer, timer, flushTimer, request, version = 0, disposed = false, posting = false, inflight = false, dirty = false
  let unsubscribe = []
  const foreground = () => active.value && document.visibilityState === 'visible' && document.hasFocus()
  const scheduledRefresh = createCoalescedRefresh(refresh, {
    debounceMs: 180, minIntervalMs: 3000,
    visible: () => !disposed && active.value && document.visibilityState === 'visible',
  })
  function queueRefresh() { void scheduledRefresh.schedule() }
  async function refresh() {
    if (disposed || !active.value || !projectId.value) return
    const clock = performance.now()
    const missing = [...visible].filter(id => invalidated.has(id) || clock - (checkedAt.get(id) ?? -Infinity) >= STATS_STALE_MS)
    const ids = missing.slice(0, STATS_BATCH_SIZE)
    if (!ids.length) return
    // 已有统计请求在途时只登记一次补查，不取消在途请求：取消只会让浏览器放弃响应，后端仍要完整执行，
    // 滚动或新消息密集到达时反而叠加数据库负载。
    if (inflight) { dirty = true; return }
    const requestedPath = base.value
    ids.forEach(id => invalidated.delete(id))
    inflight = true; request = new AbortController(); const current = ++version
    try {
      const data = await chatRequest(`${requestedPath}/message-stats`, { method: 'post',
        data: { messageIds: ids, includeReaders: false }, signal: request.signal })
      if (disposed || current !== version) return
      viewsAvailable.value = data.viewsAvailable; error.value = ''
      for (const item of data.items || []) stats[String(item.messageId)] = item
      ids.forEach(id => checkedAt.set(id, performance.now()))
      if (missing.length > ids.length) dirty = true
      queueFlush()
    } catch (e) {
      if (current === version && e.code !== 'ERR_CANCELED') {
        ids.forEach(id => invalidated.add(id))
        error.value = '消息状态暂未加载'
      }
    }
    finally { inflight = false; if (dirty && !disposed) { dirty = false; queueRefresh() } }
  }
  async function loadReaders(id) {
    const data = await chatRequest(`${base.value}/message-stats`, { method: 'post', data: { messageIds: [String(id)] } })
    return data.items?.[0]
  }
  let flushPending = false
  function queueFlush() { clearTimeout(flushTimer); flushTimer = setTimeout(flush, 350) }
  async function flush() {
    if (disposed || !foreground() || viewsAvailable.value !== true) return
    if (posting) { flushPending = true; return }
    const ids = [...visible].filter(id => !recorded.has(id)).slice(0, 100)
    if (!ids.length) return
    posting = true
    const requestedPath = base.value
    const kind = projectType.value, conversation = projectId.value
    const owner = globalThis.localStorage?.getItem('user_id')
    const saved = new Set(ids)
    const rows = messages.value.filter(row => saved.has(String(row.id)))
    try {
      await chatRequest(`${requestedPath}/message-views`, { method: 'post', data: { messageIds: ids } })
      // 回执返回时可能已切换会话。仅清理原账号、原会话中已成功记录的消息。
      if (owner !== globalThis.localStorage?.getItem('user_id')) return
      settleViewedMessages(kind, conversation, rows)
      if (!disposed && requestedPath === base.value) {
        ids.forEach(id => recorded.add(id))
        if ([...visible].some(id => !recorded.has(id))) flushPending = true
      }
    } catch { /* 阅读回执失败不能伪装成功，下次可见时重试。 */ }
    finally {
      posting = false
      if (flushPending && !disposed) queueFlush()
      flushPending = false
    }
  }
  function observe(el, message) {
    const id = message?.optimisticStatus ? '' : String(message?.id || '')
    if (!id) return
    const previous = elements.get(id)
    if (previous && previous !== el) observer?.unobserve(previous)
    if (!el) { elements.delete(id); visible.delete(id); return }
    el.dataset.interactionMessageId = id; elements.set(id, el); observer?.observe(el)
  }
  const onFocus = () => { queueRefresh(); queueFlush() }
  watch(() => messages.value.map(row => row.id).join(','), (_, previous) => {
    const known = new Set(previous.split(','))
    for (const row of messages.value) {
      if (row.reply?.id && !known.has(String(row.id))) invalidated.add(String(row.reply.id))
    }
    queueRefresh()
  })
  watch(active, value => { if (value) onFocus() })
  watch(base, () => {
    ++version; request?.abort(); recorded.clear(); visible.clear()
    checkedAt.clear(); invalidated.clear()
    for (const key of Object.keys(stats)) delete stats[key]
    viewsAvailable.value = null; queueRefresh()
  })
  onMounted(() => {
    // 使用浏览器视口并计入所有滚动祖先裁切，不能把屏幕外的平铺窗口算作已读。
    observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        const id = entry.target.dataset.interactionMessageId
        if (!entry.isIntersecting) { visible.delete(id); continue }
        // 长消息可能超过两屏，按消息与聊天可视区中较小的高度判断。
        const viewport = entry.target.closest?.('.el-scrollbar__wrap, .group-timeline')
        const box = entry.boundingClientRect, shown = entry.intersectionRect
        const fillsViewport = viewport?.clientHeight > 0 && box?.height > viewport.clientHeight &&
          shown.height >= viewport.clientHeight / 2 && shown.width >= box.width / 2
        if (entry.intersectionRatio >= .5 || fillsViewport) visible.add(id)
        else visible.delete(id)
      }
      queueRefresh(); queueFlush()
    }, { root: null, threshold: [0, .01, .025, .05, .1, .15, .2, .25, .3, .35, .4, .45, .5, 1] })
    elements.forEach(el => observer.observe(el))
    for (const type of ['chat_message_interactions', 'annotation_chat_changed', 'direct_chat_changed', 'chat_sessions_changed', 'chat_remote_message_changed']) {
      unsubscribe.push(subscribe(type, event => {
        if (event.projectId && String(event.projectId) !== String(projectId.value)) return
        if (event.projectType && event.projectType !== projectType.value) return
        if (['read', 'state', 'message'].includes(event.kind)) return
        const affected = Array.isArray(event.messageIds) ? event.messageIds : event.messageId ? [event.messageId] : visible
        for (const id of affected) invalidated.add(String(id))
        queueRefresh()
      }))
    }
    timer = setInterval(() => { if (foreground()) { queueRefresh(); queueFlush() } }, 20000 + Math.floor(Math.random() * 5000))
    document.addEventListener('visibilitychange', onFocus); window.addEventListener('focus', onFocus)
    queueRefresh()
  })
  onBeforeUnmount(() => {
    disposed = true; ++version; request?.abort(); observer?.disconnect()
    clearInterval(timer); scheduledRefresh.stop(); clearTimeout(flushTimer); unsubscribe.forEach(fn => fn())
    document.removeEventListener('visibilitychange', onFocus); window.removeEventListener('focus', onFocus)
  })
  return { stats, viewsAvailable, error, observe, refresh, loadReaders }
}
