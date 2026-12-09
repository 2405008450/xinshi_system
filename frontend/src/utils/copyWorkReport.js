import { createUuid } from './uuid.js'
import {isEmptyReportRow,normalizeReportRow} from './workReportForm.js'
import {ensureReportKeys,nestDuplicateOrder,syncReportChildren} from './workReportHierarchy.js'

const copiedFields=['order_no','project_id','project_type','selected_project_type','selected_project_name','report_types','custom_project_type','custom_work_types','client_id','sub_client_id','client_name','client_short_name','technical_task_id','technical_task_no','arranger_id','arranger_name','client_source','vocabulary_clients','quantity','quantity_unit','quantity_unit_other','layout_task_choices']
export function appendCopiedReportRows(existing,source,{autoNest=true}={}){
 const target=JSON.parse(JSON.stringify(existing||[])),copies=[],keys=new Map()
 for(const row of source||[]){
  if(row.source_type==='system_event'||isEmptyReportRow(row))continue
  const metadata=row.display_metadata||{},key=createUuid()
  keys.set(metadata._feedback_key||row.id,key)
  const copied=normalizeReportRow({...row,source_type:'manual',source_id:null,id:undefined,display_metadata:Object.fromEntries(copiedFields.filter(field=>metadata[field]!=null).map(field=>[field,JSON.parse(JSON.stringify(metadata[field]))]))})
  copied.display_metadata._feedback_key=key
  copies.push({copied,parent:metadata.parent_item_key})
 }
 for(const {copied,parent} of copies){if(parent&&keys.has(parent))copied.display_metadata.parent_item_key=keys.get(parent);target.push(copied)}
 ensureReportKeys(target)
 if(autoNest)for(const {copied} of copies)if(!copied.display_metadata.parent_item_key)nestDuplicateOrder(target,copied)
 syncReportChildren(target)
 return {rows:target,count:copies.length,copiedKeys:copies.map(({copied})=>copied.display_metadata._feedback_key)}
}
