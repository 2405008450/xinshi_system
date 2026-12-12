import api from './index'

const root = '/translation-projects'
const projectPath = id => `${root}/${encodeURIComponent(id)}/ai-sync`
export const getAiSyncOptions = (config = {}) => api.get(`${root}/ai-sync/options`, { timeout: 150000, ...config })
export const getAiSync = (id, config = {}) => api.get(projectPath(id), { timeout: 120000, ...config })
export const syncAiProject = (id, data) => api.post(`${projectPath(id)}/project`, data, { timeout: 120000 })
export const searchAiRemoteProjects = (id, search, config = {}) => api.get(`${projectPath(id)}/remote-candidates`, { params: search ? { search } : {}, timeout: 45000, ...config })
export const bindAiProject = (id, aiProjectId) => api.post(`${projectPath(id)}/bind`, { ai_project_id: aiProjectId }, { timeout: 60000 })
export const uploadAiLocalFiles = (id, files, params, projectOptions) => {
  const body = new FormData()
  files.forEach(file => body.append('files', file))
  Object.entries(params).forEach(([key, value]) => {
    if (Array.isArray(value)) value.forEach(item => body.append(key, String(item)))
    else if (value !== null && value !== undefined && value !== '') body.append(key, String(value))
  })
  body.append('project_options', JSON.stringify(projectOptions))
  return api.post(`${projectPath(id)}/upload`, body, { timeout: 300000, headers: { 'Content-Type': undefined } })
}
export const uploadAiUncFiles = (id, data) => api.post(`${projectPath(id)}/upload-unc`, data, { timeout: 300000 })
export const getAiImportTask = (id, config = {}) => api.get(`${root}/ai-sync/import-tasks/${encodeURIComponent(id)}`, { timeout: 45000, ...config })
export const createAiSsoLaunch = (data = {}) => api.post(`${root}/ai-sync/sso-launch`, data, { timeout: 30000 })
export const startAiPretranslation = (id, data) => api.post(`${projectPath(id)}/pretranslation-runs`, data, { timeout: 60000 })
export const getAiPretranslationRun = (id, runId, config = {}) => api.get(`${projectPath(id)}/pretranslation-runs/${encodeURIComponent(runId)}`, { timeout: 30000, ...config })
export const getAiActivePretranslationTasks = (id, config = {}) => api.get(`${projectPath(id)}/pretranslation-tasks/active`, { timeout: 30000, ...config })
export const cancelAiPretranslationTask = (id, taskId) => api.post(`${projectPath(id)}/pretranslation-tasks/${encodeURIComponent(taskId)}/cancel`, {}, { timeout: 30000 })
export const unbindAiProject = id => api.delete(`${projectPath(id)}/binding`)
