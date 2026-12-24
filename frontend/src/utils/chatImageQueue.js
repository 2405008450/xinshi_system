import { chatFileSupported } from './chatFileTypes.js'
import { getLocalizedErrorMessage } from './errorMessages.js'

export const CHAT_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']
export const CHAT_IMAGE_LIMIT = 9
export const CHAT_IMAGE_MAX_BYTES = 20 * 1024 * 1024

// 状态由调用者提供，兼容 Vue reactive，也便于验证异步上传竞态。
export function createChatImageQueue(items, { upload, createUrl, revokeUrl, warn, allowFiles = false, limit = () => CHAT_IMAGE_LIMIT }) {
  let sequence = 0
  const contains = item => items.some(value => value.key === item.key)
  async function retry(item) {
    if (!contains(item) || item.status === 'uploading') return
    item.status = 'uploading'
    item.error = ''
    const controller = new AbortController()
    item.controller = controller
    try {
      const attachment = await upload(item.file, { signal: controller.signal })
      if (!contains(item) || controller.signal.aborted) return
      item.attachment = attachment
      item.status = 'ready'
    } catch (error) {
      if (!contains(item) || controller.signal.aborted) return
      item.status = 'failed'
      item.error = getLocalizedErrorMessage(error, '图片上传失败，请重试或移除')
    }
  }
  function add(files) {
    for (const file of files) {
      if (allowFiles && !chatFileSupported(file.name)) { warn('附件名称无效或为高风险文件，无法发送'); continue }
      if (!allowFiles && !CHAT_IMAGE_TYPES.includes(file.type)) { warn('仅支持 JPEG、PNG、GIF、WebP 图片'); continue }
      if (!file.size || file.size > CHAT_IMAGE_MAX_BYTES) { warn('文件不能为空，图片最多20MB（10MB以内保留原图），其他文件最多20MB'); continue }
      if (items.length >= limit()) { warn('每条留言最多添加 9 个附件'); break }
      items.push({ key: ++sequence, file, url: createUrl(file), status: 'pending', attachment: null, error: '' })
      // 从响应式数组重新读取，确保异步状态变更触发视图更新。
      void retry(items[items.length - 1])
    }
  }
  function remove(key) {
    const index = items.findIndex(item => item.key === key)
    if (index < 0) return
    items[index].controller?.abort()
    if (items[index].url) revokeUrl(items[index].url)
    items.splice(index, 1)
  }
  function clear() {
    items.forEach(item => { item.controller?.abort(); if (item.url) revokeUrl(item.url) })
    items.splice(0)
  }
  return { add, retry, remove, clear }
}
