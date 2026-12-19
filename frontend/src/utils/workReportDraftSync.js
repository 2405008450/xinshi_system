import { draftStringify } from './autoDraftStore.js'
import { idleDeclarationText } from './workReportIdle.js'
// 同一账号、同一报告日期的主页面和项目弹窗共享草稿。
export const REPORT_DRAFT_CHANGED = 'work-report-draft-changed'
const clone = value => JSON.parse(JSON.stringify(value))
const equal = (a, b) => draftStringify(a) === draftStringify(b)
export const stripDraftMeta = value => value && typeof value === 'object' && !Array.isArray(value)
  ? Object.fromEntries(Object.entries(value).filter(([key]) => !key.startsWith('_')))
  : value
export const draftContentEqual = (a, b) => draftStringify(stripDraftMeta(a)) === draftStringify(stripDraftMeta(b))
export function normalizeReportDraft(value = {}, reportDate = value?.report_date || '') {
  const clean = stripDraftMeta(value) || {}
  return {
    report_date: reportDate || clean.report_date || '',
    amending: clean.amending === true,
    dinner: clean.dinner ?? null,
    work_time_leave: clean.work_time_leave ?? {enabled:false,entries:[]},
    items: Array.isArray(clean.items) ? clean.items : [],
    unfinished_tasks: Array.isArray(clean.unfinished_tasks) ? clean.unfinished_tasks : [],
    unfinished_carryover_applied: clean.unfinished_carryover_applied===true,
    supplemental_note: clean.supplemental_note || '',
    idle_minutes: clean.idle_minutes ?? null,
    idle_declaration_text: clean.idle_declaration_text ?? null,
    idle_declaration_confirmed: clean.idle_declaration_confirmed === true && clean.idle_declaration_text === idleDeclarationText,
  }
}
const rowKey = row => row.key || (row.source_type==='system_event'&&row.display_metadata?.source==='resource_development'&&row.source_id?`resource-development:${row.source_id}`:null) || row.display_metadata?._feedback_key || row.id ||
  (row.display_metadata?.personal_task_id && `operation:${row.display_metadata.personal_task_id}`) || draftStringify(row)

function mergeRows(base = [], current = [], incoming = []) {
  const previous = new Map(base.map(row => [rowKey(row), row]))
  const local = new Map(current.map(row => [rowKey(row), row]))
  const remote = new Map(incoming.map(row => [rowKey(row), row]))
  const result = []
  for (const [key, row] of local) {
    const old = previous.get(key)
    // 另一窗口删除的旧行不复活；系统汇总行不可在前端删除，且当前窗口修改过的行仍保留。
    if (row.source_type !== 'system_event' && old && !remote.has(key) && equal(old, row)) continue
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
    if(key==='work_time_leave'){const entries=mergeRows(base[key]?.entries,current[key]?.entries,incoming[key]?.entries);result[key]={enabled:entries.length>0||Boolean(!equal(current[key]?.enabled,base[key]?.enabled)?current[key]?.enabled:incoming[key]?.enabled),entries}}
    else if(key==='unfinished_carryover_applied')result[key]=current[key]===true||incoming[key]===true
    else if (key === 'items' || key === 'unfinished_tasks') result[key] = mergeRows(base[key], current[key], incoming[key])
    else if (!equal(current[key], base[key])) result[key] = current[key]
  }
  return clone(result)
}

// 云端冲突恢复使用双方共同读取的旧版本比较，不能把本机版本强写回云端。
export function reconcileReportDrafts(base, local, remote, choice = 'local') {
  if (!local || !remote || local.report_date !== remote.report_date) throw new Error('草稿日期不一致，无法合并')
  const conflicts = [], result = { report_date: local.report_date }
  const select = (old, mine, theirs, label) => {
    if (equal(mine, theirs) || equal(theirs, old)) return mine
    if (equal(mine, old)) return theirs
    conflicts.push(label)
    return choice === 'remote' ? theirs : mine
  }
  for (const key of new Set([...Object.keys(local), ...Object.keys(remote)])) {
    if (key.startsWith('_') || key === 'report_date') continue
    if(key==='unfinished_carryover_applied'){result[key]=local[key]===true||remote[key]===true;continue}
    if (key === 'items' || key === 'unfinished_tasks' || key==='work_time_leave') {
      const rows = value => new Map((value || []).map(row => [rowKey(row), row]))
      const isLeave=key==='work_time_leave'
      const old = rows(isLeave?base?.[key]?.entries:base?.[key]), mine = rows(isLeave?local[key]?.entries:local[key]), theirs = rows(isLeave?remote[key]?.entries:remote[key])
      result[key] = []
      for (const id of new Set([...mine.keys(), ...theirs.keys(), ...old.keys()])) {
        const row = select(old.get(id), mine.get(id), theirs.get(id), `${key==='work_time_leave'?'工作时间请假':key === 'items' ? '工作任务' : '未完成任务'}：${mine.get(id)?.task_name || theirs.get(id)?.task_name || mine.get(id)?.progress_content || theirs.get(id)?.progress_content || id}`)
        if (row !== undefined) result[key].push(row)
      }
      if(isLeave)result[key]={enabled:result[key].length>0||Boolean(select(base?.[key]?.enabled,local[key]?.enabled,remote[key]?.enabled,'工作时间请假选择')),entries:result[key]}
    } else result[key] = select(base?.[key], local[key], remote[key], ({work_time_leave:'工作时间请假',dinner:'晚餐记录',supplemental_note:'补充说明',idle_minutes:'休息时间',idle_declaration_confirmed:'休息时间声明',amending:'修订状态'})[key] || key)
  }
  return { draft: clone(result), conflicts }
}
