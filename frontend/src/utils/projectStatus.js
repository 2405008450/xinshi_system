import { isBlankFilter, isBlankValue } from './listFieldFilters.js'

const TRANSLATION_STATUS_ALIASES = {
  '简单需求': 'simple_requirement',
  '原文件+简单需求': 'source_file_simple_requirement',
  pending: 'pending_confirmation',
  in_progress: 'confirmed',
  completed: 'sent_to_client',
  terminated: 'cancelled',
}

export const PROJECT_STATUS_OPTIONS = {
  translation: [
    { value: 'cost_calculation', label: '计算费用' },
    { value: 'initial_consultation', label: '初步咨询' },
    { value: 'simple_requirement', label: '简单需求' },
    { value: 'source_file_simple_requirement', label: '原文件+简单需求' },
    { value: 'pending_confirmation', label: '待确认' },
    { value: 'confirmed', label: '已确认' },
    { value: 'organized', label: '已整理' },
    { value: 'arranged', label: '已安排' },
    { value: 'translator_assigned', label: '已排译员' },
    { value: 'sent_to_translator', label: '已发译员' },
    { value: 'translator_returned', label: '译员发回' },
    { value: 'special_checked', label: '已专检' },
    { value: 'typeset', label: '已排版' },
    { value: 'special_checked_typeset', label: '已专检排版' },
    { value: 'reviewed', label: '已审核' },
    { value: 'sent_to_client', label: '已发客户' },
    { value: 'client_feedback', label: '客户反馈' },
    { value: 'feedback_sent_to_client', label: '反馈后发客户' },
    { value: 'cancelled', label: '已取消' },
    { value: 'partially_cancelled', label: '已部分取消' },
    { value: 'paused', label: '已暂停' },
  ],
  interpretation: [
    { value: 'initial_follow_up', label: '初步跟进中' },
  { value: 'client_contract_signed', label: '客户合同签署' },
  { value: 'interpreter_contract_signed', label: '译员合同签署' },
  { value: 'both_contracts_signed', label: '客户+译员合同签署' },
  { value: 'client_interpreter_connected', label: '客户与译员对接' },
    { value: 'candidates_provided', label: '已提供人选' },
    { value: 'candidates_added', label: '人选增加' },
    { value: 'candidates_adjusted', label: '人选调整' },
    { value: 'client_selected', label: '客户已定人选' },
    { value: 'client_changed', label: '客户改变人选' },
  { value: 'client_cancelled', label: '客户取消人选' },
  { value: 'client_added', label: '客户增加人选' },
  { value: 'client_reduced', label: '客户减少人数' },
  { value: 'client_mixed', label: '客户增减人选' },
    { value: 'deal_pending_execution', label: '已成交待执行' },
    { value: 'in_progress', label: '进行中' },
    { value: 'cancelled', label: '已取消' },
    { value: 'partially_cancelled', label: '已部分取消' },
    { value: 'ended', label: '已结束' },
    { value: 'settled', label: '已结款' },
  ],
  annotation: [
    {value:"assessment_preparation",label:"准备考核"},{value:"assessment_in_progress",label:"考核中"},{value:"assessment_completed",label:"考核结束"},
    { value: 'initial_consultation', label: '初步咨询' },
    { value: 'consultation_no_result', label: '初步咨询后无结果' },
    { value: 'resource_sourcing', label: '资源开拓' },
    { value: 'resource_sourcing_cancelled', label: '取消资源开拓' },
    { value: 'trial_preparation', label: '试标准备' },
    { value: 'trial_in_progress', label: '试标中' },
    { value: 'trial_submitted', label: '试标已提交' },
    { value: 'trial_passed', label: '试标通过' },
    { value: 'trial_failed', label: '试标未通过' },
    { value: 'trial_partially_passed', label: '部分试标通过' },
    { value: 'project_in_progress', label: '项目进行中' },
    { value: 'sent_to_client', label: '已发客户' },
    { value: 'client_feedback', label: '客户反馈' },
    { value: 'cancelled', label: '已取消' },
    { value: 'partially_cancelled', label: '已部分取消' },
    { value: 'paused', label: '暂停' },
    { value: 'actively_abandoned', label: '主动放弃' },
    { value: 'ended', label: '已结束' },
  ],
  development: ['待启动','进行中','待验收','已交付','已暂停','已取消'].map(value=>({value,label:value})),
  recruitment: [
    { value: 'pending_setup', label: '新建待立项' },
    { value: 'sourcing', label: '立项启动（寻访阶段）' },
    { value: 'recommending', label: '简历推荐中' },
    { value: 'interviewing', label: '面试进行中' },
    { value: 'offer_negotiation', label: 'Offer谈判阶段' },
    { value: 'pending_onboard', label: '候选人待入职' },
    { value: 'probation', label: '已入职保用期' },
    { value: 'cancelled', label: '项目取消' },
    { value: 'closed', label: '项目结案' },
  ],
}

const PROJECT_STATUS_TYPES = {
  cost_calculation: 'info',
  pending_confirmation: 'info',
  confirmed: 'primary',
  organized: 'primary',
  arranged: 'primary',
  translator_assigned: 'warning',
  sent_to_translator: 'warning',
  translator_returned: 'primary',
  special_checked: 'primary',
  typeset: 'primary',
  special_checked_typeset: 'primary',
  reviewed: 'success',
  sent_to_client: 'success',
  client_feedback: 'warning',
  feedback_sent_to_client: 'success',
  cancelled: 'danger',
  partially_cancelled: 'warning',
  paused: 'warning',
  actively_abandoned: 'danger',
  initial_follow_up: 'warning',
  candidates_provided: 'primary',
  candidates_added: 'primary',
  candidates_adjusted: 'warning',
  client_selected: 'primary',
  client_changed: 'warning',
  deal_pending_execution: 'primary',
  in_progress: 'primary',
  ended: 'success',
  settled: 'success',
  initial_consultation: 'info',
  consultation_no_result: 'info',
  resource_sourcing: 'primary',
  resource_sourcing_cancelled: 'danger',
  trial_preparation: 'warning',
  trial_in_progress: 'warning',
  trial_submitted: 'primary',
  trial_passed: 'success',
  trial_failed: 'danger',
  trial_partially_passed: 'warning',
  project_in_progress: 'primary',
  pending_setup: 'info',
  sourcing: 'primary',
  recommending: 'warning',
  interviewing: 'warning',
  offer_negotiation: 'warning',
  pending_onboard: 'primary',
  probation: 'success',
  full_time_dispatch: 'success',
  closed: 'success',
}

const LABEL_BY_VALUE = Object.fromEntries(
  Object.values(PROJECT_STATUS_OPTIONS).flat().map((item) => [item.value, item.label])
)

export function resolveProjectType(row) {
  return row?.project_type || 'translation'
}

export function resolveProjectId(row) {
  return row?.project_id || row?.translation_project_id || row?.id || ''
}

export function normalizeProjectStatus(projectType, status) {
  if (!status) return ''
  const value = String(status).trim()
  if ((projectType || 'translation') === 'translation') {
    const normalized = value === '已安排' ? 'arranged' : value === '初步咨询' ? 'initial_consultation' : value.toLowerCase()
    return TRANSLATION_STATUS_ALIASES[normalized] || normalized
  }
  return value
}

export function filterTranslationSubOrdersByStatus(subOrders, selectedStatuses) {
  if (!Array.isArray(subOrders)) return []
  if (isBlankFilter(selectedStatuses)) return subOrders.filter(subOrder => isBlankValue(subOrder?.status))

  const statusValues = Array.isArray(selectedStatuses)
    ? selectedStatuses
    : (selectedStatuses ? [selectedStatuses] : [])
  const normalizedStatuses = new Set(
    statusValues
      .map((status) => normalizeProjectStatus('translation', status))
      .filter(Boolean)
  )

  if (!normalizedStatuses.size) return subOrders
  return subOrders.filter((subOrder) => (
    normalizedStatuses.has(normalizeProjectStatus('translation', subOrder?.status))
  ))
}

const dispatchStatuses = PROJECT_STATUS_OPTIONS.recruitment.map(item =>
  item.value === 'probation' ? { ...item, label: '已派遣/执行中' } : item
)

export function getProjectStatusOptions(projectType, subtype) {
  if (projectType === 'recruitment' && subtype === '全职外派') return dispatchStatuses
  return PROJECT_STATUS_OPTIONS[projectType] || PROJECT_STATUS_OPTIONS.translation
}

export function getProjectStatusLabel(projectType, status, subtype) {
  const normalized = normalizeProjectStatus(projectType, status)
  if (projectType === 'recruitment' && normalized === 'full_time_dispatch') return '全职外派（历史状态）'
  const typed = getProjectStatusOptions(projectType, subtype).find((item) => item.value === normalized)
  return typed?.label || LABEL_BY_VALUE[normalized] || status || '-'
}

export function getProjectStatusType(projectType, status) {
  const normalized = normalizeProjectStatus(projectType, status)
  if ((projectType || 'translation') === 'translation') {
    if (normalized === 'client_feedback') return 'success'
    if (normalized === 'partially_cancelled') return 'danger'
  }
  return PROJECT_STATUS_TYPES[normalized] || 'info'
}

export function isProjectStatusOptionDisabled(projectType, optionValue, currentStatus) {
  return optionValue === normalizeProjectStatus(projectType, currentStatus)
}
