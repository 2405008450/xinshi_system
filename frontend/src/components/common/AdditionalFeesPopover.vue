<template>
 <el-popover v-model:visible="visible" :persistent="false" trigger="click" placement="left" :fallback-placements="['right','bottom','top']" :popper-options="popoverOptions" :width="760" title="其他费用" popper-class="additional-fees-popper" @show="load">
  <template #reference><div><small v-for="item in displayedFees" :key="item.kind" class="fee-summary">{{item.label}} · {{item.currency}} {{item.amount}}／{{item.unit==='pages'?'页':item.unit==='documents'?'份':item.unit}}<template v-if="item.quantity!=null"> × {{item.quantity}}</template></small><el-button link type="primary" :disabled="disabled">其他费用</el-button></div></template>
  <div v-loading="loading" class="fee-popover-body"><p v-if="loading">正在读取订单费用…</p><el-alert v-if="error" :title="error" type="error" :closable="false"/><AppForm v-if="source && !loading" :model="form" label-position="top" data-auto-draft="off" :disabled="loading||saving"><AdditionalServicePrices :client-id="row.clientId||row.client_id" v-model="form.fees" v-model:workload-counts="form.counts" :module="module" :matrix="matrix" :rates="source?.payload?.rates" :tax-basis="basis"/></AppForm>
    <AdditionalFeeSync v-if="source && !loading && !saving && module==='translation'" :key="version" :row="{...source,rootId:rootId()}" :version="version" :dirty="dirty" @synced="visible=false;emit('saved')"/>
  </div>
  <div class="fee-popover-actions"><el-button :disabled="saving" @click="visible=false">取消</el-button><el-button type="primary" :loading="saving" :disabled="loading||!source" @click="save">保存其他费用</el-button></div>
 </el-popover>
</template>
<script setup>
import {computed,onBeforeUnmount,reactive,ref} from 'vue'
import api from '@/api'
import {getCustomerFinanceProject,saveCustomerFinanceTable} from '@/api/translationCustomerFinance'
import {notifyInvoiceParties} from '@/api/invoiceParties'
import {serviceFeesForm,serviceFeePayload,additionalFeeLines} from '@/utils/additionalServiceFees'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import AdditionalFeeSync from './AdditionalFeeSync.vue'
import AdditionalServicePrices from './AdditionalServicePrices.vue'
import AppForm from './AppForm.vue'
const props=defineProps({row:{type:Object,required:true},module:{type:String,default:'translation'},disabled:Boolean,prepare:Function})
const emit=defineEmits(['saved'])
const popoverOptions={modifiers:[{name:'preventOverflow',options:{rootBoundary:'viewport',padding:16,tether:false,altAxis:true}}]}
const visible=ref(false),loading=ref(false),saving=ref(false),error=ref(''),source=ref(null),version=ref(''),form=reactive({fees:{},counts:{}})
const dirty=computed(()=>JSON.stringify(serviceFeesForm(source.value?.additionalFees))!==JSON.stringify(serviceFeesForm(form.fees)))
const displayedFees=computed(()=>additionalFeeLines(props.row.additionalFees||props.row.additional_fees||props.row.payload?.additional_fees,{matrix:props.row.wordCountMatrix||props.row.word_count_matrix}))
const matrix=computed(()=>source.value?.wordCountMatrix||source.value?.word_count_matrix)
const basis=computed(()=>source.value?.billingTaxMode||source.value?.effectiveBillingTaxMode||source.value?.payload?.settlement?.tax_basis||'excl_tax')
const rootId=()=>props.row.rootId||props.row.root_id||props.row.id
const path=()=>props.module==='interpretation'?`/interpretation-customer-finance/project/${props.row.id}`:`/business-finance/${props.module}/project/${props.row.id}`
const clone=value=>JSON.parse(JSON.stringify(value))
let controller
async function load(){
 controller?.abort();const request=controller=new AbortController();loading.value=true;error.value='';source.value=null
 try{
  if(props.prepare&&await props.prepare()===false)throw Error('请先处理当前单元格的保存提示')
  const data=props.module==='translation'?await getCustomerFinanceProject(rootId(),{signal:request.signal}):await api.get(path(),{signal:request.signal,timeout:60000})
  if(request.signal.aborted)return
  if(props.module==='translation'){const find=node=>node.id===props.row.id?node:(node.children||[]).map(find).find(Boolean);source.value=find(data.item);version.value=data.version}else source.value=data
  if(!source.value)throw Error('订单已变化，请重新查询')
  form.fees=serviceFeesForm(source.value.additionalFees||source.value.payload?.additional_fees);form.counts=clone(source.value.payload?.workload_counts||{})
 }catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,e.message||'附加单价读取失败')}finally{if(!request.signal.aborted)loading.value=false}
}
async function save(){
 if(saving.value||!source.value)return;saving.value=true;error.value=''
 try{
  let result
  if(props.module==='translation')result=await saveCustomerFinanceTable(rootId(),{version:version.value,order_id:props.row.id,additional_fees:serviceFeePayload(form.fees)})
  else{
   const keys=props.module==='interpretation'?['rates','settlement','settlement_adjustments','explanation','has_overtime','overtime','adjusted_totals','fixed_totals']:['rates','settlement','settlement_adjustments','explanation','salary_basis','salary_pricing','salary_period','salary_multiplier','aggregate_children']
   const payload=Object.fromEntries(keys.filter(key=>source.value.payload[key]!==undefined).map(key=>[key,clone(source.value.payload[key])]))
   result=await api.put(path(),{...payload,revision:source.value.revision,...(props.module==='annotation'?{aggregate_version:source.value.aggregate_version}:{}),additional_fees:serviceFeePayload(form.fees),workload_counts:form.counts},{timeout:60000})
  }
  visible.value=false;emit('saved',result);notifyInvoiceParties({kind:'additional-fees',module:props.module,projectId:rootId()})
 }catch(e){error.value=getLocalizedErrorMessage(e,'其他费用保存失败，当前输入已保留')}finally{saving.value=false}
}
onBeforeUnmount(()=>controller?.abort())
</script>
<style scoped>.fee-popover-body{max-height:min(560px,calc(100vh - 160px));overflow:auto}.fee-popover-actions{display:flex;justify-content:flex-end;gap:8px;padding-top:12px;border-top:1px solid var(--el-border-color)}</style>

<style>.additional-fees-popper{max-width:calc(100vw - 32px)}.fee-summary{display:block}</style>
