import {folderExtractionValues} from './folderExtraction.js'
import {translationFileExtension} from './translationFileName.js'

export const countPathKey = path => String(path || '').replaceAll('\\', '/').replace(/\/+$/, '').toLowerCase()

export function orderFileTargets(rows, rootPath) {
  const root = countPathKey(rootPath)
  if (!root) return []
  const candidates = []
  const pathCounts = new Map()
  for (const row of rows) {
    if (row.folderInfo || row.wordCountCopyBaseline || row.wordCountMatrixSource === 'suborder_aggregate') continue
    const fullPath = row.networkFilePath
    const key = countPathKey(fullPath)
    if (!key.startsWith(root + '/')) continue
    const path = fullPath.replaceAll('\\', '/').slice(root.length + 1)
    pathCounts.set(key, (pathCounts.get(key) || 0) + 1)
    candidates.push({ id: row.id, orderNo: row.subOrderNo, fullPath, path, key })
  }
  return candidates.filter(item => pathCounts.get(item.key) === 1)
}

export function* countFileBatches(files) {
  let batch = []
  let bytes = 0
  for (const file of files) {
    if (batch.length === 50 || bytes + file.size > 200 * 1024 ** 2) {
      yield batch
      batch = []
      bytes = 0
    }
    batch.push(file)
    bytes += file.size
  }
  if (batch.length) yield batch
}

// 一个订单对应整个目录时，只有所有文件都成功取得的指标才能覆盖旧合计。
export function workloadTotals(files, mode) {
  if (!files.length) throw Error('未找到可统计的文件')
  const failed = files.filter(file => file?.status !== 'counted' && !file?.metadata_only)
  if (failed.length) throw Error(failed.length+' 个文件统计失败，保留原工作量。'+(failed[0]?.message || ''))
  const values = files.map(file => folderExtractionValues(file, mode))
  const totals = {}
  for (const key of Object.keys(values[0])) {
    if (values.every(row => Number.isSafeInteger(row[key]))) {
      totals[key] = values.reduce((sum,row) => sum + row[key],0)
    }
  }
  return totals
}

export function hasRecountExtension(order) {
  const name = order.subProjectName || order.sourceFileName || order.projectName
  return !!translationFileExtension(name)
}

// 目录和无扩展名的上级汇总行不对应单一文件，仍有原文件的多语向上级保留分类。
export function isFolderSummaryOrder(order, hasChildren = false) {
  if (!order) return false
  if (order.folderInfo) return true
  // 已拆页的证件原单仍有剩余页时独立计价，全拆后才成为汇总行。
  const split = order.pageSplit ?? order.page_split
  if (split?.role === 'source' && 'certificate' in split) return !split.certificate
  const parent = hasChildren || order.subOrders?.length || order.children?.length || order.previewChildren?.length ||
    Number(order.subOrderCount) > 0 || Number(order.childCount) > 0 || Number(order.wordCountSubOrderCount) > 0 ||
    order.wordCountMatrixSource === 'suborder_aggregate'
  return !!parent && !hasRecountExtension(order)
}

// 上级订单以实际层级判断。独立订单的原文路径也可以是目录，不能按路径后缀拦截。
export function recountParentNumbers(children) {
  const parents = new Set()
  for (const row of children) {
    const no = row.subOrderNo
    if (!no) continue
    const dot = no.lastIndexOf('.')
    if (dot > 0) parents.add(no.slice(0, dot))
    if (row.folderInfo || row.subOrderCount || row.wordCountSubOrderCount || row.wordCountMatrixSource === 'suborder_aggregate') {
      parents.add(no)
    }
  }
  return parents
}

export function recallOrders(all, selected) {
  const roots = new Set(selected.map(row=>row.subOrderNo))
  const matches = all.filter(row=>{
    let number=row.subOrderNo
    while(number){
      if(roots.has(number))return true
      const dot=number.lastIndexOf('.')
      if(dot<0)break
      number=number.slice(0,dot)
    }
    return false
  })
  const parents = new Set(matches.filter(row=>row.networkFilePath!=='同上一级订单')
    .map(row=>row.subOrderNo?.split('.').slice(0,-1).join('.')))
  return matches.filter(row=>!row.folderInfo && !parents.has(row.subOrderNo))
}
