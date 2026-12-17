import { onScopeDispose, ref } from 'vue'
import { chatRequest } from '@/api/projectChat'

export const emojiMaxBytes = 10 * 1024
const supported = new Set(['image/png', 'image/jpeg', 'image/gif', 'image/webp'])
const changed = 'chat-custom-emojis-changed'
const currentUser = () => localStorage.getItem('user_id')

export async function collectChatEmoji(context, text) {
  const actor = currentUser()
  if (!actor || !context?.messageId || !context.senderId || context.senderId === actor) {
    throw new Error('只能收藏其他人发来的表情')
  }
  await chatRequest('emojis/collect', {
    method: 'post', data: { messageId: String(context.messageId), chatKind: context.kind, text },
  })
  if (actor !== currentUser()) return false
  window.dispatchEvent(new Event(changed))
  return true
}

// 相同消息中的重复表情共用正在进行的读取，不能跨消息复用读取授权。
const pending = new Map()
export async function readChatEmoji(id, messageId, kind) {
  const actor = currentUser()
  const key = JSON.stringify([actor, id, messageId, kind])
  if (!pending.has(key)) {
    const params = messageId ? { chat_message_id: messageId, chat_kind: kind } : undefined
    const request = chatRequest('emojis/' + id + '/image', { params, responseType: 'blob' })
      .finally(() => pending.delete(key))
    pending.set(key, request)
  }
  const blob = await pending.get(key)
  if (!actor || actor !== currentUser() || !supported.has(blob?.type) || !blob.size || blob.size > emojiMaxBytes) {
    throw new Error('表情图片无法读取')
  }
  return blob
}

// 仅打开自定义页时加载，退出登录或切换账号时丢弃未完成的返回值。
export function useChatCustomEmojis() {
  const items = ref([])
  const loading = ref(false)
  const busy = ref(false)
  const error = ref('')
  const actor = currentUser()
  let closed = false, version = 0, pendingRead
  const active = () => !closed && actor && actor === currentUser()

  async function load() {
    if (!active()) return
    pendingRead?.abort()
    pendingRead = new AbortController()
    const current = ++version
    loading.value = true
    error.value = ''
    try {
      const data = await chatRequest('emojis', { signal: pendingRead.signal })
      if (current === version && active()) items.value = data.items
    } catch (e) {
      if (current === version && active()) error.value = e.detail || '加载表情失败，请重试'
    } finally {
      if (current === version) loading.value = false
    }
  }

  async function mutate(save) {
    if (busy.value || !active()) return false
    busy.value = true
    error.value = ''
    try {
      await save()
      if (actor !== currentUser()) return false
      window.dispatchEvent(new Event(changed))
      return true
    } catch (e) {
      if (active()) error.value = e.detail || e.message || '操作失败，请重试'
      return false
    } finally {
      busy.value = false
    }
  }

  function upload(file) {
    return mutate(async () => {
      if (!file?.size || !supported.has(file.type)) throw new Error('请选择 PNG、JPG、GIF 或 WebP 图片')
      if (file.size > emojiMaxBytes) throw new Error('每个表情不能超过 10 KB')
      if (items.value.filter(item => item.source === 'upload').length >= 3) throw new Error('已上传 3 个，请先删除一个再添加')
      const data = new FormData()
      data.append('file', file)
      await chatRequest('emojis', { method: 'post', data })
    })
  }

  function remove(id) {
    if (!items.value.some(item => item.id === id)) return Promise.resolve(false)
    return mutate(() => chatRequest('emojis/' + id, { method: 'delete' }))
  }

  function dispose() {
    closed = true
    pendingRead?.abort()
    items.value = []
    window.removeEventListener(changed, load)
    window.removeEventListener('auth-session-clearing', dispose)
  }
  window.addEventListener(changed, load)
  window.addEventListener('auth-session-clearing', dispose)
  onScopeDispose(dispose)
  return { items, loading, busy, error, load, upload, remove }
}
