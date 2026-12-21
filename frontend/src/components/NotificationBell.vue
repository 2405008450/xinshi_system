<template>
  <el-popover title="通知"
    v-model:visible="popoverVisible"
    placement="bottom-end"
    :width="620"
    trigger="click"
    popper-class="notification-popover"
    @show="handlePopoverShow"
  >
    <template #reference>
      <el-badge :value="badgeTotal" :hidden="badgeTotal === 0" :max="99">
        <el-button class="notification-trigger" circle text aria-label="系统通知" title="系统通知：交接、待处理事项及关键业务动态">
          <el-icon :size="18"><Bell /></el-icon>
        </el-button>
      </el-badge>
    </template>

    <div class="notification-panel">
      <div class="notification-panel__header">
        <span>系统通知</span>
        <el-button text size="small" @click="openReceivedNotifications">收到的通知</el-button>
        <el-button
          v-if="unreadCount > 0"
          text
          size="small"
          @click="handleMarkAllRead"
        >
          全部已读
        </el-button>
      </div>

      <CollapsibleHint><p class="notification-panel__hint">仅显示系统交接、待处理事项及业务动态。所有群聊、单聊、@ 和会话通知请到左侧“会话”查看。</p></CollapsibleHint>
      <div class="desktop-notification-card" :class="`desktop-notification-card--${desktopStatus.type}`">
        <div class="desktop-notification-card__content">
          <div class="desktop-notification-card__title">
            <span class="desktop-notification-card__dot" />
            {{ desktopStatus.title }}
          </div>
          <div class="desktop-notification-card__description">{{ desktopStatus.description }}</div>
        </div>
        <el-button v-if="desktopNotificationState.enabled" size="small" @click="handleTestDesktopNotification">发送测试通知</el-button>
        <el-button
          v-if="desktopStatus.action === 'enable'"
          size="small"
          type="primary"
          :loading="permissionRequesting"
          @click="handleEnableDesktopNotifications"
        >
          启用
        </el-button>
        <el-button
          v-else-if="desktopStatus.action === 'disable'"
          size="small"
          text
          @click="handleDisableDesktopNotifications"
        >
          关闭
        </el-button>
        <el-button
          v-else-if="desktopStatus.action === 'help'"
          size="small"
          text
          @click="showPermissionHelp"
        >
          查看方法
        </el-button>
      </div>

      <p v-if="desktopTestStatus" class="notification-panel__hint" role="status">{{ desktopTestStatus }}</p>
      <NotificationQueryFilters :feed="systemFeed" /><p v-if="systemFeed.error.value" role="alert">{{systemFeed.error.value}}</p>
      <el-scrollbar max-height="300px" v-loading="systemFeed.loading.value">
        <div v-if="systemFeed.items.value.length" class="notification-list">
          <button
            v-for="item in systemFeed.items.value"
            :key="item.id"
            class="notification-item"
            :class="{ 'notification-item--unread': !item.is_read }"
            @click="handleNotificationClick(item)"
          >
            <div class="notification-item__title">{{ item.title }}</div>
            <div class="notification-item__content">{{ item.content }}</div>
            <div class="notification-item__meta">
              <span>{{ formatTime(item.created_at) }}</span>
              <span v-if="!item.is_read">未读</span>
            </div>
          </button>
        </div>
        <el-empty v-else description="暂无通知" :image-size="72" />
      </el-scrollbar><el-pagination :teleported="false" v-model:current-page="systemFeed.page.value" v-model:page-size="systemFeed.pageSize.value" :page-sizes="[10, 20, 50]" @size-change="systemFeed.pageSizeChanged" :total="systemFeed.total.value" layout="total,sizes,prev,pager,next" :pager-count="5" @current-change="systemFeed.pageChanged"/>
    </div>
  </el-popover>
  <ReceivedNotificationsDialog v-if="receivedVisible" :has-target="hasNotificationTarget" @close="receivedVisible=false" @open="openReceivedTarget" />
  <ResourceRequestDispatchDialog v-if="dispatchBatchId" :batch-id="dispatchBatchId" @close="dispatchBatchId=''" />
  <TranslationSimpleRequirementDialog v-if="simpleRequirementId||simpleDispatchId" :key="simpleRequirementId||simpleDispatchId" :requirement-id="simpleRequirementId" :dispatch-id="simpleDispatchId" @close="simpleRequirementId='';simpleDispatchId=''" />
  <BusinessInvoiceRequestDialog v-if="businessInvoiceRequestId" :model-value="!!businessInvoiceRequestId" :request-id="businessInvoiceRequestId" @update:model-value="businessInvoiceRequestId=''" />
  <InvoiceAdjustmentDialog v-if="invoiceAdjustmentId" :request-id="invoiceAdjustmentId" @close="invoiceAdjustmentId=''"/>
  <InvoiceRequestDialog v-if="invoiceRequestId" :key="invoiceRequestId" :request-id="invoiceRequestId" @close="invoiceRequestId=''" />
</template>

<script setup>
import { createUuid } from '@/utils/uuid'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import NotificationQueryFilters from './common/NotificationQueryFilters.vue'
import {useChatRequestNotifications} from '@/composables/useChatRequestNotifications'
import { useDesktopHeartbeat } from '@/composables/useDesktopHeartbeat'
useDesktopHeartbeat()
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
const ResourceRequestDispatchDialog=defineAsyncComponent(()=>import('@/views/resource/components/ResourceRequestDispatchDialog.vue'))
const TranslationSimpleRequirementDialog=defineAsyncComponent(()=>import('@/components/common/TranslationSimpleRequirementDialog.vue'))
const InvoiceRequestDialog=defineAsyncComponent(()=>import('@/components/common/InvoiceRequestDialog.vue'))
const businessInvoiceRequestId=ref('')
const BusinessInvoiceRequestDialog=defineAsyncComponent(()=>import('./common/BusinessInvoiceRequestDialog.vue'))
const invoiceRequestId=ref(''),invoiceAdjustmentId=ref('')
const InvoiceAdjustmentDialog=defineAsyncComponent(()=>import('./common/InvoiceAdjustmentDialog.vue'))
const ReceivedNotificationsDialog=defineAsyncComponent(()=>import('@/components/ReceivedNotificationsDialog.vue'))
const simpleRequirementId=ref('')
const simpleDispatchId=ref('')
const dispatchBatchId=ref('')
import { useProjectChatDock } from '@/composables/useProjectChatDock'
import { useRouter } from 'vue-router'
import { Bell } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { formatBusinessDateTimeMinute as formatTime } from '@/utils/dateTime'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { isSystemNotification } from '@/utils/notificationChannels'
import { notificationAcknowledgements } from '@/utils/notificationAcknowledgements'
import {
  getNotifications,
  getUnreadNotificationCount,
  markAllNotificationsRead,
  markNotificationRead,
} from '../api/notifications'
import { closeSocket, ensureConnected, subscribe } from '@/utils/realtimeSocket'
import { createVisiblePolling } from '@/utils/visiblePolling'
import { createCoalescedRefresh } from '@/utils/coalescedRefresh'
import {
  disableDesktopNotifications,
  enableDesktopNotifications,
  getDesktopNotificationState,
  hasSeenDesktopNotificationGuide,
  markDesktopNotificationGuideSeen,
  showDesktopNotification,
} from '../utils/desktopNotifications'

const router = useRouter()
const notifications = ref([])
const unreadCount = ref(0)
const badgeTotal = computed(() => unreadCount.value)
const popoverVisible = ref(false)
const systemFeed = useChatRequestNotifications({ channel: 'system', active: popoverVisible, trackUnread: ref(false) })
const receivedVisible = ref(false)
const permissionRequesting = ref(false)
const desktopTestStatus = ref('')
const desktopNotificationState = ref(getDesktopNotificationState())
let notificationPollInFlight = false
let unreadRevision = 0
let unsubscribeNotification = null
let unsubscribeSnapshot = null
let unsubscribeConnected = null
let disposed = false

const seenNotificationIds = new Set()
const readingNotificationIds = new Set()
const MAX_SEEN_NOTIFICATIONS = 200
// 推送为主通道，轮询只补偿局域网与云端后端互不同步的通知；隐藏页面放慢，保留桌面提醒能力。
const NOTIFICATION_POLL_INTERVAL_MS = 60 * 1000
const NOTIFICATION_HIDDEN_POLL_INTERVAL_MS = 180 * 1000
const NOTIFICATION_LIST_LIMIT = 10

const desktopStatus = computed(() => {
  const state = desktopNotificationState.value
  if (!state.supported) {
    return { type: 'unavailable', title: '桌面通知不可用', description: '当前浏览器不支持系统通知。', action: null }
  }
  if (!state.secure) {
    return { type: 'unavailable', title: '桌面通知需要 HTTPS', description: '请通过公司提供的 HTTPS 域名访问系统。', action: null }
  }
  if (state.permission === 'denied') {
    return { type: 'denied', title: '桌面通知已被拒绝', description: '请在浏览器的网站权限中改为允许。', action: 'help' }
  }
  if (state.enabled) {
    return { type: 'enabled', title: '桌面通知已启用', description: '已允许业务和聊天桌面提醒，可发送测试通知验证显示效果。', action: 'disable' }
  }
  return {
    type: 'disabled',
    title: '桌面通知未启用',
    description: state.permission === 'granted' ? '浏览器已授权，可随时重新启用业务和聊天桌面提醒。' : '启用业务和聊天桌面提醒，网页保持打开时有效。',
    action: 'enable',
  }
})

const syncDesktopNotificationState = () => {
  desktopNotificationState.value = getDesktopNotificationState()
}

const rememberNotification = (notificationId) => {
  if (!notificationId) return true
  const id = String(notificationId)
  if (seenNotificationIds.has(id)) return false
  seenNotificationIds.add(id)
  while (seenNotificationIds.size > MAX_SEEN_NOTIFICATIONS) {
    seenNotificationIds.delete(seenNotificationIds.values().next().value)
  }
  return true
}

const loadNotifications = async () => {
  try {
    const data = await getNotifications({ limit: 10, channel: 'system' })
    notifications.value = Array.isArray(data) ? data.filter(isSystemNotification) : []
    notifications.value.forEach((item) => rememberNotification(item.id))
  } catch (error) {
    console.error('加载通知失败', error)
  }
}

const loadUnreadCount = async () => {
  const token = localStorage.getItem('token')
  if (!token) return
  const revision = unreadRevision
  try {
    const data = await getUnreadNotificationCount({ channel: 'system' })
    if (disposed || token !== localStorage.getItem('token')) return
    if (revision === unreadRevision) unreadCount.value = Number(data?.count || 0)
    else scheduleUnreadCount()
  } catch (error) {
    console.error('加载未读数失败', error)
  }
}
const unreadRefresh = createCoalescedRefresh(loadUnreadCount)
const scheduleUnreadCount = () => { void unreadRefresh.schedule() }

const upsertNotification = (notification) => {
  const current = notifications.value.filter((item) => item.id !== notification.id)
  notifications.value = [notification, ...current].slice(0, 10)
}

const markItemRead = async (item, showError = false) => {
  if (!item?.id || item.is_read) return true
  const id = String(item.id)
  if (readingNotificationIds.has(id)) return false
  readingNotificationIds.add(id)
  try {
    await markNotificationRead(item.id)
    item.is_read = true
    window.dispatchEvent(new CustomEvent('business-notifications-changed'))
    const listItem = notifications.value.find((candidate) => String(candidate.id) === id)
    if (listItem) listItem.is_read = true
    if (isSystemNotification(item)) {
      ++unreadRevision
      unreadCount.value = Math.max(0, unreadCount.value - 1)
    }
    return true
  } catch (error) {
    console.error('标记通知已读失败', error)
    if (showError) ElMessage.error(getLocalizedErrorMessage(error, '更新通知失败'))
    return false
  } finally {
    readingNotificationIds.delete(id)
  }
}

import {canManageDepartments, canManageHr} from '@/utils/permission'
const projectNotificationRoutes = {
  translation: 'TranslationProjectDetails', interpretation: 'InterpretationProjectDetails',
  annotation: 'AnnotationProjectDetails', recruitment: 'RecruitmentProjectDetails',
}
const workflowTargets = ['workflow_handover_pending', 'project_manager_handover_pending']
const notificationEntityTargets = [
  'resource_development_arrangement',
  'meeting_invitation', 'meeting_task',
  'translation_simple_dispatch', 'translation_simple_dispatch_receipt',
  'translation_simple_requirement', 'translation_simple_requirement_receipt', 'resource_request_dispatch', 'chat_summary',
  'offboarding',
]
function hasNotificationTarget(item) {
  if(item.notification_type==='work_report_feedback'&&item.related_entity_id)return true
  if(['business_invoice_request','interpretation_invoice_request','invoice_request','invoice_lifecycle'].includes(item.related_project_type)&&item.related_entity_id)return true
  return item.category === 'administration' || workflowTargets.includes(item.notification_type) ||
    Boolean(item.related_project_id || (item.related_entity_id && (
      projectNotificationRoutes[item.related_project_type] || notificationEntityTargets.includes(item.notification_type)
    )))
}
function openReceivedNotifications() {
  popoverVisible.value = false
  receivedVisible.value = true
}
async function openReceivedTarget(item) {
  if (!hasNotificationTarget(item)) return
  receivedVisible.value = false
  try { await openNotificationAndMarkRead(item, true) }
  catch (error) {
    receivedVisible.value = true
    ElMessage.error(getLocalizedErrorMessage(error, '无法打开关联业务'))
  }
}
async function openNotificationAndMarkRead(item, showError) {
  const opening = ElMessage({ type: 'info', message: '正在打开通知目标…', duration: 0 })
  try {
    await navigateToNotification(item)
    void markItemRead(item, showError)
  } finally {
    opening.close()
  }
}
const navigateToNotification = async (item) => {
  if(item.notification_type==='work_report_feedback'&&item.related_entity_id){popoverVisible.value=false;await router.push({path:'/workbench',query:{section:'received-reports',reportFeedbackId:String(item.related_entity_id)}});return}
  if(item.notification_type==='offboarding'&&item.related_entity_id){
    popoverVisible.value=false
    const caseId=String(item.related_entity_id)
    if(canManageHr()||canManageDepartments()){
      await router.push({path:'/hr-management/organization',query:{tab:'offboarding',caseId}})
    }else{
      await router.push({path:'/profile',query:{offboardingCaseId:caseId}})
    }
    return
  }
  if(item.notification_type==='meeting_task'){popoverVisible.value=false;await router.push({path:'/workbench',query:{section:'my-tasks'}});return}
  if(['meeting_invitation','meeting_task'].includes(item.notification_type)&&item.related_entity_id){popoverVisible.value=false;window.dispatchEvent(new CustomEvent('meeting-open',{detail:{meetingId:String(item.related_entity_id)}}));return}
  if(item.related_project_type==='invoice_lifecycle'&&item.related_entity_id){popoverVisible.value=false;invoiceAdjustmentId.value=String(item.related_entity_id);return}
  if(['business_invoice_request','interpretation_invoice_request'].includes(item.related_project_type)&&item.related_entity_id){popoverVisible.value=false;businessInvoiceRequestId.value=String(item.related_entity_id);return}
  if (item.related_project_type === 'invoice_request' && item.related_entity_id) {
    popoverVisible.value = false
    invoiceRequestId.value = String(item.related_entity_id)
    return
  }
  if(['translation_simple_dispatch','translation_simple_dispatch_receipt'].includes(item.notification_type)&&item.related_entity_id){popoverVisible.value=false;simpleRequirementId.value='';simpleDispatchId.value=String(item.related_entity_id);return}
  if(['translation_simple_requirement','translation_simple_requirement_receipt'].includes(item.notification_type)&&item.related_entity_id){popoverVisible.value=false;simpleDispatchId.value='';simpleRequirementId.value=String(item.related_entity_id);return}
  if(item.notification_type==='attendance_clock_correction'){popoverVisible.value=false;await router.push({path:canManageHr()?'/hr-management/attendance':'/workbench',query:{section:'attendance',attendanceSection:'corrections'}});await nextTick();window.dispatchEvent(new Event('attendance-open-corrections'));return}
  if(item.category==='administration'||['attendance_leave','home_office_application','attendance_delay_start'].includes(item.notification_type)){popoverVisible.value=false;await router.push({path:'/workbench',query:{section:'attendance'}});return}
  if(item.notification_type==='resource_development_arrangement'){popoverVisible.value=false;router.push({path:'/resource-management/resource-development',query:{section:'arrangements'}});return}
  if(item.notification_type==='resource_request_dispatch' && item.related_entity_id){popoverVisible.value=false;dispatchBatchId.value=String(item.related_entity_id);return}
  if(item.notification_type==='chat_summary'&&item.related_entity_id){useProjectChatDock().openFullscreen();await nextTick();window.dispatchEvent(new CustomEvent('chat-open-summary',{detail:{issueId:item.related_entity_id}}));return}
  if (workflowTargets.includes(item.notification_type)) {
    await router.push('/workbench')
    return
  }
  if (item.related_project_type && item.related_entity_id) {
    const routeName = projectNotificationRoutes[item.related_project_type]
    if (routeName) {
      const query = { projectId: item.related_entity_id }
      await router.push({ name: routeName, query })
      return
    }
  }
  if (item.related_project_id) {
    const targetTab = 'overview'
    await router.push({ path: '/translation', query: { projectId: item.related_project_id, tab: targetTab } })
    return
  }
  popoverVisible.value = true
}

const activateNotification = async (item, showError = false) => {
  notificationAcknowledgements.acknowledge(item.id)
  window.focus()
  try {
    popoverVisible.value = false
    await openNotificationAndMarkRead(item, showError)
  } catch (error) {
    console.error('跳转通知目标失败', error)
    popoverVisible.value = true
    if (showError) ElMessage.error('无法打开通知目标，已为你打开通知列表')
  }
}

const displayIncomingNotification = (notification) => {
  if (!isSystemNotification(notification) || notification.is_read || notificationAcknowledgements.has(notification.id)) return
  showDesktopNotification(notification, () => activateNotification(notification))
}

// WebSocket 连接只在当前后端进程内生效。轮询用于补偿局域网与云端后端之间的通知同步。
const pollNotifications = async () => {
  const token = localStorage.getItem('token')
  if (notificationPollInFlight || !token) return

  notificationPollInFlight = true
  const revision = unreadRevision
  try {
    const data = await getNotifications({ limit: NOTIFICATION_LIST_LIMIT, channel: 'system' })
    if (disposed || token !== localStorage.getItem('token')) return
    const latestNotifications = Array.isArray(data) ? data.filter(isSystemNotification) : []
    const incomingNotifications = latestNotifications.filter((item) => rememberNotification(item.id))

    notifications.value = latestNotifications
    // 列表未满一页时已包含全部系统通知（含已读），未读数可直接得出，省去一次数据库往返。
    if (revision === unreadRevision && Array.isArray(data) && data.length < NOTIFICATION_LIST_LIMIT) {
      unreadCount.value = latestNotifications.filter((item) => !item.is_read).length
    } else {
      scheduleUnreadCount()
    }
    if (!incomingNotifications.length) return
    // 接口按时间倒序返回；按正序弹出，避免多条提醒遮挡时顺序颠倒。
    incomingNotifications.slice().reverse().forEach(displayIncomingNotification)
  } catch (error) {
    console.error('轮询通知失败', error)
  } finally {
    notificationPollInFlight = false
  }
}

const notificationPolling = createVisiblePolling({
  task: pollNotifications,
  visibleMs: NOTIFICATION_POLL_INTERVAL_MS,
  hiddenMs: NOTIFICATION_HIDDEN_POLL_INTERVAL_MS,
})

const startNotificationPolling = () => {
  notificationPolling.stop()
  notificationPolling.start()
}

const stopNotificationPolling = () => notificationPolling.stop()

// 旧快照的 business 数量含会话业务通知，不能用于系统铃铛。
const handleSocketSnapshot = scheduleUnreadCount

const handleSocketNotification = (payload) => {
  const notification = payload?.notification
  if (!notification || !isSystemNotification(notification) || !rememberNotification(notification.id)) return
  upsertNotification(notification)
  ++unreadRevision
  unreadCount.value += notification.is_read ? 0 : 1
  if (notification.notification_type === 'workflow_handover_pending') {
    window.dispatchEvent(new CustomEvent('workflow-handover-pending'))
  }
  if (notification.notification_type === 'project_manager_handover_pending') {
    window.dispatchEvent(new CustomEvent('project-manager-handover-pending'))
  }
  displayIncomingNotification(notification)
}

const handlePopoverShow = () => {
  syncDesktopNotificationState()
  scheduleUnreadCount()
}

const handleNotificationClick = (item) => activateNotification(item, true)

const showPermissionHelp = () => ElMessageBox.alert(
  '点击地址栏左侧的网站信息图标，将“通知”改为“允许”，然后刷新页面。还需确认 Windows“设置 → 系统 → 通知”中已开启 Edge 或 Chrome 通知。',
  '开启桌面通知',
  { confirmButtonText: '知道了' }
)

const handleEnableDesktopNotifications = async () => {
  permissionRequesting.value = true
  try {
    desktopNotificationState.value = await enableDesktopNotifications()
    if (desktopNotificationState.value.enabled) {
      ElMessage.success('桌面通知已启用')
      if (!hasSeenDesktopNotificationGuide()) {
        markDesktopNotificationGuideSeen()
        await ElMessageBox.alert(
          '桌面通知已经启用。请确保 Windows“设置 → 系统 → 通知”中也已开启 Edge 或 Chrome 通知。',
          '桌面通知使用提示',
          { confirmButtonText: '知道了' }
        )
      }
    } else if (desktopNotificationState.value.permission === 'denied') {
      await showPermissionHelp()
    }
  } catch (error) {
    console.error('申请桌面通知权限失败', error)
    ElMessage.error('无法启用桌面通知，请检查浏览器设置')
  } finally {
    permissionRequesting.value = false
  }
}

const handleTestDesktopNotification = () => {
  syncDesktopNotificationState()
  desktopTestStatus.value = '已发起测试，等待浏览器展示反馈；若未看到，请检查 Windows 通知设置。'
  const sent = showDesktopNotification({ id: `desktop-test-${createUuid()}`, title: '新时系统测试通知', content: '业务和聊天桌面提醒使用同一通知通道。' }, undefined, {
    onShow: () => { desktopTestStatus.value = '浏览器报告展示成功；请确认 Windows 中实际看到了通知。' },
    onError: () => { desktopTestStatus.value = '测试失败，请检查浏览器网站权限和 Windows 通知设置。' },
  })
  if (!sent) desktopTestStatus.value = '测试未发起，请先允许并启用桌面通知，再检查浏览器和 Windows 通知设置。'
}

const handleDisableDesktopNotifications = () => {
  desktopNotificationState.value = disableDesktopNotifications()
  ElMessage.success('已关闭本系统的桌面通知')
}

const handleMarkAllRead = async () => {
  try {
    await markAllNotificationsRead({ channel: 'system' })
    for (const id of notifications.value.map(item => item.id)) notificationAcknowledgements.acknowledge(id)
    notifications.value = notifications.value.map((item) => ({ ...item, is_read: true }))
    ++unreadRevision
    unreadCount.value = 0
    window.dispatchEvent(new CustomEvent('business-notifications-changed'))
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, '批量已读失败'))
  }
}

onMounted(() => {
  syncDesktopNotificationState()
  loadNotifications()
  scheduleUnreadCount()
  unsubscribeSnapshot = subscribe('snapshot', handleSocketSnapshot)
  unsubscribeNotification = subscribe('notification', handleSocketNotification)
  // 推送重连期间可能漏掉通知；重连成功后补查一次（15 秒内已查过则合并）。
  const mountedAt = Date.now()
  unsubscribeConnected = subscribe('connected', () => { if (Date.now() - mountedAt > 5000) void notificationPolling.trigger(false) })
  ensureConnected()
  startNotificationPolling()
  window.addEventListener('business-notifications-changed', scheduleUnreadCount)
  window.addEventListener('focus', syncDesktopNotificationState)
})

onBeforeUnmount(() => {
  disposed = true
  window.removeEventListener('business-notifications-changed', scheduleUnreadCount)
  unsubscribeSnapshot?.()
  unsubscribeNotification?.()
  unsubscribeConnected?.()
  closeSocket()
  stopNotificationPolling()
  unreadRefresh.stop()
  window.removeEventListener('focus', syncDesktopNotificationState)
})

</script>

<style scoped>
.notification-trigger {
  color: var(--color-text-secondary);
}

.notification-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.notification-panel__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  font-weight: 600;
}

.desktop-notification-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-page-bg);
}

.desktop-notification-card__content {
  flex: 1;
  min-width: 0;
}

.desktop-notification-card__title {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.desktop-notification-card__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #94a3b8;
}

.desktop-notification-card--enabled .desktop-notification-card__dot {
  background: #22c55e;
}

.desktop-notification-card--denied .desktop-notification-card__dot,
.desktop-notification-card--unavailable .desktop-notification-card__dot {
  background: #f59e0b;
}

.desktop-notification-card__description {
  margin-top: 4px;
  font-size: 11px;
  line-height: 1.45;
  color: var(--color-text-muted);
}

.notification-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.notification-item {
  width: 100%;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  padding: 12px;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.2s ease, background-color 0.2s ease;
}

.notification-item:hover {
  border-color: #cbd5e1;
  background: var(--color-page-bg);
}

.notification-item--unread {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.notification-item__title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.notification-item__content {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--color-text-secondary);
}

.notification-item__meta {
  margin-top: 8px;
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--color-text-muted);
}

</style>

<style scoped>.notification-panel__hint{margin:0;color:var(--el-text-color-secondary);font-size:12px;line-height:1.6}</style>
<style>.notification-popover{z-index:100001!important;max-width:calc(100vw - 32px)}.notification-popover .app-window-popover__body{max-height:calc(100vh - 130px);overflow-y:auto}.notification-popover .notification-panel__hint{margin:0}.notification-popover .notification-query-filters{gap:8px;margin:0}.notification-popover .notification-query-filters .el-select{width:145px}</style>
