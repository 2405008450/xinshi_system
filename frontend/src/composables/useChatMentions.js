import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { chatRequest } from '@/api/projectChat'
import { subscribe } from '@/utils/realtimeSocket'
import { isChatMentionNotification } from '@/utils/notificationChannels'
import { chatLoadDeadline } from '@/utils/chatLoadDeadline'
import { mentionHistoryRanges } from '@/utils/chatMentionSort'

export function useChatMentions(keyword, active, filters = ref({}), anchor = ref('')) {
  const items = ref([])
  const senders = ref([])
  const total = ref(0)
  const loading = ref(false)
  const error = ref('')
  const hasMore = ref(false)
  let nextBefore = null
  let generation = 0
  let controller
  let timer
  let eventTimer
  let refreshPending = false
  let inflightKey = ''
  let loadedScope = ''
  let loadedRangeIndex = -1
  let cleanup = []

  async function load({ append = false, background = false, recover = false } = {}) {
    if (!active.value || (append && (!hasMore.value || loading.value))) return
    // inflightKey 管请求互斥，loading 只表示首次加载和用户操作。恢复连接时也让手动翻页先完成。
    if (background && inflightKey && (!recover || (loading.value && items.value.length))) {
      refreshPending = true
      return
    }
    const silent = background && !loading.value
    const params = { keyword: keyword.value, project_type: filters.value.projectType || undefined,
      project_status: filters.value.projectStatus || undefined, project_id: filters.value.projectId || undefined, sort: filters.value.sort || undefined,
      mention_kind: filters.value.mentionKind || undefined, sender_id: filters.value.senderId || undefined, sender_name: filters.value.senderName || undefined, sender_names: filters.value.senderNames?.length ? JSON.stringify(filters.value.senderNames) : undefined, include_senders: filters.value.includeSenders || undefined }
    const userId = localStorage.getItem('user_id')
    const scope = JSON.stringify([userId, params])
    if (params.sort === 'session_desc' && params.mention_kind === 'personal') {
      params.history_range = filters.value.historyRange || 'today'
    }
    const paramsKey = JSON.stringify(params)
    if (!append && !background && loading.value && inflightKey === paramsKey) return
    controller?.abort()
    const current = new AbortController()
    controller = current
    const version = ++generation
    inflightKey = paramsKey
    // 扩大日期范围后同一会话的历史消息会插入组内，须从头重新分组，不能沿用旧游标。
    const rangeIndex = params.history_range ? mentionHistoryRanges.findIndex(range => range.value === params.history_range) : -1
    const extending = scope === loadedScope && loadedRangeIndex >= 0 && rangeIndex > loadedRangeIndex
    const target = extending ? items.value.length + 1 : background ? items.value.length : 0
    // 前一个会话的旧消息可能占满整页，补到此前已显示的其余会话为止。
    const remaining = extending ? new Set(items.value.map(row => row.messageId)) : null
    const collected = []
    let before = append ? nextBefore : null
    if (!silent) {
      loading.value = true
      error.value = ''
    }
    if (!append && !background && !extending) {
      items.value = []; total.value = 0
      if (loadedRangeIndex !== rangeIndex) senders.value = []
      loadedScope = ''; loadedRangeIndex = -1
    }
    if (!append && !silent) { hasMore.value = false; nextBefore = null }
    try {
      let data
      // 实时刷新保留已展开的历史范围，避免浏览旧消息时突然跳回第一页。
      do {
        data = await chatLoadDeadline(()=>chatRequest('mentions', { params: { ...params, before, limit: 50 }, signal: current.signal }),current)
        if (version !== generation || userId !== localStorage.getItem('user_id')) return
        collected.push(...(data.items || []))
        if (remaining?.size) for (const row of data.items || []) remaining.delete(row.messageId)
        before = data.nextBefore
      } while (data.hasMore && before && (collected.length < target || remaining?.size ||
        (!append && anchor.value && !collected.some(row => row.messageId === anchor.value))))
      const rows = append ? [...items.value, ...collected] : collected
      error.value = ''
      items.value = [...new Map(rows.map(row => [row.messageId, row])).values()]
      loadedScope = scope
      loadedRangeIndex = rangeIndex
      if (Array.isArray(data.senders)) senders.value = data.senders
      total.value = data.total || 0
      hasMore.value = !!data.hasMore
      nextBefore = data.nextBefore
    } catch (e) {
      if (!silent && version === generation && (!current.signal.aborted || e.code==='CHAT_LOAD_TIMEOUT')) error.value = e.detail || e.message || '提及消息加载失败'
    } finally {
      if (version === generation) {
        loading.value = false
        inflightKey = ''
        if (refreshPending) { refreshPending = false; refresh() }
      }
    }
  }

  function refresh() {
    clearTimeout(eventTimer)
    if (active.value) eventTimer = setTimeout(() => load({ background: true }), 100)
  }
  function cancel() { ++generation; controller?.abort(); clearTimeout(eventTimer); refreshPending = false; loading.value = false; inflightKey = '' }
  watch(keyword, () => load())
  watch(filters, () => load(), { deep: true })
  watch(active, value => { if (value) load(); else cancel() })
  onMounted(() => {
    if (active.value) load()
    cleanup = [
      subscribe('chat_mentions_refresh', () => active.value ? load({ background: true, recover: true }) : undefined),
      subscribe('foreground',()=>{if(active.value)void load({background:true,recover:true})}),
      ...['chat_mention_notification', 'chat_mention_changed', 'chat_message_acknowledgement', 'chat_realtime_recovered', 'connected']
        .map(event => subscribe(event, refresh)),
      ...['annotation_chat_changed', 'direct_chat_changed', 'chat_sessions_changed'].map(event => subscribe(event, payload => {
        if (payload?.kind !== 'message') refresh()
      })),
      subscribe('notification', payload => { if (isChatMentionNotification(payload?.notification)) refresh() }),
    ]
    timer = setInterval(refresh, 15000)
  })
  onBeforeUnmount(() => { cancel(); clearInterval(timer); cleanup.forEach(fn => fn()) })
  return { items, senders, total, loading, error, hasMore, reload: () => load(), refresh: () => load({ background: true }), loadMore: () => load({ append: true }) }
}
