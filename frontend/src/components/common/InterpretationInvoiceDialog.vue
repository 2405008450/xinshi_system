<template>
  <BusinessInvoiceWorkspace v-if="!projectId" :model-value="modelValue" :module="module" :query="query" @update:model-value="emit('update:modelValue',$event)" @saved="emit('saved')"/>
  <component v-else :is="inline?InlineInvoice:DraggableFormDialog" :model-value="modelValue" invoice-guidance :class="inline?'project-invoice-inline':'interpretation-invoice-dialog'"
    width="min(800px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close
    :close-on-click-modal="false" :before-close="beforeClose" @update:model-value="emit('update:modelValue',$event)">
    <template v-if="!compactOrder" #header>
      <DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="title" copyable-title
        :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template #actions><span v-if="!grouped&&scope?.client_name" class="invoice-header-client">客户 {{scope.client_name}}</span></template></DialogFieldSearchHeader>
    </template>
    <div ref="body" v-loading="loading">
      <el-alert v-if="error" type="error" :title="error" :closable="false" />
      <div v-if="scope"><DispatchCycle v-if="scope.dispatch_cycle&&!compactOrder" :cycle="scope.dispatch_cycle"/>
        <el-alert v-if="scope.pending_currencies?.length" type="warning" :closable="false" :title="scope.pending_currencies.join('、')+' 有项目尚未填写含税金额，合计待补充。'"/>

        <div v-if="scope.mode==='special'" class="invoice-actions">
          <el-button :disabled="!scope.month||busy" @click="navigate('statement')">特殊结算对账单</el-button>
          <el-button :disabled="busy" @click="navigate('price')">价格与付款</el-button>
        </div>
        <CustomerInvoiceProfile v-if="current?.client_id&&canReadClients&&!compactOrder" :key="current.client_id+':'+(current.sub_client_id||'')"
          :client-id="current.client_id" :sub-client-id="current.sub_client_id" :can-write="canWriteClients" collapsible default-collapsed />
        <section v-if="grouped" class="invoice-merged-summary">
          <h4>合并开票金额 <strong>{{formatFinanceAmounts(scope.totals,scope.items)}}</strong></h4>
          <el-alert v-if="scope.items.some(item=>item.required&&(!Object.keys(item.totals||{}).length))" type="warning" :closable="false" title="部分需开票订单缺少含税金额，合计仅包含已填写的金额。"/>
          <details v-for="item in scope.items" :key="item.id" class="invoice-merged-order" @toggle="openMergedOrder(item.id,$event.currentTarget.open)">
            <summary><strong>{{item.order_no}}</strong><span>{{item.project_name}}</span><span>{{item.required===false?'无需开票':item.required==null?'开票待确认':invoiceStatusLabels[item.invoice_status]||'未开票'}}</span><span>{{formatFinanceAmounts(item.totals,item)}}</span></summary>
            <InterpretationInvoiceDialog v-if="openedMergedOrders.has(item.id)" :ref="instance=>setMergedEditor(item.id,instance)" inline compact-order :model-value="true" :project-id="item.id" :module="module" :can-write="canWrite" :event-source="invoiceEventSource" @saved="mergedOrderSaved"/>
          </details>
        </section>
        <AppForm v-else-if="current" ref="formRef" class="invoice-form" :model="draft" label-position="top" :disabled="!canWrite||saving" data-auto-draft="off">
          <div class="invoice-form-row invoice-form-status">
            <el-form-item label="是否需发票"><ReadonlyField :model-value="current.required==null?'待判断':current.required?'需':'无需'" source="auto"/><small>在价格与付款中设置。</small></el-form-item>
            <el-form-item label="项目计费金额"><ReadonlyField :model-value="formatFinanceAmounts(current.totals,current)" source="auto"/><details class="invoice-price-details"><summary>项目计价明细</summary><pre>{{financeSummary(current.pricing||{},module,current)}}</pre></details></el-form-item>
            <el-form-item label="发票状态" prop="invoice_status" :rules="current.required===false?[]:[{required:true,message:'请选择发票状态',trigger:'change'}]"><el-select v-model="draft.invoice_status" :disabled="current.required===false"><el-option v-for="option in invoiceWriteOptions(draft.invoice_status)" :key="option.value" v-bind="option"/></el-select><small v-if="current.required===false">无需开票，发票状态不可修改。</small></el-form-item>
          </div>
          <details class="invoice-disclosure invoice-selection-options"><summary>开票主体、发票类型及客户抬头</summary><div class="invoice-form-row invoice-form-status">
            <el-form-item label="开票主体"><el-select v-model="draft.subject_key" clearable><el-option v-for="row in subjects" :key="row.key" :value="row.key" :label="row.name"/></el-select><small v-if="subject">税号：{{subject.party?.tax_number||'未填写'}}</small></el-form-item>
            <el-form-item label="发票类型"><el-select v-model="draft.invoice_type"><el-option v-for="(label,key) in invoiceTypeLabels" :key="key" :value="key" :label="label"/></el-select></el-form-item>
            <el-form-item label="客户开票抬头"><el-select v-model="draft.buyer_index" :disabled="!buyerParties.length"><el-option v-for="(buyer,index) in buyerParties" :key="index" :value="index" :label="buyer.title||'未填写抬头'"/></el-select></el-form-item>
          </div></details>
          <div class="invoice-form-row invoice-form-attachments">
            <el-form-item label="发票说明"><ReadonlyField :model-value="current.note||'-'" source="auto"/><small>在价格与付款中填写。</small></el-form-item>
            <el-form-item label="发票截图及备注">
              <ScreenshotInput :key="current.id" v-model="draft.proofs" type="textarea" allow-invoice-files :invoice-order-no="current.order_no" :rows="3" :maxlength="20000" :disabled="!canWrite||saving" placeholder="拖入 PDF、OFD 发票或截图，也可填写开票备注" @uploading-change="onUploadingChange" @attachment-added="attachmentAdded=true"/>
              <el-button v-if="screenshotIds(draft.proofs).length&&canWrite" link type="danger" :disabled="busy" @click="removeInvoices">删除发票并重置状态</el-button>
              <InvoiceProofDelete v-if="draft.proofs&&canWrite" :disabled="busy" @confirm="removeProofs"/>
            </el-form-item>
          </div>
        </AppForm>
        <details v-if="!grouped&&current?.history?.length" class="invoice-disclosure"><summary>发票修改记录（{{current.history.length}}）</summary><div v-for="event in current.history" :key="event.id"><strong>{{event.actor_name}} · {{formatBusinessDateTime(event.at)}}</strong><div v-for="(value,label) in {修改前:event.before,修改后:event.after}" :key="label"><p>{{label}} · {{invoiceStatusLabel(value.invoice_status)}}</p><ScreenshotText :text="value.proofs||''"/></div></div></details>
        <details v-if="!grouped&&!compactOrder&&relatedProjects.length" class="invoice-disclosure"><summary>客户项目开票记录</summary><el-table :data="relatedProjects" border max-height="300"><el-table-column prop="order_no" label="订单号"/><el-table-column prop="project_name" label="项目名称"/><el-table-column label="发票状态"><template #default="{row}">{{invoiceStatusLabel(row.payload?.invoice?.invoice_status)}}</template></el-table-column><el-table-column label="操作"><template #default="{row}"><el-button link :disabled="row.id===current?.id" @click="relatedProjectId=row.id">打开发票</el-button></template></el-table-column></el-table></details>
      </div>
    </div>
    <template #footer>
      <el-button v-if="!inline" :disabled="busy" @click="requestClose">关闭</el-button>
      <el-button v-if="canWrite&&!compactOrder" :disabled="!current||busy||dirty" @click="openRequest">发送开票需求／查看回执</el-button>
      <el-button v-if="canWrite&&!grouped" type="primary" :loading="saving" :disabled="!current||loading||uploading" @click="save">保存发票</el-button>
    </template>
  </component>
  <InterpretationInvoiceDialog v-if="relatedProjectId" :model-value="!!relatedProjectId" :project-id="relatedProjectId" :can-write="canWrite" @update:model-value="value=>{if(!value)relatedProjectId=''}" @saved="emit('saved')"/>
  <BusinessInvoiceRequestDialog v-if="requestVisible" v-model="requestVisible" :project-id="selection.id" :project-ids="grouped?scope.items.filter(item=>item.required).map(item=>item.id):undefined" :module="module" @saved="emit('saved')" />
</template>

<script setup>
import DispatchCycle from '@/components/common/DispatchCycle.vue'
import { createUuid } from '@/utils/uuid'
import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import {formatFinanceMoney} from '@/utils/financeAmountDisplay'
const formatFinanceAmounts=(values,client)=>formatFinanceMoney(values,props.module,'待填写',client)
import api from '@/api'
import BusinessInvoiceWorkspace from './BusinessInvoiceWorkspace.vue'
import BusinessInvoiceRequestDialog from './BusinessInvoiceRequestDialog.vue'
import {computed,defineComponent,h,onBeforeUnmount,reactive,ref,watch} from 'vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import InvoiceProofDelete from './InvoiceProofDelete.vue'
import {screenshotIds,screenshotText} from '@/utils/screenshotReferences'
import {acknowledgeUnsavedModel} from '@/utils/windowUnsavedState'
import {ElMessage,ElMessageBox} from 'element-plus'
import {getInterpretationInvoice,saveInterpretationInvoice} from '@/api/interpretationCustomerFinance'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {hasPermission} from '@/utils/permission'
import {settlementModeLabels} from '@/utils/settlementModes'
import {invoiceStatusOptions,invoiceStatusLabels,invoiceStatusLabel,invoiceWriteOptions} from '@/utils/documentRequirements'
import {financeSummary} from '@/utils/interpretationCustomerFinance'
import CustomerInvoiceProfile from './CustomerInvoiceProfile.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import ReadonlyField from './ReadonlyField.vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {getClientInvoiceProfile,invoiceTypeLabels,notifyInvoiceParties,invoicePartiesEvent,connectInvoiceParties} from '@/api/invoiceParties'
import {getInterpretationFinancePage} from '@/api/interpretationCustomerFinance'
import ScreenshotText from './ScreenshotText.vue'
import ScreenshotInput from './ScreenshotInput.vue'

const props=defineProps({modelValue:Boolean,projectId:String,canWrite:Boolean,inline:Boolean,compactOrder:Boolean,eventSource:String,module:{type:String,default:'interpretation'},query:{type:Object,default:()=>({})}})
const invoiceEventSource=props.eventSource||`business-invoice-${createUuid()}`
const emit=defineEmits(['update:modelValue','saved','statement','price'])
const InlineInvoice=defineComponent({inheritAttrs:false,setup(_, {slots}){return()=>h('section',{class:'project-invoice-inline','aria-label':'发票详情'},[slots.header?h('header',slots.header()):null,slots.default?.(),h('footer',slots.footer?.())])}})
const formRef=ref(),attachmentAdded=ref(false),openedMergedOrders=reactive(new Set()),mergedEditors=new Map()
function openMergedOrder(id,open){if(open)openedMergedOrders.add(id)}
function setMergedEditor(id,instance){if(instance)mergedEditors.set(id,instance);else mergedEditors.delete(id)}
async function mergedOrderSaved(){await refreshScope();emit('saved')}
async function openRequest(){if(busy.value||dirty.value)return;for(const editor of mergedEditors.values())if(editor.dirty||editor.busy){ElMessage.warning('请先保存展开项目的发票修改');return}requestVisible.value=true}
async function onUploadingChange(value){uploading.value=value;if(value||!attachmentAdded.value)return;attachmentAdded.value=false;if(current.value?.required===false)return;draft.invoice_status='issued';await save()}

const requestVisible=ref(false),subjects=ref([]),buyerParties=ref([]),relatedProjects=ref([]),relatedProjectId=ref('')
const subject=computed(()=>subjects.value.find(row=>row.key===draft.subject_key))
const canWriteClients=hasPermission('clients:write')
const canReadClients=canWriteClients||hasPermission('clients:read')
const scope=ref(null),error=ref(''),loading=ref(false),saving=ref(false),uploading=ref(false),body=ref()
const targetId=computed(()=>props.projectId)
const selection=reactive({id:''}),draft=reactive({invoice_status:'unissued',proofs:'',subject_key:null,invoice_type:'electronic_normal',buyer_index:0})
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const current=computed(()=>scope.value?.items.find(item=>item.id===selection.id))
const grouped=computed(()=>!props.compactOrder&&(!!scope.value?.dispatch_cycle||['monthly','sub_client'].includes(scope.value?.mode)))
const title=computed(()=>grouped.value?`发票开具 · ${scope.value.dispatch_cycle?scope.value.dispatch_cycle.months+'个月付款':settlementModeLabels[scope.value.mode]}`:current.value?`发票开具 · ${current.value.order_no}`:'发票开具')
const dirty=computed(()=>!!current.value&&(draft.invoice_status!==current.value.invoice_status||draft.proofs!==current.value.proofs||draft.subject_key!==(current.value.subject_key||null)||draft.invoice_type!==(current.value.invoice_type||'electronic_normal')||draft.buyer_index!==(current.value.buyer_index||0)))
const busy=computed(()=>saving.value||uploading.value)
let controller
function assign(id){
  selection.id=id
  Object.assign(draft,{invoice_status:current.value?.invoice_status||'unissued',proofs:current.value?.proofs||'',subject_key:current.value?.subject_key||null,invoice_type:current.value?.invoice_type||'electronic_normal',buyer_index:current.value?.buyer_index||0})
  acknowledgeUnsavedModel(draft)
}
async function removeInvoices(){try{await ElMessageBox.confirm('删除当前发票附件并将状态改为未开票？修改记录保留原发票。','删除发票')}catch{return};draft.proofs=screenshotText(draft.proofs);if(current.value.required!==false)draft.invoice_status='unissued';await save()}
async function removeProofs(){
  const previous=draft.proofs
  draft.proofs=''
  await save()
  if(error.value)draft.proofs=previous
}
watch(()=>[current.value?.client_id,current.value?.sub_client_id],async([clientId,subClientId],_,onCleanup)=>{const request=new AbortController();onCleanup(()=>request.abort());buyerParties.value=[];relatedProjects.value=[];if(!clientId)return;try{const info=await getClientInvoiceProfile(clientId,subClientId);if(!request.signal.aborted)buyerParties.value=info.parties?.length?info.parties:[info.party].filter(Boolean);if(props.module==='interpretation'&&!props.compactOrder){const data=await getInterpretationFinancePage({client_id:clientId,only_mine:false,skip:0,limit:100},request.signal);if(!request.signal.aborted)relatedProjects.value=data.items}}catch{/* 开票主体仍可通过客户开票信息管理。 */}})
async function canLeave(){
  if(busy.value)return false
  for(const editor of mergedEditors.values())if(!await editor.confirmClose())return false
  if(grouped.value||!dirty.value)return true
  try{await ElMessageBox.confirm('发票修改尚未保存，是否放弃？','确认关闭');return true}catch{return false}
}
async function load(){if(await canLeave())await refreshScope()}
async function beforeClose(done){if(await canLeave())done()}
async function requestClose(){if(await canLeave())emit('update:modelValue',false)}
async function navigate(action){
  if(!await canLeave())return
  emit('update:modelValue',false)
  emit(action)
}
async function save(){
  if(!current.value||busy.value||!props.canWrite||!await formRef.value?.validate().catch(()=>false))return
  const {id,revision}=current.value
  saving.value=true;error.value=''
  try{
    const item=await (props.module==='interpretation'?saveInterpretationInvoice(id,{...draft,revision}):api.put(`/business-finance/${props.module}/project/${id}/invoice`,{...draft,revision}))
    scope.value.items=scope.value.items.map(row=>row.id===id?item:row)
    assign(id)
    await refreshScope(id)
    notifyInvoiceParties({kind:'statement-subject',clientId:item.client_id,source:invoiceEventSource})
    emit('saved')
    ElMessage.success('发票已保存')
  }catch(e){error.value=getLocalizedErrorMessage(e,'口译发票保存失败')}
  finally{saving.value=false}
}
async function refreshScope(preferred=selection.id){
  controller?.abort()
  if(!props.modelValue||!targetId.value){loading.value=false;return}
  const request=controller=new AbortController()
  loading.value=true
  try{
    const data=await (props.module==='interpretation'?getInterpretationInvoice(targetId.value,{signal:request.signal}):api.get(`/business-finance/${props.module}/project/${targetId.value}/invoice`,{signal:request.signal}))
    if(!request.signal.aborted){scope.value=data;assign(data.items.some(item=>item.id===preferred)?preferred:data.items[0]?.id||'')}
  }catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'发票列表刷新失败，请重新打开窗口')}
  finally{if(!request.signal.aborted)loading.value=false}
}
watch(()=>[props.modelValue,props.projectId],async ([opened,id])=>{
  controller?.abort()
  if(!opened||!id){scope.value=null;return}
  clearFieldSearch();openedMergedOrders.clear();mergedEditors.clear();scope.value=null;error.value=''
  api.get('/invoice-parties/subjects').then(data=>subjects.value=data.items).catch(()=>{})
  await refreshScope(id)
},{immediate:true})
function subjectChanged(event){
  if(event.detail?.source===invoiceEventSource)return
  if(!props.modelValue||busy.value||String(event.detail?.clientId)!==String(current.value?.client_id))return
  if(dirty.value){error.value='主体已在其他窗口更新，请保留当前修改并重新加载发票。';return}
  void refreshScope()
}
connectInvoiceParties();window.addEventListener(invoicePartiesEvent,subjectChanged)
onBeforeUnmount(()=>window.removeEventListener(invoicePartiesEvent,subjectChanged))
defineExpose({confirmClose:canLeave,dirty,busy})
onBeforeUnmount(()=>controller?.abort())
</script>

<style scoped>
:global(.interpretation-invoice-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.interpretation-invoice-dialog>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}
:global(.interpretation-invoice-dialog>.el-dialog__header),:global(.interpretation-invoice-dialog>.el-dialog__footer){flex:none}
:global(.interpretation-invoice-dialog>.el-dialog__footer){border-top:1px solid var(--el-border-color-light)}
.invoice-disclosure{margin:12px 0;padding:10px;border:1px solid var(--el-border-color);border-radius:6px}.invoice-disclosure summary{cursor:pointer;font-weight:600}.invoice-disclosure pre{white-space:pre-wrap;overflow-wrap:anywhere}.invoice-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:0 12px}
.invoice-actions{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px}
.invoice-actions>.el-button{margin:0}
</style>

<style scoped>.invoice-header-client{font-size:13px;font-weight:400;margin-left:14px}.invoice-form-row{display:grid;gap:16px}.invoice-form-status{grid-template-columns:repeat(3,minmax(0,1fr))}.invoice-form-attachments{grid-template-columns:minmax(0,1fr) minmax(0,2fr)}.invoice-form-row :deep(.el-select){width:100%}.invoice-form-row small{color:var(--el-text-color-secondary);font-size:12px}.invoice-selection-options{margin:16px 0}.invoice-price-details{width:100%;font-size:12px}.invoice-price-details summary{cursor:pointer}.invoice-price-details pre{white-space:pre-wrap;overflow-wrap:anywhere}@media(max-width:700px){.invoice-form-row{grid-template-columns:minmax(0,1fr)}}</style>

<style scoped>
.invoice-form{container-type:inline-size;container-name:invoice-form}.invoice-form-row{grid-template-columns:minmax(0,1fr)}.project-invoice-inline{min-width:0;margin-top:12px;padding:16px;border:1px solid var(--el-border-color-light);border-radius:8px}.project-invoice-inline>footer{display:flex;justify-content:flex-end;gap:8px;margin-top:12px}.invoice-merged-summary{margin:16px 0}.invoice-merged-summary h4{display:flex;flex-wrap:wrap;gap:12px;margin:0 0 12px}.invoice-merged-order{border-bottom:1px solid var(--el-border-color-light);padding:10px 0}.invoice-merged-order>summary{cursor:pointer;line-height:1.5;overflow-wrap:anywhere}.invoice-merged-order>summary span{margin-inline-start:12px}.invoice-merged-order[open]>summary{margin-bottom:8px}@container invoice-form (min-width:500px){.invoice-form-status{grid-template-columns:repeat(3,minmax(0,1fr))}.invoice-form-attachments{grid-template-columns:minmax(0,1fr) minmax(0,1.5fr)}}
</style>
