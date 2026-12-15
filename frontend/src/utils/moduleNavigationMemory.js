import { reactive } from 'vue'

const destinations = reactive(new Map())
const owner = () => localStorage.getItem('user_id') || localStorage.getItem('user_name') || ''
export function rememberedModulePath(entry) {
  const root = entry.split(/[?#]/)[0].split('/').filter(Boolean)[0]
  return destinations.get(`${owner()}:${root}`) || entry
}
export function installModuleNavigationMemory(router) {
  const stop = router.afterEach((to, from, failure) => {
    if (failure || to.path === '/login') return
    const root = to.path.split('/').filter(Boolean)[0]
    // 仅保留模块内导航，业务对象编辑链接仍按原入口打开。
    if (['resource-management', 'client-management', 'hr-management', 'administration', 'technology-management', 'sales-management', 'finance-management', 'project-management'].includes(root)) {
      destinations.set(`${owner()}:${root}`, to.fullPath)
    }
  })
  const clear = () => destinations.clear()
  window.addEventListener('auth-session-clearing', clear)
  return () => { stop(); clear(); window.removeEventListener('auth-session-clearing', clear) }
}
