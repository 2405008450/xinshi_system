// 仅保留本次登录、当前浏览器标签页的筛选，不写入永久偏好或表单草稿。
export function getWorkbenchFilterStorageKey(scope, userId, userName = '') {
  const owner = String(userId || userName || 'anonymous').trim() || 'anonymous'
  return `workbench-filters:${scope}:${owner}`
}

export function createFilterSessionStore() {
  const entries = new Map()
  const copy = value => value === undefined ? undefined : structuredClone(value)
  return {
    read(scope, field) { return copy(entries.get(scope)?.[field]) },
    has(scope, field) { return Object.hasOwn(entries.get(scope) || {}, field) },
    write(scope, values) { entries.set(scope, { ...entries.get(scope), ...copy(values) }) },
    clear() { entries.clear() },
  }
}
