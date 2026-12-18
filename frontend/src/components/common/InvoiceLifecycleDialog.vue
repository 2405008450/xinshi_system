<template>
 <DraggableFormDialog model-value append-to-body width="min(1000px,calc(100vw - 32px))" top="5vh" class="invoice-lifecycle-dialog" :title="'发票流程 · '+(row.label||'')" @update:model-value="emit('close')">
  <p>{{invoiceStatusLabel(invoice.invoice_status)}} · 客户：{{row.customerName}}</p>
  <FinancePageSplitHint :row="row" />
  <el-tabs v-model="tab"><el-tab-pane label="流程与开票记录" name="events"/><el-tab-pane label="发票存储框" name="files"/></el-tabs>
  <div v-if="tab==='events'"><p>开票需求记录（{{events.filter(event=>event.kind==='issue_requested').length}}次）</p>
   <el-timeline>
    <el-timeline-item v-for="event in events" :key="event.id" :timestamp="formatBusinessDateTime(event.at||event.created_at)">
      <strong>{{eventLabel(event.kind)}}{{event.status?' · '+invoiceStatusLabel(event.status):''}}</strong>
      <span v-if="event.cycle"> · 第{{event.cycle}}轮</span> · {{event.name||event.sender||'未记录'}}
      <p v-if="event.request_number||event.adjustment_number">{{[event.request_number,event.adjustment_number].filter(Boolean).join(' · ')}}</p>
      <el-button v-if="event.request_id" link @click="openRequest(event)">查看需求与回执</el-button>
      <ScreenshotText v-if="event.proofs" :text="event.proofs"/>
    </el-timeline-item>
   </el-timeline>
   <el-empty v-if="!events.length" description="暂无流程记录"/>
  </div>
  <section v-for="cycle in cycles" v-else :key="cycle.number" class="invoice-cycle">
   <h4>第{{cycle.number}}轮发票 · {{invoiceStatusLabel(cycle.invoice_status)}}</h4><p>开票需求编号：{{cycle.request_number||'历史需求未编号'}}</p><p>开票人：{{cycle.issued_by?.name||'未记录'}} · {{formatBusinessDateTime(cycle.issued_at)}}</p>
   <p v-if="cycle.deleted_by&&!cycleFiles(cycle)">
    已删除 · {{cycle.deleted_by.name}} · {{formatBusinessDateTime(cycle.deleted_by.at)}}
    <el-button link @click="tab='events'">查看删除记录</el-button>
   </p>
   <template v-else>
    <ReadonlyField :model-value="cycleFiles(cycle)||'尚未上传发票'" source="auto" type="textarea"/>
    <ScreenshotText :text="cycleFiles(cycle)"/>
    <InvoiceProofDelete v-if="canWrite&&cycleFiles(cycle)" :cycle="cycle.number" :multi="!!cycle.multi_request_id"
      :disabled="deleteDisabled||deleting" @confirm="removeCycle(cycle)"/>
   </template>
   <template v-if="cycle.adjustment"><p>{{cycle.adjustment==='void'?'作废':'红冲'}}需求：{{cycle.adjustment_number}} · {{cycle.adjustment_by?.name}} · {{formatBusinessDateTime(cycle.adjustment_by?.at)}}</p></template>
  </section>
  <template #footer><el-button @click="emit('close')">关闭</el-button><el-button @click="tab='files'">查看发票存储框</el-button><el-button @click="emit('open-invoice')">打开发票</el-button></template>
 </DraggableFormDialog>
 <InvoiceAdjustmentDialog v-if="adjustmentId" :request-id="adjustmentId" @close="adjustmentId=''" @saved="emit('saved')"/>
 <InvoiceRequestDialog v-if="issueId&&issueModule==='translation'" :request-id="issueId" @close="issueId=''"/>
 <BusinessInvoiceRequestDialog v-if="issueId&&issueModule!=='translation'" model-value :module="issueModule" :request-id="issueId" @update:model-value="issueId=''" @saved="emit('saved')"/>
</template>
<script setup>
import FinancePageSplitHint from './FinancePageSplitHint.vue'
import InvoiceProofDelete from './InvoiceProofDelete.vue'
import { hasPermission } from '@/utils/permission'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { ElMessage } from 'element-plus'
import api from '@/api'
import {computed,defineAsyncComponent,ref} from 'vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import ReadonlyField from './ReadonlyField.vue'
import ScreenshotText from './ScreenshotText.vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {invoiceStatusLabel} from '@/utils/documentRequirements'
const InvoiceAdjustmentDialog=defineAsyncComponent(()=>import('./InvoiceAdjustmentDialog.vue')),InvoiceRequestDialog=defineAsyncComponent(()=>import('./InvoiceRequestDialog.vue')),BusinessInvoiceRequestDialog=defineAsyncComponent(()=>import('./BusinessInvoiceRequestDialog.vue'))
const props=defineProps({row:{type:Object,required:true},module:String,deleteDisabled:Boolean}),emit=defineEmits(['close','open-invoice','saved','deleted'])
const canWrite=hasPermission('finance:write')||hasPermission('projects:write')
const deleting=ref(false)
async function removeCycle(cycle){
  if(props.deleteDisabled||deleting.value||!canWrite)return
  const {unit,customerId}=props.row
  deleting.value=true
  try{
    await api.post(`/invoice-parties/settlement-units/${props.module}/${customerId}/delete-proofs`,{
      unit_id:unit.id,version:unit.invoice_version,cycle:cycle.number
    },{timeout:60000})
    tab.value='events'
    emit('deleted')
    ElMessage.success('发票存储框已删除，原内容保留在流程记录中')
  }catch(error){ElMessage.error(getLocalizedErrorMessage(error,'删除发票存储框失败'))}
  finally{deleting.value=false}
}
const tab=ref('events'),adjustmentId=ref(''),issueId=ref('')
const issueModule=ref('')
const invoice=computed(()=>props.row.unit.unit_invoice||{}),cycles=computed(()=>invoice.value.cycles?.length?invoice.value.cycles:[{number:1,invoice_status:invoice.value.invoice_status,proofs:invoice.value.proofs,request_number:invoice.value.request_number}])
const events=computed(()=>{const result=[...(invoice.value.events||[])];for(const record of props.row.unit.invoice_request_records||[])if(!result.some(event=>event.request_id===record.id))result.push({...record,kind:'issue_requested',request_id:record.id});return result.sort((a,b)=>String(b.at||b.created_at).localeCompare(String(a.at||a.created_at)))})
const eventLabel=kind=>({invoice_proofs_deleted:'删除发票存储框',invoice_attachments_deleted:'移除发票附件（修改前）',issue_requested:'发送开票需求',invoice_uploaded:'开票人上传／变更发票文件',invoice_notes_updated:'更新发票备注',invoice_issued:'调整开票状态',void_requested:'发送作废需求',red_requested:'发送红冲需求',adjustment_received:'开票人确认收到需求',invoice_voided:'发票已作废',invoice_red_credited:'已上传红冲发票并完成红冲'})[kind]||kind
const cycleFiles=cycle=>[cycle.proofs,cycle.red_proofs].filter(Boolean).join('\n')
function openRequest(event){
  if(event.kind!=='issue_requested'){adjustmentId.value=event.request_id;return}
  const record=props.row.unit.invoice_request_records?.find(item=>item.id===event.request_id)
  issueModule.value=event.module||record?.module||props.module
  issueId.value=event.request_id
}
</script>
<style>.invoice-lifecycle-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.invoice-lifecycle-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.invoice-lifecycle-dialog>.el-dialog__header,.invoice-lifecycle-dialog>.el-dialog__footer{flex:none}.invoice-cycle{border:1px solid var(--el-border-color-light);border-radius:8px;padding:14px;margin:14px 0}</style>
