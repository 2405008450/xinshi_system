import {folderExtractionValues} from './folderExtraction.js'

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
  const failed = files.filter(file => file?.status !== 'counted')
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
