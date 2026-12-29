<template>
  <section class="discussion-chat" aria-label="资源讨论会话" @dragenter="fileDrop.dragEnter" @dragover="fileDrop.dragOver" @dragleave="fileDrop.dragLeave" @drop.capture="fileDrop.drop">
    <ChatLocalPreview v-if="localPreview.length && !storageReady && (!accessPending || catalogVisible) && !targetMessageId" :rows="localPreview" :error="error" @retry="refresh(true)" />
    <ChatInitialLoad v-else-if="accessPending && !storageReady" :error="error" :loading="loading" @retry="refresh(true)" />
    <template v-else>
    <ChatFileDropOverlay :active="draggingFiles" />
    <TechnicalRequirementsPanel v-if="storageReady" ref="technicalPanel" :room-id="projectId" :active="active" @loaded="technicalRoom=$event" />
    <DiscussionSearchFilters v-if="searchOpen" v-model:keyword="keyword" v-model:kind="searchKind" v-model:formats="searchFormats" v-model:sender="searchSender" v-model:dates="searchDates" v-model:favorites="favoritesOnly" :senders="searchSenders" :loading-senders="loadingSearchSenders" @search="searchNow" @reset="resetSearchFilters" @close="closeSearch" />
    <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button v-if="!loading" link @click="refresh(true)">重试</el-button></el-alert>
    <div ref="list" class="discussion-chat__timeline" :data-chat-first-screen="storageReady && !loading ? '' : null" @scroll="onScroll">
      <div class="chat-timeline-content" style="display: flow-root">
      <el-button v-if="hasEarlier" link :loading="loadingEarlier" @click="loadEarlier">加载更早的消息</el-button>
      <div v-if="loading" class="discussion-chat__hint">正在加载消息…</div>
      <el-empty v-else-if="!messages.length && !error" :description="searchFiltering ? (searchKind === 'miniapp' ? '没有匹配的小程序分享记录' : '没有匹配的消息') : '暂无消息，开始讨论吧'" :image-size="50" />
      <template v-for="(message, index) in messages" :key="message.id">
        <div v-if="showMessageDates && (!index || chatDayKey(message.createdAt) !== chatDayKey(messages[index - 1].createdAt))" class="discussion-chat__date"><span>{{ formatMessageDay(message.createdAt) }}</span></div>
        <ChatUnreadDivider v-if="unreadBoundary === message.id && !message.recalledAt" />
        <article :data-message-id="message.id" :ref="el=>messageInteractions.observe(el,message)" class="discussion-chat__message" :class="{ 'is-own': message.senderUserId === currentUserId, 'is-grouped': !chatGroupStart(message, unreadBoundary === message.id ? undefined : messages[index - 1]), 'is-mentioned': mentionsMe(message), 'is-sending': message.optimisticStatus === 'sending', 'is-failed': message.optimisticStatus === 'failed' }">
          <span v-if="!message.recalledAt && message.senderUserId !== currentUserId && chatGroupStart(message, unreadBoundary === message.id ? undefined : messages[index - 1])" class="discussion-chat__avatar" aria-hidden="true">{{ chatAvatarText(message.senderName) }}</span>
          <div v-if="!message.recalledAt && ((message.senderUserId !== currentUserId && chatGroupStart(message, unreadBoundary === message.id ? undefined : messages[index - 1])) || (showMessageTime && timestampIndexes.has(index)))" class="discussion-chat__meta"><strong v-if="message.senderUserId !== currentUserId && chatGroupStart(message, unreadBoundary === message.id ? undefined : messages[index - 1])">{{ message.senderName }}</strong><time v-if="showMessageTime && timestampIndexes.has(index)" :title="chatMessageTime(message.createdAt)">{{ chatMessageTime(message.createdAt) }}</time></div>
          <ChatMentionRecipients :message="message" :user-id="currentUserId" class="discussion-chat__mention-recipients" />
          <ChatRecalledMessage v-if="message.recalledAt" :message="message" :can-reedit="recallDrafts.canReedit(message)" @reedit="reeditMessage" />
          <template v-else>
            <div class="discussion-chat__message-main"><div class="discussion-chat__bubble" tabindex="0" data-message-menu-anchor @contextmenu="!message.optimisticStatus && messageMenu?.open($event,message)" @keydown="!message.optimisticStatus && messageMenu?.openKeyboard($event,message)"><blockquote v-if="message.reply"><span class="chat-quote-clamp">{{ message.reply.senderName }}：{{ screenshotPreview(message.reply.content) }}</span></blockquote><ChatMessageInlineEditor v-if="editingMessageId === message.id" :message="message" :saving="editingSaving" :error="editingError" preserve-discussion-files @save="payload => saveEdit(message, payload)" @cancel="cancelEdit" /><template v-else><p><ChatFormattedText :message="message" :user-id="currentUserId" kind="discussion" /></p><span v-if="message.editedAt" class="chat-edited-tag" :title="`已编辑于 ${chatMessageTime(message.editedAt)}`">已编辑</span></template><DiscussionFileReferences :text="message.content" :room-id="projectId" /></div>
            <button v-if="!message.optimisticStatus" type="button" class="chat-message-more" aria-label="消息操作" @click="messageMenu?.open($event,message)">⋯</button>
            <span v-else-if="message.optimisticStatus === 'sending'" class="chat-optimistic-sending" role="status">发送中…</span>
            <span v-else-if="message.optimisticStatus === 'failed'" class="chat-optimistic-failed" role="alert" :title="message.optimisticError || '发送失败'">
              <span>发送失败</span>
              <button type="button" class="chat-optimistic-action" @click="retryOptimisticMessage(message)">重试</button>
              <button type="button" class="chat-optimistic-action is-muted" @click="removeOptimisticMessage(message)">移除</button>
            </span>
            </div>
            <el-button v-if="roomTitle.trim()===financeRoom&&message.content?.includes('【进账核对】')" link type="primary"
              @click="(openThread || showFinanceThread)(projectId,String(message.id))">进入子会话</el-button>
            <ChatMessageActions :message="message" :current-user-id="currentUserId" :stats="messageInteractions.stats[message.id]" :load-readers="messageInteractions.loadReaders" :views-available="messageInteractions.viewsAvailable.value" @acknowledge="acknowledge" @reply="quoteMessage" @references="(id,event)=>references.open(id,event)" />
          </template>
        </article>
      </template>
      </div>
    </div>
    <el-button v-if="pendingNew" class="discussion-chat__new" @click="goBottom()">有新消息，点击查看</el-button>
    <div class="discussion-chat__composer">
      <div v-if="replyTo" class="discussion-chat__reply"><span class="chat-compose-reply__text">回复 {{ replyTo.senderName }}：{{ screenshotPreview(replyTo.content) }}</span><button type="button" class="chat-compose-reply__close" aria-label="取消引用" title="取消引用" :disabled="sending || !!retryPayload" @click="cancelQuote"><el-icon><Close /></el-icon></button></div>
      <DiscussionMentionInput :room-id="projectId" ref="input" v-model="content" v-model:content-json="contentJson" :users="mentionUsers" :selected-users="mentionSelection.selectedUsers||[]" :disabled="!storageReady || sending || !!retryPayload" @mention-open="ensureMentionUsers" @selection="mentionSelection=$event" @uploading-change="screenshotUploading=$event" @send="send" />
      <small v-if="draft.error.value" role="alert">{{draft.error.value}}</small>
      <div class="discussion-chat__footer"><span class="discussion-chat__shortcut">Enter 发送 · Shift+Enter 换行</span><el-button v-if="retryPayload" size="small" :disabled="sending" @click="retryPayload = null; sendError = ''">继续编辑</el-button><el-button type="primary" size="small" :disabled="!storageReady || !canSend" :loading="sending" @click="send">{{ retryPayload ? '重试发送' : '发送' }}</el-button></div>
      <p v-if="sendError" class="discussion-chat__error" role="alert">{{ sendError }}</p>
    </div>
    <ChatMessageContextMenu ref="messageMenu" :messages="messages" :current-user-id="currentUserId" :handlers="menuHandlers" project-type="discussion" :project-id="projectId" :progress-project-type="progressProject?.type" :progress-project-id="progressProject?.id" :active="active" />
    <ChatMessageReferences ref="references" :project-id="projectId" project-type="discussion" @locate="locate" />
    <TechnicalTaskDialog v-if="taskDraft" dialog-only :initial-content="taskDraft.content" :subtask-mode="taskDraft.subtaskMode||false" :progress-mode="taskDraft.progressMode||false" :initial-room-id="projectId" :initial-chat-sources="taskDraft.chatSources||[]" @close="taskDraft = null" />
    </template>
  </section>
</template>
<script setup>
import {showFinanceThread,financeRoom} from '@/utils/financeThreads'
import ChatLocalPreview from '@/components/chat/ChatLocalPreview.vue'
import { useChatLocal, useNetworkReplay } from '@/composables/useChatLocal'
import ChatUnreadDivider from './ChatUnreadDivider.vue'
import { useFilterSession } from '@/composables/useFilterSession'


import { useChatAutoScroll } from '@/composables/useChatAutoScroll'
import { useAnnotationFollowed, settleRepliedMention } from '@/composables/useAnnotationFollowed'
import {useChatDraft} from '@/composables/useChatDraft'
import ChatRecalledMessage from './ChatRecalledMessage.vue'
import ChatMessageInlineEditor from './ChatMessageInlineEditor.vue'
import ChatInitialLoad from './ChatInitialLoad.vue'
import { useRecalledMessageDrafts } from '@/composables/useRecalledMessageDrafts'
import { combineRecallDraft } from '@/utils/recallDrafts'
import {quoteSpeakerMention,clearAutomaticQuoteMention} from '@/utils/quoteSpeakerMention'
import ChatFormattedText from './ChatFormattedText.vue'
import {rebaseTextFormat,formatText} from '@/utils/chatTextFormat'
import DiscussionMentionInput from './DiscussionMentionInput.vue'
import { departmentMention, departmentFromId, mentionSelection as buildMentionSelection } from '@/utils/chatMentionInput'
import ChatFileDropOverlay from './ChatFileDropOverlay.vue'
import {createChatFileDrop} from '@/utils/chatFileDrop'
import DiscussionSearchFilters from './DiscussionSearchFilters.vue'
import DiscussionFileReferences from './DiscussionFileReferences.vue'
import ChatMentionRecipients from './ChatMentionRecipients.vue'
import { screenshotPreview } from '@/utils/screenshotReferences'
import ChatMessageActions from './ChatMessageActions.vue'
import ChatMessageContextMenu from './ChatMessageContextMenu.vue'
import TechnicalRequirementsPanel from './TechnicalRequirementsPanel.vue'
import { copyChatContent } from '@/utils/chatContentClipboard'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Close } from '@element-plus/icons-vue'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import ChatMessageReferences from './ChatMessageReferences.vue'
import { useChatMessageInteractions } from '@/composables/useChatMessageInteractions'
import { computed, defineAsyncComponent, h, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { canViewTechnicalDevelopment } from '@/utils/technicalDevelopmentAccess'
import { chatRequest } from '@/api/projectChat'
import { discussionMessagePayload, pendingDiscussionNames, resolveDiscussionNames } from '@/utils/discussionMessagePayload'
import { chatAvatarText, chatDayKey, chatGroupStart, chatTimestampIndexes } from '@/utils/chatLayout'
const splitUrgentText = text => {
  const value = String(text || '')
  if (!value.includes('**急**')) return [{ text: value }]
  return value.split(/(\*\*急\*\*)/).filter(Boolean).map(seg => seg === '**急**' ? { urgent: true } : { text: seg })
}
import { useChatTimeDisplay } from '@/composables/useChatTimeDisplay'
const { formatMessageTime: chatMessageTime, formatMessageDay, showMessageTime, showMessageDates } = useChatTimeDisplay()
import { formatBusinessDateTime } from '@/utils/dateTime'
import { chatSocketHealthy, subscribe } from '@/utils/realtimeSocket'
import { createCoalescedRefresh } from '@/utils/coalescedRefresh'
import { CHAT_MEMBERS_REFRESH_MS, CHAT_WINDOW_REFRESH_MS, createChatWindowFreshness } from '@/utils/chatWindowFreshness'
import { createOptimisticMessage, isOptimisticMessage, mergeWithOptimistic } from '@/utils/chatOptimistic'
import { networkRetryUntil, loadOutboxMessages, markOutboxInFlight, removeOutboxMessage, sendWithAutoRetry, unmarkOutboxInFlight, upsertOutboxMessage } from '@/utils/chatOutbox'
import { trimMessageWindow } from '@/utils/chatMessageWindow'
import { createChatMessageScroller } from '@/utils/chatMessageScroll'
import { watchLocateInterrupt } from '@/utils/chatLocateInterrupt'
import { captureChatHistoryAnchor } from '@/utils/chatHistoryAnchor'
const props = defineProps({ projectId: { type: String, required: true }, roomTitle: { type: String, default: '' }, openThread: Function, active: Boolean, accessPending: Boolean, catalogVisible: Boolean, targetMessageId: { type: String, default: '' }, targetMessageSeq: { type: Number, default: 0 } })
const emit = defineEmits(['timeline-ready', 'access-confirmed'])
const TechnicalTaskDialog = defineAsyncComponent(() => import('@/views/technology/TechnicalDevelopment.vue'))
const taskDraft = ref(null)
const canCreateDevelopmentTask = computed(() => props.roomTitle.replace(/\s/g, '') === '技术/开发沟通' && canViewTechnicalDevelopment())
function createDevelopmentTask(message, excerpt, subtaskMode = false) {
  if (!canCreateDevelopmentTask.value || message.recalledAt) return
  const content = excerpt || message.content || ''
  if (content.length > 100000) { ElMessage.warning('聊天记录超过具体任务的10万字上限，请选取部分内容后添加'); return }
  taskDraft.value = { content, subtaskMode }
}
const progressProject=ref(null)
const currentUserId = localStorage.getItem('user_id') || ''
const currentUserName = localStorage.getItem('user_name') || localStorage.getItem('username') || '我'
const outboxScope = () => ({ userId: currentUserId, projectType: 'discussion', projectId: String(props.projectId || '') })
const { refresh: refreshSessions, sessions } = useAnnotationFollowed()
const unreadBoundary = ref(null)
const recallDrafts = useRecalledMessageDrafts(computed(() => ['discussion', props.projectId]))
const messages = ref([]), list = ref(), input = ref(), content = ref(''),contentJson=ref(null), replyTo = ref(null)
const timestampIndexes = computed(() => chatTimestampIndexes(messages.value))
const references=ref(), messageMenu=ref()
const technicalPanel=ref(),technicalRoom=ref(null)
const messageInteractions=useChatMessageInteractions({projectId:computed(()=>props.projectId),projectType:computed(()=>'discussion'),messages,active:computed(()=>props.active)})
const mentionsMe = message => !message?.recalledAt && (message?.mentions || []).some(item => String(item.mentionedUserId ?? item.mentioned_user_id) === String(currentUserId))
const loading = ref(false), loadingEarlier = ref(false), hasEarlier = ref(false), storageReady = ref(false)
watch(() => storageReady.value && !loading.value, ready => emit('timeline-ready', ready), { flush: 'post' })
watch(() => props.projectId, () => { progressProject.value = null })
watch(() => props.active && storageReady.value ? props.projectId : '', (roomId, _, onCleanup) => {
  if (!roomId) return
  const request = new AbortController()
  // 先显示聊天记录，快速切走的群不再查询项目进度。
  const timer = setTimeout(async () => {
    try {
      const result = await chatRequest(`conversations/discussion/${roomId}/progress-context`, { signal: request.signal })
      if (!request.signal.aborted) progressProject.value = result.project
    } catch { /* 项目信息暂不可用时，聊天记录仍然可用。 */ }
  }, 250)
  onCleanup(() => { clearTimeout(timer); request.abort() })
}, { immediate: true })
const error = ref(''), sendError = ref(''), sending = ref(false), retryPayload = ref(null), pendingNew = ref(false)
const searchOpen = ref(false), keyword = ref(''), favoritesOnly=ref(false)
useFilterSession("components/chat/DiscussionConversation.vue", { keyword, favoritesOnly })

const searchFormats=ref([])
useFilterSession("components/chat/DiscussionConversation.vue", { searchFormats })

const searchKind=ref('all'),searchSender=ref(''),searchDates=ref([]),searchSenders=ref([]),loadingSearchSenders=ref(false)
useFilterSession("components/chat/DiscussionConversation.vue", { searchKind, searchSender, searchDates })

const searchFiltering=computed(()=>!!keyword.value.trim()||favoritesOnly.value||searchKind.value!=='all'||!!searchSender.value||searchDates.value.length>0||searchFormats.value.length>0)
function searchParams(){return {keyword:keyword.value.trim(),favorites_only:favoritesOnly.value||undefined,kind:searchKind.value,format_filters:searchFormats.value.join(',')||undefined,
  sender_user_id:searchSender.value||undefined,start_date:searchDates.value[0]||undefined,end_date:searchDates.value[1]||undefined}}
function resetSearchFilters(){searchFormats.value=[];keyword.value='';favoritesOnly.value=false;searchKind.value='all';searchSender.value='';searchDates.value=[]}
function closeSearch(){searchOpen.value=false;resetSearchFilters()}
function searchNow(){unreadBoundary.value=null;clearTimeout(searchTimer);searchTimer=undefined;void refresh(true)}
let optionsController,optionsVersion=0,earlierController
async function loadSearchSenders(){
  optionsController?.abort();const current=new AbortController(),version=++optionsVersion;optionsController=current;loadingSearchSenders.value=true
  try{const data=await chatRequest(`${base}/search-options`,{signal:current.signal});if(!disposed&&version===optionsVersion)searchSenders.value=data.senders||[]}
  catch(e){if(!disposed&&version===optionsVersion&&!current.signal.aborted)ElMessage.error(e.detail||e.message||'发送人列表加载失败')}
  finally{if(version===optionsVersion)loadingSearchSenders.value=false}
}
watch(searchOpen,open=>{if(open)void loadSearchSenders();else{optionsController?.abort();++optionsVersion;loadingSearchSenders.value=false}})

const screenshotUploading=ref(false)
const mentionUsers=ref([]),mentionSelection=ref({mentionedUserIds:[],mentionAll:false})
const automaticQuoteMention=ref(null)
function selectedMentionPeople(){return mentionSelection.value.selectedUsers || (mentionSelection.value.mentionedUserIds||[]).map(id=>mentionUsers.value.find(person=>person.id===id)||{id})}
function applyQuoteMention(result) {
  content.value = result.content
  automaticQuoteMention.value = result.automatic
  mentionSelection.value = { selectedUsers: result.selectedUsers, ...buildMentionSelection(result.selectedUsers) }
  if (result.warning) ElMessage.warning(result.warning)
}
async function quoteMessage(message){if(sending.value||retryPayload.value)return;await ensureMentionUsers();if(!canRefresh()||sending.value||retryPayload.value)return;const result=quoteSpeakerMention({content:content.value,selectedUsers:selectedMentionPeople(),automatic:automaticQuoteMention.value,message,currentUserId,users:mentionUsers.value});replyTo.value=message;applyQuoteMention(result);await nextTick();input.value?.focus()}
function cancelQuote(){if(sending.value||retryPayload.value)return;applyQuoteMention(clearAutomaticQuoteMention(content.value,selectedMentionPeople(),automaticQuoteMention.value));replyTo.value=null}
watch(replyTo,value=>{if(!value&&automaticQuoteMention.value)applyQuoteMention(clearAutomaticQuoteMention(content.value,selectedMentionPeople(),automaticQuoteMention.value))})
async function loadMentionUsers() {
  const markFresh = memberFreshness.begin()
  try {
    const group = await chatRequest(`${base}/group`)
    if (disposed) return
    mentionUsers.value = [...(group.eligibleUsers || []), ...(group.invitableUsers || []).map(person => ({ ...person, outside: true }))]
    markFresh()
  } catch { /* 暂时繁忙时保留上次获得的候选人。 */ }
}
const canSend = computed(() => !screenshotUploading.value && !sending.value && (!!retryPayload.value || !!content.value.trim()))
const base = `discussions/${props.projectId}`
const draggingFiles=ref(false)
const fileDrop=createChatFileDrop({enabled:()=>props.active&&storageReady.value&&!sending.value&&!retryPayload.value,addFiles:files=>input.value?.addFiles(files),setActive:value=>{draggingFiles.value=value}})
watch(()=>props.active,active=>{if(!active)fileDrop.reset()})
let disposed = false, reading = false, requestVersion = 0, controller, pollTimer, searchTimer, readVersion = '0'
let pendingFilterReset = false
const canRefresh = () => !disposed && props.active && document.visibilityState === 'visible'
const messageFreshness = createChatWindowFreshness(CHAT_WINDOW_REFRESH_MS)
const memberFreshness = createChatWindowFreshness(CHAT_MEMBERS_REFRESH_MS)
let pendingLatestWindow = false, pendingLiveId
const messageRefresh = createCoalescedRefresh(() => {
  if (loading.value || loadingEarlier.value) return
  const liveId = pendingLatestWindow ? undefined : pendingLiveId
  pendingLatestWindow = false
  pendingLiveId = undefined
  return refresh(false, liveId)
}, { visible: canRefresh, minIntervalMs: 1500 })
function scheduleMessageRefresh(options, messageId) {
  if (!messageId) pendingLatestWindow = true
  else if (!pendingLiveId || BigInt(messageId) < BigInt(pendingLiveId)) pendingLiveId = messageId
  return messageRefresh.schedule(options)
}
watch([loading, loadingEarlier], ([busy, earlier]) => {
  if (!busy && !earlier && canRefresh() && (pendingLatestWindow || pendingLiveId)) void messageRefresh.schedule()
})
let membersRequest
function ensureMentionUsers() {
  if (!canRefresh() || !memberFreshness.isStale()) return Promise.resolve()
  membersRequest ??= loadMentionUsers().finally(() => { membersRequest = undefined })
  return membersRequest
}
const atBottom = () => !list.value || list.value.scrollHeight - list.value.scrollTop - list.value.clientHeight < 50
const compareDiscussionMessages = (a, b) => BigInt(a.id) < BigInt(b.id) ? -1 : BigInt(a.id) > BigInt(b.id) ? 1 : 0
const lastRealMessageId = () => [...messages.value].reverse().find(row => !isOptimisticMessage(row))?.id
const firstRealMessageId = () => messages.value.find(row => !isOptimisticMessage(row))?.id
const merge = (rows, options = {}) => {
  const scope = outboxScope()
  for (const row of rows) {
    const cid = row?.clientMessageId || row?.client_message_id
    if (cid && !isOptimisticMessage(row)) removeOutboxMessage(scope, cid)
  }
  messages.value = mergeWithOptimistic(messages.value, rows, {
    replaceTempId: options.replaceTempId || '',
    compareReal: compareDiscussionMessages,
  })
  const map = new Map(messages.value.map(row => [row.id, row]))
  if (replyTo.value && map.get(replyTo.value.id)?.recalledAt) replyTo.value = null
  if (editingMessageId.value && map.get(editingMessageId.value)?.recalledAt) { editingMessageId.value = ''; editingError.value = '' }
}
watch(storageReady, ready => {
  if (!ready || keyword.value || favoritesOnly.value) return
  const pending = loadOutboxMessages(outboxScope()).filter(item => !messages.value.some(row => !isOptimisticMessage(row) && (row.clientMessageId || row.client_message_id) === item.clientMessageId))
  if (pending.length) merge(pending)
})
async function markRead() {
  const last = lastRealMessageId()
  if (reading || !canRefresh() || !document.hasFocus() || !storageReady.value || searchFiltering.value || !last || BigInt(last) <= BigInt(readVersion)) return
  reading = true
  try { await chatRequest(`${base}/preferences`, { method: 'put', data: { readMessageId: last } }); readVersion = last } catch { /* 下轮重试，不能提前清除未读。 */ } finally { reading = false }
}
const autoScroll = useChatAutoScroll(() => list.value, () => props.active)
const messageScroller = createChatMessageScroller({ onLockChange: locked => autoScroll.setLocateLock(locked) })
let locatedTarget = ''
let pendingLocate
function pruneMessageWindow() {
  if (keyword.value || favoritesOnly.value || editingMessageId.value) return
  const result = trimMessageWindow(messages.value)
  if (!result.trimmed) return
  messages.value = result.messages
  hasEarlier.value = true
}
async function goBottom() { cancelLocate(); messageScroller.stop(); await autoScroll.bottom(); pendingNew.value = false; pruneMessageWindow(); void markRead() }
async function followNewMessages() {
  if (!await autoScroll.follow()) {
    pendingNew.value = true
    return
  }
  pendingNew.value = false
  pruneMessageWindow()
  void markRead()
}
function onScroll() { if (atBottom()) { pendingNew.value = false; markRead() } }
async function refresh(reset = false, liveId, openUnread = false) {
  if (!props.active || disposed || (!reset && searchTimer) || ((loading.value || loadingEarlier.value) && !reset)) return
  // 搜索结果按本次条件保存快照；轮询不能将普通时间线追加进搜索结果。
  if (!reset && searchFiltering.value) return
  controller?.abort(); controller = new AbortController(); const version = ++requestVersion
  const signal = controller.signal, params = searchParams(), signature = JSON.stringify(params)
  const requestController = controller
  const deadline = window.setTimeout(() => {
    if (disposed || version !== requestVersion) return
    error.value = '消息加载超时，请点击重试'
    loading.value = false
    requestController.abort()
  }, 20000)
  if (reset) { cancelLocate(); messageScroller.stop(); pendingFilterReset = false; messageFreshness.invalidate() }
  const markFresh = messageFreshness.begin()
  const hasPendingLocate = Boolean(props.targetMessageId && locatedTarget !== `${props.targetMessageId}:${props.targetMessageSeq}`)
  const previousLast = lastRealMessageId()
  if (reset) { earlierController?.abort(); loadingEarlier.value = false; loading.value = true; messages.value = []; replyTo.value = null; pendingNew.value = false }
  try {
    const opening = openUnread && !hasPendingLocate && !searchFiltering.value
    const forwardOnly = !reset && previousLast && liveId && BigInt(liveId) > 1n
    const after = forwardOnly ? (BigInt(previousLast) < BigInt(liveId) ? previousLast : String(BigInt(liveId) - 1n)) : null
    const data = await chatRequest(`${base}/messages`, { params: after ? { after, limit: 100 } : opening ? { ...params, open_unread: true } : params, signal })
    if (disposed || version !== requestVersion || signature !== JSON.stringify(searchParams())) return
    const missed = []
    const firstRecent = data.items[0]?.id
    if (after) {
      let page = data, cursor = after
      while (page.hasMore) {
        const last = page.items.at(-1)?.id
        if (!last || BigInt(last) <= BigInt(cursor)) break
        cursor = last
        page = await chatRequest(`${base}/messages`, { params: { after: cursor, limit: 100 }, signal })
        if (disposed || version !== requestVersion || signature !== JSON.stringify(searchParams())) return
        missed.push(...page.items)
      }
    } else if (!reset && !keyword.value.trim() && !favoritesOnly.value && data.hasMore && previousLast && firstRecent) {
      let after = previousLast
      // 断线时最新一页可能与本地消息完全错开，按游标补齐中间的消息。
      while (BigInt(after) < BigInt(firstRecent)) {
        const page = await chatRequest(`${base}/messages`, { params: { after, limit: 100 }, signal })
        if (disposed || version !== requestVersion || signature !== JSON.stringify(searchParams())) return
        missed.push(...page.items.filter(row => BigInt(row.id) < BigInt(firstRecent)))
        const last = page.items.at(-1)?.id
        if (!page.hasMore || !last || BigInt(last) <= BigInt(after)) break
        after = last
      }
    }
    if (openUnread) unreadBoundary.value = data.firstUnreadId || null
    if (opening && data.firstUnreadId) autoScroll.pause()
    storageReady.value = true; emit('access-confirmed'); error.value = ''; if (reset || !messages.value.length) hasEarlier.value = data.hasMore
    const lastBeforeMerge = lastRealMessageId()
    if (!reset && !after && !searchFiltering.value) {
      // Only reconcile the interval covered by this response. Keep concurrent pushes.
      const returned = new Set(data.items.map(row => String(row.id)))
      messages.value = messages.value.filter(row => isOptimisticMessage(row) || !previousLast ||
        BigInt(row.id) > BigInt(previousLast) || (data.hasMore && firstRecent && BigInt(row.id) < BigInt(firstRecent)) ||
        returned.has(String(row.id)))
    }
    merge([...missed, ...data.items])
    markFresh()
    void resumeQueue()
    if (opening && data.firstUnreadId) {
      await nextTick()
      if (disposed || version !== requestVersion) return
      messageScroller.scrollTo(() => list.value, () => list.value?.querySelector('.chat-unread-divider'))
      if (data.hasNewer) void scheduleMessageRefresh()
      else if (atBottom()) void markRead()
    } else if (reset && !hasPendingLocate && !messageScroller.isLocating()) await goBottom()
    else if (!reset && BigInt(lastRealMessageId() || 0) > BigInt(lastBeforeMerge || 0)) await followNewMessages()
  } catch (e) {
    if (disposed || version !== requestVersion || e.code === 'ERR_CANCELED') return
    error.value = e.message || '加载讨论消息失败'; if ([503, 403, 404].includes(e.status || e.response?.status)) storageReady.value = false
  } finally { window.clearTimeout(deadline); if (version === requestVersion) loading.value = false }
}
async function loadEarlier() {
  const firstId = firstRealMessageId()
  if (loadingEarlier.value || !hasEarlier.value || !firstId) return
  autoScroll.pause()
  earlierController?.abort()
  const request = new AbortController()
  earlierController = request
  loadingEarlier.value = true; const version = requestVersion
  try {
    const params = searchParams(), signature = JSON.stringify(params)
    const data = await chatRequest(`${base}/messages`, { params: { ...params, before: firstId }, signal: request.signal })
    if (disposed || version !== requestVersion || signature !== JSON.stringify(searchParams())) return
    const restore = captureChatHistoryAnchor(list.value)
    merge(data.items); hasEarlier.value = data.hasMore
    await nextTick()
    if (!disposed && version === requestVersion && props.active) restore()
  } catch (e) { if (!disposed && version === requestVersion && !request.signal.aborted) error.value = e.message } finally { if(version===requestVersion)loadingEarlier.value = false }
}
function newClientId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16)); bytes[6] = (bytes[6] & 15) | 64; bytes[8] = (bytes[8] & 63) | 128
  const hex = [...bytes].map(value => value.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`
}
function updateOptimisticMessage(tempId, patch) {
  const index = messages.value.findIndex(item => item.id === tempId)
  if (index < 0) return
  const next = [...messages.value]
  next[index] = { ...next[index], ...patch }
  messages.value = next
}
async function deliverOptimisticMessage(tempMessage) {
  if (!tempMessage.optimisticPayload) return
  const payload = discussionMessagePayload(tempMessage.optimisticPayload)
  const scope = outboxScope()
  const roomName = props.roomTitle || ''
  const sendingCopy = { ...tempMessage, optimisticStatus: 'sending', optimisticError: '' }
  updateOptimisticMessage(tempMessage.id, { optimisticStatus: 'sending', optimisticError: '' })
  upsertOutboxMessage(scope, sendingCopy)
  markOutboxInFlight(tempMessage.clientMessageId)
  try {
    const row = await sendWithAutoRetry(() => chatRequest(`${base}/messages`, { method: 'post', data: payload }))
    if (payload.replyToId) settleRepliedMention('discussion', scope.projectId, payload.replyToId, !!tempMessage.reply?.metadata?.mentionAll)
    removeOutboxMessage(scope, tempMessage.id)
    if (disposed) {
      if (payload.replyToId) void refreshSessions({ projectType: 'discussion', projectId: props.projectId })
      return
    }
    if (payload.replyToId) void refreshSessions({ projectType: 'discussion', projectId: props.projectId })
    if (keyword.value) {
      keyword.value = ''
      await refresh(true)
    } else {
      merge([row], { replaceTempId: tempMessage.id })
      await autoScroll.follow()
    }
  } catch (e) {
    const until = Math.min(tempMessage.networkRetryUntil || Infinity, networkRetryUntil(e))
    const errText = until ? '网络异常，30 分钟内恢复连接后将自动重试' : e?.message || '请稍后重试'
    upsertOutboxMessage(scope, { ...tempMessage, networkRetryUntil: until, optimisticStatus: 'failed', optimisticError: errText })
    if (!disposed) {
      updateOptimisticMessage(tempMessage.id, { optimisticStatus: 'failed', optimisticError: errText })
    }
    ElMessage.error(roomName ? `「${roomName}」有消息发送失败：${errText}` : `消息发送失败：${errText}`)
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
  if (!storageReady.value || !canSend.value) return
  const original = content.value
  const selection = mentionSelection.value
  const pending = retryPayload.value ? [] : pendingDiscussionNames(original, selectedMentionPeople())
  let extraIds = []
  let skipInlineMentions = false
  if (pending.length) {
    sending.value = true
    try {
      await ensureMentionUsers()
      if (!canRefresh() || original !== content.value || selection !== mentionSelection.value) return
      const {people, unresolved} = resolveDiscussionNames(pending, memberFreshness.isStale() ? [] : mentionUsers.value, currentUserId)
      extraIds = people.map(person => person.id)
      let includeExtra = true
      const prompt = h('div', {style: {maxHeight: '50vh', overflowY: 'auto', overflowWrap: 'anywhere'}}, [
        people.length ? h('label', [
          h('input', {type: 'checkbox', checked: true, onChange: event => { includeExtra = event.target.checked }}),
          ' 补充提醒群成员 ' + people.map(person => '@' + person.name).join('、'),
        ]) : null,
        unresolved.length ? h('p', '无法唯一匹配群成员，以下名字仅作为文字发送：' + unresolved.map(name => '@' + name).join('、') + '。如需提醒，请返回输入框从 @ 列表选人。') : null,
      ])
      await ElMessageBox.confirm(prompt, '确认消息提醒', {
        confirmButtonText: '发送', cancelButtonText: '返回编辑',
      })
      if (!includeExtra) extraIds = []
      skipInlineMentions = !includeExtra || unresolved.length > 0
    } catch (error) {
      if (error === 'cancel' || error === 'close') return
      ElMessage.error('核对提醒人员失败，请稍后重试')
      return
    } finally {
      sending.value = false
    }
    if (!canRefresh() || !canSend.value || original !== content.value || selection !== mentionSelection.value) return
  }
  const payload = discussionMessagePayload(retryPayload.value || { content: content.value.trim(), contentJson: rebaseTextFormat(contentJson.value, formatText(contentJson.value), content.value.trim()), clientMessageId: newClientId(), ...mentionSelection.value, replyToId: replyTo.value?.id || null })
  if (skipInlineMentions) payload.skipInlineMentions = true
  if (extraIds.length) {
    payload.mentionedUserIds = [...new Set([...payload.mentionedUserIds, ...extraIds])]
    if (payload.mentionedUserIds.length > 20) {
      ElMessage.warning('每条消息最多提及20人，请分开发送')
      return
    }
  }
  sendError.value = ''
  const tempMessage = createOptimisticMessage({
    clientMessageId: payload.clientMessageId,
    senderUserId: currentUserId,
    senderName: currentUserName,
    content: payload.content,
    reply: replyTo.value,
    payload,
  })
  retryPayload.value = null
  content.value = ''; contentJson.value = null
  replyTo.value = null
  mentionSelection.value = { mentionedUserIds: [], mentionAll: false }
  merge([tempMessage])
  await goBottom()
  await nextTick()
  input.value?.focus()
  void deliverOptimisticMessage(tempMessage)
}
function keydown(event) { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) { event.preventDefault(); send() } }
async function recall(message) {
  try { await recallDrafts.remember(message); const row = await chatRequest(`${base}/messages/${message.id}/recall`, { method: 'put' }); if (!disposed) { if(searchFiltering.value)await refresh(true);else merge([row]) } }
  catch (e) { if (!disposed && e !== 'cancel' && e !== 'close') error.value = e.message }
}
const editingMessageId = ref(''), editingSaving = ref(false), editingError = ref('')
function startEdit(message) {
  if (!message || message.recalledAt || !message.canEdit) return
  editingMessageId.value = message.id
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
    const row = await chatRequest(`${base}/messages/${message.id}`, { method: 'patch', data: payload })
    if (disposed) return
    merge([row])
    editingMessageId.value = ''
  } catch (e) {
    if (!disposed) editingError.value = e.detail || e.message || '编辑失败，请重试'
  } finally {
    editingSaving.value = false
  }
}
async function reeditMessage(message) {
  if (sending.value || retryPayload.value) return ElMessage.warning('请先处理当前正在发送或发送失败的消息')
  const recovered = await recallDrafts.restore(message)
  if (!recovered || sending.value || retryPayload.value) return
  try {
    const result = combineRecallDraft({ content: content.value, contentJson:contentJson.value, mentionIds: [...(mentionSelection.value.mentionedUserIds || []), ...(mentionSelection.value.mentionDepartments||[]).map(name=>departmentMention(name).id), ...(mentionSelection.value.mentionAll ? ['__all__'] : []),...(mentionSelection.value.mentionManagers ? ['__managers__'] : [])], replyTo: replyTo.value }, recovered)
    content.value = result.content;contentJson.value=result.contentJson||null; replyTo.value = result.replyTo
    const selectedUsers = result.mentionIds.map(id => departmentFromId(id) ? departmentMention(departmentFromId(id)) : id === '__all__' ? { id, name: '所有人', all: true } : id==='__managers__'?{id,name:'所有项目经理+客户经理',managerGroup:true}: mentionUsers.value.find(person => String(person.id) === id) || recovered.mentions.find(person => person.id === id)).filter(Boolean)
    mentionSelection.value = { selectedUsers, ...buildMentionSelection(selectedUsers) }
    sendError.value = ''; draft.persistNow(); recallDrafts.forget(message)
    await nextTick(); input.value?.focus()
  } catch (e) { ElMessage.warning(e.message) }
}
async function action(message, name, enabled) {
  try { const row=await chatRequest(`${base}/message-actions/${message.id}/${name}`,{method:enabled?'put':'delete'});if(!disposed){if(searchFiltering.value)await refresh(true);else merge([row])}return row }
  catch(e){ElMessage.error(e.message||'操作失败')}
}
const acknowledge = message=>action(message,'acknowledgement',!message.isAcknowledged)
const menuHandlers=computed(()=>({
  copy:async(message,excerpt)=>{if(!await copyChatContent(message,excerpt,'discussion'))ElMessage.error('复制失败，请使用 Ctrl+C')},
  reply:quoteMessage,
  favorite:message=>action(message,'favorite',!message.isFavorited),acknowledge,edit:startEdit,recall,
  ...(storageReady.value && technicalRoom.value?{technical:message=>technicalPanel.value?.append(message)}:{}),
  ...(canViewTechnicalDevelopment()?{'task-progress':(message,excerpt)=>{const content=excerpt||message.content||'';if(content.length>30000){ElMessage.warning('具体进度最多30000字，请选取部分消息');return}taskDraft.value={content,progressMode:true,chatSources:[{projectType:'discussion',projectId:props.projectId,messageId:String(message.id)}]}}}:{}),
  ...(canCreateDevelopmentTask.value ? { 'development-task': createDevelopmentTask, 'development-subtask': (message, excerpt) => createDevelopmentTask(message, excerpt, true) } : {}),
}))
const discussionFilterKey = () => JSON.stringify([favoritesOnly.value, searchKind.value, searchSender.value, searchFormats.value, searchDates.value])
watch([keyword, discussionFilterKey], ([value, filters], [, previousFilters]) => {
  // 定位本身会清空筛选条件，只有新筛选才应中断这次定位。
  if (searchFiltering.value) cancelLocate()
  messageScroller.stop()
  pendingFilterReset = true
  clearTimeout(searchTimer); controller?.abort(); earlierController?.abort(); ++requestVersion
  loading.value = false; loadingEarlier.value = false
  messages.value = []; hasEarlier.value = false; pendingNew.value = false
  searchTimer = setTimeout(() => { searchTimer = undefined; void refresh(true) }, value && filters === previousFilters ? 400 : 0)
})
function normalizeLiveDiscussionMessage(raw) {
  if (!raw || typeof raw !== 'object' || !raw.id) return null
  const senderUserId = String(raw.senderUserId ?? raw.sender_user_id ?? '')
  const isOwn = Boolean(currentUserId && senderUserId === currentUserId)
  const mentions = Array.isArray(raw.mentions)
    ? raw.mentions.map(item => ({
        mentionedUserId: String(item.mentionedUserId ?? item.mentioned_user_id ?? ''),
        mentionedUserName: item.mentionedUserName ?? item.mentioned_user_name ?? '',
        isAll: Boolean(item.isAll ?? item.is_all),
      }))
    : []
  const replyRaw = raw.reply
  const reply = replyRaw && typeof replyRaw === 'object'
    ? { id: String(replyRaw.id), senderName: replyRaw.senderName ?? replyRaw.sender_name ?? '', content: replyRaw.content ?? '' }
    : null
  return {
    id: String(raw.id),
    sequenceNo: String(raw.sequenceNo ?? raw.sequence_no ?? raw.id),
    clientMessageId: raw.clientMessageId ?? raw.client_message_id ?? null,
    senderUserId,
    senderName: raw.senderName ?? raw.sender_name ?? '',
    content: raw.content ?? '',
    contentJson: raw.contentJson ?? raw.content_json ?? null,
    createdAt: raw.createdAt ?? raw.created_at ?? null,
    recalledAt: raw.recalledAt ?? raw.recalled_at ?? null,
    editedAt: raw.editedAt ?? raw.edited_at ?? null,
    canRecall: Boolean(raw.canRecall ?? raw.can_recall ?? isOwn),
    canEdit: Boolean(raw.canEdit ?? raw.can_edit ?? isOwn),
    isFavorited: Boolean(raw.isFavorited ?? raw.is_favorited ?? false),
    isAcknowledged: Boolean(raw.isAcknowledged ?? raw.is_acknowledged ?? false),
    acknowledgements: raw.acknowledgements || [],
    acknowledgementCount: Number(raw.acknowledgementCount ?? raw.acknowledgement_count ?? 0),
    mentions,
    metadata: raw.metadata || { mentionAll: mentions.some(item => item.isAll) },
    reply,
  }
}
watch(() => props.active, active => {
  clearInterval(pollTimer)
  if (active) {
    const targetId = typeof props !== 'undefined' ? props.targetMessageId : ''
    const targetSeq = typeof props !== 'undefined' ? props.targetMessageSeq : ''
    const targetKey = targetId ? `${targetId}:${targetSeq}` : ''
    if ((!storageReady.value || pendingFilterReset) && targetId && locatedTarget !== targetKey) {
      clearTimeout(searchTimer)
      pendingFilterReset = false
      locatedTarget = targetKey
      void locate(targetId)
    }
    else if (!storageReady.value || pendingFilterReset) {
      clearTimeout(searchTimer)
      void refresh(true, undefined, true)
    }
    else if (!targetId && props.projectId && !searchFiltering.value && !editingMessageId.value && !replyTo.value &&
      sessions.value.some(item => item.key === `discussion:${props.projectId}` && item.unread)) {
      void refresh(true, undefined, true)
    }
    else if (messageFreshness.isStale()) void scheduleMessageRefresh({ immediate: true })
    else if (atBottom()) void markRead()
    let pollCount = 0
    pollTimer = setInterval(() => {
      if (navigator.onLine && (++pollCount % 3 === 0 || !chatSocketHealthy())) void scheduleMessageRefresh()
    }, 15000 + Math.floor(Math.random() * 5000))
  } else {
    if (pendingLocate && !storageReady.value) locatedTarget = ''
    cancelLocate()
    messageScroller.stop(); controller?.abort(); earlierController?.abort()
    ++requestVersion; loading.value = false; loadingEarlier.value = false; pruneMessageWindow()
  }
}, { immediate: true })
async function refreshChangedMessage(id) {
  const version = requestVersion
  try {
    const page = await chatRequest(`${base}/messages`, { params: { around: id, limit: 1 } })
    if (disposed || version !== requestVersion || searchFiltering.value) return
    const current = page.items.find(row => String(row.id) === id)
    if (current) merge([current])
    else messages.value = messages.value.filter(row => String(row.id) !== id)
  } catch { if (!disposed) void scheduleMessageRefresh() }
}
const cleanup = [
  subscribe('chat_sessions_changed', event => {
    if (event.projectType && (event.projectType !== 'discussion' || String(event.projectId) !== String(props.projectId))) return
    if (!event.membersChanged && ['state', 'read'].includes(event.kind)) return
    if (!event.projectType || event.membersChanged) memberFreshness.invalidate()
    // 同进程 WS 直推携带轻量消息体时，若本地时间线已就绪且未处于搜索过滤态，直接合并上屏避免惊群回源。
    if (['edit', 'recall'].includes(event.kind) && event.messageId && !loading.value && !searchFiltering.value &&
        messages.value.some(row => String(row.id) === String(event.messageId))) {
      void refreshChangedMessage(String(event.messageId))
      return
    }
    const pushed = event.kind === 'message' && event.message ? normalizeLiveDiscussionMessage(event.message) : null
    if (pushed && props.active && storageReady.value && !loading.value && !searchFiltering.value) {
      const previousLast = lastRealMessageId()
      const alreadyExists = messages.value.some(row => !isOptimisticMessage(row) && row.id === pushed.id)
      merge([pushed])
      if (!alreadyExists && previousLast !== lastRealMessageId()) void followNewMessages()
      return
    }
    messageFreshness.invalidate()
    const liveId = event.kind === 'message' && /^\d+$/.test(event.messageId || '') ? event.messageId : undefined
    void scheduleMessageRefresh({ immediate: !!liveId }, liveId)
  }),
  ...['connected', 'chat_realtime_recovered'].map(event => subscribe(event, () => {
    messageFreshness.invalidate(); memberFreshness.invalidate()
    if (!storageReady.value && !pendingLocate) return refresh(true, undefined, true)
    return scheduleMessageRefresh()
  })),
  subscribe('foreground', () => {
    if (messageFreshness.isStale()) void scheduleMessageRefresh()
    else if (atBottom()) void markRead()
  }),
]
watch(() => [props.active, props.targetMessageId, props.targetMessageSeq, loading.value, storageReady.value], ([active, id, seq, busy, ready]) => {
  const key = id ? `${id}:${seq}` : ''
  if (active && id && (pendingLocate || (!busy && ready)) && locatedTarget !== key) { locatedTarget = key; void locate(id) }
}, { flush: 'post' })
const draft=useChatDraft(computed(()=>['discussion',props.projectId]),()=>({content:content.value,contentJson:contentJson.value,mentionSelection:mentionSelection.value,replyTo:replyTo.value,automaticQuoteMention:automaticQuoteMention.value,retryPayload:retryPayload.value}),data=>{content.value=data.content;contentJson.value=data.contentJson||null;mentionSelection.value=data.mentionSelection||{mentionedUserIds:[],mentionAll:false};replyTo.value=data.replyTo||null;automaticQuoteMention.value=data.automaticQuoteMention||null;retryPayload.value=data.retryPayload||null})
onBeforeUnmount(() => {
  cancelLocate()
  messageScroller.stop()
  disposed = true; controller?.abort(); earlierController?.abort(); optionsController?.abort(); clearInterval(pollTimer); clearTimeout(searchTimer)
  messageRefresh.stop(); cleanup.forEach(unsubscribe => unsubscribe())
})
function finishLocate(request) {
  if (pendingLocate !== request) return
  pendingLocate = undefined
  if (request.loading) loading.value = false
  // 已开始居中时由滚动器在布局稳定后解除锁定。
  if (!messageScroller.isLocating()) autoScroll.setLocateLock(false)
}
function cancelLocate() {
  const request = pendingLocate
  if (!request) return
  request.controller.abort()
  finishLocate(request)
}
async function locate(id) {
  if (!id || disposed || !props.active) return
  cancelLocate()
  messageScroller.stop()
  autoScroll.pause()
  autoScroll.setLocateLock(true)
  const request = { controller: new AbortController(), loading: false }
  pendingLocate = request
  const current = () => pendingLocate === request && props.active && !disposed
  const { signal } = request.controller
  const stopWatching = watchLocateInterrupt(list.value, cancelLocate, signal)
  try {
    const target = String(id)
    if (searchFiltering.value || pendingFilterReset) {
      // 同一帧内切换目标时，下一次定位也要等筛选列表清空。
      pendingFilterReset = true
      closeSearch()
      await nextTick()
      if (!current()) return
      clearTimeout(searchTimer)
      searchTimer = undefined
      pendingFilterReset = false
      messages.value = []
      hasEarlier.value = false
    }
    if (!messages.value.some(row => row.id === target)) {
      request.loading = !messages.value.length
      if (request.loading) loading.value = true
      const markFresh = messageFreshness.begin()
      const data = await chatRequest(`${base}/messages`, { params: { around: target, limit: 50 }, signal })
      if (!current()) return
      storageReady.value = true
      emit('access-confirmed')
      error.value = ''
      merge(data.items || [])
      if (request.loading) hasEarlier.value = Boolean(data.hasMore)
      markFresh()
    }
    await nextTick()
    if (!current()) return
    const findTarget = () => list.value?.querySelector(`[data-message-id="${target}"]`)
    const element = findTarget()
    if (element) {
      messageScroller.scrollTo(() => list.value, findTarget)
      element.animate?.([{background:'#fef3c7'},{background:'transparent'}],{duration:2200})
    }
  } catch (e) {
    if (!current()) return
    error.value = e.detail || e.message || '定位消息失败'
    if ([503, 403, 404].includes(e.status || e.response?.status)) storageReady.value = false
  } finally {
    stopWatching()
    finishLocate(request)
  }
}
defineExpose({ openSearch: () => { searchOpen.value = true }, locate, addFiles:files=>{if(props.active&&storageReady.value&&!sending.value&&!retryPayload.value)return input.value?.addFiles(files)} })
const resumeQueue = useNetworkReplay(props, outboxScope, deliverOptimisticMessage,
  () => !disposed && !loading.value && storageReady.value && !searchFiltering.value)
const localPreview = useChatLocal(props, () => "discussion", messages, storageReady, () => !loading.value && !searchFiltering.value)
</script>
<style scoped>.discussion-chat{position:relative}</style>
<style scoped>
.discussion-chat__message-main{display:flex;align-items:center;gap:6px}.discussion-chat__message.is-own .discussion-chat__message-main{flex-direction:row-reverse}.discussion-chat__message-main .discussion-chat__bubble{margin-left:0;max-width:min(680px,calc(100% - 34px))}.discussion-chat__message:hover .chat-message-more,.discussion-chat__message:focus-within .chat-message-more{opacity:1}.discussion-mention-highlight{background:#fef3c7;color:#92400e;border-radius:4px;padding:0 3px;font-weight:500}.discussion-chat__meta{flex-wrap:wrap}.discussion-chat__meta time{overflow-wrap:anywhere}
.discussion-chat{display:flex;flex-direction:column;height:100%;min-height:0;background:var(--chat-stage-bg,#f4f6f9);color:var(--chat-text,#1e293b);font-size:13.5px}.discussion-chat__search{display:flex;gap:8px;padding:8px 12px;background:#fff;border-bottom:1px solid var(--chat-border,#e2e8f0)}.discussion-chat__timeline{flex:1;min-height:0;overflow-y:auto;padding:16px 20px}.discussion-chat__date{display:flex;justify-content:center;margin:18px 0}.discussion-chat__date>span{padding:2px 10px;border-radius:10px;background:#e8edf4;color:#64748b;font-size:11px;line-height:1.5}.discussion-chat__message{position:relative;padding-left:42px;margin:14px 0}.discussion-chat__message.is-own{padding-left:0}.discussion-chat__message.is-grouped{margin-top:-6px}.discussion-chat__avatar{position:absolute;left:0;top:1px;display:grid;place-items:center;width:32px;height:32px;border-radius:50%;background:#e3ebf5;color:#3b526b;font-size:12.5px;font-weight:600;border:1px solid #d5e0ee}.discussion-chat__meta{display:flex;align-items:center;gap:8px;margin-bottom:4px;color:#64748b;font-size:12px}.discussion-chat__meta strong{font-weight:600;color:#334155}.discussion-chat__meta time{font-size:11px;color:#94a3b8;font-variant-numeric:tabular-nums}.discussion-chat__bubble{width:fit-content;max-width:min(680px,84%);padding:10px 13px;border:1px solid var(--chat-bubble-border,#e5eaf0);border-radius:4px 12px 12px 12px;background:var(--chat-bubble-bg,#fff);box-shadow:var(--chat-bubble-shadow,0 1px 2px rgba(15,23,42,.04));overflow-wrap:anywhere}.discussion-chat__bubble p{white-space:pre-wrap;line-height:1.65;margin:0;user-select:text;color:#1e293b}.discussion-chat__message.is-own .discussion-chat__meta,.discussion-chat__message.is-own .discussion-chat__message-actions{justify-content:flex-end}.discussion-chat__message.is-own .discussion-chat__bubble{margin-left:auto;border-radius:12px 4px 12px 12px;background:var(--chat-bubble-own-bg,#e3ecf6);border-color:var(--chat-bubble-own-border,#ccd9e8)}.discussion-chat__message.is-mentioned .discussion-chat__bubble{background:var(--chat-bubble-mention-bg,#fef9ec);border-color:#f3d99b;border-left:3px solid var(--chat-bubble-mention-accent,#d97706)}.chat-urgent-badge{display:inline-flex;align-items:center;justify-content:center;margin-right:5px;padding:0 5px;height:18px;border-radius:4px;background:#fee2e2;color:#dc2626;font-size:11px;font-weight:600;line-height:18px;vertical-align:1px}.discussion-chat__message-actions{display:flex;gap:8px;opacity:0}.discussion-chat__message:hover .discussion-chat__message-actions,.discussion-chat__message:focus-within .discussion-chat__message-actions{opacity:1}.discussion-chat__message-actions .el-button{font-size:10px;color:#94a3b8}.discussion-chat__recalled,.discussion-chat__hint{text-align:center;color:#94a3b8;font-size:12px}.discussion-chat__composer{flex:none;margin:10px 14px 14px;padding:8px 12px 10px;border:1px solid #dce4ee;border-radius:12px;background:#fff;box-shadow:0 2px 8px rgba(15,23,42,.03);transition:border-color .14s ease,box-shadow .14s ease}.discussion-chat__composer:focus-within{border-color:var(--color-primary,#334155);box-shadow:0 0 0 3px rgba(51,65,85,.08)}.discussion-chat__composer :deep(.el-textarea__inner){box-shadow:none;background:#fff;padding:4px 2px;line-height:1.6;color:#1e293b}.discussion-chat__footer{display:flex;align-items:center;justify-content:flex-end;gap:8px;margin-top:6px}.discussion-chat__shortcut{margin-right:auto;font-size:11px;color:#94a3b8}.discussion-chat__reply{display:flex;align-items:center;justify-content:space-between;max-height:65px;overflow:auto;padding:6px 8px;background:#f1f5f9;font-size:12px;overflow-wrap:anywhere}.discussion-chat__error{color:#b91c1c;font-size:12px;margin:5px 0}.discussion-chat__new{align-self:center}@media(max-width:600px){.discussion-chat__shortcut{display:none}.discussion-chat__bubble{max-width:94%}.discussion-chat__timeline{padding:12px 10px}}
</style>

<style scoped src="./chatQuotes.css" />

<style scoped>
.is-own .discussion-chat__mention-recipients{justify-content:flex-end}
.chat-edited-tag{display:inline-block;margin-top:4px;font-size:11px;color:#94a3b8}
.discussion-chat__message.is-sending .discussion-chat__bubble{opacity:.9}
.discussion-chat__message.is-failed .discussion-chat__bubble{border-color:#fca5a5}
.chat-optimistic-sending{font-size:11px;color:#94a3b8;white-space:nowrap;opacity:0;animation:chat-opt-fade .18s ease .4s forwards}
.chat-optimistic-failed{display:inline-flex;align-items:center;gap:6px;font-size:11px;color:#dc2626;white-space:nowrap}
.chat-optimistic-action{border:0;background:transparent;padding:0 2px;font:inherit;color:#2563eb;cursor:pointer}
.chat-optimistic-action:hover{text-decoration:underline}
.chat-optimistic-action.is-muted{color:#64748b}
@keyframes chat-opt-fade{to{opacity:1}}
</style>
