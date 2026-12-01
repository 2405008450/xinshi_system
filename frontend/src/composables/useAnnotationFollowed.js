import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { chatRequest } from '@/api/projectChat'
import { chatLoadDeadline } from '@/utils/chatLoadDeadline'
import { subscribe, ensureConnected } from '@/utils/realtimeSocket'
import { useProjectChatDock, refreshOpenAnnotationStatuses } from '@/composables/useProjectChatDock'
import { applySessionCategories } from '@/composables/useChatSessionCategories'
import { useChatTopics } from '@/composables/useChatTopics'
const { refresh: refreshTopics } = useChatTopics()

const sessions = ref([])
const followed = computed(() => sessions.value.filter(s => s.kind === 'annotation' && s.following !== false).map(s => ({ ...s, projectName: s.title, orderNo: s.subtitle })))
const mentionTotal = ref(0)
const mentionHistoryTotal = ref(0)
const annotationMentionCounts = ref([])
const phaseOneEnabled = ref(false)
const total = ref(0)
const error = ref('')
const loading = ref(false)
let users = 0
let timer = 0
let retryTimer
let eventRefreshTimer
let pending = false
let rerun = false
let cleanup = []
let generation = 0
let controller

function scheduleRefresh() {
  if (!users || eventRefreshTimer !== undefined) return
  eventRefreshTimer = window.setTimeout(() => {
    eventRefreshTimer = undefined
    void refresh()
  }, 1000)
}

function cancelRetry() {
  if (retryTimer !== undefined) window.clearTimeout(retryTimer)
  retryTimer = undefined
}

function transientFailure(cause) {
  return [502, 503, 504].includes(cause.response?.status) ||
    ['ERR_NETWORK', 'ECONNABORTED', 'ETIMEDOUT'].includes(cause.code)
}

async function refresh(options = {}) {
  if (!localStorage.getItem('user_id')) return
  if (!options?.force && typeof document !== 'undefined' && document.visibilityState === 'hidden') return
  if (options?.force) { controller?.abort(); pending = false; rerun = false }
  if (pending) {
    rerun = true
    return
  }
  cancelRetry()
  pending = true
  loading.value = true
  const version = ++generation
  const userId = localStorage.getItem('user_id')
  const current = new AbortController()
  controller = current
  try {
    const data = await chatLoadDeadline(() => chatRequest('sessions', { signal: current.signal, timeout: 20000 }), current)
    if (version !== generation || userId !== localStorage.getItem('user_id')) return
    sessions.value = data.items || []
    applySessionCategories(data.sessionCategories)
    phaseOneEnabled.value = !!data.phaseOneEnabled
    mentionTotal.value = data.mentionTotal || 0
    mentionHistoryTotal.value = data.mentionHistoryTotal || 0
    annotationMentionCounts.value = data.annotationMentionCounts || []
    total.value = followed.value.reduce((sum, item) => sum + (item.unread || 0), 0)
    error.value = ''
    const { state } = useProjectChatDock()
    state.windows.forEach((item) => {
      const session = sessions.value.find(row => row.key === (item.conversationKey || item.key))
      if (session) { item.unread = session.unread; item.mentionUnread = session.mentionUnread; item.projectStatus = session.projectStatus || ''; if (item.projectType === 'discussion') item.title = session.title }
    })
    void refreshOpenAnnotationStatuses(sessions.value).catch(() => {})
  } catch (cause) {
    if (version === generation && (!current.signal.aborted || cause.code === 'CHAT_LOAD_TIMEOUT')) {
      error.value = sessions.value.length ? '会话目录刷新失败，已保留当前列表' : '会话目录加载超时或失败，请重试'
      if (!options?.retry && transientFailure(cause)) {
        const retryAfter = Number(cause.response?.headers?.['retry-after'])
        const delay = Math.max(1000, Math.min(10000, (retryAfter || 1) * 1000))
        retryTimer = window.setTimeout(() => {
          retryTimer = undefined
          if (version === generation && userId === localStorage.getItem('user_id')) {
            void refresh({ retry: true })
          }
        }, delay)
      } else {
        console.warn('会话目录刷新失败', JSON.stringify({ code: cause.code, status: cause.response?.status, message: cause.message }))
        error.value = sessions.value.length ? '会话目录刷新失败，已保留当前列表' : '会话目录加载失败，请重试'
      }
    }
  } finally {
    if (version === generation) {
      pending = false
      loading.value = false
      if (rerun) {
        rerun = false
        scheduleRefresh()
      }
    }
  }
}

function start() {
  if (users !== 1) return
  refresh()
  refreshTopics().catch(() => {})
  ensureConnected()
  cleanup = [
    subscribe('annotation_chat_changed', scheduleRefresh),
    subscribe('direct_chat_changed', scheduleRefresh),
    subscribe('chat_sessions_changed', scheduleRefresh),
    subscribe('chat_conversation_removed', event => {
      window.dispatchEvent(new CustomEvent('chat-conversation-access-denied', { detail: { projectType: event.projectType, projectId: event.projectId } }))
      scheduleRefresh()
    }),
    subscribe('chat_topics_changed', () => refreshTopics(true).catch(() => {})),
    subscribe('chat_message', scheduleRefresh),
    subscribe('notification', scheduleRefresh),
    subscribe('connected', scheduleRefresh),
    subscribe('foreground', () => refresh()),
  ]
  timer = window.setInterval(refresh, 15000)
}

function stop() {
  if (users !== 0) return
  ++generation
  controller?.abort()
  cancelRetry()
  window.clearTimeout(eventRefreshTimer)
  eventRefreshTimer = undefined
  pending = false; rerun = false; loading.value = false
  sessions.value = []
  applySessionCategories(null)
  total.value = 0
  mentionTotal.value = 0
  mentionHistoryTotal.value = 0
  annotationMentionCounts.value = []
  phaseOneEnabled.value = false
  error.value = ''
  window.clearInterval(timer)
  cleanup.forEach(fn => fn())
  cleanup = []
}

export function useAnnotationFollowed() {
  onMounted(() => {
    users += 1
    start()
  })
  onBeforeUnmount(() => {
    users -= 1
    stop()
  })
  return { followed, sessions, total, mentionTotal, mentionHistoryTotal, annotationMentionCounts, phaseOneEnabled, error, loading, refresh }
}
