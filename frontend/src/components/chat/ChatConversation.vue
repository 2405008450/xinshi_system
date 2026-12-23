<template>
  <section @dragenter="fileDrop.dragEnter" @dragover="fileDrop.dragOver" @dragleave="fileDrop.dragLeave" @drop.capture="fileDrop.drop" class="annotation-group" :class="{ 'annotation-group--embedded': !conversationMode, 'annotation-group--search-side': searchOpen && historyPlacement === 'side' }">
    <ChatLocalPreview v-if="localPreview.length && !timelineReady && (!accessPending || catalogVisible) && !targetMessageId" :rows="localPreview" :error="error" @retry="initializeConversation" />
    <ChatInitialLoad v-else-if="accessPending || (conversationMode && !timelineReady)" :error="error" :loading="loading || initializing" @retry="initializeConversation" />
    <template v-else>
    <div class="annotation-group__main">
    <Teleport :to="headerReady && toolbarTarget ? toolbarTarget : 'body'" :disabled="!toolbarTarget || !headerReady"><div v-show="!toolbarTarget || active" class="group-toolbar" :class="{ 'group-toolbar--header': toolbarTarget, 'group-toolbar--menu':toolbarMenu }">
      <ChatParticipantsPopover v-if="!isDirect" v-model="inviteIds" :members="group.members" :invitable-users="group.invitableUsers" :current-user-id="currentUserId" :z-index="participantsZ" :inviting="inviting" show-follow-note @invite="invite" @member-click="startDirect">
        <template #reference><el-button text size="small" class="group-participants" :icon="User" aria-label="参与人" title="参与人" @click="participantsZ = chatOverlayZIndex($event.currentTarget)"><template v-if="!toolbarTarget || toolbarMenu">参与人</template> <span class="group-member-count">{{ group.members.length }}</span></el-button></template>
        <template #management><ChatParticipantActions :project-type="projectType" :project-id="projectId" :members="group.members" @changed="loadGroup" /></template>
      </ChatParticipantsPopover>
      <span v-if="!toolbarTarget" class="group-toolbar-spacer" />
      <el-button v-if="!toolbarTarget" text size="small" :icon="Search" aria-label="聊天记录" title="聊天记录" @click="openSearch">聊天记录</el-button>
      <el-button v-if="canAddToProgress" size="small" :disabled="!selected.length" @click="toProgress">转进度 {{ selected.length || '' }}</el-button>
    </div></Teleport>
    <ChatFileDropOverlay :active="draggingFiles" />
    <div v-if="error" class="group-error" role="alert">{{ error }} <el-button link @click="retryLoad">重新加载</el-button></div>
    <div class="chat-timeline-area" :data-chat-first-screen="timelineReady ? '' : null" :class="{ 'has-mention-tools': !!$slots['mention-navigation'] || unreadMentions.length, 'has-both-mention-tools': !!$slots['mention-navigation'] && unreadMentions.length }">
      <ChatTimeline />
      <div v-if="$slots['mention-navigation'] || unreadMentions.length" class="chat-timeline-corner">
        <slot name="mention-navigation" />
        <el-button v-if="unreadMentions.length" class="group-mention-jump" size="small" type="warning" @click="nextMention">{{ unreadMentions.length }} 条消息@了你</el-button>
      </div>
    </div>
    <el-button v-if="pendingNew || viewingHistory" size="small" class="group-new" @click="returnLatest">{{ pendingNew ? `有 ${pendingNew} 条新消息` : '返回最新消息' }}</el-button>
    <ChatComposer />
    </div>
    <ChatHistorySearchPanel
      v-model:visible="searchOpen"
      :project-id="projectId"
      :project-type="projectType"
      :senders="historySenders"
      allow-files
      :placement="historyPlacement"
      @locate="onSearchLocate"
    />
    </template>
  </section>
</template>

<script setup>
import { useDepartmentMentions, useDepartmentPicker } from '@/composables/useDepartmentMentions'
import { cachedChatImage } from '@/utils/chatLocal'
import ChatLocalPreview from '@/components/chat/ChatLocalPreview.vue'
import { useChatLocal, useNetworkReplay } from '@/composables/useChatLocal'
import { chatFileCategory, chatFileMaxBytes, chatFileHint, chatFileSupported, chatClipboardFiles } from '@/utils/chatFileTypes'
import { mentionAudience } from '@/utils/mentionAudience'
import { departmentFromId, departmentMention, isIndividualMention, hasSelectedMention, mentionSelection, mentionTriggerAt } from '@/utils/chatMentionInput'
import {openFilePreview} from '@/utils/filePreview'
import {chatLoadDeadline} from '@/utils/chatLoadDeadline'
import { matchesSearch } from '@/utils/searchMatching'
import ChatParticipantActions from './ChatParticipantActions.vue'
import ChatParticipantsPopover from './ChatParticipantsPopover.vue'
import { chatOverlayZIndex } from '@/utils/chatOverlay'
import { useChatMessageInteractions } from '@/composables/useChatMessageInteractions'

import { useChatAutoScroll } from '@/composables/useChatAutoScroll'
import { provide, computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Paperclip, User, Star, StarFilled, Search } from '@element-plus/icons-vue'
import { annotationChatRequest, directChatRequest, chatRequest, createProjectChatMessage, favoriteProjectChatMessage, unfavoriteProjectChatMessage,
  acknowledgeProjectChatMessage, unacknowledgeProjectChatMessage, getProjectChatAttachmentBlob } from '@/api/projectChat'
import { useProjectChatDock } from '@/composables/useProjectChatDock'
import { useAnnotationFollowed, settleRepliedMention } from '@/composables/useAnnotationFollowed'
import ChatTimeline from './ChatTimeline.vue'
import ChatFileDropOverlay from './ChatFileDropOverlay.vue'
import {createChatFileDrop} from '@/utils/chatFileDrop'
import ChatComposer from './ChatComposer.vue'
import ChatInitialLoad from './ChatInitialLoad.vue'
import ChatHistorySearchPanel from '@/components/chat/ChatHistorySearchPanel.vue'
import { chatSocketHealthy, subscribe, watchAnnotationChat } from '@/utils/realtimeSocket'
import { createCoalescedRefresh } from '@/utils/coalescedRefresh'
import { CHAT_MEMBERS_REFRESH_MS, CHAT_WINDOW_REFRESH_MS, createChatWindowFreshness } from '@/utils/chatWindowFreshness'
import { createOptimisticMessage, isOptimisticMessage, mergeWithOptimistic } from '@/utils/chatOptimistic'
import { networkRetryUntil, loadOutboxMessages, markOutboxInFlight, removeOutboxMessage, sendWithAutoRetry, unmarkOutboxInFlight, upsertOutboxMessage } from '@/utils/chatOutbox'
import { trimMessageWindow } from '@/utils/chatMessageWindow'
import { copyChatContent } from '@/utils/chatContentClipboard'
import { formatBusinessDateTime as formatDateTime } from '@/utils/dateTime'
import {useChatDraft} from '@/composables/useChatDraft'
import {draftFiles, draftImages} from '@/utils/chatDrafts'
import { createChatImageQueue } from '@/utils/chatImageQueue'
import { uploadEditorScreenshot } from '@/utils/uploadEditorScreenshot'
import { editScreenshotText, screenshotIds, screenshotText, screenshotValue } from '@/utils/screenshotReferences'
import { mentionParts as splitMentionParts } from '@/utils/chatMentions'
import { quoteSpeakerMention,clearAutomaticQuoteMention } from '@/utils/quoteSpeakerMention'
import { projectManagerRecipients, projectMentionOrder } from '@/utils/projectMentionOrder'
import { useAnnotationMentionManagers } from '@/composables/useAnnotationMentionManagers'
import { useRecalledMessageDrafts } from '@/composables/useRecalledMessageDrafts'
import { combineRecallDraft } from '@/utils/recallDrafts'
import { createChatMessageScroller } from '@/utils/chatMessageScroll'
import { captureChatHistoryAnchor } from '@/utils/chatHistoryAnchor'
import { watchLocateInterrupt } from '@/utils/chatLocateInterrupt'

const props = defineProps({
  projectType: { type: String, default: 'annotation' },
  targetMessageId: { type: String, default: '' },
  targetMessageSeq: { type: Number, default: 0 },
  projectId: [String, Number],
  active: Boolean,
  accessPending: Boolean, catalogVisible: Boolean,
  conversationMode: Boolean,
  toolbarTarget: { type: String, default: '' },
  toolbarMenu: Boolean,
  canAddToProgress: Boolean,
  historyPlacement: { type: String, default: 'overlay' },
})
const draggingFiles = ref(false)
const fileDrop=createChatFileDrop({enabled:()=>props.active&&!sending.value&&!retryPayload.value,addFiles,setActive:value=>{draggingFiles.value=value}})
watch(() => props.active, active => { if (!active) fileDrop.reset() })
const isDirect = computed(() => props.projectType === 'direct')
// 首次直接打开浮动会话时，等待外层标题栏插入 DOM 后再传送工具栏。
const headerReady = ref(false)
onMounted(() => { headerReady.value = true })
const request = (...args) => (isDirect.value ? directChatRequest : annotationChatRequest)(...args)
const emit = defineEmits(['add-to-progress', 'unread', 'timeline-ready'])
const currentUserId = localStorage.getItem('user_id') || ''
const currentUserName = localStorage.getItem('user_name') || localStorage.getItem('username') || '我'
const outboxScope = () => ({ userId: currentUserId, projectType: props.projectType, projectId: String(props.projectId || '') })
const recallDrafts = useRecalledMessageDrafts(computed(() => [props.projectType, props.projectId]))
// 局域网 HTTP 下 randomUUID 可能不可用，getRandomValues 仍可生成标准 UUID。
const newMessageId = () => {
  const bytes = crypto.getRandomValues(new Uint8Array(16)); bytes[6] = (bytes[6] & 15) | 64; bytes[8] = (bytes[8] & 63) | 128
  const hex = [...bytes].map(b => b.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`
}
const group = reactive({ members: [], eligibleUsers: [], invitableUsers: [], following: false })
const participantsZ = ref(2110)
const messages = ref([]), list = ref(null), input = ref(null), content = ref(''), contentJson=ref(null), replyTo = ref(null)
const interactions = useChatMessageInteractions({ projectId: computed(() => props.projectId), projectType: computed(() => props.projectType), messages, active: computed(() => props.active) })
const composer = ref(null), mentionMenu = ref(null), mentionOpen = ref(false), mentionQuery = ref(''), mentionIndex = ref(0), mentionStyle = ref({})
const mentionListId = `mention-${newMessageId()}`
const mentionProject = useAnnotationMentionManagers(computed(() => props.projectId), computed(() => props.projectType === 'annotation' && props.active && mentionOpen.value))
const showExternalMentions = ref(false)
const mentionExternalAvailable = computed(() => group.invitableUsers.length > 0)
watch(mentionOpen, value => { if (!value) showExternalMentions.value = false })
const mentionCandidates = computed(() => projectMentionOrder([
  ...((!isDirect.value && matchesSearch('所有项目经理+客户经理', mentionQuery.value)) ? [{id:'__managers__',name:'所有项目经理+客户经理',managerGroup:true,outside:false}] : []),
  ...mentionAudience(group.eligibleUsers, group.invitableUsers, {
  query: mentionQuery.value, expanded: showExternalMentions.value, currentUserId,
})], props.projectType === 'annotation' ? mentionProject.value : null))
let mentionTrigger = -1
const { visible: visibleMentions, expanded: departmentsExpanded, toggleIndex: departmentIndex, toggle: toggleDepartments } = useDepartmentMentions(mentionCandidates, mentionOpen, mentionQuery, mentionIndex)
const departmentPicker = useDepartmentPicker(mentionOpen, insertMentions)
const projectManagers = computed(() => projectManagerRecipients(group.eligibleUsers, mentionProject.value, currentUserId))
const selected = ref([]), selectionMessage = ref(null), inviteIds = ref([]), mentionIds = ref([])
const files = ref([]), sending = ref(false), retryPayload = ref(null), sendError = ref(''), composing = ref(false)
const automaticQuoteMention = ref(null)
const pendingImages = reactive([])
const imageQueue = createChatImageQueue(pendingImages, {
  upload: (file, options) => uploadEditorScreenshot(file, 'chat', options),
  createUrl: file => URL.createObjectURL(file), revokeUrl: url => URL.revokeObjectURL(url),
  warn: text => ElMessage.warning(text), limit: () => 9 - screenshotIds(content.value).length,
})
const outgoingContent = () => screenshotValue(screenshotText(content.value), [
  ...screenshotIds(content.value),
  ...pendingImages.filter(row => row.status === 'ready').map(row => row.attachment.reference || row.attachment.id),
])
const contentTooLong = computed(() => outgoingContent().length > 10000)

const inviting = ref(false), followingBusy = ref(false), searchOpen = ref(false)
const loading = ref(false), loadingEarlier = ref(false), hasEarlier = ref(false), error = ref('')
const timelineReady = ref(false), initializing = ref(false)
watch(() => timelineReady.value && !props.accessPending, ready => emit('timeline-ready', ready), { flush: 'post' })
const pendingNew = ref(0), viewingHistory = ref(false), highlighted = ref('')
const imageUrls = reactive({}), imageErrors = reactive({}), imageRequests = new Set()
const historySenders = computed(() => group.eligibleUsers.map(user => ({ id: user.id, name: user.name })))
const canSend = computed(() => !sending.value && (retryPayload.value || (!files.value.some(f => f.status !== 'ready') && !pendingImages.some(f => f.status !== 'ready') && !contentTooLong.value && (!!content.value.trim() || files.value.length > 0 || pendingImages.length > 0))))
const detail = e => e?.detail || e?.message || '操作失败，请重试'
const sizeLabel = bytes => bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)}KB` : `${(bytes / 1024 / 1024).toFixed(1)}MB`
let disposed = false, generation = 0, searchController, searchTimer, syncTimer, unwatch, observer, readTimer
let groupController, startupController, startupPending
let locateVersion = 0, locateController, initialized = false, resolveReady
let syncedSequence = 0, refreshLoadedMessages = false
const ready = new Promise(resolve => { resolveReady = resolve })
function cancelLocate() {
  ++locateVersion
  highlighted.value = ''
  messageScroller.stop()
  autoScroll.setLocateLock(false)
  if (locateController) { ++generation; locateController.abort(); locateController = null }
}
watch(() => props.active, active => { if (!active) cancelLocate() })
const unreadBoundary = ref(null)
let catchUpUnread = false
let lastRead = 0, readBusy = false
const visibleMessages = new Map(), observedElements = new WeakSet(), cleanup = []
const atBottom = () => !!list.value && list.value.scrollHeight - list.value.scrollTop - list.value.clientHeight < 45
const autoScroll = useChatAutoScroll(() => list.value, () => props.active)
const messageScroller = createChatMessageScroller({ onLockChange: locked => autoScroll.setLocateLock(locked) })
function positionUnread() {
  return messageScroller.scrollTo(() => list.value, () => list.value?.querySelector('.chat-unread-divider'))
}
watch(() => props.accessPending, pending => {
  if (!pending && props.active && !props.targetMessageId && unreadBoundary.value) positionUnread()
}, { flush: 'post' })
const bottom = async () => { cancelLocate(); await autoScroll.bottom(); pendingNew.value = 0 }


const { sessions: followed, refresh: refreshSessions } = useAnnotationFollowed()
const seenMentions = ref([])
const session = computed(() => followed.value.find(s => s.key === `${props.projectType}:${props.projectId}`))
const unreadMentions = computed(() => (session.value?.mentionMessageIds || []).filter(id => !seenMentions.value.includes(id)))
const mentionsMe = message => !message.recalledAt && (message.mentions || []).some(m => m.mentionedUserId === currentUserId)
function mentionParts(message) {
  return splitMentionParts(message, currentUserId)
}
async function nextMention() {
  const id = unreadMentions.value[0]
  if (!id) return
  await locate(id)
  const message = messages.value.find(m => m.id === id)
  if (!message || !props.active || !document.hasFocus()) return
  try {
    await request(props.projectId, 'read', { method: 'put', data: { messageId: id } })
    seenMentions.value.push(id); lastRead = Math.max(lastRead, message.sequenceNo)
    void refreshSessions({ projectType: props.projectType, projectId: props.projectId })
  } catch (e) { ElMessage.error(detail(e)) }
}
async function startDirect(member) {
  try {
    const data = await chatRequest('direct/conversations', { method: 'post', data: { userId: member.id } })
    useProjectChatDock().openChat({ projectId: data.id, projectType: 'direct', title: data.title, subtitle: data.subtitle })
    await refreshSessions()
  } catch (e) { ElMessage.error(detail(e)) }
}
watch(() => [props.targetMessageId, props.targetMessageSeq], ([id]) => { if (id && initialized) locate(id) })

const messageFreshness = createChatWindowFreshness(CHAT_WINDOW_REFRESH_MS)
const memberFreshness = createChatWindowFreshness(CHAT_MEMBERS_REFRESH_MS)
let groupVersion = 0
async function loadGroup() {
  const version = ++groupVersion
  const markFresh = memberFreshness.begin()
  groupController?.abort()
  const controller = new AbortController()
  groupController = controller
  try {
    const data = await chatLoadDeadline(() => request(props.projectId, 'group', { signal: controller.signal }), controller)
    if (disposed || version !== groupVersion) return
    Object.assign(group, data)
    lastRead = Math.max(lastRead, data.lastReadSequence || 0)
    markFresh()
  } catch (e) { if (!disposed && version === groupVersion) error.value = detail(e) }
}
const canRefresh = () => !disposed && props.active && document.visibilityState === 'visible'
const groupRefresh = createCoalescedRefresh(() => {
  if (memberFreshness.isStale()) return loadGroup()
}, { visible: canRefresh, minIntervalMs: 8000 })
const messageRefresh = createCoalescedRefresh(sync, { visible: canRefresh })
function scheduleFullSync() {
  refreshLoadedMessages = true
  return messageRefresh.schedule()
}
function compareChatMessages(a, b) {
  const seqA = a.sequenceNo ?? a.sequence_no ?? 0
  const seqB = b.sequenceNo ?? b.sequence_no ?? 0
  if (seqA !== seqB) return seqA - seqB

  const timeA = new Date(a.createdAt || a.created_at || 0).getTime()
  const timeB = new Date(b.createdAt || b.created_at || 0).getTime()
  if (timeA !== timeB) return timeA - timeB

  return String(a.id).localeCompare(String(b.id))
}
function merge(rows, options = {}) {
  const scope = outboxScope()
  for (const row of rows) {
    const cid = row?.clientMessageId || row?.client_message_id
    if (cid && !isOptimisticMessage(row)) removeOutboxMessage(scope, cid)
  }
  messages.value = mergeWithOptimistic(messages.value, rows, {
    replaceTempId: options.replaceTempId || '',
    compareReal: compareChatMessages,
  })
  const merged = new Map(messages.value.map(m => [m.id, m]))

  selected.value = selected.value.filter(id => merged.has(id) && !merged.get(id).recalledAt)
  if (replyTo.value && merged.get(replyTo.value.id)?.recalledAt) replyTo.value = null
  if (editingMessageId.value && merged.get(editingMessageId.value)?.recalledAt) { editingMessageId.value = ''; editingError.value = '' }
  const validImages = new Set(messages.value.flatMap(m => m.attachments || []).map(f => f.id))
  Object.keys(imageUrls).forEach(id => {
    if (!validImages.has(id)) {
      URL.revokeObjectURL(imageUrls[id]); delete imageUrls[id]
    }
  })

  rows.filter(m => !m.recalledAt).forEach(m => {
    if (m.attachments && Array.isArray(m.attachments)) {
      m.attachments.filter(f => f.contentType && f.contentType.startsWith('image/')).forEach(loadImage)
    }
  })
}
async function search({ scrollToBottom = true, openUnread = !initialized && scrollToBottom } = {}) {
  if (initialized) cancelLocate()
  clearTimeout(searchTimer)
  searchController?.abort()
  const controller = new AbortController()
  searchController = controller
  const version = ++generation
  const markFresh = messageFreshness.begin()
  loading.value = true; error.value = ''; viewingHistory.value = false
  try {
    const data = await chatLoadDeadline(()=>request(props.projectId, 'timeline', { params: openUnread ? { open_unread: true } : {}, signal: controller.signal }),controller)
    if (version !== generation || disposed) return
    unreadBoundary.value = data.firstUnreadId || null
    catchUpUnread = !!data.hasNewer
    if (unreadBoundary.value) autoScroll.pause()
    const pendingOutbox = loadOutboxMessages(outboxScope())
    messages.value = []; visibleMessages.clear(); merge([...pendingOutbox, ...data.items]); hasEarlier.value = data.hasMore
    syncedSequence = data.items.at(-1)?.sequenceNo || 0
    timelineReady.value = true
    markFresh()
    if (scrollToBottom && unreadBoundary.value) {
      await nextTick()
      if (version !== generation || disposed) return
      positionUnread()
      if (initialized && catchUpUnread) void messageRefresh.schedule()
    } else if (scrollToBottom) await bottom()
  } catch (e) { if (version === generation && (!controller.signal.aborted || e.code==='CHAT_LOAD_TIMEOUT')) error.value = detail(e) }
  finally { if (version === generation) loading.value = false }
}
async function loadEarlier() {
  const firstReal = messages.value.find(m => !isOptimisticMessage(m))
  if (loadingEarlier.value || !firstReal) return
  autoScroll.pause()
  const version = generation
  loadingEarlier.value = true
  try {
    const data = await request(props.projectId, 'timeline', { params: { before: firstReal.sequenceNo } })
    if (version !== generation || disposed) return
    const restore = captureChatHistoryAnchor(list.value)
    merge(data.items); hasEarlier.value = data.hasMore
    await nextTick()
    if (version === generation && !disposed && props.active) restore()
  } catch (e) { error.value = detail(e) } finally { loadingEarlier.value = false }
}
async function sync() {
  if (!canRefresh() || !initialized || !props.projectId || loading.value) return
  const version = generation
  const markFresh = messageFreshness.begin()
  const refreshLoaded = refreshLoadedMessages || viewingHistory.value
  refreshLoadedMessages = false
  try {
    // 重连、定时兜底和消息操作会补查已加载历史。跨端新消息只读取增量。
    const ids = refreshLoaded ? messages.value.filter(m => !isOptimisticMessage(m)).map(m => m.id) : []
    for (let i = 0; i < ids.length; i += 200) {
      const data = await request(props.projectId, 'refresh', { method: 'post', data: { messageIds: ids.slice(i, i + 200) } })
      if (version !== generation || disposed) return
      const requested = new Set(ids.slice(i, i + 200))
      const returned = new Set(data.items.map(row => row.id))
      messages.value = messages.value.filter(row => !requested.has(row.id) || returned.has(row.id))
      merge(data.items)
    }
    if (!viewingHistory.value) {
      let more = true
      while (more) {
        // WebSocket 可能先收到后写入的消息，补拉的起点必须以 HTTP 确认的游标为准。
        const data = await request(props.projectId, 'timeline', { params: { after: syncedSequence, limit: 100 } })
        if (version !== generation || disposed) return
        const incoming = data.items.filter(m => !messages.value.some(existing => existing.id === m.id))
        if (!props.active) incoming.filter(m => !m.recalledAt && m.senderUserId !== currentUserId).forEach(() => emit('unread'))
        const next = Number(data.items.at(-1)?.sequenceNo || 0)
        merge(data.items)
        more = data.hasMore && next > syncedSequence
        if (next > syncedSequence) syncedSequence = next
        if (incoming.length) {
          const followed = await autoScroll.follow()
          if (version !== generation || disposed) return
          if (!followed) pendingNew.value += incoming.length
        }
      }
    }
    error.value = ''
    markFresh()
    void resumeQueue()
  } catch (e) {
    refreshLoadedMessages ||= refreshLoaded
    if (!disposed && version === generation) error.value = detail(e)
  }
}
async function returnLatest() { await search() }
async function locate(id) {
  cancelLocate()
  const requestVersion = locateVersion
  if (!initialized) await ready
  if (disposed || requestVersion !== locateVersion) return false
  autoScroll.setLocateLock(true)
  const version = ++generation
  searchController?.abort()
  loading.value = false
  if (!messages.value.some(m => m.id === id)) {
    const controller = new AbortController(); searchController = controller; locateController = controller
    const stopWatching = watchLocateInterrupt(list.value, cancelLocate, controller.signal)
    try {
      const data = await request(props.projectId, 'timeline', { params: { around: id }, signal: controller.signal })
      if (version !== generation || disposed || requestVersion !== locateVersion) return false
      if (!data.items?.some(m => m.id === id && !m.recalledAt)) { autoScroll.setLocateLock(false); return false }
      messages.value = []; visibleMessages.clear(); merge(data.items); hasEarlier.value = true; viewingHistory.value = true
    } catch (e) {
      if (requestVersion === locateVersion) {
        autoScroll.setLocateLock(false)
        if (!controller.signal.aborted) ElMessage.error(detail(e))
      }
      return false
    } finally {
      stopWatching()
      if (locateController === controller) locateController = null
    }
  }
  await nextTick()
  if (disposed || requestVersion !== locateVersion || version !== generation) return false
  const findTarget = () => list.value?.querySelector(`[data-message-id="${id}"]`)
  const target = findTarget()
  if (!target || messages.value.find(m => m.id === id)?.recalledAt) { autoScroll.setLocateLock(false); return false }
  messageScroller.scrollTo(() => list.value, findTarget)
  highlighted.value = id
  setTimeout(() => { if (requestVersion === locateVersion) highlighted.value = '' }, 1800)
  return true
}
function observeMessage(el, message) {
  if (isOptimisticMessage(message)) return
  interactions.observe(el, message)
  if (el && observer && !observedElements.has(el)) { observedElements.add(el); observer.observe(el) }
}
watch(list, root => {
  observer?.disconnect()
  observer = undefined
  visibleMessages.clear()
  if (!root) return
  observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      const id = entry.target.dataset.messageId
      if (entry.isIntersecting && entry.intersectionRatio >= 0.5) visibleMessages.set(id, Number(entry.target.dataset.sequence))
      else visibleMessages.delete(id)
    })
    scheduleRead()
  }, { root, threshold: [0, 0.5, 1] })
  for (const el of root.querySelectorAll('[data-message-id][data-sequence]')) {
    observedElements.add(el)
    observer.observe(el)
  }
}, { flush: 'post' })
function scheduleRead() { clearTimeout(readTimer); readTimer = setTimeout(markRead, 350) }
async function markRead() {
  if (loading.value || initializing.value || props.accessPending || document.querySelector('.chat-topic-results-dialog')) return
  if (!props.active || document.visibilityState !== 'visible' || !document.hasFocus() || readBusy || (!isDirect.value && unreadMentions.value.length > 0)) return
  const visible = [...visibleMessages.entries()].filter(([id]) => messages.value.some(m => m.id === id)).sort((a, b) => b[1] - a[1])[0]
  if (!visible || visible[1] <= lastRead) return
  readBusy = true
  try { await request(props.projectId, 'read', { method: 'put', data: { messageId: visible[0] } }); lastRead = Math.max(lastRead, visible[1]) }
  catch { /* 下次进入前台或轮询时重试，不提前清除未读。 */ }
  finally { readBusy = false }
}
function onScroll() { if (atBottom()) pendingNew.value = 0; scheduleRead() }
async function toggleFollow() {
  followingBusy.value = true
  try { await request(props.projectId, 'following', { method: 'put', data: { following: !group.following } }); await loadGroup() }
  catch (e) { ElMessage.error(detail(e)) } finally { followingBusy.value = false }
}
async function invite() {
  inviting.value = true
  try { const data = await request(props.projectId, 'invitations', { method: 'post', data: { userIds: inviteIds.value } }); inviteIds.value = []; await loadGroup(); ElMessage.success(`已邀请 ${data.invitedCount} 人；已关注或主动取消关注的用户保持原状态`) }
  catch (e) { ElMessage.error(detail(e)) } finally { inviting.value = false }
}
async function copy(message, excerpt = '') { const copied = await copyChatContent(message,excerpt,'project'); copied ? ElMessage.success('已复制') : ElMessage.error('复制失败，请使用 Ctrl+C') }
async function favorite(message) {
  try { const result = await (message.isFavorited ? unfavoriteProjectChatMessage : favoriteProjectChatMessage)(message.id); Object.assign(message, result);return result } catch (e) { ElMessage.error(detail(e)) }
}
async function acknowledge(message) {
  try { const result = await (message.isAcknowledged ? unacknowledgeProjectChatMessage : acknowledgeProjectChatMessage)(message.id); Object.assign(message, result); if (message.isAcknowledged) { seenMentions.value = [...new Set([...seenMentions.value, message.id])] }; void refreshSessions({ projectType: props.projectType, projectId: props.projectId }) } catch (e) { ElMessage.error(detail(e)) }
}
async function recall(message) {
  try {
    await recallDrafts.remember(message, fileBlob)
    const data = await request(props.projectId, `messages/${message.id}/recall`, { method: 'post' }); merge([data]); await sync()
  } catch (e) { if (e !== 'cancel' && e !== 'close') ElMessage.error(detail(e)) }
}
const editingMessageId = ref(''), editingSaving = ref(false), editingError = ref('')
async function startEdit(message) {
  if (!message || message.recalledAt || !message.canEdit) return
  // 编辑器只在挂载时读取一次内容，打开前先向服务端取最新版本，避免使用本地旧快照。
  try {
    const data = await request(props.projectId, 'refresh', { method: 'post', data: { messageIds: [message.id] } })
    if (disposed) return
    const fresh = (data.items || []).find(row => String(row.id) === String(message.id))
    if (fresh) merge([fresh])
  } catch (e) { /* 取最新失败时退回本地数据 */ }
  const latest = messages.value.find(row => String(row.id) === String(message.id))
  if (!latest || latest.recalledAt || !latest.canEdit) return
  editingMessageId.value = latest.id
  editingError.value = ''
}
function cancelEdit() {
  if (editingSaving.value) return
  editingMessageId.value = ''
  editingError.value = ''
}
async function saveEdit(message, payload) {
  if (editingSaving.value || !message) return
  editingSaving.value = true
  editingError.value = ''
  try {
    const data = await request(props.projectId, `messages/${message.id}`, { method: 'patch', data: payload })
    if (disposed) return
    merge([data])
    editingMessageId.value = ''
    await sync()
  } catch (e) {
    if (!disposed) editingError.value = detail(e)
  } finally {
    editingSaving.value = false
  }
}
async function reeditMessage(message) {
  if (sending.value || retryPayload.value) return ElMessage.warning('请先处理当前正在发送或发送失败的消息')
  const recovered = await recallDrafts.restore(message)
  if (!recovered || sending.value || retryPayload.value) return
  try {
    const result = combineRecallDraft({ content: content.value, contentJson:contentJson.value, mentionIds: mentionIds.value, replyTo: replyTo.value }, recovered)
    content.value = result.content;contentJson.value=result.contentJson||null; mentionIds.value = result.mentionIds; replyTo.value = result.replyTo
    if (recovered.files.length) addFiles(recovered.files)
    if (recovered.files.length < recovered.attachmentCount) ElMessage.warning('原文已恢复，部分附件暂存不可用，请重新添加')
    closeMention(); sendError.value = ''; draft.persistNow(); recallDrafts.forget(message)
    await nextTick(); input.value?.focus()
  } catch (e) { ElMessage.warning(e.message) }
}
function toProgress(customRows) {
  const rows = Array.isArray(customRows) ? customRows : messages.value.filter(m => selected.value.includes(m.id) && !m.recalledAt && m.content)
  if (rows.reduce((sum, m) => sum + m.content.length + m.senderName.length + 6, 0) > 10000) return ElMessage.warning('所选消息超过具体进度10000字限制')
  emit('add-to-progress', rows.map(row=>({...row,chatSources:[{projectType:props.projectType,projectId:props.projectId,messageId:String(row.id)}]})))
}
async function fileBlob(file, signal) {
  try { return await request(props.projectId, `files/${file.id}`, { responseType: 'blob', signal, timeout: 300000 }) }
  catch (e) { if (file.contentType.startsWith('image/')) return getProjectChatAttachmentBlob(file.id); throw e }
}
async function loadImage(file) {
  if (imageUrls[file.id] || imageRequests.has(file.id)) return
  imageRequests.add(file.id); delete imageErrors[file.id]
  try { const blob = await cachedChatImage([props.projectType, props.projectId, file.id].join(":"), () => fileBlob(file)); if (!disposed && messages.value.some(m => !m.recalledAt && m.attachments?.some(f => f.id === file.id))) imageUrls[file.id] = URL.createObjectURL(blob) }
  catch { imageErrors[file.id] = true } finally { imageRequests.delete(file.id) }
}
async function download(file,downloadOnly=false) {
  try { const blob = await fileBlob(file);if(!downloadOnly){openFilePreview(blob,file.originalName);return}const url = URL.createObjectURL(blob), a = document.createElement('a'); a.href = url; a.download = file.originalName; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000) }
  catch (e) { ElMessage.error(detail(e)) }
}
function chooseFile(file, uploadFiles) { addFiles([file.raw]); uploadFiles.splice(0) }
function addFiles(chosen) {
  if (sending.value || retryPayload.value) return
  for (const file of chosen) {
    if (chatFileCategory(file.name) === 'image') { imageQueue.add([file]); continue }
    if (files.value.length >= 9) { ElMessage.warning('每条消息最多9个附件'); break }
    if (!chatFileSupported(file.name)) { ElMessage.warning(`不支持此文件格式：${file.name}；${chatFileHint}`); continue }
    if (!file.size || file.size > chatFileMaxBytes(file.name)) { ElMessage.warning(`文件不能为空；${chatFileHint}：${file.name}`); continue }
    const row = reactive({ key: newMessageId(), file, status: 'uploading', progress: 0, data: null, error: '' }); files.value.push(row); uploadFile(row)
  }
}
async function uploadFile(row) {
  row.controller?.abort()
  const controller = new AbortController(); row.controller = controller
  row.status = 'uploading'; row.progress = 0; row.error = ''
  const data = new FormData(); data.append('file', row.file)
  try {
    const result = await request(props.projectId, 'files', {
      method: 'post', data, signal: controller.signal,
      onUploadProgress: event => {
        if (!controller.signal.aborted) row.progress = Math.min(100, Math.round(event.loaded / (event.total || row.file.size) * 100))
      },
    })
    if (!controller.signal.aborted && !disposed) { row.data = result; row.status = 'ready' }
  }
  catch (e) { if (!controller.signal.aborted) { row.status = 'failed'; row.error = detail(e) } }
}
function removeFile(file) { file.controller?.abort(); files.value = files.value.filter(f => f.key !== file.key) }
function paste(event) {
  const pastedFiles = chatClipboardFiles(event.clipboardData)
  if (!pastedFiles.length) return
  // 在输入组件之前接管文件，避免截图捕获逻辑吞掉文件或重复上传。
  event.stopPropagation()
  if (!event.clipboardData.getData('text/plain')) event.preventDefault()
  addFiles(pastedFiles)
}
function onKeydown(event) {
  if (event.isComposing || composing.value || event.keyCode === 229) return
  if (mentionOpen.value) {
    if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); closeMention(); return }
    if (['ArrowDown', 'ArrowUp'].includes(event.key)) {
      event.preventDefault()
      const count = visibleMentions.value.length
      if (count) mentionIndex.value = (mentionIndex.value + (event.key === 'ArrowDown' ? 1 : -1) + count) % count
      nextTick(() => mentionMenu.value?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' }))
      return
    }
    if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); departmentPicker.confirm(visibleMentions.value[mentionIndex.value]); return }
    if (event.key === 'Tab') closeMention()
  }
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && !composing.value && event.keyCode !== 229) { event.preventDefault(); send() }
}
function closeMention() { mentionOpen.value = false; mentionTrigger = -1 }
function finishComposition() { composing.value = false; nextTick(onInput) }
async function onInput() {
  if (composing.value) return
  await nextTick()
  const textarea = input.value?.textarea, cursor = textarea?.selectionStart || 0
  const match = mentionTriggerAt(textarea?.value || '', cursor)
  if (!match || textarea.selectionStart !== textarea.selectionEnd) { closeMention(); return }
  mentionTrigger = match.start
  mentionQuery.value = match.query; mentionIndex.value = 0; mentionOpen.value = true
  positionMention()
}
function positionMention() {
  const textarea = input.value?.textarea
  if (!mentionOpen.value || !textarea || !composer.value) return
  // 镜像文本的字体、换行和滚动位置，将候选面板锚定到当前 @ 所在行。
  const mirror = document.createElement('div'), style = getComputedStyle(textarea)
  for (const key of ['fontFamily', 'fontSize', 'fontWeight', 'lineHeight', 'letterSpacing', 'padding', 'border', 'boxSizing', 'wordBreak', 'tabSize']) mirror.style[key] = style[key]
  Object.assign(mirror.style, { position: 'fixed', visibility: 'hidden', whiteSpace: 'pre-wrap', overflowWrap: 'break-word', width: `${textarea.clientWidth}px`, left: '0', top: '0' })
  mirror.textContent = content.value.slice(0, mentionTrigger)
  const anchor = document.createElement('span'); anchor.textContent = content.value.slice(mentionTrigger) || '@'; mirror.append(anchor); document.body.append(mirror)
  const field = textarea.getBoundingClientRect(), root = composer.value.getBoundingClientRect()
  const x = field.left + anchor.offsetLeft - textarea.scrollLeft, y = Math.max(field.top, field.top + anchor.offsetTop - textarea.scrollTop)
  mirror.remove()
  const width = Math.min(280, root.width - 16)
  mentionStyle.value = { width: `${width}px`, left: `${Math.max(8, Math.min(x - root.left, root.width - width - 8))}px`, bottom: `${root.bottom - y + 6}px`, maxHeight: `${Math.max(60, Math.min(250, y - 12))}px` }
}
function selectMention(user) {
  if (!user || String(user.id) === String(currentUserId)) return
  return departmentPicker.select(user)
}
function selectProjectManagers() {
  const pending = projectManagers.value.filter(user =>
    !mentionIds.value.includes(user.id) || !hasSelectedMention(content.value, user.name))
  if (!pending.length) return ElMessage.info('已提及本会话的全部项目经理')
  return insertMentions([...departmentPicker.pending.values(), ...pending])
}
async function insertMentions(users) {
  if (mentionTrigger < 0) return
  const ids = [...new Set([...mentionIds.value, ...users.map(user => user.id)])]
  if (ids.filter(isIndividualMention).length > 20) { ElMessage.warning('每条消息最多提及20人'); return }
  if (ids.filter(id=>departmentFromId(id)).length > 100) return ElMessage.warning('每条消息最多提及100个部门')
  const cursor = input.value.textarea.selectionStart
  const text = users.map(user => '@' + user.name + ' ').join('')
  const end = mentionTrigger + text.length
  content.value = screenshotValue(editScreenshotText(screenshotText(content.value), mentionTrigger, cursor, text, true), screenshotIds(content.value))
  mentionIds.value = ids
  closeMention(); await nextTick(); input.value.focus(); input.value.textarea.setSelectionRange(end, end)
}
function selectedMentionPeople(){const people=[{id:'__all__',name:'所有人',all:true},{id:'__managers__',name:'所有项目经理+客户经理',managerGroup:true},...group.eligibleUsers,...group.invitableUsers,...group.members];return mentionIds.value.map(id=>departmentFromId(id) ? departmentMention(departmentFromId(id)) : people.find(person=>person.id===id)||{id})}
function applyQuoteMention(result){content.value=result.content;mentionIds.value=result.selectedUsers.map(person=>person.id);automaticQuoteMention.value=result.automatic;if(result.warning)ElMessage.warning(result.warning)}
async function quoteMessage(message){
  if(sending.value||retryPayload.value)return
  const result=quoteSpeakerMention({content:content.value,selectedUsers:selectedMentionPeople(),automatic:automaticQuoteMention.value,message,currentUserId,users:[...group.eligibleUsers,...group.members]})
  replyTo.value=message;applyQuoteMention(result);closeMention();await nextTick();input.value?.focus()
}
function cancelQuote(){if(sending.value||retryPayload.value)return;applyQuoteMention(clearAutomaticQuoteMention(content.value,selectedMentionPeople(),automaticQuoteMention.value));replyTo.value=null}
watch(replyTo,value=>{if(!value&&automaticQuoteMention.value){applyQuoteMention(clearAutomaticQuoteMention(content.value,selectedMentionPeople(),automaticQuoteMention.value))}})
function updateOptimisticMessage(tempId, patch) {
  const index = messages.value.findIndex(item => item.id === tempId)
  if (index < 0) return
  const next = [...messages.value]
  next[index] = { ...next[index], ...patch }
  messages.value = next
}
async function deliverOptimisticMessage(tempMessage) {
  const version = generation
  const payload = tempMessage.optimisticPayload
  if (!payload) return
  const scope = outboxScope()
  const sessionTitle = session.value?.title || ''
  const sendingCopy = { ...tempMessage, optimisticStatus: 'sending', optimisticError: '' }
  updateOptimisticMessage(tempMessage.id, { optimisticStatus: 'sending', optimisticError: '' })
  upsertOutboxMessage(scope, sendingCopy)
  markOutboxInFlight(tempMessage.clientMessageId)
  try {
    const message = await sendWithAutoRetry(() => createProjectChatMessage(scope.projectId, payload, scope.projectType))
    if (payload.replyToMessageId) settleRepliedMention(scope.projectType, scope.projectId, payload.replyToMessageId, !!tempMessage.reply?.metadata?.mentionAll)
    removeOutboxMessage(scope, tempMessage.id)
    if (disposed) {
      void refreshSessions({ projectType: scope.projectType, projectId: scope.projectId })
      return
    }
    if (payload.replyToMessageId) {
      seenMentions.value = [...new Set([...seenMentions.value, payload.replyToMessageId])]
    }
    void refreshSessions({ projectType: scope.projectType, projectId: scope.projectId })
    if (viewingHistory.value && version === generation && autoScroll.canFollow()) {
      await search()
    } else if (!viewingHistory.value || messages.value.some(row => row.id === tempMessage.id)) {
      merge(message ? [message] : [], { replaceTempId: tempMessage.id })
      await autoScroll.follow()
    }
    if (!isDirect.value && payload.mentionedUserIds?.length) {
      memberFreshness.invalidate()
      void groupRefresh.schedule()
    }
  } catch (e) {
    const until = Math.min(tempMessage.networkRetryUntil || Infinity, networkRetryUntil(e))
    const errText = until ? '网络异常，30 分钟内恢复连接后将自动重试' : detail(e) || '请稍后重试'
    upsertOutboxMessage(scope, { ...tempMessage, networkRetryUntil: until, optimisticStatus: 'failed', optimisticError: errText })
    if (!disposed) {
      updateOptimisticMessage(tempMessage.id, { optimisticStatus: 'failed', optimisticError: errText })
    }
    ElMessage.error(sessionTitle ? `「${sessionTitle}」有消息发送失败：${errText}` : `消息发送失败：${errText}`)
  } finally {
    unmarkOutboxInFlight(tempMessage.clientMessageId)
  }
}
function retryOptimisticMessage(message) {
  if (!message || message.optimisticStatus !== 'failed') return
  void deliverOptimisticMessage(message)
}
function removeOptimisticMessage(message) {
  if (!message || !isOptimisticMessage(message)) return
  removeOutboxMessage(outboxScope(), message.id)
  messages.value = messages.value.filter(item => item.id !== message.id)
}
async function send() {
  if (!canSend.value) return
  sendError.value = ''
  closeMention()
  const payload = retryPayload.value || {
    content: outgoingContent(),
    contentJson: contentJson.value,
    ...mentionSelection(selectedMentionPeople().filter(person => hasSelectedMention(content.value, person.name))),
    attachmentIds: files.value.map(f => f.data.id),
    replyToMessageId: replyTo.value?.id || null,
    clientMessageId: newMessageId(),
  }
  const optimisticAttachments = files.value.map(f => f.data).filter(Boolean)
  const tempMessage = createOptimisticMessage({
    clientMessageId: payload.clientMessageId,
    senderUserId: currentUserId,
    senderName: currentUserName,
    content: payload.content,
    reply: replyTo.value,
    attachments: optimisticAttachments,
    payload,
  })
  retryPayload.value = null
  content.value = ''
  contentJson.value = null
  files.value = []
  imageQueue.clear()
  replyTo.value = null
  mentionIds.value = []
  merge([tempMessage])
  await bottom()
  nextTick(() => input.value?.focus())
  void deliverOptimisticMessage(tempMessage)
}
async function cancelRetry() {
  if (!retryPayload.value || sending.value) return
  sending.value = true
  try {
    const result = await request(props.projectId, `sent/${retryPayload.value.clientMessageId}`)
    if (result.message) {
      merge([result.message]); content.value = ''; contentJson.value = null; files.value = []; imageQueue.clear(); replyTo.value = null; mentionIds.value = []
      ElMessage.success('已确认上一条消息发送成功')
    }
    retryPayload.value = null; sendError.value = ''
  } catch (e) { sendError.value = `暂时无法确认发送结果，请重试：${detail(e)}` }
  finally { sending.value = false }
}
function foreground(force = false) {
  if (document.visibilityState !== 'visible' || !props.active) return
  scheduleRead()
  if (force === true || messageFreshness.isStale()) void scheduleFullSync()
  if (memberFreshness.isStale()) void groupRefresh.schedule()
}
function topicChanged(event) { const row = messages.value.find(value => value.id === event.detail.id); if (row) Object.assign(row, event.detail) }
function pruneMessageWindow() {
  if (viewingHistory.value || editingMessageId.value || selected.value.length) return
  const result = trimMessageWindow(messages.value)
  if (!result.trimmed) return
  messages.value = result.messages
  hasEarlier.value = true
  const validImages = new Set(messages.value.flatMap(m => m.attachments || []).map(f => f.id))
  Object.keys(imageUrls).forEach(id => {
    if (!validImages.has(id)) {
      URL.revokeObjectURL(imageUrls[id]); delete imageUrls[id]
    }
  })
}
watch(() => props.active, active => {
  if (active && initialized) {
    if (!props.targetMessageId && !editingMessageId.value && !selected.value.length && (session.value?.unread || pendingNew.value)) {
      void search({ openUnread: true })
    } else foreground()
  }
  else if (!active) { closeMention(); pruneMessageWindow() }
})
function retryLoad() { return initialized ? search() : initializeConversation() }
function initializeConversation() {
  if (initialized) return search()
  if (disposed) return
  if (startupPending) return startupPending
  startupPending = startConversation().finally(() => { startupPending = null })
  return startupPending
}
async function startConversation() {
  initializing.value = true
  error.value = ''
  try {
    if (!isDirect.value) {
      const controller = new AbortController()
      startupController = controller
      await chatLoadDeadline(() => annotationChatRequest(props.projectId, 'start', { method: 'post', signal: controller.signal }), controller)
    }
    if (disposed) return
    await Promise.all([loadGroup(), search({ scrollToBottom: !props.targetMessageId })])
    if (disposed) return
    initialized = true; resolveReady()
    if (catchUpUnread && !props.targetMessageId) void messageRefresh.schedule()
    scheduleRead()
    if (props.targetMessageId) {
      const locating = locate(props.targetMessageId)
      const version = locateVersion
      if (!await locating && version === locateVersion && !disposed && props.active) await bottom()
    }
    // 实时事件即时同步，低频轮询覆盖连接恢复前的断线间隔。
    let pollCount = 0
    if (!disposed) syncTimer = setInterval(() => {
      if (!props.active || document.visibilityState !== 'visible') return
      if (navigator.onLine === false) return
      scheduleRead()
      if (++pollCount % 2 === 0 || !chatSocketHealthy()) {
        void scheduleFullSync()
        void groupRefresh.schedule()
      }
    }, 30000 + Math.floor(Math.random() * 5000))
  } catch (e) {
    if (!disposed) error.value = detail(e)
  } finally {
    initializing.value = false
  }
}
onMounted(async () => {
  window.addEventListener('chat-topic-message-changed', topicChanged)
  if (!isDirect.value) unwatch = watchAnnotationChat(props.projectId)

  // 监听通用的状态变更
  cleanup.push(subscribe(isDirect.value ? 'direct_chat_changed' : 'annotation_chat_changed', event => {
    if (!initialized || event.projectId !== String(props.projectId)) return
    if (event.kind === 'members') {
      memberFreshness.invalidate()
      void groupRefresh.schedule()
    }
    if (event.kind === 'message' && event.relayed) void messageRefresh.schedule()
    else if (event.kind !== 'message' && event.kind !== 'state') {
      messageFreshness.invalidate()
      void scheduleFullSync()
    }
  }))

  // 完整消息广播先更新当前会话，状态事件和轮询继续补偿断线。
  cleanup.push(subscribe('chat_message', event => {
    if (!initialized || !event.message?.id || event.projectType !== props.projectType || event.projectId !== String(props.projectId)) return
    const isNew = !messages.value.some(row => row.id === event.message.id)
    if (isNew && viewingHistory.value) { pendingNew.value += 1; return }
    merge([event.message])
    if (!isDirect.value && event.message.mentions?.some(mention => !group.members.some(member => member.id === mention.mentionedUserId))) {
      memberFreshness.invalidate()
      void groupRefresh.schedule()
    }
    if (isNew) {
      const version = generation
      void autoScroll.follow().then(followed => {
        if (!disposed && version === generation && !followed) pendingNew.value += 1
      })
    }
    if (props.active && document.hasFocus()) scheduleRead()
  }))
  const recoverRealtime = () => {
    messageFreshness.invalidate(); memberFreshness.invalidate()
    if (!timelineReady.value && props.active) void retryLoad()
    else if (initialized) foreground(true)
  }
  cleanup.push(subscribe('connected', recoverRealtime), subscribe('chat_realtime_recovered', recoverRealtime))
  cleanup.push(subscribe('chat_remote_message_changed', event => {
    if (event.projectType !== props.projectType || event.projectId !== String(props.projectId)) return
    if (event.kind === 'message') void messageRefresh.schedule()
    else void scheduleFullSync()
  }))
  cleanup.push(subscribe('chat_message_acknowledgement', event => {
    if (event.projectType === props.projectType && event.projectId === String(props.projectId)) {
      messageFreshness.invalidate()
      void scheduleFullSync()
    }
  }))
  document.addEventListener('visibilitychange', foreground); window.addEventListener('focus', foreground)
  window.addEventListener('resize', closeMention)
  await initializeConversation()
})
const draft = useChatDraft(
  computed(() => [props.projectType, props.projectId]),
  () => ({ content: content.value, contentJson: contentJson.value, mentionIds: mentionIds.value, replyTo: replyTo.value, automaticQuoteMention: automaticQuoteMention.value,
    files: draftFiles(files.value), images: draftImages(pendingImages), retryPayload: retryPayload.value }),
  data => {
    imageQueue.clear()
    files.value.forEach(row => row.controller?.abort())
    content.value = data.content
    contentJson.value = data.contentJson || null
    mentionIds.value = data.mentionIds || []
    replyTo.value = data.replyTo || null
    automaticQuoteMention.value = data.automaticQuoteMention || null
    files.value = data.files || []
    pendingImages.push(...(data.images || []))
    retryPayload.value = data.retryPayload || null
  },
)
onBeforeUnmount(() => {
  window.removeEventListener('chat-topic-message-changed', topicChanged)
  files.value.forEach(row => row.controller?.abort())
  imageQueue.clear()
  disposed = true; ++generation; startupController?.abort(); groupController?.abort(); searchController?.abort(); clearTimeout(searchTimer); clearTimeout(readTimer); clearInterval(syncTimer)
  messageRefresh.stop(); groupRefresh.stop()
  cancelLocate(); resolveReady()
  unwatch?.(); cleanup.forEach(fn => fn()); observer?.disconnect()
  document.removeEventListener('visibilitychange', foreground); window.removeEventListener('focus', foreground)
  window.removeEventListener('resize', closeMention)
  Object.values(imageUrls).forEach(URL.revokeObjectURL)
})
function openSearch() { searchOpen.value = !searchOpen.value }
function onSearchLocate(messageId) { return locate(messageId) }
provide('chatController', { selectedMentionPeople, recallDrafts, reeditMessage, editingMessageId, editingSaving, editingError, startEdit, cancelEdit, saveEdit, contentTooLong, pendingImages, imageQueue, draft, props, interactions, messages, unreadBoundary, list, hasEarlier, loadingEarlier, loadEarlier, loading, currentUserId, selected, selectionMessage, highlighted, observeMessage, onScroll, formatDateTime, locate, imageUrls, imageErrors, sizeLabel, loadImage, fileBlob, download, copy, replyTo, quoteMessage, cancelQuote, favorite, acknowledge, recall, toProgress, mentionsMe, mentionParts, composer, sending, retryPayload, files, chooseFile, uploadFile, removeFile, input, content, contentJson, mentionOpen, mentionListId, mentionQuery, mentionCandidates: visibleMentions, departmentPicker, departmentIndex, departmentsExpanded, toggleDepartments, projectManagers, selectProjectManagers, showExternalMentions, mentionExternalAvailable, mentionIndex, onInput, closeMention, onKeydown, composing, finishComposition, paste, mentionMenu, mentionStyle, selectMention, cancelRetry, retryOptimisticMessage, removeOptimisticMessage, canSend, send, sendError, isDirect })
defineExpose({ openSearch, locate, cancelLocate, toggleFilters: openSearch, addFiles:files=>{if(props.active)addFiles(files)} })
const resumeQueue = useNetworkReplay(props, outboxScope, deliverOptimisticMessage,
  () => !disposed && !loading.value && timelineReady.value)
const localPreview = useChatLocal(props, () => props.projectType, messages, timelineReady, () => !loading.value && !viewingHistory.value)
</script>

<style scoped src="./chatConversation.css" />
<style>
.el-overlay:has(.chat-confirm-message-box){z-index:100001!important}
.annotation-members-popover{max-width:calc(100vw - 32px)!important;max-height:min(560px,calc(100vh - 120px));overflow-y:auto}

</style>
<style scoped>
.chat-timeline-area{position:relative;display:flex;flex:1;min-height:0;min-width:0;overflow:hidden}
.chat-timeline-corner{position:absolute;right:12px;top:8px;z-index:3;display:flex;flex-direction:column;align-items:flex-end;gap:6px;max-width:calc(100% - 24px);pointer-events:none}
.chat-timeline-corner>*{pointer-events:auto}
.chat-timeline-corner .group-mention-jump{position:static;margin:0}
.chat-timeline-area.has-mention-tools :deep(.group-timeline){padding-top:52px;scroll-padding-top:52px}
.chat-timeline-area.has-both-mention-tools :deep(.group-timeline){padding-top:86px;scroll-padding-top:86px}
</style>

<style scoped>
.group-toolbar--header{padding:0;border:0;flex-wrap:nowrap;gap:2px;align-items:center;background:transparent}.group-toolbar--header .el-button{width:var(--chat-control-h,32px);height:var(--chat-control-h,32px);padding:0;margin:0}.group-toolbar--header .group-participants{width:auto;gap:2px}.group-toolbar--header .group-member-count{margin:0;font-size:10px;padding:0 3px}.chat-file-drop{position:absolute;inset:8px;z-index:30;display:grid;place-items:center;pointer-events:none;border:2px dashed var(--color-primary);border-radius:12px;background:rgb(241 245 249 / 95%);color:var(--color-primary);font-size:15px}.group-mention-jump{top:8px}
</style>

<style scoped>.group-toolbar--menu .el-button{width:100%;height:34px;min-height:34px;padding:8px 10px;justify-content:flex-start}.group-toolbar--menu .group-participants{width:100%;gap:10px}.group-toolbar--menu .group-member-count{margin-left:auto}.group-toolbar--menu .group-follow.is-following{color:#526781}</style>
