import api from './index'
import {createFinanceWriteGuard} from '../utils/financeWriteGuard.js'
import {notifyInvoiceParties} from './invoiceParties'
import {getCachedOptions, invalidateOptionCache} from '@/utils/optionCache'
const camel = value => Array.isArray(value) ? value.map(camel) : value && typeof value === 'object' ? Object.fromEntries(Object.entries(value).map(([key,item]) => [key.replace(/_([a-z])/g,(_,letter)=>letter.toUpperCase()),camel(item)])) : value
export async function getLedgerCustomerPage(params,signal){
  const data=await api.get('/business-finance/ledger/customers/page',{params,paramsSerializer:{indexes:null},signal,timeout:120000})
  return {...data,sources:data.sources.map(source=>source.type==='translation'?camel(source):source)}
}
export const getCustomerFinancePage=(params,config={})=>api.get('/translation-customer-finance/page',{
  timeout:60000, savedSyncVisibleOnly:true, savedSync:params?.load_stage!=='overview',
  ...config, params, paramsSerializer:{indexes:null},
}).then(camel)
export function getFinanceRowFilterOptions(params = {}, signal) {
  // 经理和客户 ID 都是集合。复制后排序，避免改动界面选择和缓存等待期间的请求参数。
  const query = Object.fromEntries(Object.keys(params).sort().map(key => {
    const value = params[key]
    return [key, Array.isArray(value) ? [...value].sort() : value]
  }))
  const key = 'finance-row-filter-options:' + JSON.stringify(query)
  return getCachedOptions(key, requestSignal =>
    api.get('/translation-customer-finance/row-filter-options', {
      params: query, paramsSerializer: { indexes: null }, signal: requestSignal, savedSyncVisibleOnly: true,
      invalidateSavedOptions: () => invalidateOptionCache(key),
    }), { ttlMs: 30_000, signal, cancelWhenUnused: true })
}
const customerSortFields = { clientShortName: 'client_short_name', clientManager: 'client_manager' }
export function customerFinanceSort({ prop, order }) {
  const field = customerSortFields[prop]
  if (!field || !order) return undefined
  return field + (order === 'ascending' ? '_asc' : '_desc')
}
export const getFinanceManagerOptions=(config={},departmentScope='both')=>getCachedOptions('finance-manager-options:'+departmentScope,()=>api.get('/translation-customer-finance/manager-options',{...config,params:{...config.params,department_scope:departmentScope},signal:undefined,timeout:15000}).then(camel),{signal:config.signal})
export const getCustomerFinanceProject=(id,config)=>api.get(`/translation-customer-finance/project/${id}`,{timeout:60000,savedSyncVisibleOnly:true,...config}).then(camel)
export const getSubClientPeriodProjects=(id,signal)=>api.get(`/translation-customer-finance/project/${id}/sub-client-period-projects`,{signal}).then(camel)
export const getProjectInvoiceScope=(id,config)=>api.get(`/translation-customer-finance/project/${id}/invoice-scope`,config).then(camel)
export const getSubClientFinancePreferences=(id,config)=>api.get(`/translation-customer-finance/sub-clients/${id}/preferences`,config)
export const saveSubClientFinancePreferences=(id,data)=>api.put(`/translation-customer-finance/sub-clients/${id}/preferences`,data)
export const getSubClientSettlementParty=(id,params,signal)=>api.get(`/translation-customer-finance/sub-clients/${id}/settlement-party`,{params,signal})
export const saveSubClientSettlementParty=(id,data)=>api.put(`/translation-customer-finance/sub-clients/${id}/settlement-party`,data)
export async function saveSpecialSettlement(id,data){
  const result=await api.put(`/translation-customer-finance/project/${id}/special-settlement`,data)
  notifyInvoiceParties({kind:'special-settlement',projectId:id})
  return result
}
// 同一结算组的各项目共享订单 ID，仅刷新当前视图实际持有的汇总。
export const getFinancePaymentSummary=(id,method,config)=>api.get(`/translation-customer-finance/project/${id}/payment-summary`,{...config,params:{method},savedSyncVisibleOnly:true}).then(camel)
export const setProjectStatementRequired=(id,data)=>api.put(`/translation-customer-finance/project/${id}/statement-required`,data).then(camel)
export const getStatementRequirementContext=params=>api.get('/translation-customer-finance/statement-requirement-context',{params}).then(camel)
export const getStatementCustomers=(params,config={})=>api.get('/translation-customer-finance/statement-customers',{...config,params}).then(camel)
const writeFinance=createFinanceWriteGuard(
  (method,id,data,config)=>api[method](`/translation-customer-finance/project/${id}${method==='patch'?'/table':''}`,data,method==='put'?{...config,timeout:60000}:config).then(camel),
  getCustomerFinanceProject,
  ()=>localStorage.getItem('user_id'),
)
export const saveCustomerFinanceProject=(id,data)=>writeFinance('put',id,data)
export const getCustomerTranslationRates=(id,config)=>api.get(`/customer-translation-rates/${id}`,config).then(camel)
export const saveCustomerTranslationRates=(id,data,config)=>api.put(`/customer-translation-rates/${id}`,data,config).then(camel)
export const syncCustomerOrders=(id,subId,data)=>api.post(`/customer-translation-rates/${id}/sync-orders`,data,
  {params:{sub_client_id:subId||undefined},timeout:120000,retry:false}).then(camel)
export const getCustomerTranslationRateHistory=(id,params={},config={})=>api.get(`/customer-translation-rates/${id}/history`,{...config,params:{...config.params,...params}}).then(camel)
export const getTranslationFinanceHistory=(id,params={},config={})=>api.get(`/translation-customer-finance/project/${id}/history`,{...config,params}).then(camel)
export const previewSameMonthPrices=(id,data)=>api.post(`/translation-customer-finance/project/${id}/sync-orders/preview`,data).then(camel)
export const applySameMonthPrices=(id,data)=>api.post(`/translation-customer-finance/project/${id}/sync-orders/apply`,data).then(camel)
export const getSameMonthPriceSyncStatus=(id,orderId)=>api.get(`/translation-customer-finance/project/${id}/sync-orders/status`,{params:{order_id:orderId}}).then(camel)

export const saveCustomerFinanceTable=(id,data)=>writeFinance('patch',id,data)

export const getStatementCustomerGroups=(params,config={})=>api.get('/translation-customer-finance/statement-customer-groups',{timeout:30000,...config,params,paramsSerializer:{indexes:null}}).then(camel)
export const moveStatementCustomer=(id,data)=>api.put(`/translation-customer-finance/statement-customer-groups/${id}`,data).then(camel)

export const setStatementProgress=(id,data)=>api.put(`/translation-customer-finance/statement-customer-groups/${id}/progress`,data).then(camel)
export const getStatementProgress=(id,params,config={})=>api.get(`/translation-customer-finance/statement-customer-groups/${id}/progress`,{...config,params,paramsSerializer:{indexes:null}}).then(camel)

export const previewFees=(id,data)=>api.post(`/translation-customer-finance/project/${id}/sync-fees/preview`,data,{timeout:120000}).then(camel)
export const applyFees=(id,data)=>api.post(`/translation-customer-finance/project/${id}/sync-fees/apply`,data,{timeout:120000,retry:false}).then(camel)
