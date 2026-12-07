import { translationFileNameError } from './translationFileName.js'
import { normalizeWordCountMatrix } from './wordCountMatrix.js'

export const smallOrderCreateHint = '支持 Office 和 WPS（.wps、.et、.dps）字数提取，可在工作量统计中选择文件。首次在带文件扩展名的上级订单下新增时，原文件及其资料先保留为当前级别的 .001，本次新增自动编号为 .002；上级名称须重新核对并改为不带扩展名或后缀的汇总名称。已有下级订单时沿用现有编号。'

export function preservePendingMotherFile(form) {
  if (form.id || form.pendingFolderImport || String(form.initialSubOrderNamesText || '').trim()) return false
  const name = String(form.sourceFileName || form.projectName || '').trim()
  if (translationFileNameError(name)) return false
  const fields = ['serviceContent', 'customerRequirementProfessional', 'customerRequirementSpecial', 'remarks', 'fileTypeSecondary', 'languagePair', 'priority', 'customerDeadlineTime', 'sentToClientTime', 'clientFeedback', 'customerChargeItems', 'translatorId', 'translatorAssignmentTime', 'translatorDeliveryProgress', 'preReviewQcProgress', 'review1Progress', 'review2Progress', 'postReviewQcProgress', 'layoutProgress', 'consolidationProgress']
  const detail = JSON.parse(JSON.stringify(Object.fromEntries(fields.filter(key => form[key] !== undefined).map(key => [key, form[key]]))))
  detail.status = form.projectStatus
  detail.networkFilePath = form.originalStoragePath || form.networkFilePath || ''
  detail.wordCountMatrix = normalizeWordCountMatrix(form.wordCountMatrix)
  form.pendingSubOrderDetails = { ...form.pendingSubOrderDetails, '001': detail }
  form.initialSubOrderNamesText = name
  form.pendingOriginalFileSplit = name
  form.sourceFileName = name.slice(0, name.lastIndexOf('.'))
  form.projectName = form.sourceFileName
  return true
}

export function parentSplitMessage(notice) {
  return `已将原文件“${notice.originalName}”及其资料保留为 ${notice.firstSubOrderNo}，本次新增为 ${notice.addedSubOrderNo}。请重新命名上级订单，使用不带扩展名或后缀的汇总名称，并核对相关资料。`
}
