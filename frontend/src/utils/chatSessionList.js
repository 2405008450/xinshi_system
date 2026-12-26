import { businessDateTimeInputValue } from './dateTime.js'
import { matchesSearch } from './searchMatching.js'

// 群聊名称和订单号与会话目录接口的 title、subtitle 使用相同的搜索范围。
export function matchesGroupKeyword(session, keyword) {
  return matchesSearch(`${session.title || ''} ${session.subtitle || ''}`, keyword)
}

const messageStamp = value => {
  if (!value) return 0
  const normalized = businessDateTimeInputValue(value)
  return normalized ? Date.parse(normalized.replace(' ', 'T') + '+08:00') : 0
}

export function latestSessionMessageAt(session) {
  return (session.variants || [session]).reduce((latest, row) =>
    messageStamp(row.lastMessage?.createdAt) > messageStamp(latest) ? row.lastMessage.createdAt : latest, null)
}

// 普通会话按所有人的最新消息排列；手动置顶仍有效，提及未读不参与排序。
export function compareSessionActivity(a, b) {
  return Number(!!b.pinned) - Number(!!a.pinned)
    || compareRecentSessionActivity(a, b)
}

export function compareRecentSessionActivity(a, b) {
  return messageStamp(latestSessionMessageAt(b)) - messageStamp(latestSessionMessageAt(a))
    || String(a.key).localeCompare(String(b.key))
}

// 标注子订单由主订单号追加 .001 生成；按订单系列收拢，不能按同名项目合并。
export function sessionListKey(session) {
  const type = session.projectType || session.kind
  const order = String(session.subtitle || '').trim()
  const match = type === 'annotation' && /^(AP-\d{6}-\d+)(?:\.\d{3}){0,2}$/.exec(order)
  return match ? `annotation-order:${match[1]}` : session.key || `${type}:${session.projectId}`
}

const hasConversation = row => row.opened || row.lastMessage || Number(row.unread) > 0 || Number(row.mentionUnread) > 0

export function mentionUnreadCount(sessions) {
  const counts = new Map()
  for (const row of sessions) {
    const key = row.key || row
    counts.set(key, Math.max(counts.get(key) || 0, Number(row.mentionUnread) || 0))
  }
  return [...counts.values()].reduce((sum, count) => sum + count, 0)
}

export function directUnreadCount(sessions) {
  const counts = new Map()
  for (const row of sessions) {
    if ((row.projectType || row.kind) !== 'direct') continue
    const key = row.conversationKey || (row.projectId ? `direct:${row.projectId}` : row.key)
    if (!key) continue
    const unread = Number(row.unread)
    counts.set(key, Math.max(counts.get(key) || 0, Number.isFinite(unread) ? Math.max(0, Math.floor(unread)) : 0))
  }
  return [...counts.values()].reduce((sum, count) => sum + count, 0)
}

export function isActiveChatSession(session,activeKey){
  return !!activeKey&&(session.key===activeKey||!!session.variants?.some(row=>row.key===activeKey))
}
export function recentGroupSessions(sessions,activeKey){
  return groupSessionList(sessions.filter(row=>(row.projectType||row.kind)!=='direct').sort(compareRecentSessionActivity),activeKey).sort(compareRecentSessionActivity)
}

export function sessionUnreadSignal(session) {
  const mentions = Math.max(0, Number(session.mentionUnread) || 0)
  return { mentions, ordinary: (Number(session.unread) || 0) > mentions || !!session.manualUnread }
}

export function hasUnreadSession(session) {
  return Number(session.unread) > 0 || Number(session.mentionUnread) > 0
}

export function firstUnreadMentionSession(sessions) {
  const first = sessions.find(row => Number(row.mentionUnread) > 0)
  if (!first) return null
  // 合并列表项可能选中主订单，实际未读提及来自子订单，必须打开准确订单。
  const unread = (first.variants?.length ? first.variants : [first]).filter(row => Number(row.mentionUnread) > 0)
  const target = unread.find(row => Number(row.mentionUnread) > Number(row.mentionAllUnread || 0) && row.mentionMessageIds?.length)
    || unread.find(row => row.mentionMessageIds?.length) || unread[0]
  if (!target) return null
  const ids = target.mentionMessageIds || []
  if (!ids.length && target.threadNoticeId && target.threadRootId) {
    return { ...target, messageId: target.threadRootId, locateThreadNoticeId: target.threadNoticeId }
  }
  const personal = ids.find(id => String(id) === String(target.firstPersonalMentionId))
  return { ...target, messageId: personal || ids[0] || '' }
}

export function unreadMentionPreview(session) {
  const target = firstUnreadMentionSession([session])
  const order = target?.key !== session.key ? target?.subtitle : ''
  const message = [target?.unreadMentionPreview, target?.lastMessage].find(row =>
    row && target.messageId && String(row.id) === String(target.messageId))
  const personal = Number(target?.mentionUnread) > Number(target?.mentionAllUnread || 0)
  return { order, message, personal }
}

export function filterClosedSessions(sessions, closedKeys = []) {
  const closableDiscussions = new Set(sessions.filter(row => row.deletionProtected).map(row => row.key))
  const closed = new Set(closedKeys.filter(key => !key.startsWith('discussion:') || closableDiscussions.has(key)))
  const closedGroups = new Set(sessions.filter(row => !row.pinned && closed.has(row.key)).map(sessionListKey))
  // 关闭当前订单后，不能用自动关注的空白关联订单重新填回同名列表项；置顶会话始终保留在近期会话中。
  return sessions.filter(row => row.pinned || (!closed.has(row.key) && (!closedGroups.has(sessionListKey(row)) || hasConversation(row))))
}

export function groupSessionList(sessions, activeKey) {
  const groups = new Map()
  for (const session of sessions) {
    const key = sessionListKey(session)
    if (!groups.has(key)) groups.set(key, new Map())
    // 目录与临时窗口可能同时包含同一会话，未读数只能统计一次。
    const members = groups.get(key)
    const previous = members.get(session.key)
    members.set(session.key, previous ? { ...session, ...previous, opened: previous.opened || session.opened } : session)
  }
  return Array.from(groups.values(), members => {
    const catalog = Array.from(members.values())
    // 自动关注只表示目录可见，不能据此把整个订单系列当作已发起的聊天。
    const started = catalog.filter(hasConversation)
    // 尚未发起聊天的系列保留一个入口；有主订单时优先使用主订单。
    const fallback = catalog.reduce((first, row) =>
      String(row.subtitle || '').split('.').length < String(first.subtitle || '').split('.').length ? row : first)
    const variants = started.length ? started : [fallback]
    const selected = variants.find(row => row.key === activeKey) || variants.find(row => row.opened) || variants[0]
    return {
      ...selected,
      catalogKeys: catalog.map(row => row.key),
      unread: variants.reduce((sum, row) => sum + (Number(row.unread) || 0), 0),
      manualUnread: variants.some(row => !!row.manualUnread),
      mentionUnread: variants.reduce((sum, row) => sum + (Number(row.mentionUnread) || 0), 0),
      mentionAllUnread: variants.reduce((sum, row) => sum + (Number(row.mentionAllUnread) || 0), 0),
      variants,
    }
  })
}
