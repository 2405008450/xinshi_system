import api from './index'
import { statementExportParams } from '../utils/statementExportParams.js'
export const previewStatementProjects=data=>api.post('/translation-customer-finance/statement-preview',data)
export const getStatementPreference=(id,config={})=>api.get(`/clients/${id}/statement-preference`,config)
export const saveStatementPreference=(id,data)=>api.put(`/clients/${id}/statement-preference`,data)
export const getStatementPreferenceHistory=(id,page,pageSize=10)=>api.get(`/clients/${id}/statement-preference/history`,{params:{page,page_size:pageSize}})
export const getStatementSettings=subjectKey=>api.get('/customer-statement-settings',{params:{subject_key:subjectKey}})
export const saveStatementSettings=(data,subjectKey)=>api.put('/customer-statement-settings',data,{params:{subject_key:subjectKey}})
export const getCompanyLogo=subjectKey=>api.get('/company-logo-settings',{params:{subject_key:subjectKey}})
export const saveCompanyLogo=(data,subjectKey)=>api.put('/company-logo-settings',data,{params:{subject_key:subjectKey}})
export const getStatement=(params,config={})=>api.get('/translation-statements/preview',{...config,params})
export const exportStatement=params=>api.get('/translation-statements/excel',{params,responseType:'blob'})
export const getStatementWorkspace=(projectId,mode,config={})=>api.get(`/translation-statement-workspaces/project/${projectId}`,{timeout:30000,...config,params:{mode}})
export const getOrderBillingPeriods=(projectId,month,signal)=>api.get(`/translation-statement-workspaces/project/${projectId}/billing-period`,{params:{month},signal})
export const getStatementPeriodOptions=(month,clientId,settlementScope,signal)=>api.get(`/translation-statement-workspaces/period-options/${month}`,{params:{client_id:clientId||undefined,settlement_scope:settlementScope},signal})
export const saveOrderBillingPeriod=(projectId,data)=>api.put(`/translation-statement-workspaces/project/${projectId}/billing-period`,data)
export const getClientStatementWorkspace=(clientId,mode,config={})=>api.get(`/translation-statement-workspaces/${clientId}`,{timeout:30000,...config,params:{...config.params,mode}})
export const importStatementMonths=(data,mode)=>api.post('/translation-statement-workspaces/import',data,{params:{mode},timeout:120000,retryUnprocessed:true})
export const changeStatementWorkspace=(clientId,data,mode,settlementScope)=>api.post(`/translation-statement-workspaces/${clientId}/actions`,data,{params:{mode,settlement_scope:settlementScope}})
export const getPendingStatementPeriods=(clientId,data,settlementScope,signal)=>api.post(
  `/translation-statement-workspaces/${clientId}/pending-period-preview`,data,
  {params:{settlement_scope:settlementScope},signal,skipDraftSubmit:true},
)
export const getStatementProjectCoverage=(clientId,data,settlementScope,signal)=>api.post(`/translation-statement-workspaces/${clientId}/project-coverage`,data,{params:{settlement_scope:settlementScope},signal,timeout:30000,skipDraftSubmit:true})
export const getStatementWorkspaceHistory=(clientId,params,config={})=>api.get(`/translation-statement-workspaces/${clientId}/history`,{...config,params})
export const exportStatementWorkspace=(clientId,params)=>api.get(`/translation-statement-workspaces/${clientId}/excel`,{params:statementExportParams(params),paramsSerializer:{indexes:null},responseType:'blob'})

export const getStatementWorkspaceHistoryEntry=(clientId,id)=>api.get(`/translation-statement-workspaces/${clientId}/history/${id}`)
export const getStatementGenerationStatus=(clientId,data,config={})=>api.post(`/translation-statement-workspaces/${clientId}/generation-status`,data,config)
export const getStatementGenerationVersions=(clientId,params,config={})=>api.get(`/translation-statement-workspaces/${clientId}/generation-versions`,{...config,params})
export const getStatementGenerationVersion=(clientId,id,config={})=>api.get(`/translation-statement-workspaces/${clientId}/generation-versions/${id}`,config)
export const getStatementHistoricalVersions=(clientId,params,config={})=>api.get(`/translation-statement-workspaces/${clientId}/historical-versions`,{...config,params})
export const getStatementHistoricalVersion=(clientId,id,settlementScope,config={})=>api.get(`/translation-statement-workspaces/${clientId}/historical-versions/${id}`,{...config,params:{settlement_scope:settlementScope}})
export const previewStatementVersionStatus=(clientId,data,settlementScope)=>api.post(`/translation-statement-workspaces/${clientId}/historical-status-preview`,data,{params:{settlement_scope:settlementScope},skipDraftSubmit:true})

export const exportStatementWorkspacePdf=(clientId,params)=>api.get(`/translation-statement-workspaces/${clientId}/pdf`,{params:statementExportParams(params),paramsSerializer:{indexes:null},responseType:'blob'})
