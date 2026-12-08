// 仅在回复发送成功后清除对应提醒；不推进阅读位置，也不影响其他提及。
export function settleMentionReply(session, messageId, mentionAll = false) {
  const ids = session.mentionMessageIds || []
  if (!ids.some(id => String(id) === String(messageId))) return session
  const remaining = ids.filter(id => String(id) !== String(messageId))
  const count = Math.max(0, (Number(session.mentionUnread) || 0) - 1)
  return { ...session, mentionMessageIds: remaining, mentionUnread: count,
    mentionAllUnread: Math.min(Math.max(0, (Number(session.mentionAllUnread) || 0) - (mentionAll ? 1 : 0)), count) }
}
