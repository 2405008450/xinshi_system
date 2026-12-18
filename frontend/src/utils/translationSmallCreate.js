import { translationFileNameError } from './translationFileName.js'
import { normalizeWordCountMatrix } from './wordCountMatrix.js'
import { certificateSelection, certificateTypes, isCertificateClient } from './translationCertificate.js'

export const smallOrderCreateHint = '请按文件逐个填写新增，每次保存一个文件。选择单个文件开始统计后，系统会自动填入空白文件名称。A 提取份数、页数和字数，B 提取份数和页数。常规文件每个计 1 份，凯琛留学教育在 A 模式按证件规则判断份数。支持 Office 和 WPS（.wps、.et、.dps）。首次在带文件扩展名的上级订单下新增时，原文件及其资料保留为 .001，本次新增为 .002。请将上级订单改为不带扩展名的汇总名称。已有下级订单时沿用现有编号。'

export function preservePendingMotherFile(form, recognition) {
  if (form.id || form.pendingFolderImport || String(form.initialSubOrderNamesText || '').trim()) return false
  const name = String(form.sourceFileName || form.projectName || '').trim()
  if (translationFileNameError(name)) return false
  const fields = ['serviceContent', 'customerRequirementProfessional', 'customerRequirementSpecial', 'remarks', 'fileTypeSecondary', 'languagePair', 'priority', 'customerDeadlineTime', 'sentToClientTime', 'clientFeedback', 'customerChargeItems', 'translatorId', 'translatorAssignmentTime', 'translatorDeliveryProgress', 'preReviewQcProgress', 'review1Progress', 'review2Progress', 'postReviewQcProgress', 'layoutProgress', 'consolidationProgress']
  const detail = JSON.parse(JSON.stringify(Object.fromEntries(fields.filter(key => form[key] !== undefined).map(key => [key, form[key]]))))
  detail.status = form.projectStatus
  detail.networkFilePath = form.originalStoragePath || form.networkFilePath || ''
  detail.wordCountMatrix = normalizeWordCountMatrix(form.wordCountMatrix)
  const file = form.filePathDraft
  if (isCertificateClient(form) && file?.file_type === '证件类' && certificateTypes.includes(file.file_type_secondary)) {
    detail.certificate = certificateSelection({
      ...(recognition?.category === file.file_type_secondary ? recognition : {}),
      category: file.file_type_secondary, variant: file.bank_variant,
    })
  }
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
