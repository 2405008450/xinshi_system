import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { getNotificationPage, getNotificationFilterOptions, getUnreadNotificationCount, markNotificationRead } from '@/api/notifications'
import { subscribe } from '@/utils/realtimeSocket'
import { createVisiblePolling } from '@/utils/visiblePolling'
import { createCoalescedRefresh } from '@/utils/coalescedRefresh'
import { CONVERSATION_NOTIFICATION_TYPES, isBusinessNotification, isSystemNotification } from '@/utils/notificationChannels'
import { useFilterSession } from './useFilterSession'

const types = [...CONVERSATION_NOTIFICATION_TYPES, 'meeting_invitation', 'meeting_task']
const NOTIFICATION_FEED_POLL_INTERVAL_MS = 60 * 1000
export function useChatRequestNotifications({ allBusiness = false, channel = 'business', active = ref(true), trackUnread = active } = {}) {
  const params = allBusiness || channel==='system' ? { channel } : { channel, notification_types: types }
  const items = ref([]), unread = ref(0), loading = ref(false), error = ref(''), total = ref(0), page = ref(1), pageSize = ref(20)
  const options=ref({senders:[],types:[]})
  const defaults = { keyword: '', notificationType: '', readStatus: 'all', category: '', summaryCategory: '', senderUserId:'', executionStatus:'' }
  const filters = reactive({ ...defaults })
  useFilterSession(`notification-feed:${channel}:${allBusiness}`, { filters, page, pageSize })
  const hasMore = computed(() => page.value * pageSize.value < total.value)
  let sequence = 0, polling, debounceTimer, controller, unsubscribe, unsubscribeSnapshot, disposed = false
  let unsubscribeIncoming
  let unreadSequence = 0, optionsSequence = 0
  let applied = buildApplied()
  function buildApplied() {
    return { keyword: filters.keyword.trim() || undefined, read_status: filters.readStatus,
      notification_type: filters.notificationType || undefined, category: filters.category || undefined,
      summary_category: filters.category === 'conversation_saved' ? filters.summaryCategory || undefined : undefined,
      sender_user_id:filters.senderUserId||undefined,execution_status:filters.executionStatus||undefined }
  }
  function cancelRequest() { controller?.abort(); sequence++; loading.value = false }
  async function refreshUnread() {
    const token = localStorage.getItem('token')
    if (!token || disposed || allBusiness || !trackUnread.value) return
    const current = ++unreadSequence
    try {
      const count = await getUnreadNotificationCount(params)
      if (!disposed && trackUnread.value && current === unreadSequence && token === localStorage.getItem('token')) {
        unread.value = Number(count?.count || 0)
      }
    } catch { /* 保留上次的未读数字，下一轮重新校对。 */ }
  }
  async function refresh() {
    const token = localStorage.getItem('token')
    if (disposed || !active.value || !token) return
    controller?.abort(); controller = new AbortController()
    const current = ++sequence
    loading.value = true
    try {
      const [result] = await Promise.all([
        getNotificationPage({ ...params, ...applied, skip: (page.value - 1) * pageSize.value, limit: pageSize.value }, { signal: controller.signal }),
        // 导航未读数字始终覆盖整个通知模块，不受搜索条件影响。
        refreshUnread(),
      ])
      if (disposed || current !== sequence || token !== localStorage.getItem('token')) return
      const last = Math.max(1, Math.ceil(result.total / pageSize.value))
      if (page.value > last) { page.value = last; return await refresh() }
      items.value = result.items
      total.value = result.total
      error.value = ''
    } catch (e) { if (!disposed && current === sequence && e.code !== 'ERR_CANCELED') error.value = e.detail || e.message || '通知加载失败' }
    finally { if (current === sequence) loading.value = false }
  }
  function query() {
    clearTimeout(debounceTimer); debounceTimer = null
    applied = buildApplied()
    page.value = 1
    return refresh()
  }
  function keywordInput() {
    clearTimeout(debounceTimer); cancelRequest()
    if (!filters.keyword.trim()) return query()
    debounceTimer = setTimeout(() => { debounceTimer = null; void query() }, 400)
  }
  function reset() { Object.assign(filters, defaults); return query() }
  function pageChanged() { if (debounceTimer) return query(); return refresh() }
  function pageSizeChanged() { page.value = 1; return query() }
  const deferredRefresh = createCoalescedRefresh(async () => {
    if (active.value && !debounceTimer) await refresh()
    else await refreshUnread()
  }, { visible: () => !disposed && (active.value || trackUnread.value) && document.visibilityState !== 'hidden' })
  const reload = () => { void deferredRefresh.schedule() }
  async function read(item) {
    if (!item.is_read) {
      await markNotificationRead(item.id)
      item.is_read = true
      unreadSequence++
      unread.value = Math.max(0, unread.value - 1)
      window.dispatchEvent(new CustomEvent('business-notifications-changed'))
    }
  }
  function open() {
    void refreshOptions()
    void refresh()
  }
  watch(active, (value) => {
    if (value) open()
    else {
      cancelRequest()
      clearTimeout(debounceTimer)
      debounceTimer = null
      optionsSequence++
    }
  })
  watch(trackUnread, (value) => { if (value && !active.value) reload() })
  onMounted(() => {
    if (active.value) open()
    else reload()
    // 推送为主通道；该列表只在页面可见时兜底刷新。
    polling = createVisiblePolling({ task: reload, visibleMs: NOTIFICATION_FEED_POLL_INTERVAL_MS, hiddenMs: null }); polling.start()
    unsubscribe = subscribe('notification', ({ notification } = {}) => {
      if (!notification) return
      const relevant = channel === 'system' ? isSystemNotification(notification)
        : allBusiness ? isBusinessNotification(notification) : types.includes(notification.notification_type)
      if (relevant) reload()
    })
    unsubscribeSnapshot = subscribe('snapshot', reload)
    if(channel==='business')unsubscribeIncoming=subscribe('incoming_assignments_changed',reload)
    window.addEventListener('business-notifications-changed', reload)
    window.addEventListener('focus', reload)
  })
  onBeforeUnmount(() => {
    disposed = true; cancelRequest(); clearTimeout(debounceTimer); polling?.stop()
    deferredRefresh.stop()
    unsubscribe?.(); unsubscribeSnapshot?.(); unsubscribeIncoming?.()
    window.removeEventListener('business-notifications-changed', reload)
    window.removeEventListener('focus', reload)
  })
  async function refreshOptions() {
    const token = localStorage.getItem('token')
    if (disposed || !active.value || !token) return
    const version = ++optionsSequence
    try {
      const result = await getNotificationFilterOptions(params)
      if (!disposed && active.value && version === optionsSequence && token === localStorage.getItem('token')) options.value = result
    } catch { /* 下次打开时重试。 */ }
  }
  return { items, unread, loading, error, hasMore, total, page, pageSize, filters, options, refreshOptions, refresh, read, query, keywordInput, reset, pageChanged, pageSizeChanged }
}
