import { splitLanguagePairs } from './languagePair.js'

// 有实际待建资料时保留原表单，交回录入它们的选项卡保存。
export function pendingFileOrderTab(form) {
  if (form.id) return ''
  if (form.pendingFolderImport) return 'parentchildren'
  return String(form.initialSubOrderNamesText || '').trim() ? 'suborders' : ''
}

export function prepareMotherOrderCreation(form) {
  if (form.id || pendingFileOrderTab(form)) return false
  const pairs = splitLanguagePairs(form.languagePair)
  const details = form.pendingSubOrderDetails || {}
  form.pendingSubOrderDetails = pairs.length > 1
    ? Object.fromEntries(pairs.map((pair, index) => {
      const suffix = String(index + 1).padStart(3, '0')
      const detail = { ...details[suffix], languagePair: pair }
      // 方向子单只对应母订单原文件，不能由旧草稿变成文件单或再拆方向。
      for (const key of ['subProjectName', 'folderInfo', 'parentProjectId', 'parentSubOrderId', 'subOrderNo', 'id']) delete detail[key]
      return [suffix, detail]
    })) : {}
  form.createWithSubOrders = false
  form.folderRoot = false
  form.wordCountSubOrderCount = 0
  form.initialSubOrderNamesText = ''
  form.pendingSubOrderDefaults = {}
  if (pairs.length < 2) {
    form.pendingDirectionWordCountMatrix = null
    form.wordCountMatrixSource = 'project'
    form.wordCountByDirection = []
  }
  for (const key of ['initialSubOrderNames', 'initialFolderImport', 'initialSubOrderDetails']) delete form[key]
  return true
}
