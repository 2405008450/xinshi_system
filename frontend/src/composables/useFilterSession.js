import { getCurrentInstance, isReactive, isReadonly, isRef, onBeforeUnmount, toRaw } from 'vue'
import { createFilterSessionStore } from '@/utils/filterSessionStore'

const store = createFilterSessionStore()
const instances = new WeakMap(), groups = new Set()
const owner = () => localStorage.getItem('user_id') || localStorage.getItem('user_name') || 'anonymous'
const copy = value => {
  value = toRaw(value)
  if (value instanceof Date) return new Date(value.getTime())
  if (Array.isArray(value)) return value.map(copy)
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, copy(item)]))
  return value
}

function groupFor(module) {
  const instance = getCurrentInstance()
  if (!instance) throw new Error('筛选状态必须在 setup 中注册')
  let modules = instances.get(instance)
  if (!modules) instances.set(instance, modules = new Map())
  if (modules.has(module)) return modules.get(module)
  // 同一组件在不同业务对象中使用时，不能相互覆盖条件。
  const identities = []
  for (let parent = instance; parent; parent = parent.parent) {
    const props = parent.props || {}
    const identity = Object.entries(props).filter(([key, value]) => /^(?:id|.*Id|.*_id|scope|.*Scope|kind|type|month|billingMonth|periodNumber|module|required|special|admin|customerView)$/.test(key) && ['string', 'number', 'boolean'].includes(typeof value))
    if (identity.length || parent.vnode.key != null) identities.push([parent.type.__file || parent.type.name, parent.vnode.key, identity])
  }
  const group = { scope: JSON.stringify([owner(), location.pathname, module, identities]), path: location.pathname, owner: owner(), bindings: new Map(), locked: false, disabled: false }
  group.save = () => {
    if (group.disabled || group.owner !== owner()) return
    const values = {}
    for (const [key, binding] of group.bindings) values[key] = copy(binding.read())
    store.write(group.scope, values)
  }
  groups.add(group); modules.set(module, group)
  onBeforeUnmount(() => {
    if (!group.locked) group.save()
    groups.delete(group)
  })
  return group
}

export function useFilterSession(module, state) {
  const group = groupFor(module)
  for (const [key, target] of Object.entries(state)) {
    if (group.bindings.has(key) || isReadonly(target) || (!isRef(target) && !isReactive(target))) continue
    const binding = {
      read: () => toRaw(isRef(target) ? target.value : target),
      write(value) {
        if (isRef(target)) target.value = copy(value)
        else { for (const key of Object.keys(target)) delete target[key]; Object.assign(target, copy(value)) }
      },
    }
    binding.initial = copy(binding.read())
    group.bindings.set(key, binding)
    if (store.has(group.scope, key)) binding.write(store.read(group.scope, key))
  }
}

export function useFilterSessionReset(module) {
  const group = groupFor(module)
  return (fields) => {
    for (const [key, binding] of group.bindings) if (!Array.isArray(fields) || fields.includes(key)) binding.write(binding.initial)
    group.save()
  }
}

// 导航开始前留存，避免原页面的 route watcher 在卸载前改写页签和条件。
export function installFilterSessions(router) {
  const removeBefore = router.beforeEach((to, from) => {
    if (to.path !== from.path) for (const group of groups) if (group.path === from.path) { group.save(); group.locked = true }
  })
  const removeAfter = router.afterEach(() => {
    for (const group of groups) if (group.path === location.pathname) group.locked = false
  })
  const clear = () => {
    store.clear()
    for (const group of groups) group.disabled = true
  }
  window.addEventListener('auth-session-clearing', clear)
  return () => { removeBefore(); removeAfter(); clear(); window.removeEventListener('auth-session-clearing', clear) }
}
