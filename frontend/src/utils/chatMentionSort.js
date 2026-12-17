import { businessDateTimeInputValue } from './dateTime.js'

export const mentionSortOptions = [
  { value: 'time_desc', label: '提及时间：最新在前' },
  { value: 'time_asc', label: '提及时间：最早在前' },
  { value: 'customer_asc', label: '客户：升序' },
  { value: 'customer_desc', label: '客户：倒序' },
]

// 从小到大排列，既用于顶部选择，也决定列表底部的下一档加载范围。
export const mentionHistoryRanges = [
  { value: 'today', label: '今天', title: '今天零点起' },
  { value: 'yesterday', label: '昨天至今', title: '昨天和今天', more: '昨天的提及' },
  { value: 'week', label: '过去一周', title: '含今天的最近 7 天', more: '过去一周的提及' },
  { value: 'month', label: '过去一个月', title: '含今天的最近 30 天', more: '过去一个月的提及' },
  { value: 'all', label: '全部', title: '全部历史提及', more: '全部历史提及' },
]

// 服务端已按筛选后的完整结果排序。仅合并相邻记录，跨页追加也从同一列表计算。
export function groupConsecutiveMentions(items, combine = true) {
  const groups = []
  for (const item of items) {
    const previous = groups.at(-1)
    if (combine && item.key && previous?.[0].key === item.key) previous.push(item)
    else groups.push([item])
  }
  return groups
}

// 按会话排序时，未读记录可能在下一页。其他排序只合并本段相邻的提及。
export function mentionGroupHasUnread(group) {
  return group.some(item => item.unread === true || item.sessionHasUnread === true)
}

export function latestMentionAt(session) {
  return (session.variants || [session]).reduce((latest, row) =>
    mentionStamp(row.latestMentionAt) > mentionStamp(latest) ? row.latestMentionAt : latest, null)
}
function mentionStamp(value) {
  if (!value) return 0
  const normalized = businessDateTimeInputValue(value)
  return normalized ? Date.parse(normalized.replace(' ', 'T') + '+08:00') : 0
}
export function compareMentionSessions(a, b, sort = 'time_desc') {
  const unread = Number(Number(b.mentionUnread) > 0) - Number(Number(a.mentionUnread) > 0)
  if (unread) return unread
  if (sort.startsWith('customer_')) {
    const left = a.customerName || '', right = b.customerName || ''
    const missing = Number(!left) - Number(!right)
    if (missing) return missing
    const customer = left.localeCompare(right, 'zh-CN', { numeric: true, sensitivity: 'base' })
    if (customer) return sort === 'customer_desc' ? -customer : customer
  }
  const time = mentionStamp(latestMentionAt(a)) - mentionStamp(latestMentionAt(b))
  return (sort === 'time_asc' ? time : -time) || String(a.key).localeCompare(String(b.key))
}
