// 合并同一组列表页面都会使用的小模块，避免首次进入时请求大量碎片。
// 只沿静态依赖向上查找；异步窗口的依赖仍保留原来的按需加载边界。
import fs from 'node:fs'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
const sourceRoot=fileURLToPath(new URL('../src',import.meta.url))
const routerFile=path.join(sourceRoot,'router/index.js')
const routeRoots=[...fs.readFileSync(routerFile,'utf8').matchAll(/import\(['"]([^'"]+\.vue)['"]\)/g)].map(match=>{
 const filename=match[1].startsWith('@/')?path.join(sourceRoot,match[1].slice(2)):path.resolve(path.dirname(routerFile),match[1])
 return '/src/'+path.relative(sourceRoot,filename).replaceAll('\\','/')
})
const extraRoots = [
  '/project/translation/ProjectDetails.vue', '/project/translation/CustomerFinance.vue',
  '/project/interpretation/InterpretationProjectDetails.vue', '/project/interpretation/CustomerFinance.vue',
  '/project/AnnotationProjects.vue', '/project/RecruitmentProjects.vue', '/project/BusinessFinance.vue',
  '/client/Clients.vue', '/client/Consultations.vue',
  '/project/AnnotationChildOrders.vue', '/resource/TalentPool.vue',
  '/schedule/components/TodayTasks.vue', '/schedule/components/UnifiedTasksPanel.vue',
  '/schedule/components/MyThoughts.vue', '/schedule/components/PendingHandoversPanel.vue',
].map(path=>'/src/views'+path)
const roots=[...new Set([...routeRoots,...extraRoots,'/src/components/meetings/MeetingAssignedTasks.vue'])].sort()

export function routeSupportChunks() {
  const names = new Map()
  function name(id, context) {
    if (names.has(id)) return names.get(id)
    const pending = [id], visited = new Set()
    let mask = 0n, core = false
    while (pending.length) {
      const next = pending.pop()
      if (visited.has(next)) continue
      visited.add(next)
      const normalized = next.replaceAll('\\', '/')
      if (normalized.endsWith('/src/main.js') || normalized.endsWith('/src/views/schedule/WorkDashboard.vue')) {
        core = true
        break
      }
      const root = roots.findIndex(suffix => normalized.endsWith(suffix))
      if (root >= 0) { mask |= 1n << BigInt(root); continue }
      for (const parent of context.getModuleInfo(next)?.importers || []) pending.push(parent)
    }
    const result = core || !mask ? null : 'route-support-' + mask.toString(16)
    names.set(id, result)
    return result
  }
  return { groups: [{ name, test: /[\\/]src[\\/](?:utils|api|components[\\/]common)[\\/].*\.(?:js|vue)$/, includeDependenciesRecursively: false }] }
}
