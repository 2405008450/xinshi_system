import api from './index'

export const getMyWorkItems = () => api.get('/work-items/my')
export const getUnifiedProjectTasks = (params, config = {}) => api.get('/work-items/project-tasks', { ...config, params })

export const getNonProjectTasks = (params) => api.get('/non-project-tasks', { params })
export const createNonProjectTask = (data) => api.post('/non-project-tasks', data)
export const updateNonProjectTask = (id, data) => api.patch(`/non-project-tasks/${id}`, data)
export const changeNonProjectTaskStatus = (id, action, note = '') =>
  api.post(`/non-project-tasks/${id}/actions/${action}`, { note })

export const createTaskRecurrence = (data) => api.post('/non-project-tasks/recurrences', data)
export const getTaskRecurrences = () => api.get('/non-project-tasks/recurrences')
export const setTaskRecurrenceActive = (id, active) =>
  api.patch(`/non-project-tasks/recurrences/${id}/active`, null, { params: { active } })

export const createWorkEntry = (data) => api.post('/work-entries', data)
export const getWorkEntries = (params) => api.get('/work-entries', { params })
export const updateWorkEntry = (id, data) => api.patch(`/work-entries/${id}`, data)

export const previewDailyReport = (reportDate, refresh = false, config = {}) =>
  api.get('/daily-reports/preview', { ...config, params: { report_date: reportDate, refresh } })
export const saveDailyReport = (reportDate, data) =>
  api.put(`/daily-reports/${reportDate}`, data)
export const finalizeDailyReport = (reportDate, data) =>
  api.post(`/daily-reports/${reportDate}/finalize`, data)
export const withdrawDailyReport = (reportDate) =>
  api.post(`/daily-reports/${reportDate}/withdraw`)
export const exportDailyReport = (reportDate) =>
  api.get(`/daily-reports/${reportDate}/export`, { responseType: 'blob' })
export const getDailyReportMailAccount = () => api.get('/daily-reports/mail-account')
export const saveDailyReportMailAccount = (authorizationCode) =>
  api.put('/daily-reports/mail-account', { authorization_code: authorizationCode })
export const verifyDailyReportMailAccount = () => api.post('/daily-reports/mail-account/verify')
export const deleteDailyReportMailAccount = () => api.delete('/daily-reports/mail-account')
export const previewDailyReportMail = (reportDate) =>
  api.get(`/daily-reports/${reportDate}/mail-preview`)
export const sendDailyReportMail = (reportDate, data) =>
  api.post(`/daily-reports/${reportDate}/send`, data, { timeout: 30000 })
export const getDailyReportDeliveries = (reportDate) =>
  api.get(`/daily-reports/${reportDate}/deliveries`)

export const getDailyReportEditorContext = () => api.get('/daily-reports/editor-context')
export const getUnfinishedReportCarryover = (date,config={}) => api.get('/daily-reports/unfinished-carryover',{...config,params:{report_date:date}})
export const createDailyReportCategory = data => api.post('/daily-reports/categories', data)
export const createDailyReportCategoryGroup = data => api.post('/daily-reports/category-groups',data)
export const savePreferredReportTypes = types => api.put('/daily-reports/preferred-types', { types })
export const createLayoutTaskPreset = name => api.post('/daily-reports/layout-task-presets',{parent:'__layout_tasks__',name})
export const updateLayoutTaskPreset = (old_name,name) => api.put('/daily-reports/layout-task-presets',{old_name,name})
export const deleteLayoutTaskPreset = name => api.delete('/daily-reports/layout-task-presets',{params:{name}})
export const getReportAccessContext = () => api.get('/daily-reports/access-context')
export const getReportAccessSettings = () => api.get('/daily-reports/access-settings')
export const createReportAccessRule = data => api.post('/daily-reports/access-settings', data)
export const updateReportAccessRule = (id, data) => api.put(`/daily-reports/access-settings/${id}`, data)
export const getReceivedReportSenders = () => api.get('/daily-reports/received-senders')
export const getReceivedReports = (params, config = {}) => api.get('/daily-reports/received', {...config, params})
export const getReceivedReport = id => api.get(`/daily-reports/received/${id}`)
export const getReportReviewDirectory = () => api.get('/daily-reports/review-directory')
export const getReportClientOptions = (params, config = {}) => api.get('/daily-reports/client-options', {...config, params})
export const getReportStatistics = (params,config={}) => api.get('/daily-reports/statistics',{...config,params})
export const getReportMissingAlerts = (params, config = {}) => api.get('/daily-reports/missing-alerts', { ...config, params })
export const getReportIdleStatistics = (params, config = {}) => api.get('/daily-reports/idle-statistics', { ...config, params })
export const getReportOvertimeStatistics = (params, config = {}) => api.get('/daily-reports/overtime-statistics', { ...config, params })
export const getReportFeedback = id => api.get(`/daily-reports/feedback/${id}`)
export const getReportFeedbackRecipients = id => api.get(`/daily-reports/feedback/${id}/recipients`)
export const addReportFeedback = (id,data) => api.post(`/daily-reports/feedback/${id}`,data)
export const getReportFeedbackInbox = params => api.get('/daily-reports/feedback-inbox',{params})
export const getReportRevisionHistory = id => api.get(`/daily-reports/history/${id}`)
export const amendDailyReport = (date,data) => api.post(`/daily-reports/${date}/amend`,data)

export const getMyProjectTasks = (params,config={}) => api.get('/work-items/my-projects',{...config,params})

export const getReportDinnerStatistics = (params,config={}) => api.get('/daily-reports/dinner-statistics',{...config,params})

export const createReportTertiaryCategory = data => api.post('/daily-reports/tertiary-categories',data)

export const createPrivateReportCategory=data=>api.post('/daily-reports/custom-categories',data)
export const saveReportCommonTypes=paths=>api.put('/daily-reports/common-types',{paths})
export const getReportCategoryAudit=(params,config={})=>api.get('/daily-reports/category-audit',{...config,params})
