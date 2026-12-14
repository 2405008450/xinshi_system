import {newReportRow,rowTypes,updateRowTypes} from './workReportForm.js'
export const unfinishedDurationOptions=['10分钟内','10-30分钟','30-60分钟','1-1.5小时','1.5-2小时','2-3小时','3-5小时','5-7小时','7-10小时','10-20小时','20小时以上']
// 仅复制类型、订单、项目、客户、具体任务及维持这些字段关联所需的标识。
const identityKeys=['order_no','project_id','selected_project_type','selected_project_name','project_type','client_id','sub_client_id','client_name','client_short_name','client_source','technical_task_id','technical_task_no','custom_project_type','custom_work_types','vocabulary_clients']
export function copyToUnfinishedTask(source){
 const row=newReportRow(),metadata=source.display_metadata||{}
 updateRowTypes(row,rowTypes(source));row.task_name=source.task_name||'';row.progress_content=source.progress_content||''
 for(const key of identityKeys)if(metadata[key]!=null)row.display_metadata[key]=JSON.parse(JSON.stringify(metadata[key]))
 row.display_metadata.unfinished_identity=row.key
 return row
}
export function normalizeUnfinishedTask(source){
 const row=copyToUnfinishedTask(source)
 row.display_metadata.estimated_duration=source.display_metadata?.estimated_duration||''
 row.key=source.display_metadata?.unfinished_identity||source.key||row.key
 row.display_metadata.unfinished_identity=row.key
 if(source.display_metadata?.unfinished_origin)row.display_metadata.unfinished_origin=source.display_metadata.unfinished_origin
 return row
}

// 同一来源重复复制或多窗口同时延续，使用相同标识，避免重复任务。
export function appendUnfinishedTasks(current,source,targetDate,sourceDate){
 const fingerprint=row=>JSON.stringify([rowTypes(row),row.task_name||'',row.progress_content||'',row.display_metadata?.order_no||'',row.display_metadata?.client_id||'',row.display_metadata?.client_name||''])
 const legacyKey=text=>{let hash=14695981039346656037n;for(const char of text){hash=BigInt.asUintN(64,(hash^BigInt(char.codePointAt(0)))*1099511628211n)}return hash.toString(16)}
 const origins=new Set(current.map(row=>row.display_metadata?.unfinished_origin||row.display_metadata?.unfinished_identity||row.key).filter(Boolean))
 const contents=new Set(current.map(fingerprint)),rows=[...current]
 for(const [index,item] of source.entries()){
  const metadata=item.display_metadata||{}
  const origin=metadata.unfinished_origin||metadata.unfinished_identity||item.key||`legacy:${sourceDate}:${index}:${legacyKey(fingerprint(item))}`
  if(origins.has(origin)||contents.has(fingerprint(item)))continue
  const row=normalizeUnfinishedTask(item)
  row.key=`unfinished:${targetDate}:${origin}`
  Object.assign(row.display_metadata,{unfinished_identity:row.key,unfinished_origin:origin})
  rows.push(row);origins.add(origin);contents.add(fingerprint(item))
 }
 if(rows.length>500)throw new Error('未完成任务最多保留500项，请先整理后再复制')
 return {rows,count:rows.length-current.length}
}
