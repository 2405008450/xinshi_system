import api from './index'
const base='/interpretation-customer-finance'
export const getInterpretationFinancePage=(params,signal)=>api.get(`${base}/page`,{params,signal,paramsSerializer:{indexes:null}})
export const getInterpretationFinance=(scope,id,signal)=>api.get(`${base}/${scope}/${id}`,{signal,savedSyncReplay:true,timeout:60000})
export const saveInterpretationFinance=(scope,id,data)=>api.put(`${base}/${scope}/${id}`,data,{timeout:60000,retry:false})
export const saveInterpretationSettlementMode=(id,data)=>api.patch(`${base}/settlement/project/${id}`,data)
export const getInterpretationFinanceHistory=(scope,id,page,signal,pageSize=10)=>api.get(`${base}/${scope}/${id}/history`,{params:{page,page_size:pageSize},signal,savedSyncReplay:true})
export const getInterpretationStatement=(id,params,config={})=>api.get(`${base}/statement/project/${id}`,{...config,params})
export const getInterpretationInvoice=(id,config={})=>api.get(`${base}/invoice/project/${id}`,config)
export const saveInterpretationInvoice=(id,data)=>api.put(`${base}/invoice/project/${id}`,data)
