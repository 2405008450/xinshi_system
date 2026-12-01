// 同一账号、同一报告日期的主页面和项目弹窗共享草稿。
export const REPORT_DRAFT_CHANGED = 'work-report-draft-changed'
const clone = value => JSON.parse(JSON.stringify(value))
const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b)
const rowKey = row => row.display_metadata?._feedback_key || row.id ||
  (row.display_metadata?.personal_task_id && `operation:${row.display_metadata.personal_task_id}`) || JSON.stringify(row)

function mergeRows(base = [], current = [], incoming = []) {
  const previous = new Map(base.map(row => [rowKey(row), row]))
  const local = new Map(current.map(row => [rowKey(row), row]))
  const remote = new Map(incoming.map(row => [rowKey(row), row]))
  const result = []
  for (const [key, row] of local) {
    const old = previous.get(key)
    // 另一窗口删除的旧行不复活；当前窗口修改过的行仍保留。
    if (old && !remote.has(key) && equal(old, row)) continue
    result.push(old && equal(old, row) && remote.has(key) ? remote.get(key) : row)
  }
  for (const [key, row] of remote) {
    if (!local.has(key) && !previous.has(key)) result.push(row)
  }
  return result
}

export function mergeReportDrafts(base, current, incoming) {
  if (!incoming || incoming.report_date !== current.report_date) return clone(current)
  if (!base) return clone(incoming)
  const result = Object.fromEntries(Object.entries(incoming).filter(([key])=>!key.startsWith('_')))
  for (const key of Object.keys(current)) {
    if (key.startsWith('_')) continue
    if (key === 'items' || key === 'unfinished_tasks') result[key] = mergeRows(base[key], current[key], incoming[key])
    else if (!equal(current[key], base[key])) result[key] = current[key]
  }
  return clone(result)
}
