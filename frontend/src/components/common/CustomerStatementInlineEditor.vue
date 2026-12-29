<template>
  <DraggableFormDialog :model-value="modelValue" class="statement-inline-editor" data-auto-draft="off" width="min(1600px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close :close-on-click-modal="false" :before-close="beforeClose" @update:model-value="emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="`${canWrite?'对账单放大编辑':'对账单放大查看'} · ${board?.name||''}`" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
    <div v-if="draft" ref="body">
      <CollapsibleHint><p class="inline-help">客户编号：{{draft.statement.client_code||'—'}}（仅系统可见）</p></CollapsibleHint>
      <p v-if="canWrite" class="inline-help">点击单元格修改。调整{{['annotation','recruitment','development'].includes(board?.statement.module)?'需求日期':board?.statement.module==='interpretation'?'订单日期':'来稿日期'}}时必须填写事由，事由显示在对账单及导出文件中。订单号不可修改；单内调整只影响本份对账单，保存时记录修改前后内容。</p>
      <p v-if="canWrite&&board?.statement.edit_rows" class="inline-help">当前显示可编辑的计费明细。保存后可在对账单预览中核对折扣和整单合计。整单合计已包含调价差额。</p>
      <p v-if="!canWrite" class="inline-help">当前未获该账单所涉及客户的内容修改授权，仅可查看。项目调配、合并与分拆请返回账单管理操作。</p>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <AppForm ref="nameForm" :model="draft" label-position="top"><el-form-item label="对账单名称" prop="name" :rules="[{required:true,whitespace:true,message:'请填写对账单名称',trigger:'blur'}]"><el-input v-model="draft.name" :disabled="!canWrite||saving" maxlength="100" /></el-form-item></AppForm>
      <label v-if="canWrite && materialsEditable && draft.statement.private_settings_available !== false" class="inline-stamp">更换印章<input type="file" accept="image/png,image/jpeg,image/webp" :disabled="saving" @change="selectStamp" /></label>
      <AppForm ref="dateForm" :model="draft.statement"><fieldset :disabled="saving||!canWrite" class="inline-paper-fields"><CustomerStatementPaper :client-id="clientId" :statement="draft.statement" :editable="canWrite" :materials-editable="materialsEditable" :can-choose-payment-account="canWrite&&!saving" @collection-account="(choice,option)=>{draft.statement.collection_account_choice=choice;draft.statement.personal_collection_account={kind:'pending',name:option.name}}" @open-order="emit('open-order',$event)" /></fieldset></AppForm>
      <CollapsibleHint><p class="inline-help">数量或单价与“小计”均可单独编辑，小计不会自动覆盖。改动后请核对合计。右上角的账单月份仅修改显示文案；跨月调整请返回对账单管理进行调配。</p></CollapsibleHint>
    </div>
    <template #footer><span class="inline-dirty">{{dirty?'有未保存修改':'当前无未保存修改'}}</span><el-button :disabled="saving" @click="close">关闭</el-button><el-button v-if="canWrite" type="primary" :loading="saving" :disabled="!dirty" @click="save">保存修改并记录…</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,ref,watch,onBeforeUnmount} from 'vue'
import { onOrderCertificateSaved } from '@/utils/orderCertificateSync'
import { syncStatementCertificates } from '@/utils/statementCertificates'
import {ElMessage,ElMessageBox} from 'element-plus'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import AppForm from './AppForm.vue'
import CustomerStatementPaper from './CustomerStatementPaper.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
const props=defineProps({clientId:String,modelValue:Boolean,board:Object,canWrite:Boolean,saving:Boolean,error:String,materialsEditable:{type:Boolean,default:true}})
const emit=defineEmits(['update:modelValue','save','open-order','state-change'])
const body=ref(),nameForm=ref(),dateForm=ref(),draft=ref(null)
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
let baseline=null,signature=''
onBeforeUnmount(onOrderCertificateSaved(change => {
  if (!props.modelValue || !baseline?.statement?.student_statement || baseline.status === 'void') return
  syncStatementCertificates(baseline.statement, change)
  signature = JSON.stringify(baseline)
  syncStatementCertificates(draft.value.statement, change)
}))
const dirty=computed(()=>draft.value&&JSON.stringify(draft.value)!==signature)
watch(dirty,value=>emit('state-change',{dirty:!!value,busy:props.saving}))
defineExpose({confirmClose:canClose})
watch(()=>props.modelValue,visible=>{
  if(!visible)return
  draft.value=JSON.parse(JSON.stringify(props.board))
  if(props.canWrite){
    const statement=draft.value.statement
    // 展示用的原价和调整明细不直接写回，编辑从单据的实际收费行展开。
    statement.rows=(statement.edit_rows||statement.rows).flatMap(row=>row.direction_members||[row])
    delete statement.edit_rows
  }
  for(const row of draft.value.statement.rows){row._original_received_date=row.received_date||'';row._original_received_date_reason=row.received_date_reason||''}
  baseline=JSON.parse(JSON.stringify(draft.value))
  signature=JSON.stringify(draft.value)
  clearFieldSearch()
},{immediate:true})
async function canClose(){if(props.saving)return false;if(!dirty.value)return true;try{await ElMessageBox.confirm('对账单有未保存修改，确定放弃？','关闭放大编辑',{type:'warning',confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}}
async function close(){if(await canClose())emit('update:modelValue',false)}
async function beforeClose(done){if(await canClose())done()}
const rowKeys=['received_date','received_date_reason','project_name','language_pair','quantity','workload_unit','basis','unit_price','unit_size','unit_label','currency','subtotal','remarks','billing_month']
const text=value=>String(value??'')
async function save(){
  if(!await nameForm.value?.validate().catch(()=>false))return
  if(!await dateForm.value?.validate().catch(()=>false))return
  const current=draft.value.statement,old=baseline.statement,fields={}
  if(draft.value.name!==baseline.name)fields.name=draft.value.name.trim()
  for(const key of ['company','title','client_name','client_code','stamp_image','tax_included','issue_date','collection_account_choice'])if(current[key]!==old[key])fields[key]=current[key]
  if(current.month!==old.month)fields.billing_label=current.month
  for(const key of ['bank_name','account_name','account_number'])if(current.settings[key]!==old.settings[key])fields[key]=current.settings[key]
  const original=new Map(old.rows.map(row=>[row._row_id,row]))
  const rows=current.rows.filter(row=>!row.price_summary).map(row=>({row_id:row._row_id,fields:Object.fromEntries(rowKeys.filter(key=>text(row[key])!==text(original.get(row._row_id)?.[key])).map(key=>[key,row[key]]))})).filter(row=>Object.keys(row.fields).length)
  if(!Object.keys(fields).length&&!rows.length)return ElMessage.info('没有需要保存的修改')
  emit('save',{board_id:draft.value.id,fields,rows})
}
async function selectStamp(event){const file=event.target.files?.[0];if(!file)return;if(file.size>2000000||!['image/png','image/jpeg','image/webp'].includes(file.type))return ElMessage.warning('请选择2MB以内的PNG、JPG或WebP');draft.value.statement.stamp_image=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(file)});event.target.value=''}
</script>
<style scoped>.inline-help{font-size:12px;color:var(--el-text-color-secondary);line-height:1.7}.inline-paper-fields{padding:0;margin:12px 0;border:0;min-width:100%;overflow:auto}.inline-paper-fields :deep(.statement-paper){min-width:1380px}.inline-paper-fields :deep(.statement-table th:first-child),.inline-paper-fields :deep(.statement-table td:first-child){min-width:125px;white-space:nowrap}.inline-paper-fields :deep(.statement-table th:nth-child(4)){min-width:160px}.inline-paper-fields :deep(.statement-table th:last-child){min-width:160px}.inline-dirty{font-size:12px;color:var(--el-text-color-secondary);margin-right:auto}.inline-stamp{display:inline-flex;align-items:center;gap:12px;font-size:13px}:global(.statement-inline-editor){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.statement-inline-editor>.el-dialog__header),:global(.statement-inline-editor>.el-dialog__footer){flex:none}:global(.statement-inline-editor>.el-dialog__body){flex:1;min-height:0;overflow:auto}:global(.statement-inline-editor>.el-dialog__footer){display:flex;align-items:center;border-top:1px solid var(--el-border-color);background:#f8fafc}</style>
