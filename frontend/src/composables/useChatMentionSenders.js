import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { chatRequest } from '@/api/projectChat'
import { subscribe } from '@/utils/realtimeSocket'
import { createCoalescedRefresh } from '@/utils/coalescedRefresh'
import { isChatMentionNotification } from '@/utils/notificationChannels'
import { chatLoadDeadline } from '@/utils/chatLoadDeadline'

export function useChatMentionSenders(active, paramsRef = ref({ mentionKind: 'personal' })) {
  const items = ref([])
  const total = ref(0)
  const unreadTotal = ref(0)
  const loading = ref(false)
  let generation = 0
  let controller
  let timer
  let scheduler
  let refreshPending = false
  let cleanup = []

  async function load({ background = false } = {}) {
    if (!active.value) return
    if (background && loading.value) { refreshPending = true; return }
    refreshPending = false
    controller?.abort()
    const current = new AbortController()
    controller = current
    const version = ++generation
    const userId = localStorage.getItem('user_id')
    const filter = paramsRef.value || {}
    loading.value = true
    try {
      const data = await chatLoadDeadline(()=>chatRequest('mentions/senders', {
        params: {
          keyword: filter.keyword || undefined,
          project_type: filter.projectType || undefined,
          project_status: filter.projectStatus || undefined,
          project_id: filter.projectId || undefined,
          mention_kind: filter.mentionKind || undefined,
        },
        signal: current.signal,
      }),current)
      if (version !== generation || userId !== localStorage.getItem('user_id')) return
      items.value = Array.isArray(data.items) ? data.items : []
      total.value = Number(data.total) || 0
      unreadTotal.value = Number(data.unreadTotal) || 0
    } catch {
      // 静默忽略中止或瞬时网络错误，下次刷新自动恢复。
    } finally {
      if (version === generation) {
        loading.value = false
        if (refreshPending && userId === localStorage.getItem('user_id')) refresh()
      }
    }
  }

  function refresh() {
    if (active.value) void scheduler?.schedule()
  }

  function cancel() {
    ++generation
    controller?.abort()
    refreshPending = false
    loading.value = false
  }

  watch(paramsRef, () => load(), { deep: true })
  watch(active, value => { if (value) load(); else cancel() })
  onMounted(() => {
    scheduler = createCoalescedRefresh(() => load({ background: true }), {
      debounceMs: 1000 + Math.floor(Math.random() * 2000),
      minIntervalMs: 10000,
      visible: () => active.value && document.visibilityState !== 'hidden',
    })
    if (active.value) load()
    cleanup = [
      subscribe('chat_mentions_refresh', () => load()),
      ...['chat_mention_notification', 'chat_mention_changed', 'chat_realtime_recovered', 'connected', 'foreground'].map(event => subscribe(event, refresh)),
      ...['chat_sessions_changed', 'annotation_chat_changed', 'direct_chat_changed'].map(event => subscribe(event, payload => {
        if (['read', 'recall'].includes(payload?.kind)) refresh()
      })),
      subscribe('notification', payload => {
        if (isChatMentionNotification(payload?.notification)) refresh()
      }),
    ]
    timer = setInterval(refresh, 60000 + Math.floor(Math.random() * 10000))
  })
  onBeforeUnmount(() => {
    cancel()
    scheduler?.stop()
    clearInterval(timer)
    cleanup.forEach(fn => fn())
  })
  return { items, total, unreadTotal, loading, reload: () => load() }
}
