import { onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '@/api'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'

export function useProjectCreationReport(projectType, { restore = true } = {}) {
  const pendingReportId = ref('')
  const skippedReportIds = new Set()
  let afterReport
  let active = true
  async function restorePending() {
    try {
      const rows = await api.get(`/projects/${projectType}/work-report/pending`)
      const next = (rows || []).find(row => row?.id && !skippedReportIds.has(String(row.id)))
      if (active && !pendingReportId.value) pendingReportId.value = next?.id || ''
    } catch (error) {
      if (active) ElMessage.error(getLocalizedErrorMessage(error, '待填写工作报告加载失败，请刷新重试'))
    }
  }
  function requireReport(project) {
    if (project?.id) skippedReportIds.delete(String(project.id))
    pendingReportId.value = project.id
  }
  function afterReportSaved(callback) {
    if (pendingReportId.value) afterReport = callback
    else callback()
  }
  async function completeReport(payload = {}) {
    const currentId = String(pendingReportId.value || '')
    if (currentId && (payload?.result?.completed || payload?.dismissed)) skippedReportIds.add(currentId)
    pendingReportId.value = ''
    const callback = afterReport
    afterReport = undefined
    if (!payload?.deferred) callback?.()
    if (restore && !payload?.deferred) await restorePending()
  }
  function beforeUnload(event) {
    if (pendingReportId.value) { event.preventDefault(); event.returnValue = '' }
  }
  onBeforeRouteLeave(() => {
    if (!pendingReportId.value) return true
    ElMessage.warning('请先填写并保存本次新增项目工作报告')
    return false
  })
  onMounted(() => {
    window.addEventListener('beforeunload', beforeUnload)
    if (restore) void restorePending()
  })
  onBeforeUnmount(() => { active = false; window.removeEventListener('beforeunload', beforeUnload) })
  return { pendingReportId, requireReport, afterReportSaved, completeReport }
}
