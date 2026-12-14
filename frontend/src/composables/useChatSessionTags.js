import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { createUuid } from '@/utils/uuid'

export const tagColors = [
  ['蓝色', '#2563eb'], ['绿色', '#047857'], ['橙色', '#c2410c'], ['红色', '#be123c'],
  ['紫色', '#7e22ce'], ['青色', '#0e7490'], ['粉色', '#be185d'], ['灰色', '#475569'],
]
const accounts = new Map()

function read(key) {
  try {
    const data = JSON.parse(localStorage.getItem(key) || '[]')
    return data.filter(tag => typeof tag?.id === 'string' && typeof tag.name === 'string' &&
      tagColors.some(([, color]) => color === tag.color) && Array.isArray(tag.keys) &&
      tag.keys.every(value => typeof value === 'string'))
  } catch { return [] }
}

export function useChatSessionTags() {
  const key = 'xinshi.chatSessionTags.' + localStorage.getItem('user_id')
  if (accounts.has(key)) return accounts.get(key)
  const tags = ref(read(key))
  const bySession = computed(() => {
    const index = new Map()
    for (const tag of tags.value) for (const session of tag.keys) {
      if (!index.has(session)) index.set(session, [])
      index.get(session).push(tag)
    }
    return index
  })
  function commit(next) {
    try { localStorage.setItem(key, JSON.stringify(next)) }
    catch { ElMessage.error('标签保存失败，请检查浏览器存储空间'); return false }
    tags.value = next
    return true
  }
  function save(id, text, color, sessionKey) {
    const name = text.trim()
    if (!name || name.length > 20) return '请填写 1 至 20 个字的标签名称'
    if (tags.value.some(tag => tag.id !== id && tag.name.toLowerCase() === name.toLowerCase())) return '标签名称已存在'
    const next = id ? tags.value.map(tag => tag.id === id ? { ...tag, name, color } : tag)
      : [...tags.value, { id: createUuid(), name, color, keys: [sessionKey] }]
    return commit(next) ? '' : '未保存，请重试'
  }
  function toggle(id, sessionKey) {
    commit(tags.value.map(tag => tag.id !== id ? tag : {
      ...tag, keys: tag.keys.includes(sessionKey) ? tag.keys.filter(value => value !== sessionKey) : [...tag.keys, sessionKey],
    }))
  }
  const store = { tags, bySession, save, toggle, remove: id => commit(tags.value.filter(tag => tag.id !== id)) }
  accounts.set(key, store)
  return store
}

export function useSessionTagFilter() {
  const { tags } = useChatSessionTags()
  const selected = ref([])
  const matchedKeys = computed(() => {
    const active = tags.value.filter(tag => selected.value.includes(tag.id))
    return active.length ? new Set(active.flatMap(tag => tag.keys)) : null
  })
  return { selected, matchedKeys }
}
