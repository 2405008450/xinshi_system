import {reactive} from 'vue'
import api from '@/api'
import {taxPriceForm,taxPricePayload} from '@/utils/taxPrices'
import {initializeSalaryGroups} from '@/utils/recruitmentSalaryPricing'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
export function inlineBusinessDraft(payload){const draft=JSON.parse(JSON.stringify(payload));draft.rates=(draft.rates||[]).map(row=>({...row,taxPrices:taxPriceForm(row.tax_prices??(draft.settlement?.tax_basis==='legacy'?undefined:{[draft.settlement?.tax_basis==='incl_tax'?'unit_price_incl_tax':'unit_price_excl_tax']:row.amount})),quantity:row.quantity==null?undefined:Number(row.quantity),amount:row.amount==null?undefined:Number(row.amount),salary_multiplier:row.salary_multiplier==null?undefined:Number(row.salary_multiplier)}));if(draft.salary_pricing)initializeSalaryGroups(draft);return draft}
export function inlineBusinessPayload(draft,revision,aggregateVersion){const fields=['settlement','settlement_adjustments','explanation','salary_basis','salary_pricing','salary_period','salary_multiplier','aggregate_children','additional_fees','workload_counts'];return {revision,aggregate_version:aggregateVersion,...Object.fromEntries(fields.map(key=>[key,draft[key]])),rates:draft.rates.map(({taxPrices,...row})=>({...row,quantity:row.quantity??null,amount:row.amount??null,tax_prices:taxPricePayload(taxPrices)}))}}
export function useBusinessInlineRates(module,onSaved){
 const states=new Map(),pending=new Map()
 const signature=draft=>JSON.stringify(draft)
 function stateFor(row){let state=states.get(row.id);if(!state){state=reactive({draft:inlineBusinessDraft(row.payload),revision:row.revision,baseline:'',saving:false,error:'',aggregateVersion:row.aggregate_version});state.baseline=signature(state.draft);states.set(row.id,state)}else if(state.revision!==row.revision&&!state.saving&&!state.error&&signature(state.draft)===state.baseline){state.draft=inlineBusinessDraft(row.payload);state.revision=row.revision;state.aggregateVersion=row.aggregate_version;state.baseline=signature(state.draft)}return state}
 function commit(row){const state=stateFor(row);if(pending.has(row.id))return pending.get(row.id);if(signature(state.draft)===state.baseline)return Promise.resolve();state.saving=true;state.error='';const task=(async()=>{try{const result=await api.put(`/business-finance/${module.value}/project/${row.id}`,inlineBusinessPayload(state.draft,state.revision,state.aggregateVersion));Object.assign(row,result);state.draft=inlineBusinessDraft(result.payload);state.revision=result.revision;state.aggregateVersion=result.aggregate_version;state.baseline=signature(state.draft);await onSaved()}catch(error){state.error=getLocalizedErrorMessage(error,'保存失败，当前输入已保留')}finally{state.saving=false;pending.delete(row.id)}})();pending.set(row.id,task);return task}
 async function reload(row){states.delete(row.id);await onSaved()}
 return {stateFor,commit,reload}
}
