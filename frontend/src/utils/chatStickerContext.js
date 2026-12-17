import { isOptimisticMessage } from './chatOptimistic.js'

// 讨论群使用整数 ID，其他会话使用 UUID。临时消息只预览本人表情，不携带未确认的 ID。
export function chatStickerContext(message, kind = 'project') {
  if (!message || message.recalledAt || message.recalled_at) return undefined
  const senderId = String(message.senderUserId ?? message.sender_user_id ?? '')
  if (message.id == null || isOptimisticMessage(message)) return { kind, senderId }
  return { kind, senderId, messageId: String(message.id) }
}
