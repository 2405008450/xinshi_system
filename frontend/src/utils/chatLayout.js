import { businessDateTimeInputValue } from './dateTime.js'

export const chatAvatarText = name => String(name || '').match(/[\p{L}\p{N}]/u)?.[0]?.toUpperCase() || '聊'
export const chatDayKey = value => businessDateTimeInputValue(value).slice(0, 10)
export const chatClock = value => businessDateTimeInputValue(value).slice(11, 16)

export function chatMessageTime(value, now = new Date(), mode = 'full') {
  if (mode === 'hidden') return ''
  const formatted = businessDateTimeInputValue(value)
  if (!formatted) return '-'
  if (mode === 'time') return formatted.slice(11, 19)
  const day = formatted.slice(0, 10), today = chatDayKey(now)
  const label = mode === 'no-year' ? day.slice(5).replace('-', '月') + '日' : day.replace(/^(\d{4})-(\d{2})-(\d{2})$/, '$1年$2月$3日')
  const difference = Date.parse(`${today}T00:00:00+08:00`) - Date.parse(`${day}T00:00:00+08:00`)
  if (mode === 'default') {
    const date = difference === 0 ? '' : difference === 86400000 ? '昨天' : Number(day.slice(0, 4)) < Number(today.slice(0, 4)) ? label : day.slice(5).replace('-', '月') + '日'
    return `${date ? date + ' ' : ''}${formatted.slice(11, 19)}`
  }
  const date = difference === 0 ? `今天（${label}）` : difference === 86400000 ? `昨天（${label}）` : label
  return `${date} ${formatted.slice(11, 19)}`
}

export function chatDateLabel(value, now = new Date(), withWeekday = false) {
  const day = chatDayKey(value), today = chatDayKey(now)
  if (!day) return ''
  if (day === today) return withWeekday ? '今天' : chatClock(value)
  const stamp = Date.parse(`${day}T00:00:00+08:00`)
  if (Date.parse(`${today}T00:00:00+08:00`) - stamp === 86400000) return '昨天'
  const [, month, date] = day.split('-')
  const label = `${day.slice(0, 4) !== today.slice(0, 4) ? `${day.slice(0, 4)}年` : ''}${Number(month)}月${Number(date)}日`
  return withWeekday ? `${label} 星期${'日一二三四五六'[new Date(stamp + 8 * 3600000).getUTCDay()]}` : label
}

export function chatGroupStart(message, previous) {
  if (!previous || message.recalledAt || previous.recalledAt || message.senderUserId !== previous.senderUserId || chatDayKey(message.createdAt) !== chatDayKey(previous.createdAt)) return true
  // 公共工具将历史聊天无时区值按已确认的 UTC+8 语义解析。
  const stamp = value => Date.parse(businessDateTimeInputValue(value).replace(' ', 'T') + '+08:00')
  const gap = stamp(message.createdAt) - stamp(previous.createdAt)
  return !Number.isFinite(gap) || gap < 0 || gap > 5 * 60000
}

// 以最后一次实际显示的时间为起点，避免连续消息使时间永久隐藏。
export function chatTimestampIndexes(messages, interval = 10 * 60000) {
  const indexes = new Set()
  let lastShown = null
  messages.forEach((message, index) => {
    const formatted = businessDateTimeInputValue(message.createdAt)
    const stamp = formatted ? Date.parse(formatted.replace(' ', 'T') + '+08:00') : NaN
    if (lastShown === null || !Number.isFinite(stamp) || stamp < lastShown || stamp - lastShown >= interval) {
      indexes.add(index)
      lastShown = Number.isFinite(stamp) ? stamp : null
    }
  })
  return indexes
}

// Only the generated emergency-notice prefix (including its legacy marker) changes the session avatar.
export function isUrgentProjectNotice(session){
  const preview=String(session?.lastMessage?.preview||'')
  return /^\s*(?:\*\*急\*\*|[（(]紧急[）)]\s*项目预告知(?:[：:\s]|$))/.test(preview)
}
