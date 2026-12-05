import {getProjectStatusLabel,normalizeProjectStatus} from './projectStatus.js'
import {matchesSearchFields} from './searchMatching.js'

export const invoiceRequired=row=>row.payload?.settlement?.invoice_required??null
export const invoiceState=row=>(row.invoice||row.payload?.invoice)?.invoice_status||'unissued'
export const documentManager=row=>row.client_manager_name||row.client_manager||''
export const documentClientFields=row=>[row.client_name,row.client_full_name,row.client_short_name,row.sub_client_name]
export function documentClients(rows){
  const result=new Map()
  for(const row of flattenDocumentRows(rows))if(row.client_id){
    result.set('client:'+row.client_id,{key:'client:'+row.client_id,label:row.client_name||row.client_short_name||row.client_full_name})
    if(row.sub_client_id)result.set('sub:'+row.sub_client_id,{key:'sub:'+row.sub_client_id,label:[row.client_name||row.client_short_name,row.sub_client_name].filter(Boolean).join(' · ')})
  }
  return [...result.values()]
}
export function flattenDocumentRows(rows){return (rows||[]).flatMap(row=>[row,...flattenDocumentRows(row.children)])}
export function filterDocumentRows(rows,filters,{invoice=false,module='interpretation'}={}){
  const statementClients=new Set(flattenDocumentRows(rows).filter(row=>row.payload?.settlement?.statement_required===true).map(row=>row.client_id))
  const match=row=>(!filters.months?.length||filters.months.includes(row.billing_month))
    &&matchesSearchFields(documentClientFields(row),filters.client)
    &&matchesSearchFields([row.order_no,row.project_name],filters.keyword)
    &&(!filters.clients?.length||filters.clients.some(key=>key==='client:'+row.client_id||key==='sub:'+row.sub_client_id))
    &&(!filters.statementMode||(filters.statementMode==='include')===statementClients.has(row.client_id))
    &&(!filters.mode||row.settlement_mode===filters.mode)
    &&(!filters.projectStatuses?.length||filters.projectStatuses.some(status=>normalizeProjectStatus(module,status)===normalizeProjectStatus(module,row.project_status??row.projectStatus)||getProjectStatusLabel(module,status)===(row.project_status??row.projectStatus)))
    &&(!invoice||(!filters.required||(filters.required==='unknown'?invoiceRequired(row)==null:invoiceRequired(row)===(filters.required==='yes')))
      &&(!filters.status||invoiceState(row)===filters.status))
  function visit(values){return (values||[]).flatMap(row=>{const children=visit(row.children),matches=match(row);return matches||children.length?[{...row,_documentMatch:matches,children}]:[]})}
  return visit(rows)
}
export const canSelectInvoiceRow=row=>row._documentMatch!==false&&!row.billed_by_parent&&invoiceRequired(row)===true
