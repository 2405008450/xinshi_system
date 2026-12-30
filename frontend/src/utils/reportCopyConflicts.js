import {rowTypes,projectCategory} from './workReportForm.js'
import {reportRowKey,groupReportRows,syncReportChildren} from './workReportHierarchy.js'
const numbered=['笔译项目','标注项目','口译项目','招聘项目','开发工作']
export function copyConflictIdentity(row){
 const types=rowTypes(row),kind=types.map(projectCategory).find(value=>numbered.includes(value)),m=row.display_metadata||{}
 if(kind){const number=String(kind==='开发工作'?(m.technical_task_no||m.order_no||m.technical_task_id||''):(m.order_no||'')).trim().toLowerCase();return number?JSON.stringify([kind,number]):null}
 return types.length?JSON.stringify([...new Set(types)].sort()):null
}
export function findCopyConflicts(rows,copiedKeys){
 const copied=new Set(copiedKeys),groups=new Map()
 for(const row of rows){if(row.source_type==='system_event')continue;const key=copyConflictIdentity(row);if(!key)continue;if(!groups.has(key))groups.set(key,[]);groups.get(key).push({key:reportRowKey(row),row,copied:copied.has(reportRowKey(row))})}
 return [...groups.entries()].filter(([,items])=>items.some(x=>x.copied)&&items.some(x=>!x.copied)).map(([id,items])=>({id,items}))
}
export function mergeRestriction(rows){
 if(rows.reduce((sum,row)=>sum+(Number(row.duration_minutes)||0),0)>1440)return '合并后单行耗时超过1440分钟，请归为下级或分别保留。'
 if(rows.some(row=>row.display_metadata?.quantity!=null&&row.display_metadata.quantity!==''&&!Number.isFinite(Number(row.display_metadata.quantity))))return '存在无法相加的工作量，请先核对数字后再合并。'
 if(!Number.isFinite(rows.reduce((sum,row)=>sum+(Number(row.display_metadata?.quantity)||0),0)))return '合并后的工作量超出可保存范围，请分别保留。'
 if(['progress_content','result_content'].some(field=>[...new Set(rows.map(row=>String(row[field]||'').trim()).filter(Boolean))].join('\n').length>10000))return '合并后的任务或成果超过10000字，请归为下级或分别保留。'
 if(rows.some(row=>row.display_metadata?.lunch_overtime))return '含午间时段任务，不能直接相加；请选择归为下级或忽略。'
 const units=new Set(rows.filter(row=>row.display_metadata?.quantity!==''&&row.display_metadata?.quantity!=null).map(row=>row.display_metadata?.quantity_unit==='其他'?row.display_metadata.quantity_unit_other:row.display_metadata?.quantity_unit).filter(Boolean))
 if(units.size>1)return '工作量单位不一致，不能直接相加；请选择归为下级或忽略。'
 return ''
}
const joinContent=values=>[...new Set(values.map(value=>String(value||'').trim()).filter(Boolean))].join('\n')
export function resolveCopyConflicts(input,decisions){
 let rows=JSON.parse(JSON.stringify(input))
 for(const decision of decisions){
  if(decision.action==='ignore')continue
  if(decision.action==='skip_copied'){
   const removed=new Set(decision.copiedKeys||decision.items?.filter(item=>item.copied).map(item=>item.key)||[])
   if(!removed.size)continue
   rows=rows.filter(row=>!removed.has(reportRowKey(row)))
   for(const row of rows)if(removed.has(row.display_metadata?.parent_item_key))delete row.display_metadata.parent_item_key
   continue
  }
  const selected=rows.filter(row=>decision.keys.includes(reportRowKey(row))),parent=selected.find(row=>reportRowKey(row)===decision.parent)
  if(!parent||selected.length<2)throw new Error('请选择至少两项任务，并从所选任务中指定保留的主任务')
  const removed=new Set(selected.filter(row=>row!==parent).map(reportRowKey))
  if(decision.action==='merge'){
   const reason=mergeRestriction(selected);if(reason)throw new Error(reason)
   parent.progress_content=joinContent(selected.map(row=>row.progress_content));parent.result_content=joinContent(selected.map(row=>row.result_content))
   parent.duration_minutes=selected.reduce((sum,row)=>sum+(Number(row.duration_minutes)||0),0)
   const quantities=selected.filter(row=>row.display_metadata?.quantity!==''&&row.display_metadata?.quantity!=null)
   if(quantities.length){parent.display_metadata.quantity=quantities.reduce((sum,row)=>sum+Number(row.display_metadata.quantity),0);const unit=quantities.find(row=>row.display_metadata.quantity_unit);if(unit){parent.display_metadata.quantity_unit=unit.display_metadata.quantity_unit;parent.display_metadata.quantity_unit_other=unit.display_metadata.quantity_unit_other}}
   rows=rows.filter(row=>!removed.has(reportRowKey(row)))
  }else if(decision.action==='child'){
   for(const row of selected)if(row!==parent)row.display_metadata.parent_item_key=reportRowKey(parent)
  }else throw new Error('请选择有效的重复任务处理方式')
  delete parent.display_metadata.parent_item_key
  for(const row of rows)if(row!==parent&&removed.has(row.display_metadata?.parent_item_key))row.display_metadata.parent_item_key=reportRowKey(parent)
 }
 syncReportChildren(rows);groupReportRows(rows);return rows
}
