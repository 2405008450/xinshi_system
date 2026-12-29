// 打开弹窗后异步回填的只读信息不是用户输入，不能因此跳过云端草稿。
export function interpretationDraftComparison({clientContactVersion, interpreterAssignments, ...fields}) {
  return {
    ...fields,
    interpreterAssignments: interpreterAssignments.map(({resumePath, ...row}) => row),
  }
}

// 人选、合同联动可能已经更新正式状态，草稿即使带有相同的 updatedAt 也可能仍是旧状态。
export function restoreProjectStatus(draft, initial, record, automaticStatuses) {
  const saved = initial.projectStatus
  const pending = draft.projectStatus
  const baseline = record.context?.projectStatusBaseline
  const paths = record.unsaved?.paths
  // 历史草稿没有基线。仅触碰过译员字段时，不把随表暂存的状态当成用户的操作。
  const edited = baseline
    ? pending !== baseline
    : paths?.includes('projectStatus') || paths?.includes('statusChangeReason')
      || Boolean(draft.statusChangeReason?.trim() || draft.cancellationDetails)
  if (pending && pending !== saved && edited && !automaticStatuses.has(pending)) return
  draft.projectStatus = saved
  draft.statusChangeReason = ''
  draft.cancellationDetails = null
}

// 同一账号的未保存内容继续恢复；已保存人选的姓名与勾选由新详情补齐。
const id=row=>String(row?.translatorId||'')
const ids=rows=>(rows||[]).map(id).filter(Boolean)
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b)
export function restoreInterpreterAssignments(draftRows,savedRows,baselineRows,stale=false){
 const local=Array.isArray(draftRows)?draftRows:[],saved=Array.isArray(savedRows)?savedRows:[]
 const bySaved=new Map(saved.filter(id).map(row=>[id(row),row]))
 let rows=local
 if(Array.isArray(baselineRows)){
  const baseline=new Map(baselineRows.filter(id).map(row=>[id(row),row]))
  if(same(ids(local),ids(baselineRows))){
   const byLocal=new Map(local.filter(id).map(row=>[id(row),row]))
   rows=saved.map(row=>{
    const before=baseline.get(id(row)),pending=byLocal.get(id(row))
    if(!before||!pending)return {...row}
    const result={...row,...pending}
    for(const key of ['clientSelected','customerRating','assignmentNote','evaluationNote','contractPath','languageIds','rates'])if(same(pending[key],before[key]))result[key]=row[key]
    return result
   })
  }
 }else if(local.length&&!ids(local).length&&saved.length){
  // 旧版自动暂存的空白占位行不表示用户删除了已有译员。
  rows=saved
 }else if(stale&&same(ids(local),ids(saved))){
  rows=local.map(row=>({...row,clientSelected:bySaved.get(id(row))?.clientSelected??row.clientSelected}))
 }
 return rows.map(row=>{const saved=bySaved.get(id(row)),result={...row,translatorLabel:row.translatorLabel||saved?.translatorLabel||''};for(const key of ['assignmentNote','contractPath','languageIds','rates'])if(result[key]===undefined&&saved?.[key]!==undefined)result[key]=saved[key];return result})
}
