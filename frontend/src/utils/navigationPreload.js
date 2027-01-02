import { loadRouteLocation } from 'vue-router'
import { canAccessRoute, hasPermission } from './permission.js'

const pending = new Map()
const projectViews = {
  translation: () => import('@/views/project/translation/ProjectDetails.vue'),
  interpretation: () => import('@/views/project/interpretation/InterpretationProjectDetails.vue'),
  annotation: () => import('@/views/project/AnnotationProjects.vue'),
  recruitment: () => import('@/views/project/RecruitmentProjects.vue'),
}
const financeViews = {
  translation: () => import('@/views/project/translation/CustomerFinance.vue'),
  interpretation: () => import('@/views/project/interpretation/CustomerFinance.vue'),
  annotation: () => import('@/views/project/BusinessFinance.vue'),
  recruitment: () => import('@/views/project/BusinessFinance.vue'),
  development: () => import('@/views/project/BusinessFinance.vue'),
}
const projectSections={
  notices:()=>import('@/views/project/ProjectNotices.vue'),
  translation:{
    arrangements:()=>import('@/views/project/translation/ProjectArrangements.vue'),
    manuscript:()=>import('@/views/manuscript/ManuscriptArrangements.vue'),
    research:projectViews.translation,
    help:()=>import('@/views/project/translation/TranslationHelp.vue'),
  },
  interpretation:{
    'customer-finance':financeViews.interpretation,
    help:()=>import('@/views/project/interpretation/InterpretationHelp.vue'),
  },
  recruitment:{help:()=>import('@/components/common/ProjectBasicsHelp.vue')},
  annotation:{
    arrangements:()=>import('@/views/project/AnnotationArrangementOverview.vue'),
    comparisons:()=>import('@/views/project/AnnotationComparisons.vue'),
    accounts:()=>import('@/views/project/AnnotationAccounts.vue'),
    trials:()=>import('@/views/project/AnnotationTrials.vue'),
    workflow:()=>import('@/views/project/AnnotationWorkflow.vue'),
    notices:()=>import('@/views/project/AnnotationNotices.vue'),
    'transcription-report':()=>import('@/views/project/AnnotationTranscriptionReport.vue'),
  },
}

export function workbenchPreloadSection(route,storage=localStorage,allowed=hasPermission){
  const fallback=allowed('tasks:read')?'my-tasks':'monthly-shift'
  let stored
  try{stored=storage.getItem('workbench_main_tab')}catch{}
  const requested=route.query?.section
  const section=requested==='attendance'?'monthly-shift':['my-tasks','daily-report','received-reports'].includes(requested)?requested:stored
  if(section==='tasks'||section==='today-tasks'||!['my-tasks','monthly-shift','daily-report','received-reports','review-tasks'].includes(section))return fallback
  if(section==='my-tasks'&&!allowed('tasks:read')||['daily-report','received-reports','review-tasks'].includes(section)&&!allowed('reports:read'))return fallback
  return section
}

export function preloadNavigationChild(route){
  if(route.path==='/workbench'){
    const section=workbenchPreloadSection(route)
    if(section==='monthly-shift')return import('@/views/schedule/components/MyMonthlyShift.vue')
    if(section==='daily-report')return import('@/views/schedule/components/DailyReportPanel.vue')
    if(section==='received-reports')return import('@/views/schedule/components/ReceivedWorkReports.vue')
    if(section==='review-tasks')return import('@/views/schedule/components/TodayTasks.vue')
    return Promise.all([
      import('@/views/schedule/components/TodayTasks.vue'),
      import('@/components/meetings/MeetingAssignedTasks.vue'),
      import('@/views/schedule/components/UnifiedTasksPanel.vue'),
      import('@/views/schedule/components/MyThoughts.vue'),
      import('@/views/schedule/components/PendingHandoversPanel.vue'),
    ])
  }
  const finance=route.path.match(/^\/finance-management\/(translation|interpretation|annotation|recruitment|development)$/)
  if(finance)return financeViews[finance[1]]()
  const project=route.path.match(/^\/(translation|interpretation|annotation|recruitment)-details$/)
  if(!project)return Promise.resolve()
  const section=route.query.section,module=project[1]
  const loader=projectSections[module]?.[section]||(section==='notices'?projectSections.notices:projectViews[module])
  return loader()
}


export function resolvePreloadRoute(router,destination) {
  let route=router.resolve(destination)
  for(let depth=0;depth<8;depth++){
    const redirect=route.matched.at(-1)?.redirect
    if(!redirect)return route
    const target=typeof redirect==='function'?redirect(route):redirect
    const next=router.resolve(typeof target==='string'?{path:target,query:route.query,hash:route.hash}:{query:route.query,hash:route.hash,...target})
    if(next.fullPath===route.fullPath)return null
    route=next
  }
  return null
}

// 只在明确悬停或聚焦入口时预取代码；不挂载组件、不读取业务数据、不遍历预加载全系统。
export function preloadNavigation(router, destination) {
  if (!localStorage.getItem('token') || navigator.connection?.saveData) return Promise.resolve()
  const route = resolvePreloadRoute(router,destination)
  if (!route?.matched.length || !canAccessRoute(route)) return Promise.resolve()
  const key = route.path + '?' + new URLSearchParams(route.query).toString()
  if (pending.has(key)) return pending.get(key)
  const request = Promise.all([loadRouteLocation(route),preloadNavigationChild(route)]).catch(() => {pending.delete(key)})
  pending.set(key, request)
  return request
}
