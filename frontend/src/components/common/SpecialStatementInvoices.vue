<template>
  <section v-loading="loading">
    <template v-if="!editorOnly"><AppForm :model="filters" inline @submit.prevent="load">
      <el-form-item label="账单月份"><el-date-picker v-model="filters.months" type="months" value-format="YYYY-MM" clearable @change="load" /><el-button @click="resetRememberedFilters(['filters']); load('')">重置</el-button></el-form-item>
      <el-form-item label="是否需发票"><el-select v-model="filters.required" @change="selected=[]"><el-option label="全部" value="all" /><el-option label="需" value="yes" /><el-option label="无需" value="no" /><el-option label="待判断" value="unknown" /></el-select></el-form-item>
      <el-form-item><el-button @click="load">查询</el-button><el-button type="primary" :disabled="!canWrite||!selected.length" @click="requestVisible=true">开票需求</el-button></el-form-item>
    </AppForm>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-table :data="visible" row-key="board_id" border max-height="560" @selection-change="selected=$event">
      <el-table-column type="selection" width="45" :selectable="row=>row.invoice_required===true" />
      <el-table-column label="对账单" min-width="320"><template #default="{row}"><details><summary>{{row.statement.statement_number||row.name}} · {{row.statement.client_name}} · {{row.statement.month}}</summary><div class="special-invoice-paper"><CustomerStatementPaper :client-id="row.client_id" :statement="row.statement" /></div></details></template></el-table-column>
      <el-table-column label="是否需发票" width="110"><template #default="{row}">{{row.invoice_required==null?'待判断':row.invoice_required?'需':'无需'}}</template></el-table-column>
      <el-table-column label="对账单金额" min-width="150"><template #default="{row}">{{formatFinanceMoney(row.totals,module,'待补',row.client_id)}}</template></el-table-column>
      <el-table-column label="开票主体" min-width="140"><template #default="{row}">{{invoiceSubjectLabels[row.invoice.subject_key||row.subject_key]||'待选择'}}</template></el-table-column>
      <el-table-column label="发票状态" width="110"><template #default="{row}">{{statusLabels[row.invoice.status||'unissued']}}</template></el-table-column>
      <el-table-column label="操作" width="100" fixed="right"><template #default="{row}"><el-button link type="primary" @click="edit(row)">开具</el-button></template></el-table-column>
    </el-table>
    <BusinessInvoiceRequestDialog v-if="requestVisible&&module!=='translation'" :model-value="true" :module="module" :project-id="selected[0]?.project_id" :statement-refs="selected.map(row=>({board_id:row.board_id,revision:row.revision}))" @update:model-value="requestVisible=$event" @saved="load"/>
    <InvoiceRequestDialog v-if="requestVisible&&module==='translation'" special-settlement :statement-refs="selected.map(row=>({client_id:row.client_id,board_id:row.board_id,revision:row.revision}))" :project-ids="[...new Set(selected.flatMap(row=>row.project_ids))]" @close="requestVisible=false" @sent="requestVisible=false;load()" />
    </template><DraggableFormDialog @closed="editorOnly&&emit('close')" v-model="editVisible" :before-close="closeEdit" class="special-statement-invoice-editor" title="对账单发票" append-to-body width="min(800px, calc(100vw - 32px))" top="5vh">
      <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="对账单发票" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
      <div ref="invoiceBody"><AppForm :model="form" label-position="top"><el-form-item label="对账单"><ReadonlyField :model-value="editing?.statement.statement_number||editing?.name" source="auto" /></el-form-item><el-form-item label="开票主体"><el-select v-model="form.subject_key"><el-option v-for="(label,key) in invoiceSubjectLabels" :key="key" :value="key" :label="label" /></el-select></el-form-item><el-form-item v-if="module!=='translation'" label="是否需发票"><el-select v-model="form.invoice_required" @change="value=>{if(value===false)form.status='unissued'}"><el-option label="待判断" :value="'unknown'"/><el-option label="需" :value="true"/><el-option label="无需" :value="false"/></el-select></el-form-item><el-form-item label="发票状态"><el-select v-model="form.status" :disabled="(module==='translation'?editing?.invoice_required:form.invoice_required)===false"><el-option v-for="(label,key) in statusLabels" :key="key" :value="key" :label="label" /></el-select></el-form-item><el-form-item label="发票及备注"><ScreenshotInput v-model="form.proofs" type="textarea" allow-invoice-files :invoice-order-no="editing?.statement.statement_number||editing?.name" :rows="4" :maxlength="20000" @uploading-change="uploading=$event" /><InvoiceProofDelete v-if="canWrite&&form.proofs" :disabled="saving||uploading" @confirm="deleteProofs"/></el-form-item></AppForm>
      <el-collapse @change="loadOriginal"><el-collapse-item title="原发票（只读）" name="original"><p v-if="originalLoading">正在加载原发票…</p><p v-else-if="!originals.length">没有已登记的原发票。</p><div v-for="(item,index) in originals" :key="index"><strong>{{item.order_no}} · {{item.kind}} · {{statusLabels[item.status]}}</strong><ScreenshotText :text="item.proofs" invoice-drag :invoice-order-no="item.order_no" /></div></el-collapse-item></el-collapse></div>
      <template #footer><el-button @click="closeEdit()">关闭</el-button><el-button type="primary" :disabled="!canWrite" :loading="saving" @click="save">保存发票</el-button></template>
    </DraggableFormDialog>
  </section>
</template>
<script setup>
import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'
const resetRememberedFilters = useFilterSessionReset("components/common/SpecialStatementInvoices.vue")

import {computed,onBeforeUnmount,reactive,ref,watch} from 'vue'
import api from '@/api'
import {ElMessage,ElMessageBox} from 'element-plus'
import {invoiceSubjectLabels,invoicePartiesEvent,connectInvoiceParties,notifyInvoiceParties} from '@/api/invoiceParties'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import AppForm from './AppForm.vue'
import ReadonlyField from './ReadonlyField.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import { onOrderCertificateSaved } from '@/utils/orderCertificateSync'
import { syncStatementCertificates } from '@/utils/statementCertificates'
import CustomerStatementPaper from './CustomerStatementPaper.vue'
import {formatFinanceMoney} from '@/utils/financeAmountDisplay'
import InvoiceRequestDialog from './InvoiceRequestDialog.vue'
import BusinessInvoiceRequestDialog from './BusinessInvoiceRequestDialog.vue'
import ScreenshotText from './ScreenshotText.vue'
import ScreenshotInput from './ScreenshotInput.vue'
import InvoiceProofDelete from './InvoiceProofDelete.vue'
const uploading=ref(false)
async function deleteProofs(){
  const previous=form.proofs
  form.proofs=''
  await save()
  if(editVisible.value)form.proofs=previous
}
const props=defineProps({module:{type:String,default:'translation'},invoiceClientId:String,invoiceClientName:String,initialMonth:String,editorOnly:Boolean,readOnly:Boolean,focusBoardId:String,managerQuery:{type:Object,default:()=>({})}})
const invoiceBody=ref()
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(invoiceBody)
const emit=defineEmits(['close','saved'])
const canWrite=computed(()=>!props.readOnly&&(hasPermission('projects:write')||hasPermission('finance:write')||hasPermission('clients:write'))),filters=reactive({months:props.initialMonth?[props.initialMonth]:[],required:'all'})
useFilterSession("components/common/SpecialStatementInvoices.vue", { filters })

onBeforeUnmount(onOrderCertificateSaved(change => {
  if (props.module !== 'translation') return
  for (const row of items.value) syncStatementCertificates(row.statement, change)
}))
const items=ref([]),selected=ref([]),loading=ref(false),saving=ref(false),error=ref(''),requestVisible=ref(false),editVisible=ref(false),editing=ref(null)
const originals=ref([]),originalLoading=ref(false);let originalLoaded=false
async function loadOriginal(names){if(!names.length||originalLoaded||originalLoading.value)return;originalLoading.value=true;try{const data=await api.get(props.module==='translation'?`/translation-statement-workspaces/${editing.value.client_id}/special-invoice-originals/${editing.value.board_id}`:`/interpretation-customer-finance/statement-workspace/project/${editing.value.project_id}/special-invoice-originals/${editing.value.board_id}` ,{params:{module:props.module}});originals.value=data.items||[];originalLoaded=true}catch(e){error.value=getLocalizedErrorMessage(e,'原发票加载失败')}finally{originalLoading.value=false}}
let editSignature=''
async function confirmClose(){if(saving.value)return false;if(requestVisible.value){try{await ElMessageBox.confirm('开票需求窗口仍在打开，是否离开？','确认离开')}catch{return false}}if(editVisible.value&&JSON.stringify(form)!==editSignature){try{await ElMessageBox.confirm('发票修改尚未保存，是否放弃？','确认离开',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})}catch{return false}}return true}
async function closeEdit(done){if(await confirmClose()){editVisible.value=false;if(typeof done==='function')done()}}
const form=reactive({status:'unissued',proofs:'',subject_key:null}),statusLabels={unissued:'未开票',partial:'部分开票',issued:'已开票'}
const visible=computed(()=>items.value.filter(row=>filters.required==='all'||(row.invoice_required==null?'unknown':row.invoice_required?'yes':'no')===filters.required))

let request,sequence=0
async function load(){request?.abort();const controller=request=new AbortController(),seq=++sequence;loading.value=true;error.value='';try{const data=await api.get(props.module==='translation'?'/translation-statement-workspaces/special-invoice-documents':'/interpretation-customer-finance/statement-workspace/special-invoice-documents',{params:{module:props.module,...props.managerQuery,client_id:props.invoiceClientId||undefined,months:filters.months.length?filters.months:undefined},paramsSerializer:{indexes:null},signal:controller.signal,timeout:60000});if(seq===sequence){items.value=data.items;selected.value=[];if(props.editorOnly&&!editVisible.value){const found=items.value.find(row=>row.board_id===props.focusBoardId);if(found)edit(found);else{ElMessage.warning('对账单已废除或不存在，请刷新需求后核对');emit('close')}}}}catch(e){if(!controller.signal.aborted)error.value=getLocalizedErrorMessage(e,'对账单发票加载失败')}finally{if(seq===sequence)loading.value=false}}
function edit(row){originals.value=[];originalLoaded=false;editing.value=row;Object.assign(form,{status:row.invoice.status||'unissued',proofs:row.invoice.proofs||'',subject_key:row.invoice.subject_key||row.subject_key,invoice_required:row.invoice_required??'unknown'});editSignature=JSON.stringify(form);editVisible.value=true}
async function save(){saving.value=true;try{if(props.module==='translation')await api.put(`/translation-statement-workspaces/${editing.value.client_id}/special-invoice/${editing.value.board_id}`,{revision:editing.value.revision,status:form.status,proofs:form.proofs,subject_key:form.subject_key});else await api.post(`/interpretation-customer-finance/statement-workspace/project/${editing.value.project_id}`,{revision:editing.value.revision,mode:'special',action:'set_special_invoice',board_id:editing.value.board_id,data:{...form,invoice_required:form.invoice_required==='unknown'?null:form.invoice_required}},{params:{module:props.module}});editVisible.value=false;emit('saved');if(!props.editorOnly)await load();notifyInvoiceParties({kind:'special-settlement',clientId:editing.value.client_id})}catch(e){error.value=getLocalizedErrorMessage(e,'发票保存失败')}finally{saving.value=false}}
watch(()=>[props.module,props.invoiceClientId,props.initialMonth,JSON.stringify(props.managerQuery)],()=>{filters.months=props.initialMonth?[props.initialMonth]:[];void load()},{immediate:true})
connectInvoiceParties();window.addEventListener(invoicePartiesEvent,load);window.addEventListener('translation-statements-changed',load)
onBeforeUnmount(()=>{sequence++;request?.abort();window.removeEventListener(invoicePartiesEvent,load);window.removeEventListener('translation-statements-changed',load)})
defineExpose({confirmClose})
</script>
<style scoped>
.special-invoice-paper{max-height:55vh;overflow-y:scroll;overflow-x:auto;overscroll-behavior:contain;scrollbar-gutter:stable;min-width:0}summary{cursor:pointer}section :deep(.el-select){min-width:130px}
:global(.special-statement-invoice-editor){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.special-statement-invoice-editor>.el-dialog__header),:global(.special-statement-invoice-editor>.el-dialog__footer){flex:none}:global(.special-statement-invoice-editor>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}
</style>
