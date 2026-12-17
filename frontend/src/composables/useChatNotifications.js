import { nextTick, onBeforeUnmount, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getNotifications, markNotificationRead } from '@/api/notifications'
import { chatRequest } from '@/api/projectChat'
import { createChatNotificationFeed } from '@/utils/chatNotificationPolicy'
import { useProjectChatDock } from '@/composables/useProjectChatDock'
import { subscribe } from '@/utils/realtimeSocket'
import { createVisiblePolling } from '@/utils/visiblePolling'
import { createCoalescedRefresh } from '@/utils/coalescedRefresh'
import { showDesktopNotification } from '@/utils/desktopNotifications'
import { CHAT_NOTIFICATION_TYPES, isChatNotification, isChatMentionNotification, CONVERSATION_NOTIFICATION_TYPES } from '@/utils/notificationChannels'
import { notificationAcknowledgements } from '@/utils/notificationAcknowledgements'

const mentionTypes = CHAT_NOTIFICATION_TYPES.filter(type => type.endsWith('_mention'))

/** 聊天独立承接留言、提及和群邀请，通知铃铛仅负责业务提醒。 */
export function useChatNotifications() {
  const { openChat, openFullscreen } = useProjectChatDock()
  const isConversationNotice = item => CONVERSATION_NOTIFICATION_TYPES.includes(String(item?.notification_type))
  const feed = createChatNotificationFeed(), reading = new Set()
  let polling, controller, noticeController, disposed = false, refreshPending = false
  const cleanups = []
  const remember = id => feed.remember(id)
  async function activateNotification(item, showError = false) {
    notificationAcknowledgements.acknowledge(item.id)
    const projectType = item.related_project_type || (String(item.notification_type).startsWith('direct_chat') ? 'direct' : 'translation')
    const projectId = item.related_entity_id || item.related_project_id
    if (!projectId) { if (showError) ElMessage.info('关联会话已不可用'); return false }
    let messageId = String(item.message_id || item.messageId || '')
    if (!messageId && !String(item.notification_type).endsWith('_invite')) {
      try { const target = await chatRequest(`mentions/${item.id}/target`); messageId = target.messageId || '' }
      catch { /* 原消息已删除时仍可打开会话。 */ }
    }
    if (disposed) return false
    window.focus(); openChat({ projectId, projectType, messageId, syncSidebar: true })
    if (!item.is_read && !reading.has(String(item.id))) {
      reading.add(String(item.id))
      void markNotificationRead(item.id)
        .then(() => { item.is_read = true })
        .catch(() => { if (showError) ElMessage.error('会话已打开，聊天提醒暂未标为已读，请重试') })
        .finally(() => { reading.delete(String(item.id)) })
    }
    return true
  }
  async function activateConversationNotice(item) {
    notificationAcknowledgements.acknowledge(item.id)
    openFullscreen(); await nextTick()
    window.dispatchEvent(new CustomEvent('chat-show-notifications'))
    try { await markNotificationRead(item.id); window.dispatchEvent(new CustomEvent('business-notifications-changed')) } catch { /* 列表仍允许重新标记已读。 */ }
  }
  function display(notification) {
    if (isConversationNotice(notification)) {
      if (!disposed && !notification.is_read && !notificationAcknowledgements.has(notification.id)) showDesktopNotification(notification, () => activateConversationNotice(notification))
      return
    }
    if (disposed || notification.is_read || notificationAcknowledgements.has(notification.id) || !isChatMentionNotification(notification)) return
    // 仅 @ 提及与消息数字提醒一致；桌面不可用时也不回退到网页弹窗。
    showDesktopNotification(notification, () => activateNotification(notification))
  }
  // 总结、报表等通知单独补查，业务请求慢或失败时，聊天提及仍能及时送达。
  async function pollConversationNotices(actor) {
    if (noticeController) return
    const current = new AbortController()
    noticeController = current
    try {
      const conversationRows = await getNotifications({ channel: 'business', notification_types: CONVERSATION_NOTIFICATION_TYPES, limit: 10, unread_only: true }, { signal: current.signal })
      if (current.signal.aborted || actor !== localStorage.getItem('user_id')) return
      for (const item of (Array.isArray(conversationRows) ? conversationRows : []).filter(isConversationNotice)) {
        if (remember(item.id)) display(item)
      }
    } catch { /* 下一轮独立补查业务通知。 */ }
    finally { if (noticeController === current) noticeController = null }
  }
  async function poll({ force = false, mentionsOnly = false } = {}) {
    if (disposed || !localStorage.getItem('token')) return
    if (force) {
      controller?.abort()
      noticeController?.abort()
      noticeController = null
    } else if (controller) {
      // 已发出的查询可能早于这次提及，合并到下一次补查，不能直接丢掉。
      refreshPending = true
      return
    }
    refreshPending = false
    const current = new AbortController()
    controller = current
    const actor = localStorage.getItem('user_id')
    if (!mentionsOnly) void pollConversationNotices(actor)
    try {
      const items = []
      // 重连期间可能超过一页；一直读取到上次基线，避免仅取最新十条漏消息。
      for (let skip = 0; ; skip += 100) {
        const rows = await getNotifications({ channel: 'chat', notification_types: mentionTypes, limit: 100, skip,
          ...(!feed.initialized ? { unread_only: true } : {}) }, { signal: current.signal })
        if (current.signal.aborted || actor !== localStorage.getItem('user_id')) return
        const page = (Array.isArray(rows) ? rows : []).filter(isChatNotification)
        items.push(...page)
        if (!feed.initialized || page.length < 100 || (Date.parse(page.at(-1)?.created_at) || 0) < feed.boundary) break
      }
      for (const item of items) {
        if (item.is_read) { notificationAcknowledgements.acknowledge(item.id) }
      }
      for (const item of feed.consume(items)) display(item)
    } catch { /* 离线时保留会话未读与现有提醒，后续轮询重试。 */ }
    finally {
      if (controller === current) {
        controller = null
        if (refreshPending && actor === localStorage.getItem('user_id')) void poll({ mentionsOnly: true })
      }
    }
  }
  const eventRefresh = createCoalescedRefresh(() => poll(), { minIntervalMs: 8000 })
  onMounted(() => {
    // 推送为主通道；轮询补偿跨后端推送，隐藏页面放慢但保留桌面提醒。
    poll(); polling = createVisiblePolling({ task: () => eventRefresh.schedule(), visibleMs: 30000 + Math.floor(Math.random() * 5000), hiddenMs: 120000 }); polling.start()
    cleanups.push(subscribe('notification', payload => {
      const item = payload?.notification
      if (item && (isChatNotification(item) || isConversationNotice(item)) && remember(item.id)) display(item)
    }))
    cleanups.push(subscribe('chat_mention_notification', event => {
      if (!event.notificationId || !remember(event.notificationId)) return
      display({ id: event.notificationId, notification_type: event.notificationType, is_read: false,
        related_project_type: event.projectType, related_entity_id: event.projectId,
        message_id: event.messageId || '',
        title: '有人在会话中 @ 你', content: '点击查看消息' })
    }))
    cleanups.push(subscribe('connected', () => poll()))
    // 普通消息由会话实时链路更新，只有提及和重连需要补查桌面提醒。
    for (const event of ['chat_realtime_recovered', 'chat_mention_changed']) {
      cleanups.push(subscribe(event, () => eventRefresh.schedule()))
    }
    cleanups.push(subscribe('foreground', () => poll({ force: true })))
  })
  onBeforeUnmount(() => {
    disposed = true; controller?.abort(); noticeController?.abort(); polling?.stop(); eventRefresh.stop(); cleanups.forEach(cleanup => cleanup())
  })
}
