import { createIdempotencyKey } from './idempotency.js'

// 普通草稿可以跨窗口恢复录入内容，只有结果尚未确认的提交才需要找回原请求。
export function translationCreationKeys(context) {
  const pending = context?.pendingCreation === true && typeof context.creationKey === 'string'
    ? context.creationKey : ''
  return { key: pending || createIdempotencyKey(), pending }
}
