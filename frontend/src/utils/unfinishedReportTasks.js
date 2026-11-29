import {newReportRow,rowTypes,updateRowTypes} from './workReportForm.js'
export const unfinishedDurationOptions=['10分钟内','10-30分钟','30-60分钟','1-1.5小时','1.5-2小时','2-3小时','3-5小时','5-7小时','7-10小时','10-20小时','20小时以上']
// 仅复制类型、订单、项目、客户、具体任务及维持这些字段关联所需的标识。
const identityKeys=['order_no','project_id','selected_project_type','selected_project_name','project_type','client_id','sub_client_id','client_name','client_short_name','client_source','technical_task_id','technical_task_no','custom_project_type','custom_work_types','vocabulary_clients']
export function copyToUnfinishedTask(source){
 const row=newReportRow(),metadata=source.display_metadata||{}
 updateRowTypes(row,rowTypes(source));row.task_name=source.task_name||'';row.progress_content=source.progress_content||''
 for(const key of identityKeys)if(metadata[key]!=null)row.display_metadata[key]=JSON.parse(JSON.stringify(metadata[key]))
 return row
}
export function normalizeUnfinishedTask(source){
 const row=copyToUnfinishedTask(source)
 row.display_metadata.estimated_duration=source.display_metadata?.estimated_duration||''
 return row
}
