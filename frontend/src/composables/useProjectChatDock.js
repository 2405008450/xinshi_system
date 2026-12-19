import { nextTick, reactive } from 'vue'
import { ElMessage } from 'element-plus'
import { sessionListKey } from '@/utils/chatSessionList'
import { getProject } from '@/api/projects'
import { translationChatTitle } from '@/utils/translationChatIdentity'
import { getAnnotationProject } from '@/api/annotationProjects'
import {createChatMinimizedTasks,minimizedTaskTitle} from '@/utils/chatMinimizedTasks'

const MAX_EXPANDED_WINDOWS = 6
let protectedDiscussionKeys = new Set()
const WINDOW_WIDTH = 420
const WINDOW_HEIGHT = 640
const VIEWPORT_MARGIN = 8
const CASCADE_STEP = 36
const DOCK_Z_BASE = 2100
const COMPACT_SCREEN_WIDTH = 768
const SIZE_MODES = ['small', 'medium', 'large']

let sequence = 0
let duplicateSequence = 0
let targetMessageSequence = 0
let openingTiledSessions=false
let zSequence = DOCK_Z_BASE

const state = reactive({
  windows: [],
  minimizedTasks: [],
  taskbarMode:'expanded',
  taskbarVisibleCount:10,
  taskbarAppearance:'manual',
  workspaceRect:null,
  closedSessionKeys: [],
  manualUnreadKeys: [],
  recentClosedSessions: [],
  recentClosedHistoryInitialized: false,
  layout: 'float',
  latestFloatRect: null,
  tileMode: '',
  workspaceMinimized: false,
  workspaceOpened: false,
  pinnedKey: '',
  workspaceSize: 'medium',
  workspaceMaximized: false,
  maximizedFrom: 'float',
  workspaceX: 0,
  workspaceY: 0,
  workspaceZ: DOCK_Z_BASE,
  workspaceReady: false,
  activeKey: '',
  preferencesReady: false,
  viewportWidth: typeof window === 'undefined' ? 1280 : window.innerWidth,
  viewportHeight: typeof window === 'undefined' ? 800 : window.innerHeight,
})

const sizePreference = { translation: 'small', annotation: 'small', direct: 'small' }
let maximizedRestoreX = 0
let maximizedRestoreY = 0
let maximizedRestoreReady = false
let floatWindowSnapshot = null
const projectMetaCache = new Map()
const projectMetaRequests = new Map()

const projectMetaLoaders = {
  translation: getProject,
  annotation: getAnnotationProject,
}

const preferenceStorageKey = () => {
  let userId = 'anonymous'
  try {
    userId = localStorage.getItem('user_id') || 'anonymous'
  } catch {
    userId = 'anonymous'
  }
  return `xinshi.chatDock.${userId}`
}

const normalizeSize = (value, fallback = 'small') => (SIZE_MODES.includes(value) ? value : fallback)

const normalizeWorkspaceSize = (value) => (value === 'large' ? 'large' : 'medium')

const persistPreferences = () => {
  try {
    localStorage.setItem(preferenceStorageKey(), JSON.stringify({
      // 全屏是本次打开的临时状态，只保存进入全屏前的布局。
      layout: state.workspaceMaximized ? state.maximizedFrom : state.layout,
      workspaceSize: state.workspaceSize,
      sizeByType: { ...sizePreference },
      latestFloatRect: state.latestFloatRect,
      taskbarMode:state.taskbarMode,
      taskbarLimit:state.taskbarVisibleCount,
      taskbarAppearance:state.taskbarAppearance,
      closedSessionKeys: [...state.closedSessionKeys],
      manualUnreadKeys: [...state.manualUnreadKeys],
      protectedDiscussionKeys: [...protectedDiscussionKeys],
      recentClosedSessions: state.recentClosedSessions,
      recentClosedHistoryInitialized: state.recentClosedHistoryInitialized,
    }))
  } catch {
    // 隐私模式或存储配额不足时仍允许本次会话使用当前档位。
  }
}

const ensurePreferences = () => {
  if (state.preferencesReady) return
  state.preferencesReady = true
  state.taskbarMode='expanded'
  state.taskbarVisibleCount=10
  state.taskbarAppearance='manual'
  try {
    const saved = JSON.parse(localStorage.getItem(preferenceStorageKey()) || '{}')
    if(['expanded','collapsed','partial'].includes(saved.taskbarMode))state.taskbarMode=saved.taskbarMode
    if(Number.isInteger(saved.taskbarLimit))state.taskbarVisibleCount=Math.max(1,Math.min(10,saved.taskbarLimit))
    if(['manual','open'].includes(saved.taskbarAppearance))state.taskbarAppearance=saved.taskbarAppearance
    protectedDiscussionKeys = new Set((saved.protectedDiscussionKeys || []).filter(key => typeof key === 'string' && key.startsWith('discussion:')))
    state.closedSessionKeys = Array.isArray(saved.closedSessionKeys)
      ? [...new Set(saved.closedSessionKeys.filter(key => typeof key === 'string' && (/^(annotation|translation|direct):.+$/.test(key) || protectedDiscussionKeys.has(key))))] : []
    state.manualUnreadKeys = Array.isArray(saved.manualUnreadKeys)
      ? [...new Set(saved.manualUnreadKeys.filter(key => typeof key === 'string' && /^(annotation|translation|direct|discussion):.+$/.test(key)))] : []
    state.recentClosedSessions = Array.isArray(saved.recentClosedSessions) ? saved.recentClosedSessions.filter(item =>
      item && typeof item.key === 'string' && (/^(annotation|translation|direct):.+$/.test(item.key) || protectedDiscussionKeys.has(item.key)) && typeof item.projectId === 'string') : []
    state.recentClosedHistoryInitialized = saved.recentClosedHistoryInitialized ?? Array.isArray(saved.recentClosedSessions)
    // 兼容旧版全屏偏好，刷新后恢复普通布局，不自动遮住业务页面。
    const savedLayout = saved.workspaceMaximized === true ? saved.maximizedFrom : saved.layout
    if (savedLayout === 'workspace' || savedLayout === 'float') state.layout = savedLayout
    state.workspaceSize = normalizeWorkspaceSize(saved.workspaceSize)
    state.latestFloatRect = normalizeFloatRect(saved.latestFloatRect)
    if (saved.sizeByType && typeof saved.sizeByType === 'object') {
      sizePreference.translation = normalizeSize(saved.sizeByType.translation)
      sizePreference.annotation = normalizeSize(saved.sizeByType.annotation)
    }
    persistPreferences()
  } catch {
    state.layout = 'float'
  }
}

export const resolveChatSize = (mode = 'small') => {
  const viewportWidth = Number(state.viewportWidth) || 1280
  const viewportHeight = Number(state.viewportHeight) || 800
  if (mode === 'maximized') {
    return {
      width: viewportWidth,
      height: viewportHeight,
    }
  }
  const presets = {
    small: { width: WINDOW_WIDTH, height: WINDOW_HEIGHT },
    medium: { width: 760, height: 680 },
    large: {
      width: Math.min(1180, Math.round(viewportWidth * 0.94)),
      height: Math.min(880, Math.round(viewportHeight * 0.92)),
    },
  }
  const size = presets[normalizeSize(mode)] || presets.small
  return {
    width: Math.min(size.width, Math.max(320, viewportWidth - VIEWPORT_MARGIN * 2)),
    height: Math.min(size.height, Math.max(360, viewportHeight - VIEWPORT_MARGIN * 2)),
  }
}

export const isChatWindowVisible = (chatWindow) => {
  if (!chatWindow) return false
  if (state.layout === 'workspace' && state.workspaceMinimized) return false
  if (state.layout === 'workspace') return state.activeKey === chatWindow.key && !chatWindow.minimized
  if (state.pinnedKey && state.pinnedKey !== chatWindow.key) return false
  return !chatWindow.minimized
}

const touchWindow = (chatWindow) => {
  sequence += 1
  chatWindow.lastActiveOrder = sequence
}

const enforceExpandedLimit = (preferredKey) => {
  if(openingTiledSessions)return
  if (state.layout === 'workspace') return
  const limit = state.tileMode === 'medium' ? 3 : MAX_EXPANDED_WINDOWS
  const oldestFirst = items => items.filter(item => item.key !== preferredKey).sort((a, b) => a.lastActiveOrder - b.lastActiveOrder)
  const medium = state.windows.filter(item => !item.minimized && item.sizeMode !== 'small')
  oldestFirst(medium).slice(0, Math.max(0, medium.length - 3)).forEach(item => { minimizedTasks.minimize(item.key,false,true,false) })
  const expanded = state.windows.filter(item => !item.minimized)
  oldestFirst(expanded).slice(0, Math.max(0, expanded.length - limit)).forEach(item => { minimizedTasks.minimize(item.key,false,true,false) })
}

const clampPosition = (x, y, width = WINDOW_WIDTH, height = WINDOW_HEIGHT) => {
  const viewportWidth = Math.max(Number(window.innerWidth) || 0, width + VIEWPORT_MARGIN * 2)
  const viewportHeight = Math.max(Number(window.innerHeight) || 0, height + VIEWPORT_MARGIN * 2)
  return {
    x: Math.min(Math.max(Number(x) || 0, VIEWPORT_MARGIN), viewportWidth - width - VIEWPORT_MARGIN),
    y: Math.min(Math.max(Number(y) || 0, VIEWPORT_MARGIN), viewportHeight - height - VIEWPORT_MARGIN),
  }
}

// 所有独立小窗共用最后一次手动调整；应用时按当前视口限制，避免窗口移出屏幕。
const normalizeFloatRect = rect => {
  if (!rect || !['x','y','width','height'].every(key=>typeof rect[key]==='number'&&Number.isFinite(rect[key])) || rect.width<=0 || rect.height<=0) return null
  const availableWidth=Math.max(1,(Number(window.innerWidth)||1280)-VIEWPORT_MARGIN*2)
  const availableHeight=Math.max(1,(Number(window.innerHeight)||800)-VIEWPORT_MARGIN*2)
  const width=Math.min(availableWidth,Math.max(Math.min(320,availableWidth),rect.width))
  const height=Math.min(availableHeight,Math.max(Math.min(280,availableHeight),rect.height))
  return {...clampPosition(rect.x,rect.y,width,height),width,height}
}
const applyFloatDefault = chat => {
  if (state.layout!=='float'||state.tileMode||!state.latestFloatRect) return
  chat.floatRect=normalizeFloatRect(state.latestFloatRect)
  Object.assign(chat,{x:chat.floatRect.x,y:chat.floatRect.y})
}
const setFloatRect = (key, rect) => {
  const chat=state.windows.find(item=>item.key===key),value=normalizeFloatRect(rect)
  if(!chat||!value)return
  chat.floatRect=value
  Object.assign(chat,{x:value.x,y:value.y})
  state.latestFloatRect={...value}
  persistPreferences()
}

const workspaceFrameMode = () => (state.workspaceMaximized ? 'maximized' : state.workspaceSize)

const ensureWorkspacePlaced = () => {
  const size = resolveChatSize(workspaceFrameMode())
  if (state.workspaceMaximized) {
    state.workspaceX = 0
    state.workspaceY = 0
    state.workspaceReady = true
    return
  }
  if (!state.workspaceReady) {
    const viewportWidth = Number(window.innerWidth) || 1280
    const viewportHeight = Number(window.innerHeight) || 800
    Object.assign(state, {
      workspaceX: viewportWidth - size.width - 24,
      workspaceY: viewportHeight - size.height - 24,
      workspaceReady: true,
    })
  }
  const position = clampPosition(state.workspaceX, state.workspaceY, size.width, size.height)
  state.workspaceX = position.x
  state.workspaceY = position.y
}

// 新窗口从右下角开始阶梯排列，超出后回到起点重新错层。
const nextCascadePosition = (mode = 'small') => {
  const size = resolveChatSize(mode)
  const viewportWidth = Number(window.innerWidth) || 1280
  const viewportHeight = Number(window.innerHeight) || 800
  const maxOffset = Math.max(
    0,
    Math.min(viewportWidth - size.width, viewportHeight - size.height) - VIEWPORT_MARGIN * 2 - 48
  )
  const stepCount = Math.max(1, Math.floor(maxOffset / CASCADE_STEP))
  const index = state.windows.length % (stepCount + 1)
  const offset = Math.min(index * CASCADE_STEP, maxOffset)
  return clampPosition(
    viewportWidth - size.width - 24 - offset,
    viewportHeight - size.height - 24 - offset,
    size.width,
    size.height,
  )
}

const resolveProjectMeta = async (projectType, projectId, refresh = false) => {
  const cacheKey = `${projectType}:${projectId}`
  if (!refresh && projectMetaCache.has(cacheKey)) return projectMetaCache.get(cacheKey)
  if (!projectMetaRequests.has(cacheKey)) {
    const loader = projectMetaLoaders[projectType]
    if (!loader) return null
    projectMetaRequests.set(
      cacheKey,
      loader(projectId)
        .then((data) => {
          const meta = {
            title: projectType === 'translation' ? translationChatTitle(data) : data?.projectName || '',
            subtitle: data?.orderNo || '',
            projectStatus: data?.projectStatus || '',
          }
          projectMetaCache.set(cacheKey, meta)
          return meta
        })
        .catch((error) => {
          console.error('加载项目信息失败', error)
          projectMetaCache.set(cacheKey, null)
          return null
        })
        .finally(() => projectMetaRequests.delete(cacheKey))
    )
  }
  return projectMetaRequests.get(cacheKey)
}

const fillChatWindowMeta = async (chatWindow, refresh = false) => {
  if ((!refresh && chatWindow.metaLoaded) || chatWindow.metaLoading) return
  chatWindow.metaLoading = true
  const meta = await resolveProjectMeta(chatWindow.projectType, chatWindow.projectId, refresh)
  if (state.windows.includes(chatWindow)) {
    chatWindow.metaLoading = false
    chatWindow.metaLoaded = true
    if (meta) {
      chatWindow.title = meta.title || chatWindow.title
      chatWindow.subtitle = meta.subtitle
      chatWindow.projectStatus = meta.projectStatus
    } else if (chatWindow.title === '正在加载项目信息…') {
      // 项目信息加载失败（无权限或已删除）仍允许查看聊天。
      chatWindow.title = '项目沟通'
    }
  }
}

// 未关注但临时打开的项目不会进入会话接口，随已有刷新周期补齐其当前状态。
export const refreshOpenAnnotationStatuses = sessions => Promise.all(state.windows
  .filter(item => item.projectType === 'annotation' && !sessions.some(session => session.key === (item.conversationKey || item.key)))
  .map(item => fillChatWindowMeta(item, true)))

const focusWorkspace = () => {
  state.workspaceZ = ++zSequence
  const active = state.windows.find(item => item.key === state.activeKey)
  if (active) {
    active.zIndex = state.workspaceZ
    touchWindow(active)
  }
}

const activateWorkspace = (key) => {
  if (state.layout !== 'workspace') return
  state.workspaceMinimized = false
  state.activeKey = key
  ensureWorkspacePlaced()
  focusWorkspace()
}

const findExistingChat=(projectId,projectType)=>state.windows.find(item=>item.key===state.activeKey&&item.projectType===projectType&&item.projectId===String(projectId))||state.windows.find(item=>item.projectType===projectType&&item.projectId===String(projectId))
const hasTaskbar=key=>state.minimizedTasks.some(task=>task.keys.includes(key))
function canRegisterOpenedChat(key){
  if(state.taskbarAppearance!=='open'||hasTaskbar(key)||state.minimizedTasks.length<state.taskbarVisibleCount)return true
  ElMessage.warning(`最多保留 ${state.taskbarVisibleCount} 个会话条，请先关闭已有会话条`);return false
}
function registerOpenedChat(key){if(state.taskbarAppearance==='open'&&!hasTaskbar(key))minimizedTasks.minimize(key,false,false)}

const openChat = ({ projectId, projectType = 'translation', title = '', subtitle = '', messageId = '', threadNoticeId = '', projectStatus = '', allowDuplicate = false, syncSidebar = false, deletionProtected = false }) => {
  if (!projectId) return null
  // 在响应式目录刷新之前取消等待中的默认会话跳转。
  window.dispatchEvent(new CustomEvent('chat-conversation-opening', { detail: { projectType, projectId: String(projectId) } }))
  ensurePreferences()
  const announce=()=>syncSidebar&&nextTick(()=>{const active=state.windows.find(row=>row.key===state.activeKey);if(active?.projectType===projectType&&active?.projectId===String(projectId))window.dispatchEvent(new CustomEvent('chat-conversation-activated',{detail:{projectType,projectId:String(projectId)}}))})
  const conversationKey = `${projectType}:${projectId}`
  const existing=!allowDuplicate&&findExistingChat(projectId,projectType)
  if(!openingTiledSessions&&!canRegisterOpenedChat(existing?.key))return null
  const key = allowDuplicate ? `${conversationKey}:copy-${++duplicateSequence}` : conversationKey
  state.recentClosedSessions = state.recentClosedSessions.filter(item => !(item.sessionKeys || [item.key]).includes(conversationKey))
  if (state.manualUnreadKeys.includes(conversationKey)) {
    state.manualUnreadKeys = state.manualUnreadKeys.filter(item => item !== conversationKey)
  }
  if (state.closedSessionKeys.includes(conversationKey)) {
    state.closedSessionKeys = state.closedSessionKeys.filter(item => item !== conversationKey)
    persistPreferences()
  }
  persistPreferences()
  if (existing) {
    const restoredTask=openingTiledSessions?null:minimizedTasks.restoreContaining(existing.key)
    if(deletionProtected)existing.deletionProtected=true
    if (messageId) {
      existing.threadNoticeId = threadNoticeId
      existing.targetMessageId = messageId
      existing.targetMessageSeq = ++targetMessageSequence
    }
    if (title) existing.title = title
    if (subtitle) existing.subtitle = subtitle
    if (projectStatus) existing.projectStatus = projectStatus
    existing.minimized = false
    if(!restoredTask)applyFloatDefault(existing)
    if (state.layout === 'float' && state.tileMode) existing.sizeMode = state.tileMode
    if (state.pinnedKey && state.layout === 'float') state.pinnedKey = existing.key
    existing.unread = 0
    state.activeKey = existing.key
    focusChat(existing.key)
    activateWorkspace(existing.key)
    enforceExpandedLimit(existing.key)
    registerOpenedChat(existing.key)
    if (!existing.metaLoaded || projectType === 'translation' || !title || !subtitle || (projectType === 'annotation' && !existing.projectStatus)) fillChatWindowMeta(existing, true)
    announce()
    return existing.key
  }

  const needsMeta = !['direct', 'discussion'].includes(projectType) && (projectType === 'translation' || !title || !subtitle || (projectType === 'annotation' && !projectStatus))
  const sizeMode = state.layout === 'float' && state.tileMode ? state.tileMode : normalizeSize(sizePreference[projectType])
  const chatWindow = reactive({
    key,
    conversationKey,
    projectId: String(projectId),
    projectType,
    deletionProtected,
    accessConfirmed: false,
    projectStatus,
    threadNoticeId,
    targetMessageId: messageId,
    targetMessageSeq: messageId ? ++targetMessageSequence : 0,
    title: title || (needsMeta ? '正在加载项目信息…' : '项目沟通'),
    subtitle,
    minimized: false,
    floatRect: null,
    unread: 0,
    lastActiveOrder: 0,
    zIndex: 0,
    x: 0,
    y: 0,
    sizeMode,
    metaLoading: false,
    metaLoaded: !needsMeta,
  })
  Object.assign(chatWindow, nextCascadePosition(sizeMode))
  applyFloatDefault(chatWindow)
  touchWindow(chatWindow)
  chatWindow.zIndex = ++zSequence
  state.activeKey = key
  state.windows.push(chatWindow)
  if (state.pinnedKey && state.layout === 'float') state.pinnedKey = key
  activateWorkspace(key)
  enforceExpandedLimit(key)
  registerOpenedChat(key)
  if (needsMeta) fillChatWindowMeta(chatWindow)
  announce()
  return key
}

const focusChat = (key, minimumZ = 0) => {
  const chatWindow = state.windows.find(item => item.key === key)
  if (!chatWindow) return
  state.activeKey = key
  zSequence = Math.max(zSequence, Number(minimumZ) || 0)
  chatWindow.zIndex = ++zSequence
  touchWindow(chatWindow)
}

const updateChatMeta = (key, { title, subtitle } = {}) => {
  const chatWindow = state.windows.find(item => item.key === key)
  if (!chatWindow) return
  if (title) chatWindow.title = title
  if (subtitle !== undefined) chatWindow.subtitle = subtitle
}

const setPosition = (key, x, y) => {
  const chatWindow = state.windows.find(item => item.key === key)
  if (!chatWindow) return
  const size = chatWindow.floatRect || resolveChatSize(chatWindow.sizeMode || 'small')
  setFloatRect(key,{x,y,width:size.width,height:size.height})
}

const setWorkspacePosition = (x, y) => {
  if (state.workspaceMaximized) return
  const size = resolveChatSize(state.workspaceSize)
  const position = clampPosition(x, y, size.width, size.height)
  state.workspaceX = position.x
  state.workspaceY = position.y
  state.workspaceReady = true
}

const applySize = (chatWindow, mode) => {
  const next = normalizeSize(mode)
  chatWindow.sizeMode = next
  chatWindow.floatRect = null
  if (chatWindow.projectType === 'translation' || chatWindow.projectType === 'annotation') {
    sizePreference[chatWindow.projectType] = next
  }
  persistPreferences()
  const size = resolveChatSize(next)
  Object.assign(chatWindow, clampPosition(chatWindow.x, chatWindow.y, size.width, size.height))
  enforceExpandedLimit(chatWindow.key)
}

const cycleSize = (key) => {
  const chatWindow = state.windows.find(item => item.key === key)
  if (!chatWindow) return
  const index = SIZE_MODES.indexOf(chatWindow.sizeMode || 'small')
  applySize(chatWindow, SIZE_MODES[(index + 1) % SIZE_MODES.length])
}

const setSize = (key, mode) => {
  const chatWindow = state.windows.find(item => item.key === key)
  if (chatWindow) { applySize(chatWindow, mode); enforceExpandedLimit(key) }
}

const setWorkspaceSize = (mode) => {
  state.workspaceRect=null
  state.workspaceSize = normalizeWorkspaceSize(mode)
  state.workspaceMaximized = false
  persistPreferences()
  ensureWorkspacePlaced()
}

const rememberFloatWindows = () => {
  if (state.layout !== 'float') return
  floatWindowSnapshot = new Map(state.windows.map(item => [item.key, item.minimized]))
}

const restoreFloatWindows = () => {
  if (!floatWindowSnapshot) return
  state.windows.forEach(item => {
    // 大屏里新开的会话先收起，避免退出时突然铺开一批窗口。
    const minimized=floatWindowSnapshot.has(item.key) ? floatWindowSnapshot.get(item.key) : true
    if(minimized&&!item.minimized)minimizedTasks.minimize(item.key,false,true,false)
    item.minimized=minimized
  })
  floatWindowSnapshot = null
}

const toggleQuickSize = (key) => {
  const chatWindow = state.windows.find(item => item.key === key)
  if (!chatWindow) return
  applySize(chatWindow, chatWindow.sizeMode === 'medium' ? 'small' : 'medium')
}

const cycleWorkspaceSize = () => {
  if (state.workspaceMaximized) state.workspaceMaximized = false
  else state.workspaceSize = state.workspaceSize === 'medium' ? 'large' : 'medium'
  persistPreferences()
  ensureWorkspacePlaced()
}

const toggleWorkspaceMaximize = () => {
  ensurePreferences()
  if (state.workspaceMaximized) {
    state.workspaceMaximized = false
    const restoreLayout = state.maximizedFrom === 'workspace' ? 'workspace' : 'float'
    state.layout = restoreLayout
    persistPreferences()
    if (restoreLayout === 'workspace') {
      state.workspaceX = maximizedRestoreX
      state.workspaceY = maximizedRestoreY
      state.workspaceReady = maximizedRestoreReady
      state.workspaceMinimized = false
      ensureWorkspacePlaced()
      focusWorkspace()
      return
    }
    restoreFloatWindows()
    const active = state.windows.find(item => item.key === state.activeKey)
    if (active && isChatWindowVisible(active)) {
      active.unread = 0
      focusChat(active.key)
    }
    enforceExpandedLimit(state.activeKey)
    return
  }
  rememberFloatWindows()
  state.maximizedFrom = state.layout === 'workspace' ? 'workspace' : 'float'
  maximizedRestoreX = state.workspaceX
  maximizedRestoreY = state.workspaceY
  maximizedRestoreReady = state.workspaceReady
  state.workspaceMaximized = true
  state.layout = 'workspace'
  state.workspaceOpened = true
  state.workspaceMinimized = false
  if (!state.windows.some(item => item.key === state.activeKey)) {
    const newest = state.windows.filter(item=>!item.minimized).sort((left, right) => right.lastActiveOrder - left.lastActiveOrder)[0]
    state.activeKey = newest?.key || ''
  }
  const active = state.windows.find(item => item.key === state.activeKey)
  if (active) active.unread = 0
  ensureWorkspacePlaced()
  focusWorkspace()
  persistPreferences()
}

const openFullscreen = () => {
  ensurePreferences()
  if (!state.workspaceMaximized) toggleWorkspaceMaximize()
  state.layout = 'workspace'
  state.workspaceOpened = true
  state.workspaceMinimized = false
  const active = state.windows.find(item => item.key === state.activeKey)
  if (active) active.minimized = false
  ensureWorkspacePlaced()
  focusWorkspace()
  // 从表单旁的小窗最大化时，工作区可能仍停在总结或项目页。
  // 显式回到当前会话，不能只放大外框后继续隐藏消息区域。
  if (active) nextTick(() => {
    if (state.layout === 'workspace' && state.activeKey === active.key) {
      window.dispatchEvent(new CustomEvent('chat-conversation-activated', { detail: { projectType: active.projectType, projectId: active.projectId } }))
    }
  })
}

const pinChat = (key = state.activeKey) => {
  const chatWindow = state.windows.find(item => item.key === key)
  if (!chatWindow) return
  state.tileMode = ''
  restoreFloatWindows()
  state.layout = 'float'
  state.workspaceMaximized = false
  state.workspaceMinimized = false
  state.pinnedKey = key
  chatWindow.minimized = false
  applySize(chatWindow, 'small')
  focusChat(key)
  persistPreferences()
}

const setLayout = (layout) => {
  ensurePreferences()
  if (layout === 'workspace') rememberFloatWindows()
  state.layout = layout === 'workspace' ? 'workspace' : 'float'
  if (state.layout === 'float') state.workspaceMaximized = false
  persistPreferences()
  if (state.layout === 'workspace') {
    state.workspaceOpened = true
    state.workspaceMinimized = false
    if (!state.windows.some(item => item.key === state.activeKey)) {
      const newest = state.windows.filter(item=>!item.minimized).sort((left, right) => right.lastActiveOrder - left.lastActiveOrder)[0]
      state.activeKey = newest?.key || ''
    }
    ensureWorkspacePlaced()
    const active = state.windows.find(item => item.key === state.activeKey)
    if (active) active.unread = 0
    focusWorkspace()
    return
  }
  restoreFloatWindows()
  if (state.activeKey) {
    const active = state.windows.find(item => item.key === state.activeKey)
    if (active) {
      active.minimized = false
      active.unread = 0
      focusChat(state.activeKey)
    }
    enforceExpandedLimit(state.activeKey)
  }
}

// 独立小窗共享原会话，不复制窗口；各自的最小化记录分别保留。
const openIndependentWindows = () => {
  state.tileMode = ''
  state.pinnedKey = ''
  setLayout('float')
  state.workspaceMinimized = false
  const active = state.windows.find(item => item.key === state.activeKey)
  if (active) {if(state.latestFloatRect)applyFloatDefault(active);else applySize(active, 'small')}
  persistPreferences()
}

const clampAllPositions = () => {
  // 视口异常（最小化到 0 或小于窗口尺寸）时保持原坐标，避免把窗口永久压到角落。
  const viewportWidth = Number(window.innerWidth) || 0
  const viewportHeight = Number(window.innerHeight) || 0
  // 视口尺寸参与 Vue 响应式计算，全屏及聊天内容区随缩放一起更新。
  if (viewportWidth > 0) state.viewportWidth = viewportWidth
  if (viewportHeight > 0) state.viewportHeight = viewportHeight
  if (viewportWidth<=0||viewportHeight<=0)return
  if (state.workspaceReady) ensureWorkspacePlaced()
  state.windows.forEach((chatWindow) => {
    if(chatWindow.floatRect){chatWindow.floatRect=normalizeFloatRect(chatWindow.floatRect);Object.assign(chatWindow,{x:chatWindow.floatRect.x,y:chatWindow.floatRect.y});return}
    if(viewportWidth<WINDOW_WIDTH+VIEWPORT_MARGIN*2||viewportHeight<WINDOW_HEIGHT+VIEWPORT_MARGIN*2)return
    const size = resolveChatSize(chatWindow.sizeMode || 'small')
    Object.assign(chatWindow, clampPosition(chatWindow.x, chatWindow.y, size.width, size.height))
  })
}

const incrementUnread = (key) => {
  const chatWindow = state.windows.find(item => item.key === key)
  if (!chatWindow || isChatWindowVisible(chatWindow)) return
  chatWindow.unread += 1
}

const rememberClosedSession = (session, sessionKeys = [session.key]) => {
  if (!session?.key || ((session.projectType === 'discussion' || session.key.startsWith('discussion:')) && !session.deletionProtected && !protectedDiscussionKeys.has(session.key))) return
  if(session.deletionProtected&&session.key.startsWith('discussion:'))protectedDiscussionKeys.add(session.key)
  const entry = {
    key: session.key, projectId: String(session.projectId || session.key.slice(session.key.indexOf(':') + 1)),
    projectType: session.projectType || session.kind || session.key.split(':')[0],
    title: session.title || session.subtitle || '未命名会话', subtitle: session.subtitle || '',
    projectStatus: session.projectStatus || '', categoryIds: session.categoryIds || [], sessionKeys,
    deletionProtected: !!session.deletionProtected || protectedDiscussionKeys.has(session.key),
  }
  const previous = state.recentClosedSessions.filter(item => sessionListKey(item) === sessionListKey(entry))
  entry.sessionKeys = [...new Set([...sessionKeys, ...previous.flatMap(item => item.sessionKeys || [item.key])])]
  state.recentClosedSessions = [entry, ...state.recentClosedSessions.filter(item => sessionListKey(item) !== sessionListKey(entry))]
  state.recentClosedHistoryInitialized = true
}

const closeChat = (key, { session, recordRecent = true, removeBar = false, hideSession = true } = {}) => {
  if (!key) return
  ensurePreferences()
  const task=state.minimizedTasks.find(row=>row.keys.includes(key))
  if(task&&!removeBar){minimizedTasks.hide(task.id);return}
  const closing = state.windows.find(item => item.key === key)
  const conversationKey = closing?.conversationKey || key
  const hasAnother = state.windows.some(item => item.key !== key && (item.conversationKey || item.key) === conversationKey)
  if (hideSession && (!conversationKey.startsWith('discussion:') || session?.deletionProtected || closing?.deletionProtected || protectedDiscussionKeys.has(conversationKey)) && !hasAnother) {
    if(conversationKey.startsWith('discussion:'))protectedDiscussionKeys.add(conversationKey)
    if (recordRecent) rememberClosedSession({ ...(session || closing || { key }), key: conversationKey }, [conversationKey])
    if (!state.closedSessionKeys.includes(conversationKey)) state.closedSessionKeys.push(conversationKey)
  }
  persistPreferences()
  const index = state.windows.findIndex(item => item.key === key)
  if (index >= 0) state.windows.splice(index, 1)
  minimizedTasks.removeKey(key)
  if (state.pinnedKey === key) state.pinnedKey = '__empty__'
  if (state.activeKey === key) {
    const newest = state.windows.filter(item=>!item.minimized).sort((left, right) => right.lastActiveOrder - left.lastActiveOrder)[0]
    state.activeKey = newest?.key || ''
  }
}

const setManualUnread = (sessionOrKey, unread) => {
  ensurePreferences()
  const primaryKey = typeof sessionOrKey === 'string'
    ? sessionOrKey
    : (sessionOrKey?.conversationKey || sessionOrKey?.key || (sessionOrKey?.projectType && sessionOrKey?.projectId ? `${sessionOrKey.projectType}:${sessionOrKey.projectId}` : ''))
  if (!primaryKey || !/^(annotation|translation|direct|discussion):.+$/.test(primaryKey)) return
  if (unread) {
    if (!state.manualUnreadKeys.includes(primaryKey)) {
      state.manualUnreadKeys = [...state.manualUnreadKeys, primaryKey]
      persistPreferences()
    }
    return
  }
  const removeKeys = new Set(typeof sessionOrKey === 'object' && Array.isArray(sessionOrKey?.catalogKeys) ? [...sessionOrKey.catalogKeys, primaryKey] : [primaryKey])
  const next = state.manualUnreadKeys.filter(key => !removeKeys.has(key))
  if (next.length !== state.manualUnreadKeys.length) {
    state.manualUnreadKeys = next
    persistPreferences()
  }
}

const closeSessionEntry = (session) => {
  ensurePreferences()
  if (session.projectType === 'discussion' && !session.deletionProtected) return
  const keys = session.catalogKeys || [session.key]
  setManualUnread(session, false)
  rememberClosedSession(session, keys)
  for (const key of keys) {
    const windows = state.windows.filter(item => (item.conversationKey || item.key) === key)
    if (windows.length) for (const item of windows) closeChat(item.key, { session, recordRecent: false, removeBar:true })
    else closeChat(key, { session, recordRecent: false, removeBar:true })
  }
}

const revealSession = (session) => {
  ensurePreferences()
  const keys = session.sessionKeys || [session.key]
  state.closedSessionKeys = state.closedSessionKeys.filter(key => !keys.includes(key))
  state.recentClosedSessions = state.recentClosedSessions.filter(item => !(item.sessionKeys || [item.key]).some(key => keys.includes(key)))
  persistPreferences()
}
const restoreClosedSession = (session) => {
  const key = openChat(session)
  if(!key)return null
  revealSession(session)
  persistPreferences()
  return key
}

const removeClosedHistory = (entry) => {
  ensurePreferences()
  const keys=new Set(entry.sessionKeys || [entry.key])
  state.recentClosedSessions=state.recentClosedSessions.filter(item=>!(item.sessionKeys || [item.key]).some(key=>keys.has(key)))
  state.recentClosedHistoryInitialized=true
  persistPreferences()
}
const clearClosedHistory = () => {
  ensurePreferences();state.recentClosedSessions=[];state.recentClosedHistoryInitialized=true;persistPreferences()
}

const syncClosedSessionCatalog = (catalog) => {
  ensurePreferences()
  for(const session of catalog)if(session.deletionProtected&&session.key?.startsWith('discussion:'))protectedDiscussionKeys.add(session.key)
  if (state.recentClosedHistoryInitialized || state.recentClosedSessions.length || !catalog.length) return
  state.recentClosedHistoryInitialized = true
  const known = new Set(state.recentClosedSessions.flatMap(item => item.sessionKeys || [item.key]))
  // 为升级前只记录了 ID 的关闭项补齐名称，不改变原有关闭顺序。
  for (const key of state.closedSessionKeys) {
    if (known.has(key)) continue
    const session = catalog.find(item => item.key === key)
    if (session) rememberClosedSession({ ...session, projectType: session.projectType || session.kind })
  }
  persistPreferences()
}

const closeAllChats = () => {
  for(const task of [...state.minimizedTasks])minimizedTasks.hide(task.id)
  for(const chat of [...state.windows])if(!state.minimizedTasks.some(task=>task.keys.includes(chat.key)))closeChat(chat.key, { recordRecent: false, hideSession: false })
  state.workspaceOpened=false
}

const closeAllTaskbars = () => {
  state.tileMode = ''
  state.windows.splice(0, state.windows.length)
  state.minimizedTasks=[]
  state.activeKey = ''
  state.pinnedKey = ''
  state.workspaceOpened = false
  state.workspaceMinimized = false
  state.workspaceMaximized = false
  floatWindowSnapshot = null
}

const closeWorkspaceSession = () => {
  if (!state.activeKey) return
  if (state.activeKey) closeChat(state.activeKey)
}

const minimizeChat = (key) => {
  minimizedTasks.minimize(key)
}

const minimizeWorkspace = () => {
  if(!state.activeKey&&!state.minimizedTasks.some(task=>!task.keys.length)&&state.minimizedTasks.length>=state.taskbarVisibleCount){ElMessage.warning(`最多打开 ${state.taskbarVisibleCount} 个会话条，请先关闭已打开的会话条`);state.workspaceOpened=false;state.workspaceMinimized=true;return}
  minimizedTasks.minimize()
}

const restoreWorkspace = () => {
  state.workspaceMinimized = false
  const active = state.windows.find(item => item.key === state.activeKey) || state.windows[0]
  if (active) {
    state.activeKey = active.key
    active.unread = 0
    focusChat(active.key)
  }
  if (state.layout === 'workspace') ensureWorkspacePlaced()
}

const selectSession = (key) => {
  const chatWindow = state.windows.find(item => item.key === key) || state.windows.find(item => item.conversationKey === key)
  if (!chatWindow) return
  if(!canRegisterOpenedChat(chatWindow.key))return
  setManualUnread(chatWindow.conversationKey || chatWindow.key, false)
  if (state.layout === 'workspace') minimizedTasks.removeKey(chatWindow.key)
  else minimizedTasks.restoreContaining(chatWindow.key)
  chatWindow.minimized = false
  chatWindow.unread = 0
  state.workspaceMinimized = false
  focusChat(chatWindow.key)
  registerOpenedChat(chatWindow.key)
  if (state.layout === 'workspace') ensureWorkspacePlaced()
}

const restoreChat = (key) => {
  if(minimizedTasks.restoreContaining(key)){focusChat(state.activeKey);return}
  const chatWindow = state.windows.find(item => item.key === key)
  if (!chatWindow) return
  if(!canRegisterOpenedChat(chatWindow.key))return
  chatWindow.minimized = false
  applyFloatDefault(chatWindow)
  if (state.pinnedKey) state.pinnedKey = key
  chatWindow.unread = 0
  focusChat(key)
  enforceExpandedLimit(key)
  registerOpenedChat(key)
}

const openTiledSessions = (sessions, mode = 'small') => {
  const unique = [...new Map(sessions.map(item => [`${item.projectType || item.kind}:${item.projectId}`, item])).values()]
  const limit = mode === 'medium' ? 3 : 6
  if (!unique.length || unique.length > limit) return false
  ensurePreferences()
  if(state.taskbarAppearance==='open'){
    const additional=unique.filter(item=>!hasTaskbar(findExistingChat(item.projectId,item.projectType||item.kind)?.key)).length
    if(state.minimizedTasks.length+additional>state.taskbarVisibleCount){ElMessage.warning(`最多保留 ${state.taskbarVisibleCount} 个会话条，请先关闭已有会话条`);return false}
  }
  floatWindowSnapshot = null
  state.layout = 'float'; state.tileMode = mode === 'medium' ? 'medium' : 'small'
  state.workspaceMaximized = false; state.workspaceOpened = false; state.pinnedKey = ''
  let keys
  openingTiledSessions=true
  try{keys=unique.map(item => openChat({ ...item, projectType: item.projectType || item.kind }))}
  finally{openingTiledSessions=false}
  state.windows.filter(item=>!keys.includes(item.key)&&!item.minimized).forEach(item=>minimizedTasks.minimize(item.key,false,true,false))
  state.windows.forEach(item => { item.minimized = !keys.includes(item.key); if (!item.minimized) item.sizeMode = state.tileMode })
  state.activeKey = keys[0]
  persistPreferences()
  return true
}

const exitTiling = () => { state.tileMode = ''; setLayout('workspace') }

const duplicateChat = (key = state.activeKey) => {
  const source = state.windows.find(item => item.key === key)
  if (!source || !['annotation', 'translation'].includes(source.projectType)) return null
  if(!canRegisterOpenedChat())return null
  floatWindowSnapshot = null
  state.layout = 'float'; state.tileMode = source.sizeMode === 'medium' ? 'medium' : 'small'
  state.workspaceMaximized = false; state.workspaceOpened = false; state.pinnedKey = ''; source.minimized = false
  return openChat({ projectId: source.projectId, projectType: source.projectType, title: source.title, subtitle: source.subtitle, projectStatus: source.projectStatus, allowDuplicate: true })
}

const minimizedTasks=createChatMinimizedTasks(state,{changed:persistPreferences,
  limitReached:()=>ElMessage.warning(`最多保留 ${state.taskbarVisibleCount} 个会话条，请先关闭已有会话条`),
  captureExtra:()=>({floatWindows:floatWindowSnapshot?[...floatWindowSnapshot]:null,maximizedRestoreX,maximizedRestoreY,maximizedRestoreReady}),
  restoreExtra:extra=>{if(!extra)return;floatWindowSnapshot=extra.floatWindows?new Map(extra.floatWindows):null;maximizedRestoreX=extra.maximizedRestoreX;maximizedRestoreY=extra.maximizedRestoreY;maximizedRestoreReady=extra.maximizedRestoreReady}})
const restoreMinimizedTask=id=>{const key=minimizedTasks.cycle(id);if(key){if(state.layout==='workspace'){ensureWorkspacePlaced();focusWorkspace()}else{focusChat(key);enforceExpandedLimit(key)}}}
const minimizeSingleChat=key=>minimizedTasks.minimize(key,false)
const closeMinimizedTask=id=>{const task=state.minimizedTasks.find(row=>row.id===id);if(task){for(const key of [...task.keys])closeChat(key,{removeBar:true});minimizedTasks.removeTask(id);if(!state.windows.length)state.workspaceOpened=false}}
const setTaskbarDisplay=(mode,count=state.taskbarVisibleCount)=>{if(!['expanded','collapsed','partial'].includes(mode))return;const limit=Math.max(1,Math.min(10,Number(count)||10));if(limit<state.minimizedTasks.length){ElMessage.warning(`当前已打开 ${state.minimizedTasks.length} 个会话条，请先关闭多余会话条`);return}state.taskbarMode=mode;state.taskbarVisibleCount=limit;persistPreferences()}
const setTaskbarAppearance=value=>{if(!['manual','open'].includes(value))return;state.taskbarAppearance=value;persistPreferences()}
const getMinimizedTasks=()=>state.minimizedTasks.map(task=>({...task,title:minimizedTaskTitle(task,state.windows)}))

export const useProjectChatDock = () => ({
  restoreMinimizedTask,closeMinimizedTask,closeAllTaskbars,setTaskbarDisplay,setTaskbarAppearance,getMinimizedTasks,minimizeSingleChat,
  revealSession,
  openTiledSessions,
  exitTiling,
  duplicateChat,
  state,
  openChat,
  closeChat,
  closeSessionEntry,
  setManualUnread,
  restoreClosedSession,
  syncClosedSessionCatalog,
  removeClosedHistory,
  clearClosedHistory,
  closeAllChats,
  closeWorkspaceSession,
  minimizeChat,
  restoreChat,
  focusChat,
  focusWorkspace,
  updateChatMeta,
  setPosition,
  setFloatRect,
  setWorkspacePosition,
  clampAllPositions,
  incrementUnread,
  cycleSize,
  setSize,
  setWorkspaceSize,
  pinChat,
  openFullscreen,
  toggleQuickSize,
  cycleWorkspaceSize,
  toggleWorkspaceMaximize,
  setLayout,
  openIndependentWindows,
  selectSession,
  minimizeWorkspace,
  restoreWorkspace,
  ensurePreferences,
  ensureWorkspacePlaced,
})

export const PROJECT_CHAT_WINDOW_SIZE = { width: WINDOW_WIDTH, height: WINDOW_HEIGHT }
export const PROJECT_CHAT_COMPACT_WIDTH = COMPACT_SCREEN_WIDTH
