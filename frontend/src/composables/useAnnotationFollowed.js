import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { chatRequest } from '@/api/projectChat'
import { decodeCatalog } from '@/utils/chatCatalogSync'
import { chatLoadDeadline } from '@/utils/chatLoadDeadline'
import { subscribe, ensureConnected } from '@/utils/realtimeSocket'
import { useProjectChatDock, refreshOpenAnnotationStatuses } from '@/composables/useProjectChatDock'
import { applySessionCategories } from '@/composables/useChatSessionCategories'
import { useChatTopics } from '@/composables/useChatTopics'
import { createCoalescedRefresh } from '@/utils/coalescedRefresh'
import { isChatNotification } from '@/utils/notificationChannels'
import { settleMentionReply } from '@/utils/chatMentionReply'
const { refresh: refreshTopics } = useChatTopics()

const sessions = ref([])
const followed = computed(() => sessions.value.filter(s => s.kind === 'annotation' && s.following !== false).map(s => ({ ...s, projectName: s.title, orderNo: s.subtitle })))
const mentionTotal = ref(0)
const mentionHistoryTotal = ref(0)
const annotationMentionCounts = ref([])
const phaseOneEnabled = ref(false)
const canReadAllSessions = ref(false)
const total = ref(0)
const error = ref('')
const loading = ref(false)
let users = 0
let timer = 0
let refreshScheduler
let updateScheduler
let initialTimer
let retryTimer
let retryPending = false
let cleanup = []
let generation = 0
let controller
let updateController
let catalogUserId
let catalogSnapshot
let mentionCounts
const pendingSessions = new Set()
let lastSuccessfulRefresh = 0
const RATE_LIMIT_STALE_MS = 60000
const SESSION_INITIAL_DELAY_MS = 200
const SESSION_INITIAL_JITTER_MS = 4000
const SESSION_UPDATE_BATCH_SIZE = 12
const SESSION_UPDATE_MIN_INTERVAL_MS = 8000
const SESSION_UPDATE_DELAY_MS = 1000
const SESSION_UPDATE_JITTER_MS = 2000
const SESSION_FULL_CALIBRATION_MS = 60000
const settledReplies = new Map()

export function settleRepliedMention(projectType, projectId, messageId, mentionAll = false) {
  if (catalogUserId !== localStorage.getItem('user_id')) return
  const key = `${projectType}:${projectId}`
  const replies = settledReplies.get(key) || new Map()
  replies.set(String(messageId), mentionAll)
  settledReplies.set(key, replies)
  const previousTotal = mentionTotal.value
  const previousVisible = sessions.value.reduce((sum, row) => sum + (Number(row.mentionUnread) || 0), 0)
  applySessions(sessions.value, new Set([key]))
  mentionTotal.value = Math.max(0, previousTotal - (previousVisible - mentionTotal.value))
}

// 仅在逐条阅读回执保存成功后移除对应提醒，不清除屏幕外的提及。
export function settleViewedMessages(projectType,projectId,messages){
  for(const message of messages)settleRepliedMention(projectType,projectId,message.id,
    message.mentionAll===true||message.metadata?.mentionAll===true||message.metadata?.mention_all===true)
}

function refresh(options = {}) {
  if (!refreshScheduler) return Promise.resolve()
  if (queueSessionUpdate(options)) {
    return Promise.resolve()
  }
  window.clearTimeout(initialTimer)
  initialTimer = undefined
  if (options?.force === true) {
    // 前台恢复时旧连接可能已挂起；废弃旧响应，恢复请求与随后的连接事件仍合并。
    ++generation
    cancelRetry()
    retryPending = false
    controller?.abort()
    updateController?.abort()
    refreshScheduler.stop()
    refreshScheduler = createScheduler()
  }
  return refreshScheduler.schedule({ immediate: options?.immediate === true })
}

function queueSessionUpdate(event) {
  const kind = event?.projectType ?? ({
    annotation_chat_changed: 'annotation',
    direct_chat_changed: 'direct',
  })[event?.type]
  if (!['annotation', 'translation', 'direct', 'discussion'].includes(kind) ||
    !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(event?.projectId)) return false
  pendingSessions.add(`${kind}:${event.projectId.toLowerCase()}`)
  if (!controller) void updateScheduler?.schedule()
  return true
}

function refreshForStateEvent(event) {
  if (!event?.membersChanged && queueSessionUpdate(event)) return
  void refresh()
}
function createScheduler() {
  return createCoalescedRefresh(fetchSessions, {
    debounceMs: 800 + Math.floor(Math.random() * 1200),
    visible: () => document.visibilityState !== 'hidden',
  })
}


function cancelRetry() {
  if (retryTimer !== undefined) window.clearTimeout(retryTimer)
  retryTimer = undefined
}

function transientFailure(cause) {
  return [429, 502, 503, 504].includes(cause.response?.status) ||
    ['ERR_NETWORK', 'ECONNABORTED', 'ETIMEDOUT'].includes(cause.code)
}

function applySessions(rows, updatedKeys, authoritative = false) {
  rows = rows.map(row => {
    if (updatedKeys && !updatedKeys.has(row.key)) return row
    const replies = settledReplies.get(row.key)
    if (!replies) return row
    if (authoritative) {
      const ids = new Set((row.mentionMessageIds || []).map(String))
      for (const id of replies.keys()) if (!ids.has(id)) replies.delete(id)
      if (!replies.size) settledReplies.delete(row.key)
    }
    for (const [id, mentionAll] of replies) row = settleMentionReply(row, id, mentionAll)
    return row
  })
  sessions.value = rows
  mentionTotal.value = rows.reduce((sum, item) => sum + (item.mentionUnread || 0), 0)
  total.value = followed.value.reduce((sum, item) => sum + (item.unread || 0), 0)
  const byKey = new Map(rows.map(row => [row.key, row]))
  const { state } = useProjectChatDock()
  state.windows.forEach(item => {
    const key = item.conversationKey || item.key
    if (updatedKeys && !updatedKeys.has(key)) return
    const session = byKey.get(key)
    item.unread = session?.unread ?? 0
    item.mentionUnread = session?.mentionUnread ?? 0
    item.projectStatus = session?.projectStatus || ''
    if (session && item.projectType === 'discussion') item.title = session.title
  })
}

function applyMentionCounts(rows, keys) {
  if (!Array.isArray(rows) || (keys && !mentionCounts)) return
  if (keys) keys.forEach(key => mentionCounts.delete(key))
  else mentionCounts = new Map()
  for (const { key, count } of rows) mentionCounts.set(key, count)
  mentionHistoryTotal.value = [...mentionCounts.values()].reduce((sum, count) => sum + count, 0)
  annotationMentionCounts.value = [...mentionCounts].filter(([key]) => key.startsWith('annotation:'))
    .map(([key, count]) => ({ projectId: key.slice('annotation:'.length), count }))
}

function updatePreferences(session, result, { markRead = false } = {}) {
  const { projectType, projectId } = session
  const key = `${projectType}:${projectId}`
  if (catalogUserId === localStorage.getItem('user_id')) {
    if (markRead) {
      // 只清除点击时的提及，避免请求期间到达的新消息被旧响应覆盖。
      const replies = settledReplies.get(key) || new Map()
      for (const id of session.mentionMessageIds || []) replies.set(String(id), false)
      if (replies.size) settledReplies.set(key, replies)
      const rows = sessions.value.map(row => {
        if (row.key !== key || row.lastMessage?.id !== session.lastMessage?.id) return row
        return { ...row, unread: 0, mentionUnread: row.threadMentionUnread || 0, mentionAllUnread: 0, mentionMessageIds: [],
          firstPersonalMentionId: null, unreadMentionPreview: null }
      })
      const extra = mentionTotal.value - sessions.value.reduce((sum, row) => sum + (Number(row.mentionUnread) || 0), 0)
      applySessions(rows, new Set([key]))
      mentionTotal.value += Math.max(0, extra)
    }
    const preferences = Object.fromEntries(['pinned', 'starred'].filter(field => typeof result?.[field] === 'boolean')
      .map(field => [field, result[field]]))
    if (Object.keys(preferences).length) {
      sessions.value = sessions.value.map(row => row.key === key ? { ...row, ...preferences } : row)
    }
  }
  return refresh({ projectType, projectId })
}

async function fetchSessionUpdates() {
  const userId = localStorage.getItem('user_id')
  if (controller || !userId || (catalogUserId && userId !== catalogUserId) || !pendingSessions.size) return
  const version = generation
  const keys = new Set([...pendingSessions].slice(0, SESSION_UPDATE_BATCH_SIZE))
  keys.forEach(key => pendingSessions.delete(key))
  const current = new AbortController()
  updateController = current
  try {
    const data = await chatLoadDeadline(()=>chatRequest('sessions/updates', { params: { keys: [...keys].join(',') }, signal: current.signal }),current)
    if (current.signal.aborted || version !== generation || userId !== localStorage.getItem('user_id')) return
    if (!catalogUserId) {
      catalogUserId = userId
      mentionCounts = new Map()
      phaseOneEnabled.value = !!data.phaseOneEnabled
    }
    const merged = new Map(sessions.value.map(row => [row.key, row]))
    const returned = new Map(data.items.map(row => [row.key, row]))
    for (const key of keys) {
      if (returned.has(key)) merged.set(key, returned.get(key))
      else merged.delete(key)
    }
    applySessions([...merged.values()], keys, true)
    applyMentionCounts(data.mentionSessionCounts, keys)
  } catch (cause) {
    if ((!current.signal.aborted || cause.code==='CHAT_LOAD_TIMEOUT') && (transientFailure(cause)||cause.code==='CHAT_LOAD_TIMEOUT') && userId === localStorage.getItem('user_id')) {
      keys.forEach(key => pendingSessions.add(key))
    }
  } finally {
    if (updateController === current) updateController = undefined
    if (users && (!catalogUserId || userId === catalogUserId) && userId === localStorage.getItem('user_id')) {
      if (version !== generation) keys.forEach(key => pendingSessions.add(key))
      if (!controller && pendingSessions.size) void updateScheduler?.schedule()
    }
  }
}

async function fetchSessions() {
  if (!localStorage.getItem('user_id')) return
  const retry = retryPending
  retryPending = false
  cancelRetry()
  loading.value = true
  const version = ++generation
  const userId = localStorage.getItem('user_id')
  const current = new AbortController()
  controller = current
  updateController?.abort()
  try {
    const previous = catalogUserId === userId ? catalogSnapshot : undefined
    const params = { sync: 'blocks1', versions: previous?.versions }
    let data = await chatLoadDeadline(() => chatRequest('sessions', { params, signal: current.signal, timeout: 20000 }), current)
    if (version !== generation || userId !== localStorage.getItem('user_id')) return
    catalogSnapshot = undefined
    if (data.sync === 'blocks1') {
      const decoded = decodeCatalog(data, previous)
      catalogSnapshot = decoded.snapshot
      data = decoded.catalog
    }
    lastSuccessfulRefresh = Date.now()
    if (catalogUserId && catalogUserId !== userId) { pendingSessions.clear(); settledReplies.clear() }
    catalogUserId = userId
    const rows = data.items || []
    const mentionsBefore = rows.reduce((sum, row) => sum + (Number(row.mentionUnread) || 0), 0)
    applySessions(rows, undefined, true)
    // 服务端总数还可能包含列表未展开的会话；只扣除本机已成功回复、尚未校准的提醒。
    const mentionsAfter = sessions.value.reduce((sum, row) => sum + (Number(row.mentionUnread) || 0), 0)
    mentionTotal.value = Math.max(0, (data.mentionTotal ?? mentionsBefore) - (mentionsBefore - mentionsAfter))
    applySessionCategories(data.sessionCategories)
    canReadAllSessions.value = data.canReadAllSessions === true
    phaseOneEnabled.value = !!data.phaseOneEnabled
    mentionHistoryTotal.value = data.mentionHistoryTotal || 0
    annotationMentionCounts.value = data.annotationMentionCounts || []
    mentionCounts = undefined
    applyMentionCounts(data.mentionSessionCounts)
    error.value = ''
    void refreshOpenAnnotationStatuses(sessions.value).catch(() => {})
  } catch (cause) {
    if (version === generation && (!current.signal.aborted || cause.code === 'CHAT_LOAD_TIMEOUT')) {
      const rateLimited = cause.response?.status === 429
      if (!retry && transientFailure(cause)) {
        const retryAfter = Number(cause.response?.headers?.['retry-after'])
        const delay = Math.max(1000, Math.min(10000, (retryAfter || 1) * 1000))
          + (rateLimited ? Math.floor(Math.random() * 3000) : 0)
        retryTimer = window.setTimeout(() => {
          retryTimer = undefined
          if (version === generation && userId === localStorage.getItem('user_id')) {
            retryPending = true
            void refresh()
          }
        }, delay)
      } else if (!rateLimited || !lastSuccessfulRefresh || Date.now() - lastSuccessfulRefresh >= RATE_LIMIT_STALE_MS) {
        console.warn('会话目录刷新失败', JSON.stringify({ code: cause.code, status: cause.response?.status, message: cause.message }))
        error.value = sessions.value.length ? '会话目录刷新失败，已保留当前列表' : '会话目录加载失败，请重试'
      }
    }
  } finally {
    if (controller === current) {
      controller = undefined
      loading.value = false
      if (pendingSessions.size) void updateScheduler?.schedule()
    }
  }
}

function start() {
  if (users !== 1) return
  refreshScheduler = createScheduler()
  updateScheduler = createCoalescedRefresh(fetchSessionUpdates, {
    debounceMs: SESSION_UPDATE_DELAY_MS + Math.floor(Math.random() * SESSION_UPDATE_JITTER_MS),
    minIntervalMs: SESSION_UPDATE_MIN_INTERVAL_MS,
    visible: () => document.visibilityState !== 'hidden',
  })
  // 后台预取分散到不同时间，用户主动打开会话时可以立即读取。
  initialTimer = window.setTimeout(() => {
    initialTimer = undefined
    void refreshScheduler.schedule({ immediate: true })
  }, SESSION_INITIAL_DELAY_MS + Math.floor(Math.random() * SESSION_INITIAL_JITTER_MS))
  refreshTopics().catch(() => {})
  ensureConnected()
  cleanup = [
    subscribe('annotation_chat_changed', refreshForStateEvent),
    subscribe('direct_chat_changed', refreshForStateEvent),
    subscribe('chat_sessions_changed', refreshForStateEvent),
    subscribe('chat_conversation_removed', event => {
      window.dispatchEvent(new CustomEvent('chat-conversation-access-denied', { detail: { projectType: event.projectType, projectId: event.projectId } }))
      refresh()
    }),
    subscribe('chat_topics_changed', () => refreshTopics(true).catch(() => {})),
    subscribe('chat_message', event => queueSessionUpdate(event)),
    subscribe('chat_remote_message_changed', refreshForStateEvent),
    subscribe('chat_mention_changed', refreshForStateEvent),
    subscribe('chat_mention_notification', event => queueSessionUpdate(event)),
    subscribe('chat_realtime_recovered', refresh),
    subscribe('notification', payload => {
      const item = payload?.notification
      if (!isChatNotification(item)) return
      if (String(item.notification_type || '').toLowerCase().endsWith('_invite')) void refresh()
      else queueSessionUpdate({ projectType: item.related_project_type, projectId: item.related_entity_id || item.related_project_id })
    }),
    subscribe('connected', () => {
      if (initialTimer === undefined && !controller) void refresh()
    }),
    subscribe('foreground', () => {
      if (initialTimer !== undefined) return
      if (controller) void refresh({ force: true, immediate: true })
      else void refresh({ immediate: true })
    }),
    subscribe('chat_mentions_refresh', () => refresh({ force: true, immediate: true })),
  ]
  // 实时事件继续合并刷新；跨环境仍以较低频率兜底，避免所有客户端同时请求。
  timer = window.setInterval(() => {
    if (document.visibilityState === 'hidden' || Date.now() - lastSuccessfulRefresh < SESSION_FULL_CALIBRATION_MS) return
    void refresh()
    refreshTopics().catch(() => {})
  }, SESSION_FULL_CALIBRATION_MS + Math.floor(Math.random() * 15000))
}

function stop() {
  if (users !== 0) return
  settledReplies.clear()
  ++generation
  refreshScheduler?.stop()
  refreshScheduler = null
  updateScheduler?.stop()
  updateScheduler = null
  controller?.abort()
  controller = undefined
  updateController?.abort()
  updateController = undefined
  cancelRetry()
  window.clearTimeout(initialTimer)
  initialTimer = undefined
  pendingSessions.clear()
  catalogUserId = undefined
  catalogSnapshot = undefined
  mentionCounts = undefined
  retryPending = false
  lastSuccessfulRefresh = 0
  loading.value = false
  sessions.value = []
  applySessionCategories(null)
  total.value = 0
  mentionTotal.value = 0
  mentionHistoryTotal.value = 0
  annotationMentionCounts.value = []
  canReadAllSessions.value = false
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
  return { followed, sessions, canReadAllSessions, total, mentionTotal, mentionHistoryTotal, annotationMentionCounts, phaseOneEnabled, error, loading, refresh, updatePreferences }
}
