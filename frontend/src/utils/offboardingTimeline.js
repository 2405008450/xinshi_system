import { formatBusinessDateTimeMinute } from './dateTime.js'

const fmtTime = (value) => (value ? formatBusinessDateTimeMinute(value) : '')

function latestLogByActions(logs, actions) {
  if (!Array.isArray(logs)) return null
  return logs.find((item) => actions.includes(item.action)) || null
}

/**
 * 将「取消离职单。原因：测试」这类带原因/意见后缀的文案拆成多行，便于清晰阅读。
 */
export function formatReasonMultiline(text) {
  const raw = String(text || '').trim()
  if (!raw) return ''
  return raw.replace(/[。；;]\s*(原因：|意见：|审批意见：|驳回原因：|备注：|说明：)/g, '\n$1')
}

/**
 * 构建离职办理顶部流转进度时间线节点，默认展示精简关键信息，支持点击展开详情。
 */
export function buildOffboardingTimeline(detail) {
  if (!detail) return []
  const status = detail.status
  const isDirect = detail.initiate_source === 'hr_direct'
  const logs = detail.action_logs || []
  const rejectLog = latestLogByActions(logs, ['rejected'])
  const cancelLog = latestLogByActions(logs, ['cancelled'])
  const managerName = detail.manager_approver_name || '未指定主管'
  const hrName = detail.hr_approved_by_name || detail.hr_owner_name || '行政与财务部'
  const progress = detail.checklist_progress || { completed: 0, total: 0, required_pending: 0 }
  const scanSummary = detail.business_scan?.summary || null

  // 1. 发起离职
  const step1 = {
    key: 'initiated',
    title: isDirect ? '行政发起' : '提交申请',
    status: 'finish',
    brief: isDirect ? '已发起' : '已提交',
    owner: isDirect ? (detail.hr_owner_name || '行政与财务部') : (detail.employee_name || '-'),
    ownerLabel: '发起人',
    meta: fmtTime(detail.created_at) || detail.apply_date || '',
    hint: detail.last_working_date ? `最后工作日：${detail.last_working_date}` : '',
  }

  // 2. 直属主管审批
  let step2Status = 'wait'
  let step2Brief = '待处理'
  let step2Meta = ''
  let step2Hint = ''
  if (isDirect) {
    step2Status = 'finish'
    step2Brief = '免审批'
    step2Meta = '行政直接发起（免审批）'
  } else if (status === 'pending_manager') {
    step2Status = 'process'
    step2Brief = '待审批'
    step2Meta = '待主管审批'
    step2Hint = `请跟进 ${managerName} 审批`
  } else if (status === 'rejected' && !detail.manager_approved_at) {
    step2Status = 'error'
    step2Brief = '已驳回'
    step2Meta = `已驳回${rejectLog?.created_at ? ` · ${fmtTime(rejectLog.created_at)}` : ''}`
    step2Hint = formatReasonMultiline(detail.manager_decision_note || rejectLog?.detail || '')
  } else if (status === 'cancelled' && !detail.manager_approved_at) {
    step2Status = 'error'
    step2Brief = '已取消'
    step2Meta = `已取消${cancelLog?.created_at ? ` · ${fmtTime(cancelLog.created_at)}` : ''}`
    step2Hint = formatReasonMultiline(cancelLog?.detail || '')
  } else {
    step2Status = 'finish'
    step2Brief = '已通过'
    step2Meta = fmtTime(detail.manager_approved_at) || '已通过'
    step2Hint = formatReasonMultiline(detail.manager_decision_note || '')
  }
  const step2 = {
    key: 'manager_approval',
    title: '主管审批',
    status: step2Status,
    brief: step2Brief,
    owner: managerName,
    ownerLabel: '审批人',
    meta: step2Meta,
    hint: step2Hint,
  }

  // 3. 行政终审
  let step3Status = 'wait'
  let step3Brief = '待流转'
  let step3Meta = ''
  let step3Hint = ''
  if (isDirect) {
    step3Status = 'finish'
    step3Brief = '已生效'
    step3Meta = '行政直接生效'
  } else if (status === 'pending_hr') {
    step3Status = 'process'
    step3Brief = '待终审'
    step3Meta = '待行政终审'
    step3Hint = `请跟进 ${hrName} 终审`
  } else if (status === 'rejected' && detail.manager_approved_at) {
    step3Status = 'error'
    step3Brief = '已驳回'
    step3Meta = `已驳回${rejectLog?.created_at ? ` · ${fmtTime(rejectLog.created_at)}` : ''}`
    step3Hint = formatReasonMultiline(detail.hr_decision_note || rejectLog?.detail || '')
  } else if (status === 'cancelled' && detail.manager_approved_at && !detail.hr_approved_at) {
    step3Status = 'error'
    step3Brief = '已取消'
    step3Meta = `已取消${cancelLog?.created_at ? ` · ${fmtTime(cancelLog.created_at)}` : ''}`
    step3Hint = formatReasonMultiline(cancelLog?.detail || '')
  } else if (['handover_in_progress', 'deactivated', 'completed'].includes(status) || detail.hr_approved_at) {
    step3Status = 'finish'
    step3Brief = '已通过'
    step3Meta = fmtTime(detail.hr_approved_at) || '已通过'
    step3Hint = formatReasonMultiline(detail.hr_decision_note || '')
  } else {
    step3Brief = status === 'rejected' || status === 'cancelled' ? '已终止' : '待流转'
    step3Meta = status === 'rejected' || status === 'cancelled' ? '流程已终止' : '等待上一节点完成'
  }
  const step3 = {
    key: 'hr_approval',
    title: '行政终审',
    status: step3Status,
    brief: step3Brief,
    owner: hrName,
    ownerLabel: '终审人',
    meta: step3Meta,
    hint: step3Hint,
  }

  // 4. 业务与清单交接
  const handoverOwnerParts = [detail.hr_owner_name || '行政与财务部']
  if (detail.manager_approver_name && detail.manager_approver_name !== detail.hr_owner_name) {
    handoverOwnerParts.push(detail.manager_approver_name)
  }
  const handoverMetrics = []
  if (scanSummary) {
    const remainingBiz = (scanSummary.manager_project_count || 0) + (scanSummary.workflow_task_count || 0)
    handoverMetrics.push(remainingBiz > 0 ? `在途业务剩 ${remainingBiz} 项` : '在途业务已清零')
  }
  if (progress.total > 0) {
    handoverMetrics.push(`清单 ${progress.completed}/${progress.total}`)
  }
  let step4Status = 'wait'
  let step4Brief = '未开始'
  let step4Meta = ''
  let step4Hint = ''
  if (status === 'handover_in_progress') {
    step4Status = 'process'
    step4Brief = '交接中'
    step4Meta = '交接办理中'
    step4Hint = handoverMetrics.join(' · ') || '请按清单完成各项交接'
  } else if (status === 'deactivated') {
    step4Status = 'process'
    step4Brief = '待收尾'
    step4Meta = '账号已停用，待收尾'
    step4Hint = handoverMetrics.join(' · ') || '待完成剩余交接并办结'
  } else if (status === 'completed') {
    step4Status = 'finish'
    step4Brief = '已完成'
    step4Meta = detail.account_deactivated_at ? `已停用 · ${fmtTime(detail.account_deactivated_at)}` : '已完成交接'
    step4Hint = handoverMetrics.join(' · ')
  } else if (status === 'cancelled' && detail.hr_approved_at) {
    step4Status = 'error'
    step4Brief = '已取消'
    step4Meta = `已取消${cancelLog?.created_at ? ` · ${fmtTime(cancelLog.created_at)}` : ''}`
    step4Hint = formatReasonMultiline(cancelLog?.detail || '')
  } else {
    step4Brief = status === 'rejected' || status === 'cancelled' ? '已终止' : '未开始'
    step4Meta = status === 'rejected' || status === 'cancelled' ? '流程已终止' : '审批通过后开启'
    step4Hint = handoverMetrics.join(' · ')
  }
  const step4 = {
    key: 'handover',
    title: '交接办理',
    status: step4Status,
    brief: step4Brief,
    owner: handoverOwnerParts.join(' / '),
    ownerLabel: '跟进人',
    meta: step4Meta,
    hint: step4Hint,
  }

  // 5. 离职办结归档
  let step5Status = 'wait'
  let step5Brief = '未办结'
  let step5Meta = ''
  let step5Hint = ''
  if (status === 'completed') {
    step5Status = 'finish'
    step5Brief = '已办结'
    step5Meta = fmtTime(detail.completed_at) || '已办结'
    step5Hint = '离职档案已归档'
  } else if (status === 'deactivated') {
    step5Brief = '待办结'
    step5Meta = '待行政确认办结'
    step5Hint = `请跟进 ${hrName} 办结归档`
  } else if (status === 'rejected' || status === 'cancelled') {
    step5Brief = '已终止'
    step5Meta = '流程已终止'
  } else {
    step5Brief = '未办结'
    step5Meta = detail.scheduled_deactivate_at ? `计划停用：${fmtTime(detail.scheduled_deactivate_at)}` : '待交接完成后办结'
  }
  const step5 = {
    key: 'completed',
    title: '办结归档',
    status: step5Status,
    brief: step5Brief,
    owner: detail.hr_owner_name || '行政与财务部',
    ownerLabel: '办结人',
    meta: step5Meta,
    hint: step5Hint,
  }

  return [step1, step2, step3, step4, step5]
}
