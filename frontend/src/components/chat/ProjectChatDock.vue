<template>
  <Teleport to="body">
    <div v-if="state.windows.length || hasExtraTasks || workspaceVisible || showWorkspaceTask" class="project-chat-dock" :class="{ 'project-chat-dock--immersive': workspaceVisible && state.workspaceMaximized }" aria-label="全局悬浮窗口">
      <div ref="workspaceSplitRoot" v-show="workspaceVisible" class="chat-workspace-shell" :class="{ 'chat-workspace-shell--maximized': state.workspaceMaximized, 'chat-workspace-shell--mobile': workspaceMobile }" :style="workspaceShellStyle" @mousedown="focusWorkspace">
        <ChatWorkspace
          :active="workspaceVisible"
          :mobile="workspaceMobile"
          @add-files="files=>panelRefs.get(state.activeKey)?.addFiles?.(files)"
          @session-panel-width="sessionPanelWidth = $event"
          @header-height="workspaceHeaderHeight=$event"
          @session-panel-dragging="sessionPanelDragging = $event"
          :annotation-filters="annotationFilters"
          @annotation-filters="applyAnnotationFilters"
          :wide-header="contentRect.wideHeader"
          :sessions="sessions"
          :can-read-all-sessions="canReadAllSessions"
          @sessions-read="onSessionsRead"
          :search-sessions="followed.map(row => ({...row,projectType:row.kind}))"
          :recent-closed="state.recentClosedSessions"
          @restore-closed="restoreClosedSession"
          @remove-closed-history="removeClosedHistory"
          @clear-closed-history="clearClosedHistory"
          @pane-change="workspacePane = $event"
          @context-empty="state.activeKey = ''"
          :mention-history-total="mentionHistoryTotal"
          :message-notification-total="mentionTotal"
          :project-mentions="mentionPreview"
          @browse-project-mentions="previewProject = $event"
          @select-project-mention="selectPreviewMention"
          @more-project-mentions="mentionPreview.loadMore"
          @retry-project-mentions="mentionPreview.refresh"
          :active-key="activeWindow?.conversationKey || state.activeKey"
          @project-status-updated="refreshFollowed"
          :error="followedError"
          :catalog-loading="followedLoading"
          :narrow="workspaceNarrow"
          :sidebar-open="sidebarOpen"
          :size-mode="state.workspaceSize"
          :maximized="state.workspaceMaximized"
          :session-width="workspaceNarrow ? 240 : sidebarWidth"
          :split-maximum="workspaceSplit.maximum.value"
          @split-start="workspaceSplit.start"
          @split-keydown="workspaceSplit.keyboard"
          @split-reset="workspaceSplit.reset"
          :title="activeWindow?.title || '沟通'"
          :subtitle="activeWindow?.subtitle || ''"
          :project-id="activeWindow?.projectId || ''"
          :project-type="activeWindow?.projectType || ''"
          :meta-loading="!!activeWindow?.metaLoading"
          :timeline-ready="!!activeWindow && timelineReadyWindows.has(activeWindow.key)"
          :dragging="draggingKey === '__workspace__'"
          @select="selectWorkspaceSession($event.key)"
          @open="openFollowed"
          @locate-mention="locateMention"
          @close="closeSessionGroup"
          @close-active="closeActiveSession"
          @exit-workspace="closeAllChats"
          @project-navigate="minimizeWorkspace"
          @open-multiple="multiPicker.open(state.tileMode || 'small')"
          @duplicate-window="duplicateChat(state.activeKey)"
          @minimize="minimizeWorkspace"
          @cycle-size="cycleWorkspaceSize"
          @resize="setWorkspaceSize"
          @fullscreen="openFullscreen"
          @pin="pinChat()"
          @pin-desktop="pinDesktopChat()"
          @toggle-maximize="toggleWorkspaceMaximize"
          @normal-size="normalWorkspace"
          @toggle-layout="setLayout('float')"
          @open-search="openSearch(state.activeKey)"
          @toggle-sidebar="sidebarOpen = !sidebarOpen"
          @header-mousedown="startWorkspaceDrag"
          @header-dblclick="onWorkspaceDblClick"
          @retry="refreshFollowed"
          @preference="updatePreference"
          @categories-changed="categoriesChanged"
          @contact-opened="onContactOpened"
        />
      </div>

      <!-- 会话内容是独立浮层，缩放边框也需置于其上方，避免右侧和底部被遮挡。 -->
      <div v-show="workspaceVisible && !state.workspaceMaximized && !workspaceMobile" class="chat-workspace-frame" :style="[workspaceShellStyle, { zIndex: state.workspaceZ + 2 }]">
        <WindowFrameHandles ref="workspaceFrame" :disabled="state.workspaceMaximized || workspaceMobile" :show-drag="false" @change="resizeWorkspaceRect" />
      </div>

      <div v-if="tiled" ref="tileToolbar" class="chat-tile-toolbar">
        <strong>{{ state.tileMode === 'medium' ? '中窗' : '小窗' }}平铺 · {{ tileWindows.length }}/{{ state.tileMode === 'medium' ? 3 : 6 }}</strong>
        <el-button size="small" @click="multiPicker.open(state.tileMode)">选择会话</el-button>
        <el-button size="small" @click="multiPicker.open(state.tileMode === 'small' ? 'medium' : 'small')">切换{{ state.tileMode === 'small' ? '中窗' : '小窗' }}</el-button>
        <span>Tab 下一输入框 · Shift+Tab 上一输入框</span>
        <el-button size="small" title="退出整个会话窗口，保留聊天记录" @click="closeAllChats">退出会话窗口</el-button>
        <el-button size="small" @click="exitTiling">退出多窗状态</el-button>
      </div>
      <div ref="chatWindowsRoot" :class="{ 'chat-tile-grid': tiled }" :style="tiled ? tileGridStyle : undefined" @keydown.capture="cycleComposer">
      <section
        v-for="chatWindow in state.windows"
        v-show="isChatWindowVisible(chatWindow) && !(state.layout === 'workspace' && (['topics','summary','notifications','annotation-projects','translation-projects','interpretation-projects','consultations'].includes(workspacePane) || (workspaceNarrow && sidebarOpen)))"
        :key="chatWindow.key"
        :data-chat-key="chatWindow.key"
        class="project-chat-window"
        :class="windowClass(chatWindow)"
        :style="[windowStyle(chatWindow),windowGroupStyle(chatWindow)]"
        @mousedown="onWindowMouseDown(chatWindow)"
      >
        <WindowFrameHandles v-if="state.layout!=='workspace'" :ref="el=>el?windowFrames.set(chatWindow.key,el):windowFrames.delete(chatWindow.key)" @change="rect=>resizeChatRect(chatWindow,rect)" />
        <header
          v-if="state.layout !== 'workspace'"
          class="project-chat-window__header"
          @dragover="headerFiles($event,chatWindow.key)" @drop.capture="headerFiles($event,chatWindow.key)"
          :class="{ 'project-chat-window__header--dragging': draggingKey === chatWindow.key }"
          @mousedown="startDrag($event, chatWindow)"
          @dblclick="onHeaderDblClick($event, chatWindow)"
        >
          <div class="project-chat-window__heading">
            <TranslationChatHeading v-if="chatWindow.projectType==='translation'" :project-id="chatWindow.projectId" :order-no="chatWindow.subtitle" :active="isChatWindowVisible(chatWindow) && timelineReadyWindows.has(chatWindow.key)"/>
            <div v-else class="chat-header-project-meta"><ChatProjectFields hide-translation-discussion v-if="chatWindow.projectType!=='annotation'" :order-no="chatWindow.subtitle" :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" :active="isChatWindowVisible(chatWindow) && timelineReadyWindows.has(chatWindow.key)" />
            <ChatCustomerDeadline :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" :active="isChatWindowVisible(chatWindow) && timelineReadyWindows.has(chatWindow.key)"/><ChatConversationManagers :annotation-filters="annotationFilters" @annotation-filters="applyAnnotationFilters($event,chatWindow.key)" v-if="chatWindow.projectType==='discussion'" :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" :active="isChatWindowVisible(chatWindow) && timelineReadyWindows.has(chatWindow.key)" /></div>
            <ChatOrderIdentity v-if="chatWindow.projectType==='annotation'" :title="chatWindow.title" :order-no="chatWindow.subtitle" :project-type="chatWindow.projectType" :project-id="chatWindow.projectId" :show-managers="isChatWindowVisible(chatWindow) && timelineReadyWindows.has(chatWindow.key)">
              <template v-if="chatWindow.projectType === 'annotation' && state.layout !== 'workspace'" #filters>
                <ChatAnnotationFilters v-bind="annotationFilters" @change="applyAnnotationFilters($event, chatWindow.key)" />
              </template>
            </ChatOrderIdentity>
            <div v-else-if="chatWindow.projectType!=='translation'" class="project-chat-window__title-row">
              <ChatTechnicalTaskHeading :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" :active="isChatWindowVisible(chatWindow) && timelineReadyWindows.has(chatWindow.key)"><strong :title="chatWindow.title">{{ chatWindow.title }}</strong></ChatTechnicalTaskHeading>
              <el-tag size="small" effect="plain" :type="chatWindow.projectType === 'annotation' ? 'success' : 'primary'">
                {{ chatWindow.projectType === 'discussion' ? '讨论' : chatWindow.projectType === 'direct' ? '私聊' : chatWindow.projectType === 'annotation' ? '标注' : '笔译' }}
              </el-tag>
            </div>
            <div class="project-chat-window__subtitle-row" :title="chatWindow.subtitle">
              <span v-if="chatWindow.metaLoading" class="project-chat-window__subtitle">正在加载项目信息…</span>
              <span v-else-if="chatWindow.subtitle" class="project-chat-window__subtitle" :title="chatWindow.subtitle">
                {{ chatWindow.subtitle }}
              </span>

            </div>
          </div>
          <div class="chat-header-command-row" title="横向滚动查看更多操作" @mousedown.stop>

          <div class="project-chat-window__actions">
            <ChatSessionQuickActions :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" />
            <ChatProjectStatusAction :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" :active="isChatWindowVisible(chatWindow) && timelineReadyWindows.has(chatWindow.key)" @updated="refreshFollowed" />
            <FinanceThreadList v-if="chatWindow.projectType==='discussion'&&chatWindow.title?.trim()===financeRoom" :key="chatWindow.projectId" :room="chatWindow.projectId"/>
            <ChatWorkReportEntry :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" :title="chatWindow.title" :order-no="chatWindow.subtitle" />
            <ChatTopicNavigation v-if="chatWindow.projectType !== 'discussion'" compact icon-only :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" />
            <ChatConversationMore :title="chatWindow.title" :order-no="chatWindow.subtitle" :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" :can-duplicate="['annotation','translation'].includes(chatWindow.projectType)" @duplicate="duplicateChat(chatWindow.key)" @multiple="multiPicker.open(state.tileMode || 'small')">
            <el-button v-if="!isCompactScreen" link @click="pinDesktopChat(chatWindow.key)">桌面置顶会话</el-button>
            <div :id="`chat-tools-${chatWindow.key.replaceAll(':', '-')}`" class="chat-header-session-tools" />
            <ChatConversationParticipants menu-layout v-if="['translation', 'discussion'].includes(chatWindow.projectType)" :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" />
            </ChatConversationMore>
            <el-button v-if="!isCompactScreen" link aria-label="固定小窗" title="固定当前小窗，边聊边工作" @click="pinChat(chatWindow.key)"><el-icon><ChatPinIcon /></el-icon></el-button>
            <button type="button" class="chat-session-close-btn" aria-label="关闭当前会话" title="关闭当前会话，保留聊天记录" @mousedown.stop @dblclick.stop @click.stop="closeChat(chatWindow.key)"><el-icon><CircleClose /></el-icon></button>
            <span class="chat-header-divider" />

          </div>
          </div>
          <ChatWindowControls :project-id="chatWindow.projectId" :project-type="chatWindow.projectType" :order-no="chatWindow.subtitle" @navigate="minimizeChat(chatWindow.key)" @search="openSearch(chatWindow.key)" @minimize="minimizeChat(chatWindow.key)" @maximize="maximizeChat(chatWindow.key)" @exit="closeAllChats" />
        </header>
        <div class="project-chat-window__body">
          <component
            :is="chatWindow.projectType === 'discussion' ? DiscussionConversation : chatWindow.projectType === 'direct' ? DirectChat : chatWindow.projectType === 'annotation' ? AnnotationGroupChat : ProjectChatPanel"
            :ref="(el) => setPanelRef(chatWindow.key, el)"
            :project-id="chatWindow.projectId"
            :access-pending="chatWindow.accessConfirmed === false"
            :catalog-visible="catalogKeys.has(chatWindow.conversationKey || chatWindow.key)"
            :room-title="chatWindow.title"
            :target-message-id="chatWindow.targetMessageId"
            :target-message-seq="chatWindow.targetMessageSeq"
            :project-type="chatWindow.projectType"
            :active="isChatWindowVisible(chatWindow) && !(state.layout === 'workspace' && ['topics','summary','notifications','annotation-projects','translation-projects','interpretation-projects','consultations'].includes(workspacePane))"
            :history-placement="historyPlacement(chatWindow)"
            :toolbar-menu="true" :toolbar-target="state.layout === 'workspace' ? '#chat-workspace-session-tools' : `#chat-tools-${chatWindow.key.replaceAll(':', '-')}`"
            conversation-mode
            compact
            :text-only="chatWindow.projectType === 'annotation'"
            :always-enabled="chatWindow.projectType === 'annotation'"
            @unread="incrementUnread(chatWindow.key)"
            @timeline-ready="ready => setTimelineReady(chatWindow.key, ready)"
            @access-confirmed="chatWindow.accessConfirmed = true"
          >
            <template v-if="chatWindow.projectType === 'annotation' && mentionSession(chatWindow).mentionHistoryCount" #mention-navigation>
              <ProjectMentionCorner :ref="el => setMentionRef(chatWindow.key, el)" :session="mentionSession(chatWindow)"
                :selected="state.activeKey === chatWindow.key" :locate="id => panelRefs.get(chatWindow.key)?.locate?.(id)"
                :cancel-locate="() => panelRefs.get(chatWindow.key)?.cancelLocate?.()" @activate="focusChat(chatWindow.key)" />
            </template>
          </component>
          <FinanceThreadPane v-if="chatWindow.projectType==='discussion'&&chatWindow.title?.trim()===financeRoom"
            :key="chatWindow.projectId" :room="chatWindow.projectId" :target="chatWindow.targetMessageId" :notice-id="chatWindow.threadNoticeId" :seq="chatWindow.targetMessageSeq"
            :active="isChatWindowVisible(chatWindow)&&!(state.layout==='workspace'&&workspacePane!=='messages')"/>
        </div>
      </section>
      </div>
      <ChatMultiWindowPicker ref="multiPicker" :sessions="sessions" />

      <div v-if="minimizedTaskRows.length || hasExtraTasks" class="project-chat-dock__taskbar" :style="{zIndex:taskbarZ}">
        <ChatMinimizedTasks v-if="minimizedTaskRows.length" :tasks="minimizedTaskRows" :mode="state.taskbarMode" :keep-count="state.taskbarVisibleCount" :appearance="state.taskbarAppearance" :z-index="taskbarZ" @restore="activateTaskbar" @locate="locateTaskMention" @close="closeMinimizedTask" @display="setTaskbarDisplay" @appearance="setTaskbarAppearance" @close-all="closeAllTaskbars"/>
        <slot name="tasks" />
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { chatTabTitle } from '@/utils/chatTabTitle'
import { subscribe } from '@/utils/realtimeSocket'
import { invalidatePreview } from '@/utils/chatLocal'
import { useFilterSession } from '@/composables/useFilterSession'


import './chatBusinessTheme.css'
import ChatOrderIdentity from './ChatOrderIdentity.vue'
import ChatMinimizedTasks from './ChatMinimizedTasks.vue'
import ChatAnnotationFilters from './ChatAnnotationFilters.vue'
import ChatMultiWindowPicker from './ChatMultiWindowPicker.vue'
import { chatTileLayout } from '@/utils/chatTiling'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { createChatFirstScreenTracker } from '@/utils/chatFirstScreen'
import { ChatDotRound, CircleClose, Search } from '@element-plus/icons-vue'
import ProjectChatPanel from '@/components/ProjectChatPanel.vue'
import { chatRequest } from '@/api/projectChat'
import { filterClosedSessions, mentionUnreadCount, firstUnreadMentionSession } from '@/utils/chatSessionList'
import { ElMessage } from 'element-plus'
import {openDesktopChat} from '@/utils/chatDesktopWindow'
import DirectChat from './DirectChat.vue'
import ChatCustomerDeadline from './ChatCustomerDeadline.vue'
import ChatConversationManagers from './ChatConversationManagers.vue'
import TranslationChatHeading from './TranslationChatHeading.vue'
import {handleChatHeaderFiles} from '@/utils/chatFileDrop'
import ChatProjectFields from './ChatProjectFields.vue'
import ChatTechnicalTaskHeading from './ChatTechnicalTaskHeading.vue'
import DiscussionConversation from './DiscussionConversation.vue'
import ChatConversationMore from './ChatConversationMore.vue'
import FinanceThreadList from './FinanceThreadList.vue'
import FinanceThreadPane from './FinanceThreadPane.vue'
import {financeRoom} from '@/utils/financeThreads'
import ChatWorkReportEntry from './ChatWorkReportEntry.vue'
import ChatProjectStatusAction from './ChatProjectStatusAction.vue'
import ChatSessionQuickActions from './ChatSessionQuickActions.vue'
import {chatGroupStyle} from '@/utils/chatGroupColors'
import {useChatSessionCategories} from '@/composables/useChatSessionCategories'
import ChatPinIcon from './ChatPinIcon.vue'
import AnnotationGroupChat from '@/components/chat/AnnotationGroupChat.vue'
import { useChatWorkspaceSplit } from '@/composables/useChatWorkspaceSplit'
import ChatWorkspace from '@/components/chat/ChatWorkspace.vue'
import AnnotationChatInbox from './AnnotationChatInbox.vue'
import ChatWindowControls from './ChatWindowControls.vue'
import ChatConversationParticipants from './ChatConversationParticipants.vue'
import ProjectMentionCorner from './ProjectMentionCorner.vue'
import { useChatMentions } from '@/composables/useChatMentions'
import ChatTopicNavigation from './ChatTopicNavigation.vue'
import { useAnnotationFollowed } from '@/composables/useAnnotationFollowed'
import { useChatNotifications } from '@/composables/useChatNotifications'
import WindowFrameHandles from '@/components/common/WindowFrameHandles.vue'
import {
  isChatWindowVisible,
  resolveChatSize,
  useProjectChatDock,
} from '@/composables/useProjectChatDock'

defineProps({ hasExtraTasks: { type: Boolean, default: false } })
const {categories:colorCategories}=useChatSessionCategories()
function windowGroupStyle(row){return chatGroupStyle({...row,...followed.value.find(item=>item.key===(row.conversationKey||row.key))},colorCategories.items)}
useChatNotifications()

const {
  state,
  getMinimizedTasks,restoreMinimizedTask,closeMinimizedTask,closeAllTaskbars,setTaskbarDisplay,setTaskbarAppearance,minimizeSingleChat,
  exitTiling,
  duplicateChat,
  openChat,
  closeChat,
  closeSessionEntry,
  revealSession,
  restoreClosedSession,
  removeClosedHistory,
  clearClosedHistory,
  syncClosedSessionCatalog,
  closeWorkspaceSession,
  closeAllChats,
  minimizeChat,
  restoreChat,
  focusChat,
  focusWorkspace,
  pinChat,
  setPosition,
  setFloatRect,
  setWorkspacePosition,
  clampAllPositions,
  incrementUnread,
  setSize,
  setWorkspaceSize,
  openFullscreen,
  toggleQuickSize,
  cycleWorkspaceSize,
  toggleWorkspaceMaximize,
  setLayout,
  selectSession,
  setManualUnread,
  minimizeWorkspace,
  restoreWorkspace,
  ensurePreferences,
} = useProjectChatDock()
const { sessions: followed, canReadAllSessions, mentionTotal, mentionHistoryTotal, annotationMentionCounts, error: followedError, loading: followedLoading,
  refresh: refreshFollowed, updatePreferences: updateSessionPreferences } = useAnnotationFollowed()
watch(followed, syncClosedSessionCatalog, { immediate: true })

const COMPACT_SCREEN_WIDTH = 768
const workspaceRect=computed({get:()=>state.workspaceRect,set:value=>{state.workspaceRect=value}})
const workspaceFrame=ref(),windowFrames=new Map()
function resizeWorkspaceRect(rect){focusWorkspace();workspaceRect.value=rect;state.workspaceX=rect.x;state.workspaceY=rect.y}
function resizeChatRect(chat,rect){if(tiled.value)state.tileMode='';focusChat(chat.key);setFloatRect(chat.key,rect)}
function normalWorkspace(){const active=state.activeKey;workspaceRect.value=null;if(state.workspaceMaximized)toggleWorkspaceMaximize();else setWorkspaceSize(state.workspaceSize);if(state.layout==='float'&&active)restoreChat(active)}
watch(()=>state.workspaceMaximized,()=>{workspaceRect.value=null})
watch(()=>state.workspaceSize,()=>{workspaceRect.value=null})
const isCompactScreen = ref(false)
const viewportSize = ref({ width: window.innerWidth, height: window.innerHeight })
const multiPicker = ref(null)
async function pinDesktopChat(key=state.activeKey){
  const chat=state.windows.find(item=>item.key===key)
  if(!chat)return
  try{await openDesktopChat({...chat,width:state.latestFloatRect?.width,height:state.latestFloatRect?.height,onAnnotationFilters:filters=>applyAnnotationFilters(filters,chat.key),onMinimize:()=>{if(!state.minimizedTasks.some(task=>task.keys.includes(chat.key)))minimizeSingleChat(chat.key)}})}
  catch(error){ElMessage.warning(error.message||'桌面置顶窗口未能打开，请重试')}
}
const minimizedTaskRows=computed(()=>getMinimizedTasks().map(task=>{
  const keys=new Set(task.keys.map(key=>state.windows.find(row=>row.key===key)).filter(Boolean).map(row=>row.conversationKey||row.key))
  const rows=sessions.value.filter(row=>keys.has(row.key))
  return {...task,mentionUnread:mentionUnreadCount(rows),mentionTarget:firstUnreadMentionSession(rows)}
}))
const taskbarZ=computed(()=>Math.max(state.workspaceZ,...state.windows.map(item=>item.zIndex||0))+1)
const tiled = computed(() => state.layout === 'float' && !!state.tileMode)
const tileToolbar=ref(null),tileToolbarHeight=ref(48)
let tileToolbarObserver
watch(tileToolbar,element=>{
  tileToolbarObserver?.disconnect()
  if(!element)return
  const measure=()=>{tileToolbarHeight.value=Math.ceil(element.getBoundingClientRect().height)}
  measure();tileToolbarObserver=new ResizeObserver(measure);tileToolbarObserver.observe(element)
},{flush:'post'})
const tileWindows = computed(() => state.windows.filter(item => !item.minimized && item.accessConfirmed !== false))
const tileGridStyle = computed(() => {
  const layout = chatTileLayout(tileWindows.value.length, state.tileMode, viewportSize.value.width, viewportSize.value.height)
  return { top:`${tileToolbarHeight.value}px`,gridTemplateColumns: `repeat(${layout.columns}, minmax(0, ${layout.maxWidth}px))`, gridTemplateRows:`repeat(${layout.rows}, minmax(0, 1fr))` }
})
function cycleComposer(event) {
  if (event.key !== 'Tab' || event.ctrlKey || event.altKey || event.metaKey || event.isComposing || state.layout !== 'float') return
  const selector = '.group-composer textarea, .chat-composer--conversation textarea, .discussion-chat__composer textarea, .chat-composer--conversation [contenteditable="true"]'
  const currentInput = event.target.matches(selector) ? event.target : event.target.closest?.(selector)
  if (!currentInput) return
  const root = event.currentTarget
  const inputs = [...root.querySelectorAll(selector)].filter(input => !input.disabled && input.getBoundingClientRect().width > 0 && input.closest('.project-chat-window')?.style.display !== 'none')
  if (inputs.length < 2) return
  event.preventDefault(); event.stopPropagation()
  const current = inputs.indexOf(currentInput), next = inputs[(current + (event.shiftKey ? -1 : 1) + inputs.length) % inputs.length]
  focusChat(next.closest('.project-chat-window').dataset.chatKey)
  next.focus({ preventScroll: true }); next.scrollIntoView({ block: 'nearest', inline: 'nearest' })
}
const draggingKey = ref('')
const workspacePane = ref('messages')
const sidebarOpen = ref(true)
function activateTaskbar(id){workspacePane.value='messages';sidebarOpen.value=false;restoreMinimizedTask(id)}
function locateTaskMention(task){
  activateTaskbar(task.id)
  if(task.mentionTarget?.messageId)locateMention(task.mentionTarget)
}
const annotationFilters = ref({ mine: false, statuses: [] })
useFilterSession("components/chat/ProjectChatDock.vue", { annotationFilters })

watch(() => !state.workspaceOpened && !state.windows.length, closed => {
  if (closed) annotationFilters.value = { mine: false, statuses: [] }
})
function applyAnnotationFilters(filters, chatKey) {
  if (chatKey) maximizeChat(chatKey)
  sidebarOpen.value = true
  annotationFilters.value = {
    mine: filters.mine ?? annotationFilters.value.mine,
    statuses: [...(filters.statuses ?? annotationFilters.value.statuses)],
  }
}
const panelRefs = new Map()
const mentionRefs = new Map()
const setMentionRef = (key, el) => { if (el) mentionRefs.set(key, el); else mentionRefs.delete(key) }
const previewProject = ref(null)
const previewQuery = useChatMentions(ref(''), computed(() => !!previewProject.value), computed(() => ({
  projectType: previewProject.value?.projectType, projectId: previewProject.value?.projectId,
})))
const mentionPreview = reactive({ project: previewProject, ...previewQuery })
const catalogKeys = computed(() => new Set(followed.value.map(row => row.key)))
const mentionSession = chatWindow => sessions.value.find(row => row.key === (chatWindow.conversationKey || chatWindow.key)) || chatWindow
async function selectPreviewMention(item) {
  const key = openChat({ projectId: item.projectId, projectType: item.projectType, title: item.title, subtitle: item.subtitle })
  if (workspaceNarrow.value) sidebarOpen.value = false
  await nextTick()
  if (state.activeKey === key) await mentionRefs.get(key)?.select(item)
}

const timelineReadyWindows = reactive(new Set())
function setTimelineReady(key, ready) {
  if (ready) timelineReadyWindows.add(key)
  else timelineReadyWindows.delete(key)
}
watch(() => state.windows.map(row => row.key), keys => {
  for (const key of timelineReadyWindows) if (!keys.includes(key)) timelineReadyWindows.delete(key)
})
const setPanelRef = (key, el) => {
  if (el) panelRefs.set(key, el)
  else panelRefs.delete(key)
}

const workspaceNarrow = computed(() => viewportSize.value.width < 640 || (!state.workspaceMaximized && workspaceRect.value?.width || resolveChatSize(state.workspaceMaximized ? 'maximized' : state.workspaceSize).width) < 640)
// 手机视口：会话窗口铺满屏幕，列表与会话分两级页面显示。
const workspaceMobile = computed(() => viewportSize.value.width < 640)
const MOBILE_CHAT_HEADER = 52
function closeActiveSession() {
  closeWorkspaceSession()
  if (workspaceMobile.value) sidebarOpen.value = true
}
const workspaceVisible = computed(() => (
  state.layout === 'workspace'
  && !state.workspaceMinimized
  && (state.workspaceOpened || state.windows.length > 0)
))
const showWorkspaceTask = computed(() => (
  state.layout === 'workspace'
  && state.workspaceMinimized
  && (state.workspaceOpened || state.windows.length > 0)
))
const minimizedWindows = computed(() => (
  state.layout !== 'workspace'
    ? state.windows.filter(item => item.minimized && (!state.pinnedKey || state.pinnedKey === item.key))
    : []
))
const sessionPanelDragging = ref(false)
const workspaceSplitRoot = ref(null)
const workspaceSplit = useChatWorkspaceSplit(workspaceSplitRoot, workspaceVisible, workspaceNarrow, computed(() => state.workspaceMaximized),{reservedWidth:()=>sessionPanelWidth.value})
const sidebarWidth = computed(() => !workspaceVisible.value || workspaceNarrow.value ? 0 : workspaceSplit.width.value)
const activeWindow = computed(() => state.windows.find(item => item.key === state.activeKey && item.accessConfirmed !== false) || null)
const workspaceTaskTitle=computed(()=>activeWindow.value?.title||'会话')
const sessions = computed(() => {
  const rows = followed.value.map(s => ({ ...s, projectType: s.kind, opened: state.windows.some(w => (w.conversationKey || w.key) === s.key) }))
  for (const item of state.windows) {
    if (item.accessConfirmed === false) continue
    const conversationKey = item.conversationKey || item.key
    if (!rows.some(s => s.key === conversationKey)) rows.push({ ...item, key: conversationKey, opened: true })
  }
  const counts = new Map(annotationMentionCounts.value.map(item => [String(item.projectId), item.count]))
  // 先保持现有目录范围，再补充个人提及信息；历史提及不能把未关注项目带入目录。
  return filterClosedSessions(rows.map(row => ({ ...row, manualUnread: Boolean(state.manualUnreadKeys?.includes(row.key)), mentionHistoryCount: row.mentionHistoryCount ?? (row.projectType === 'annotation' ? counts.get(String(row.projectId)) || 0 : 0) })), state.closedSessionKeys)
})
function closeSessionGroup(session) {
  closeSessionEntry(session)
}
// A closed window cannot merge edits. Drop its snapshot before it can be reopened.
let stopInvalidation = []
onMounted(() => {
  stopInvalidation = ['chat_message_edited', 'chat_remote_message_changed', 'chat_sessions_changed',
    'annotation_chat_changed', 'direct_chat_changed'].map(type => subscribe(type, event => {
    if (!event.projectId || (type !== 'chat_message_edited' && !['edit', 'recall', 'delete'].includes(event.kind))) return
    const kind = event.projectType || type.split('_')[0]
    invalidatePreview(kind + ':' + event.projectId)
  }))
})
onBeforeUnmount(() => stopInvalidation.forEach(stop => stop()))

function onChatAccessGranted(event) {
  const key = `${event.detail.projectType}:${event.detail.projectId}`
  state.windows.filter(row => (row.conversationKey || row.key) === key).forEach(item => { item.accessConfirmed = true })
}
function onChatAccessDenied(event) {
  const key = `${event.detail.projectType}:${event.detail.projectId}`
  const matches = state.windows.filter(row => (row.conversationKey || row.key) === key)
  const deniedActive = matches.some(item => item.key === state.activeKey)
  for (const item of matches) closeChat(item.key, { recordRecent: false, removeBar:true })
  if (deniedActive) { state.activeKey = ''; ElMessage.error('该会话不可访问或已删除，请选择其他会话') }
  state.recentClosedSessions = state.recentClosedSessions.filter(item => !(item.sessionKeys || [item.key]).includes(key))
  refreshFollowed()
}
onMounted(() => {
  window.addEventListener('chat-conversation-access-granted', onChatAccessGranted)
  window.addEventListener('chat-conversation-access-denied', onChatAccessDenied)
})
onBeforeUnmount(() => {
  window.removeEventListener('chat-conversation-access-granted', onChatAccessGranted)
  window.removeEventListener('chat-conversation-access-denied', onChatAccessDenied)
})
function onSessionsRead() {
  const keys = state.manualUnreadKeys
  if (keys.length) setManualUnread({ key: keys[0], catalogKeys: keys }, false)
  void refreshFollowed({ immediate: true, force: true })
}
async function markSessionRead(session) {
  const userId = localStorage.getItem('user_id')
  const targets = session.variants?.length ? session.variants : [session]
  const failures = []
  for (const target of targets) {
    if (userId !== localStorage.getItem('user_id')) return
    if (Number(target.unread) > 0 || Number(target.mentionUnread) > 0) {
      const path = target.projectType === 'discussion' ? `discussions/${target.projectId}` : `sessions/${target.projectType}/${target.projectId}`
      try {
        const result = await chatRequest(`${path}/preferences`, { method: 'put', data: { markRead: true } })
        if (userId !== localStorage.getItem('user_id')) return
        void updateSessionPreferences(target, result, { markRead: true })
      } catch (error) {
        failures.push(`${target.subtitle || target.title}：${error.detail || error.message || '标为已读失败'}`)
        continue
      }
    }
    setManualUnread(target, false)
  }
  if (failures.length) ElMessage.error(failures.join('、'))
  else ElMessage.success(targets.length > 1 ? '关联订单均已标为已读' : '已标为已读')
}
async function updatePreference({ session, data }) {
  if (data?.markUnread) {
    setManualUnread(session, true)
    ElMessage.success('已标为未读，可在“未读”筛选中快速定位')
    return
  }
  if (data?.markRead) return markSessionRead(session)
  try {
    const result = await chatRequest(session.projectType === 'discussion' ? `discussions/${session.projectId}/preferences` : `sessions/${session.projectType}/${session.projectId}/preferences`, { method: 'put', data })
    const key = session.key || `${session.projectType}:${session.projectId}`
    if (result?.pinned === true || (result?.pinned === undefined && data?.pinned === true)) revealSession({ key })
    state.windows.filter(row => (row.conversationKey || row.key) === key).forEach(item => {
      if (typeof result?.pinned === 'boolean') item.pinned = result.pinned
      else if (typeof data?.pinned === 'boolean') item.pinned = data.pinned
      if (typeof result?.starred === 'boolean') item.starred = result.starred
      else if (typeof data?.starred === 'boolean') item.starred = data.starred
    })
    void updateSessionPreferences(session, result)
    if (typeof data?.pinned === 'boolean') ElMessage.success(data.pinned ? '已置顶会话' : '已取消置顶')
    else if (typeof data?.starred === 'boolean') ElMessage.success(data.starred ? '已加入收藏夹' : '已取消收藏')
  }
  catch (e) { ElMessage.error(e.detail || e.message || '更新会话偏好失败') }
}
function categoriesChanged(change) {
  if (change?.key) {
    const opened = state.windows.find(row => row.key === change.key)
    if (opened) opened.categoryIds = change.categoryIds
  }
  refreshFollowed()
}
const chatTabOpen = computed(() => workspaceVisible.value || showWorkspaceTask.value || state.windows.length > 0)
function updateTitle() {
  const title = chatTabTitle(document.title, chatTabOpen.value, mentionTotal.value && !document.hasFocus())
  if (title !== document.title) document.title = title
}
watch([mentionTotal, chatTabOpen], updateTitle)
const route = useRoute()
watch(() => route.fullPath, () => nextTick(updateTitle))
watch(() => state.workspaceOpened && !state.workspaceMinimized, visible => {
  if (visible && !followed.value.length) void refreshFollowed({ immediate: true })
})
onMounted(() => { updateTitle(); window.addEventListener('focus', updateTitle); window.addEventListener('blur', updateTitle) })
onBeforeUnmount(() => { window.removeEventListener('focus', updateTitle); window.removeEventListener('blur', updateTitle); document.title = chatTabTitle(document.title, false, false) })
const workspaceUnread = computed(() => mentionUnreadCount(sessions.value))
const workspaceFrameMode = computed(() => (state.workspaceMaximized ? 'maximized' : state.workspaceSize))
const workspaceShellStyle = computed(() => {
  // 视口变化也须使尺寸计算失效，不能只依赖窗口档位。
  void viewportSize.value
  if (workspaceMobile.value) return { left: '0', top: '0', width: '100vw', height: '100dvh', zIndex: state.workspaceZ }
  const size = !state.workspaceMaximized && workspaceRect.value || resolveChatSize(workspaceFrameMode.value)
  return {
    left: `${state.workspaceX}px`,
    top: `${state.workspaceY}px`,
    width: `${size.width}px`,
    height: `${size.height}px`,
    zIndex: state.workspaceZ + (sessionPanelDragging.value ? 1 : 0),
  }
})
const sessionPanelWidth = ref(0)
const workspaceHeaderHeight=ref(0)
const contentRect = computed(() => {
  void viewportSize.value
  const size = !state.workspaceMaximized && workspaceRect.value || resolveChatSize(workspaceFrameMode.value)
  const side = sessionPanelWidth.value + sidebarWidth.value + (state.workspaceMaximized && !workspaceNarrow.value ? 64 : 0)
  const width = Math.max(160, size.width - side)
  const wideHeader = width >= 840
  const headerHeight = workspaceHeaderHeight.value || (wideHeader ? 98 : 162)
  return {
    x: state.workspaceX + side,
    y: state.workspaceY + headerHeight,
    width,
    height: Math.max(160, size.height - headerHeight),
    wideHeader,
  }
})

const historyPlacement = chatWindow => {
  const mode = state.layout === 'workspace' ? workspaceFrameMode.value : chatWindow.sizeMode
  return mode === 'large' || mode === 'maximized' ? 'side' : 'overlay'
}
const frameSize = chatWindow => {
  if (state.layout !== 'workspace') return chatWindow.sizeMode || 'small'
  return state.workspaceMaximized ? 'large' : state.workspaceSize
}
const windowClass = chatWindow => ({
  'project-chat-window--solo': !tiled.value && isCompactScreen.value && state.layout !== 'workspace',
  'project-chat-window--embedded': state.layout === 'workspace',
  'project-chat-window--pinned': state.layout === 'float' && state.pinnedKey === chatWindow.key,
  'project-chat-window--immersive': state.workspaceMaximized && state.layout === 'workspace',
  [`project-chat-window--${frameSize(chatWindow)}`]: true,
})

const openSearch = (key) => {
  if (!key) return
  focusChat(key)
  panelRefs.get(key)?.openSearch?.()
}

const maximizeChat = (key) => {
  focusChat(key)
  openFullscreen()
}
const headerFiles=(event,key)=>handleChatHeaderFiles(event,files=>panelRefs.get(key)?.addFiles?.(files))

const chatWindowsRoot = ref(null)
const firstScreen = createChatFirstScreenTracker(() => chatWindowsRoot.value)
watch(() => state.activeKey, firstScreen.cancelUnless)
onBeforeUnmount(firstScreen.cancel)

const openFollowed = (session) => {
  const start = performance.now()
  openChat({
    projectId: session.projectId,
    projectType: session.projectType,
    title: session.title,
    subtitle: session.subtitle,
    projectStatus: session.projectStatus,
  })
  if (workspaceNarrow.value) sidebarOpen.value = false
  firstScreen.start(state.activeKey, session.projectType, start)
}

const selectWorkspaceSession = (key) => {
  const start = performance.now()
  selectSession(key)
  if (workspaceNarrow.value) sidebarOpen.value = false
  const selected = state.windows.find(row => row.key === state.activeKey)
  if (selected) firstScreen.start(selected.key, selected.projectType, start)
}

const locateMention = async (item) => {
  openChat({ projectId: item.projectId, projectType: item.projectType,
    title: item.title, subtitle: item.subtitle, messageId: item.messageId, threadNoticeId:item.locateThreadNoticeId || '' })
  if (workspaceNarrow.value) sidebarOpen.value = false
}

const onContactOpened = () => {
  if (workspaceNarrow.value) sidebarOpen.value = false
}

const windowStyle = (chatWindow) => {
  if (tiled.value) return { position: 'relative', left: 'auto', top: 'auto', width: '100%', height: '100%', maxWidth: 'none', maxHeight: 'none', minWidth: '0', zIndex: 1 }
  if (state.layout === 'workspace') {
    if (workspaceMobile.value) {
      return { left: '0', top: `${MOBILE_CHAT_HEADER}px`, width: '100vw', height: `calc(100dvh - ${MOBILE_CHAT_HEADER}px)`, maxWidth: 'none', maxHeight: 'none', zIndex: state.workspaceZ, borderRadius: '0' }
    }
    const rect = contentRect.value
    return {
      left: `${rect.x}px`,
      top: `${rect.y}px`,
      width: `${rect.width}px`,
      height: `${rect.height}px`,
      zIndex: state.workspaceZ,
      borderRadius: state.workspaceMaximized ? '0' : (sidebarWidth.value ? '0 0 12px 0' : '0 0 12px 12px'),
    }
  }
  if(chatWindow.floatRect){const r=chatWindow.floatRect;return {left:`${r.x}px`,top:`${r.y}px`,width:`${r.width}px`,height:`${r.height}px`,zIndex:chatWindow.zIndex,position:'fixed',boxSizing:'border-box',maxWidth:'none',maxHeight:'none'}}
  if (isCompactScreen.value) return { zIndex: chatWindow.zIndex }
  const size = resolveChatSize(chatWindow.sizeMode || 'small')
  return {
    left: `${chatWindow.x}px`,
    top: `${chatWindow.y}px`,
    width: `${size.width}px`,
    height: `${size.height}px`,
    zIndex: chatWindow.zIndex,
  }
}

const dragState = { key: '', offsetX: 0, offsetY: 0, moved: false }

const handleDragMove = (event) => {
  if (!dragState.key) return
  if (Math.abs(event.movementX) + Math.abs(event.movementY) > 0) dragState.moved = true
  if (dragState.key === '__workspace__') {
    setWorkspacePosition(event.clientX - dragState.offsetX, event.clientY - dragState.offsetY)
    return
  }
  setPosition(dragState.key, event.clientX - dragState.offsetX, event.clientY - dragState.offsetY)
}

const stopDrag = () => {
  dragState.key = ''
  draggingKey.value = ''
  window.removeEventListener('mousemove', handleDragMove)
  window.removeEventListener('mouseup', stopDrag)
}

const beginDrag = (event, key, originX, originY) => {
  event.preventDefault()
  dragState.key = key
  dragState.offsetX = event.clientX - originX
  dragState.offsetY = event.clientY - originY
  dragState.moved = false
  draggingKey.value = key
  window.addEventListener('mousemove', handleDragMove)
  window.addEventListener('mouseup', stopDrag)
}

// 仅标题栏空白区域作为拖拽手柄；项目名、订单号和按钮保留文字选择与点击。
const startDrag = (event, chatWindow) => {
  if (tiled.value) return
  if (isCompactScreen.value || event.button !== 0) return
  if (event.target.closest('.project-chat-window__heading, .project-chat-window__actions, button, a')) return
  focusChat(chatWindow.key)
  windowFrames.get(chatWindow.key)?.start(event)
}

const startWorkspaceDrag = (event) => {
  if (isCompactScreen.value || state.workspaceMaximized || event.button !== 0) return
  if (event.target.closest('.chat-workspace__heading, .chat-workspace__actions, button, a, input')) return
  focusWorkspace()
  workspaceFrame.value?.start(event)
}

const onHeaderDblClick = (event, chatWindow) => {
  if (isCompactScreen.value || dragState.moved) return
  if (event.target.closest('.project-chat-window__heading, .project-chat-window__actions, button, a')) return
  toggleQuickSize(chatWindow.key)
}

const onWorkspaceDblClick = (event) => {
  if (dragState.moved) return
  if (event.target.closest('.chat-workspace__heading, .chat-workspace__actions, button, a, input')) return
  if (state.workspaceMaximized) toggleWorkspaceMaximize()
  else cycleWorkspaceSize()
}

const onWindowMouseDown = (chatWindow) => {
  if (state.layout === 'workspace') focusWorkspace()
  else focusChat(chatWindow.key)
}

// 小屏幕只保留最近使用的会话展开，其余自动最小化。工作区模式按当前会话显示，不改各窗口的最小化标记。
const enforceSoloWindow = () => {
  if (tiled.value) return
  if (!isCompactScreen.value || state.layout === 'workspace') return
  const expanded = state.windows
    .filter(item => !item.minimized)
    .sort((left, right) => right.lastActiveOrder - left.lastActiveOrder)
  expanded.slice(1).forEach((item) => minimizeSingleChat(item.key))
}

const syncViewportState = () => {
  viewportSize.value = { width: window.innerWidth, height: window.innerHeight }
  isCompactScreen.value = (Number(window.innerWidth) || 0) < COMPACT_SCREEN_WIDTH
  clampAllPositions()
  enforceSoloWindow()
}

const onBusinessDialogOpened = (event) => {
  if (state.layout !== 'float' || !state.pinnedKey) return
  const overlay = event.detail?.element?.closest?.('.el-overlay')
  focusChat(state.pinnedKey, overlay ? Number(window.getComputedStyle(overlay).zIndex) : 0)
}

watch(() => state.windows.length, () => {
  enforceSoloWindow()
})
watch(workspaceNarrow, (narrow) => {
  if (narrow) sidebarOpen.value = workspaceMobile.value && !state.activeKey
}, { immediate: true })
watch(workspaceVisible, (visible) => {
  if (visible && workspaceMobile.value) sidebarOpen.value = !state.activeKey
})
watch(() => state.activeKey, (key) => {
  if (!key && workspaceMobile.value) sidebarOpen.value = true
})

onMounted(() => {
  ensurePreferences()
  syncViewportState()
  window.addEventListener('resize', syncViewportState)
  document.addEventListener('app-dialog-opened', onBusinessDialogOpened)
})

onBeforeUnmount(() => {
  tileToolbarObserver?.disconnect()
  stopDrag()
  window.removeEventListener('resize', syncViewportState)
  document.removeEventListener('app-dialog-opened', onBusinessDialogOpened)
  closeAllTaskbars()
  state.preferencesReady=false
})
</script>

<style src="./chatTokens.css" />

<style scoped>
.project-chat-dock {
  position: fixed;
  inset: 0;
  z-index: 2100;
  pointer-events: none;
}

.chat-workspace-shell {
  position: fixed;
  display: flex;
  overflow: hidden;
  border-radius: 12px;
  outline: 1px solid var(--el-border-color);
  background: var(--el-bg-color);
  box-shadow: 0 12px 32px rgb(15 23 42 / 16%);
  pointer-events: auto;
}

.chat-workspace-frame {
  position: fixed;
  pointer-events: none;
}

.chat-workspace-shell--maximized {
  border-radius: 0;
  outline: 0;
}

.chat-workspace-shell--mobile {
  border-radius: 0;
  outline: 0;
  box-shadow: none;
}

/* 持续的提及提醒也必须避开全屏标题栏，确保还原、最小化、关闭始终可点击。 */
:global(body:has(.project-chat-dock--immersive) .el-notification) {
  margin-top: 52px;
  max-height: calc(100vh - 88px);
  overflow-y: auto;
}

.project-chat-window--immersive :deep(.group-timeline),
.project-chat-window--immersive :deep(.chat-conversation),
.project-chat-window--immersive :deep(.discussion-chat__timeline) {
  padding: 18px 26px;
  background: var(--chat-stage-bg, #f4f6f9);
}

.project-chat-window--immersive :deep(.group-composer),
.project-chat-window--immersive :deep(.chat-composer--conversation),
.project-chat-window--immersive :deep(.discussion-chat__composer) {
  margin: 10px 24px 16px;
  padding: 10px 14px;
}

.project-chat-window--immersive :deep(.group-composer textarea) {
  box-shadow: none;
}

.project-chat-window {
  position: fixed;
  display: flex;
  max-width: calc(100vw - 16px);
  max-height: calc(100vh - 16px);
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--el-border-color);
  border-radius: 12px;
  background: var(--el-bg-color);
  box-shadow: 0 12px 32px rgb(15 23 42 / 16%);
  pointer-events: auto;
}

.project-chat-window--embedded {
  border: 0;
  box-shadow: none;
}

.project-chat-window__header {
  display: flex;
  min-height: 52px;
  padding: 8px 8px 8px 14px;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  border-bottom: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-light);
  cursor: grab;
  user-select: none;
}

.project-chat-window__header--dragging {
  cursor: grabbing;
}

.project-chat-window__heading {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 2px;
  cursor: text;
  user-select: text;
}

.project-chat-window__title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.project-chat-window__heading strong,
.project-chat-window__subtitle {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-chat-window__subtitle-row {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 12px;
}

.project-chat-window__subtitle-row .project-chat-window__subtitle,
.project-chat-window__title-row strong {
  min-width: 0;
}

.project-chat-window__title-row .el-tag {
  flex-shrink: 0;
}

.project-chat-window__subtitle {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.project-chat-window__actions {
  display: flex;
  flex: none;
  align-items: center;
}

.project-chat-window__actions .el-button + .el-button {
  margin-left: 2px;
}

.project-chat-window__body {
  display: flex;
  min-height: 0;
  flex: 1;
  flex-direction: column;
}

.project-chat-window--medium :deep(.group-bubble),
.project-chat-window--medium :deep(.chat-conversation-item__main) {
  max-width: min(640px, 88%);
}

.project-chat-window--large :deep(.group-bubble),
.project-chat-window--large :deep(.chat-conversation-item__main) {
  max-width: min(760px, 78%);
}

.project-chat-window--medium :deep(.group-file .el-image) {
  max-width: 360px;
  max-height: 240px;
}

.project-chat-window--large :deep(.group-file .el-image) {
  max-width: 480px;
  max-height: 320px;
}

.project-chat-window--medium :deep(.message-attachment),
.project-chat-window--medium :deep(.message-attachment img) {
  width: 180px;
  height: 128px;
}

.project-chat-window--large :deep(.message-attachment),
.project-chat-window--large :deep(.message-attachment img) {
  width: 240px;
  height: 160px;
}

.project-chat-dock__taskbar {
  position: fixed;
  right: 16px;
  bottom: 12px;
  display: flex;
  max-width: calc(100vw - 32px);
  justify-content: flex-end;
  gap: 8px;
  pointer-events: auto;
}

.project-chat-dock__chat-tasks {
  display: flex;
  min-width: 0;
  gap: 8px;
  overflow-x: auto;
}

.project-chat-task,
:slotted(.floating-dock-task) {
  display: inline-flex;
  flex-shrink: 0;
  max-width: 248px;
  height: 34px;
  padding: 0 12px;
  align-items: center;
  gap: 6px;
  border: 1px solid #cbd5e1;
  border-radius: 17px;
  color: var(--color-primary-hover, #1e293b);
  background: rgba(255, 255, 255, 0.96);
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.1);
  backdrop-filter: blur(6px);
  font-size: 12.5px;
  cursor: pointer;
  transition: border-color .14s ease, box-shadow .14s ease, transform .14s ease;
}

.project-chat-task:hover,
:slotted(.floating-dock-task:hover) {
  border-color: var(--color-primary, #334155);
  box-shadow: 0 6px 18px rgba(15, 23, 42, 0.14);
  transform: translateY(-1px);
}

.project-chat-task span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-chat-task--closable { padding-right: 6px; }
.project-chat-task__restore {
  display: flex;
  flex: 1;
  min-width: 0;
  height: 100%;
  align-items: center;
  gap: 7px;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.project-chat-task__close {
  flex: none;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--el-text-color-secondary);
  font-size: 18px;
  cursor: pointer;
}
.project-chat-task__close:hover { color: var(--el-color-danger); background: var(--el-color-danger-light-9); }
.project-chat-task__close:focus-visible { outline: 2px solid var(--el-color-primary); }

.project-chat-task__subtitle {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.project-chat-task__unread {
  flex: none;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 9px;
  color: #fff;
  background: var(--el-color-danger);
  font-size: 11px;
  line-height: 18px;
  text-align: center;
}

.project-chat-window--solo {
  inset: 8px;
  width: auto !important;
  height: auto !important;
  max-width: none;
  max-height: none;
}

.project-chat-window--solo .project-chat-window__header {
  cursor: default;
}
.project-chat-window--immersive :deep(.chat-composer--conversation){margin:10px 24px 16px;padding:10px 12px}
:global(body:has(.project-chat-dock--immersive) .el-notification){margin-top:112px}
.chat-tile-toolbar{position:fixed;inset:0 0 auto 0;min-height:46px;box-sizing:border-box;padding:7px 10px;display:flex;align-items:center;gap:7px;flex-wrap:wrap;background:white;border-bottom:1px solid var(--chat-border,#e2e8f0);pointer-events:auto;z-index:3}
.chat-tile-toolbar strong{font-size:13px}.chat-tile-toolbar>span{font-size:11px;color:var(--chat-text-muted,#64748b)}.chat-tile-toolbar .el-button{margin:0}
.chat-tile-grid{position:fixed;inset:78px 0 0;display:grid;align-content:start;gap:10px;padding:10px;overflow:auto;box-sizing:border-box;pointer-events:auto;background:#e8edf4}
.chat-tile-grid .project-chat-window{box-sizing:border-box;box-shadow:0 2px 8px #0f172a12}
.chat-tile-grid .project-chat-window:focus-within{outline:2px solid var(--color-primary,#334155);outline-offset:-2px}
.chat-tile-grid :deep(.group-composer){--chat-composer-height:80px!important}
.chat-tile-grid :deep(.chat-composer--conversation textarea){max-height:80px!important}
.chat-tile-grid .project-chat-window__header{height:auto;min-height:124px;grid-template-columns:minmax(0,1fr);grid-template-rows:24px auto 24px;gap:2px;padding:4px 8px;flex-shrink:0;cursor:default}
.chat-tile-grid .project-chat-window__heading{height:auto;min-height:62px}
.chat-tile-grid .chat-fixed-window-controls,.chat-tile-grid .chat-header-command-row{height:24px}
.chat-tile-grid .chat-fixed-window-controls>button,.chat-tile-grid .chat-header-command-row :deep(.el-button),.chat-tile-grid .chat-fixed-window-controls :deep(.el-button){height:24px;min-height:24px;width:28px;min-width:28px;padding:3px}
.chat-tile-grid .project-chat-window__heading :deep(.chat-order-identity__title){height:20px;line-height:20px}
.chat-tile-grid .project-chat-window__heading :deep(.chat-order-identity__details){height:18px;line-height:18px;margin-top:0}
.chat-tile-grid :deep(.group-composer),.chat-tile-grid :deep(.discussion-chat__composer),.chat-tile-grid :deep(.chat-composer--conversation){margin:4px 8px;padding:4px 6px;max-height:48%;overflow-y:auto}
.chat-tile-grid :deep(.group-composer textarea),.chat-tile-grid :deep(.discussion-chat__composer textarea),.chat-tile-grid :deep(.chat-composer--conversation textarea){height:36px!important;min-height:36px!important}
.chat-tile-grid :deep(.group-compose-tools),.chat-tile-grid :deep(.group-compose-footer){margin:2px 0!important}
.chat-tile-grid :deep(.group-composer textarea),.chat-tile-grid :deep(.chat-composer--conversation textarea){max-height:80px!important}
.chat-multi-entry{flex:none;margin:0!important;font-size:11px;padding:6px 8px}
.chat-tile-grid .project-chat-window__exit-button,.chat-tile-grid .chat-multi-entry{display:none}
.chat-tile-grid :deep(.rich-editor__toolbar){max-height:54px;overflow-y:auto}
.chat-tile-grid :deep(.rich-editor__content .tiptap){min-height:48px!important;max-height:80px;overflow-y:auto}
@media(min-width:1000px){.chat-tile-grid{top:48px}}
</style>

<style scoped src="./chatHeader.css" />

<style scoped>
/* 标题栏：副标题行隐藏，标题与大窗保持同一字号（栅格、按钮尺寸见 chatHeader.css） */
.project-chat-window__subtitle-row{display:none}
.project-chat-window__title-row strong{font-size:14px;font-weight:600}
.project-chat-window__title-row .el-tag{font-size:10px}
@media(max-width:600px){.project-chat-window__title-row .el-tag{display:none}.project-chat-window__header{gap:4px;padding:0 5px}}
.project-chat-window__body{position:relative;display:flex;flex-direction:column;min-height:0}
.project-chat-window__body:has(> .finance-thread){flex-direction:row}
.project-chat-window__body:has(> .finance-thread)>:deep(.discussion-chat){min-width:0;overflow:hidden}
.project-chat-window__body>:deep(.annotation-group),.project-chat-window__body>:deep(.project-chat-panel),.project-chat-window__body>:deep(.project-chat),.project-chat-window__body>:deep(.discussion-chat){flex:1;min-height:0}
</style>
