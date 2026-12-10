import api from './index'

const root = '/technical-development'
export const getDevelopmentPeople = () => api.get(`${root}/people`)
export const getDevelopmentTasks = (signal, scope = 'all') => api.get(`${root}/tasks`, { signal, params: { scope } })
export const getDevelopmentTask = (id) => api.get(`${root}/tasks/${id}`)
export const createDevelopmentTask = (data, config = {}) => api.post(`${root}/tasks`, data, { timeout: data.allocations ? 60000 : 10000, ...config })
export const updateDevelopmentTask = (id, data, config = {}) => api.put(`${root}/tasks/${id}`, data, { timeout: data.allocations ? 60000 : 10000, ...config })
export const moveDevelopmentTask = (id, data) => api.put(`${root}/tasks/${id}/parent`, data)
export const deleteDevelopmentTask = (id, revision) => api.delete(`${root}/tasks/${id}`, { params: { revision } })
export const swapDevelopmentTasks = (id, data) => api.put(`${root}/tasks/${id}/swap`, data)
export const openDevelopmentConversation = id => api.post(`${root}/tasks/${id}/conversation`, {}, { timeout: 60000 })
export const saveDevelopmentProgress = (id, data) => api.post(`${root}/tasks/${id}/progress`, data)
export const addDevelopmentFeedback = (id, data) => api.post(`${root}/tasks/${id}/feedback`, data)
export const getDevelopmentReportContext = (id) => api.get(`${root}/tasks/${id}/report`)
export const addDevelopmentReport = (id, data) => api.post(`${root}/tasks/${id}/report`, data)
