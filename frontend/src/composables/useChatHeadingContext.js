import { computed, shallowRef, watch } from 'vue'
import { chatRequest } from '@/api/projectChat'
import { invalidateChatProjectContexts, loadChatProjectContext } from '@/utils/chatProjectContext'
import { chatSocketHealthy, subscribe } from '@/utils/realtimeSocket'

// 一个通知可能同时影响多个窗口和暂未打开的项目群。统一清缓存后再按会话合并请求。
const revision = shallowRef(0)
function refresh() {
  invalidateChatProjectContexts()
  revision.value++
}
const stop = subscribe('chat_sessions_changed', event => {
  if (event.client_conversion || event.kind === 'client_conversion') refresh()
})
const stopRecovery = subscribe('chat_realtime_recovered', refresh)
let connected = chatSocketHealthy()
const stopReconnect = subscribe('connected', () => {
  if (connected) refresh()
  connected = true
})
if (import.meta.hot) import.meta.hot.dispose(() => { stop(); stopRecovery(); stopReconnect() })

export function useChatHeadingContext(props, active, type) {
  const context = shallowRef(null)
  const path = computed(() => {
    const projectType = type || props.projectType
    const projectId = props.projectId
    return active() && projectId && ['discussion', 'annotation', 'translation'].includes(projectType)
      ? `conversations/${projectType}/${projectId}/project-context` : ''
  })
  watch([path, revision], async ([key], [previous], onCleanup) => {
    if (key !== previous) context.value = null
    if (!key) return
    let cancelled = false
    onCleanup(() => { cancelled = true })
    try {
      const data = await loadChatProjectContext(key, () => chatRequest(key))
      if (!cancelled) context.value = data
    } catch { /* 读取失败保留原会话标题，不能阻断聊天。 */ }
  }, { immediate: true })
  return context
}
