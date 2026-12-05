import {getProjectStatusOptions} from './projectStatus.js'
export const defaultInterpretationStatementStatuses=()=>['deal_pending_execution','in_progress','partially_cancelled','ended','settled']
export const interpretationStatementStatusOptions=getProjectStatusOptions('interpretation')
export function matchesInterpretationStatementStatus(row,selected){
  if(!selected?.length)return true
  const value=row?.project_status||row?.projectStatus||''
  return selected.some(status=>status===value||interpretationStatementStatusOptions.find(option=>option.value===status)?.label===value)
}
