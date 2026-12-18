<template>
  <section class="consultation-translation-orders" data-dialog-field-search-label="笔译临时订单、原文路径、项目名称、工作量、报价">
    <el-alert v-if="modelValue?.conversion" type="success" :closable="false" :title="`已转到笔译 ${modelValue.conversion.order_no}，以下保留原临时订单及编号`" />
    <el-form-item label="临时订单号"><ReadonlyField :model-value="form.orderNo" source="auto" /></el-form-item>
    <el-tabs v-model="form.mode" class="temporary-order-mode-tabs" :before-leave="allowModeChange">
      <el-tab-pane label="新增（临时）母订单" name="single" />
      <el-tab-pane label="新增（临时）母子订单" name="folder" />
    </el-tabs>
    <FolderExtractionOptions v-model="form.fileExtractionMode" v-model:count-options="fileCountOptions" :single="form.mode==='single'" :disabled="converted" />
    <div v-if="form.mode==='folder'" class="folder-intro"><CollapsibleHint title="临时母子订单填写提示"><span>先选择 A 完整提取或 B 提取份数和页数，再读取根路径；保存咨询时登记临时订单，确认建项后转为正式笔译订单。</span></CollapsibleHint><el-button :disabled="converted" @click="folderVisible=true">读取路径</el-button></div>
    <DraftFolderRecount v-if="form.mode==='folder' && form.pendingFolderImport && form.extracted && !converted"
      :form="form" :options="fileCountOptions" @updated="persist" />
    <el-row :gutter="16">
      <el-col :xs="24" :md="12">
        <el-form-item label="原文路径">
          <el-input v-model="form.originalStoragePath" :disabled="converted" clearable placeholder="单文件可留空；文件夹建项前需读取路径并提取至少两个文件名" @change="value => form.sourceFileName && remindSourceRecount(value)" />
          <SingleSourceExtraction v-if="form.mode==='single'" :path="form.originalStoragePath"
            :extraction-mode="form.fileExtractionMode" :count-options="fileCountOptions" :company-counts="form.wordCountMatrix?.company"
            folder-tab="新增（临时）母子订单" :disabled="converted" :can-apply-counts="()=>true"
            @file-name="applySingleName" @counts="applySingleCounts" />
        </el-form-item>
      </el-col>
      <el-col :xs="24" :md="12"><el-form-item label="项目名称（文件名）"><ReadonlyField v-if="form.mode==='folder'||converted" :model-value="form.sourceFileName" source="auto" placeholder="读取路径后自动填写" /><el-input v-else v-model="form.sourceFileName" maxlength="255" clearable placeholder="可手工填写项目名称，或提取后再修改" /></el-form-item></el-col>
    </el-row>
    <el-form-item label="项目工作量统计"><span>{{formatWordCountMatrix(form.wordCountMatrix)}}</span><WordCountMatrixPopover ref="matrixRef" :pending-draft="pendingMatrix" @update:pending-draft="value=>emit('update:pendingMatrix',value)" v-if="form.mode==='single'&&!converted" v-model="form.wordCountMatrix" v-model:source-path="form.originalStoragePath" can-sync-source-path local title="临时订单工作量统计"><template #reference><el-button link type="primary">展开工作量统计</el-button></template></WordCountMatrixPopover><el-button v-if="children.length&&!converted" link type="primary" @click="managerVisible=true">编辑临时子订单及工作量</el-button></el-form-item>
    <el-table :data="previewRows" row-key="id" border size="small" max-height="320">
      <el-table-column prop="subOrderNo" label="临时订单号" min-width="230" />
      <el-table-column prop="subProjectName" label="文件/文件夹名称" min-width="230" show-overflow-tooltip />
      <el-table-column prop="languagePair" label="翻译方向" min-width="200" />
      <el-table-column label="工作量统计" min-width="220"><template #default="{row}"><el-button v-if="!converted && !row.isRoot" link type="primary" class="temporary-order-count-entry" :aria-label="`登记 ${row.subOrderNo} 工作量`" @click="openOrderCounts(row)">{{formatWordCountMatrix(row.wordCountMatrix)}} · 登记</el-button><span v-else>{{formatWordCountMatrix(row.wordCountMatrix)}}</span></template></el-table-column>
    </el-table>
    <el-descriptions v-if="converted" :column="1" border size="small"><el-descriptions-item v-for="item in modelValue.conversion.orders" :key="item.temporary_order_no" :label="item.temporary_order_no">{{item.order_no}} · {{item.project_name}}</el-descriptions-item></el-descriptions>
    <el-row :gutter="16">
      <el-col :xs="24" :md="12"><el-form-item label="客户类型"><el-select v-model="form.customerType" :disabled="converted" clearable @change="applyDefaults"><el-option v-for="type in CUSTOMER_TYPES" :key="type" :label="type" :value="type" /></el-select></el-form-item></el-col>
      <el-col :xs="24" :md="12"><el-form-item label="是否需对账单"><el-radio-group v-model="form.statementRequired" :disabled="converted" @change="form.statementExplicit=true"><el-radio :value="true">需要</el-radio><el-radio :value="false">不需要</el-radio></el-radio-group></el-form-item></el-col>
    </el-row>
    <el-form-item label="项目报价"><el-button :disabled="converted&&!form.quotationDraft" @click="quotationVisible=true">{{converted?'查看报价明细、合计及备注':form.quotationDraft?'编辑报价明细、合计及备注':'填写报价明细、合计及备注'}}</el-button><span v-if="form.quotationDraft">已登记 {{form.quotationDraft.items.length}} 条明细</span></el-form-item>
    <el-form-item label="补充说明"><el-input v-model="form.remarks" :disabled="converted" type="textarea" :rows="3" placeholder="随临时订单保存，确认建项后带入项目及邮件/会话" /></el-form-item>
    <SubOrderBatchCreateDialog v-model="folderVisible" v-model:extraction-mode="form.fileExtractionMode" v-model:count-options="fileCountOptions" :project="form" initial-mode="unc" folder-only :inspect-tree="inspectTree" @created="applyFolder" />
    <PendingSubOrderManager v-model="managerVisible" :form="form" :initial-order-id="selectedOrderId" :require-statistics="false" @confirmed="persist" />
    <CustomerQuotationDialog v-model="quotationVisible" :draft="form.quotationDraft" :draft-project="form" defer-save :read-only="converted" write-permission="consultations:write" @update:draft="value=>form.quotationDraft=value" />
  </section>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
import {computed,reactive,ref,watch} from 'vue'
import {ElMessageBox} from 'element-plus'
import api from '@/api'
import {draftToForm,formToDraft,mapDraftKeys,translationDraftSignature,syncTranslationDraftForm} from '@/utils/consultationTranslationDraft'
import {aggregatePendingStatistics,pendingChildRows,rollUpPendingRows} from '@/utils/translationChildSubmission'
import {formatWordCountMatrix,normalizeWordCountMatrix} from '@/utils/wordCountMatrix'
import {CUSTOMER_TYPES} from '@/utils/customerTypes'
import {getStatementPreference} from '@/api/customerStatements'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import WordCountMatrixPopover from '@/components/common/WordCountMatrixPopover.vue'
import { remindSourceRecount } from '@/utils/sourcePathReminder'
import DraftFolderRecount from '@/views/project/translation/components/DraftFolderRecount.vue'
import SingleSourceExtraction from '@/views/project/translation/components/SingleSourceExtraction.vue'
import SubOrderBatchCreateDialog from '@/views/project/translation/components/SubOrderBatchCreateDialog.vue'
import FolderExtractionOptions from '@/views/project/translation/components/FolderExtractionOptions.vue'
import PendingSubOrderManager from '@/views/project/translation/components/PendingSubOrderManager.vue'
import CustomerQuotationDialog from '@/components/common/CustomerQuotationDialog.vue'
const props=defineProps({modelValue:Object,matrix:Object,pendingMatrix:{type:Object,default:null},consultationCode:String,languagePair:String,serviceContent:String,deadline:String,professional:String,special:String,clientName:String,clientId:String,subClientId:String,customerType:String})
const emit=defineEmits(['update:modelValue','update:matrix','update:projectName','update:pendingMatrix'])
const matrixRef=ref(null)
const fileCountOptions = ref({})
watch(() => props.consultationCode, () => { fileCountOptions.value = {} })
const selectedOrderId=ref('')
function openOrderCounts(row){selectedOrderId.value=row.id;managerVisible.value=true}
const form=reactive(draftToForm()),folderVisible=ref(false),managerVisible=ref(false),quotationVisible=ref(false)
const converted=computed(()=>!!form.conversion)
const children=computed(()=>{
 const rows=pendingChildRows(form)
 rollUpPendingRows(rows)
 return rows
})
const previewRows=computed(()=>[
 {id:'root',subOrderNo:form.orderNo,subProjectName:form.sourceFileName||'待填写项目名称',languagePair:form.languagePair||'-',wordCountMatrix:form.wordCountMatrix,isRoot:true},
 ...children.value,
])
let applying=false,defaultsSequence=0
watch(()=>[props.modelValue,props.matrix,props.consultationCode,props.languagePair,props.serviceContent,props.deadline,props.professional,props.special,props.clientName],()=>{
 applying=true
 syncTranslationDraftForm(form,draftToForm(props.modelValue,{code:props.consultationCode,matrix:props.matrix,languagePair:props.languagePair,serviceContent:props.serviceContent,deadline:props.deadline,professional:props.professional,special:props.special,clientName:props.clientName}))
 applying=false
},{deep:true,immediate:true,flush:'pre'})
function persist(){
 if(applying||converted.value)return
 const draft=formToDraft(form)
 const matrix=normalizeWordCountMatrix(form.wordCountMatrix),name=form.sourceFileName
 if(translationDraftSignature(draft)!==translationDraftSignature(props.modelValue))emit('update:modelValue',draft)
 if(translationDraftSignature(matrix)!==translationDraftSignature(normalizeWordCountMatrix(props.matrix)))emit('update:matrix',matrix)
 emit('update:projectName',name||'')
}
watch(form,persist,{deep:true,flush:'post'})
watch(()=>form.originalStoragePath,(value,previous)=>{if(!applying&&previous!==undefined&&value!==previous)form.extracted=false},{flush:'sync'})
async function allowModeChange(){if(converted.value)return false;if(!form.sourceFileName&&!form.pendingFolderImport)return true;try{await ElMessageBox.confirm('切换登记方式将清空本次已提取的文件层级和统计，其他咨询资料保留。是否继续？','切换临时订单登记方式',{type:'warning'});emit('update:pendingMatrix',null);form.pendingFolderImport=null;form.pendingSubOrderDetails={};form.sourceFileName='';form.extracted=false;form.wordCountMatrix=normalizeWordCountMatrix({});return true}catch{return false}}
function applySingleName(name) {
  form.sourceFileName = name
  form.extracted = true
  persist()
}
function applySingleCounts(values) {
  emit('update:pendingMatrix', null)
  const matrix = normalizeWordCountMatrix(form.wordCountMatrix)
  Object.assign(matrix.company, values)
  form.wordCountMatrix = matrix
  persist()
}
function applyFolder(result){
 if(!result.draftFolderImport)return
 emit('update:pendingMatrix',null)
 applying=true
 const plan=result.draftFolderImport
 Object.assign(form,{pendingFolderImport:plan,originalStoragePath:plan.rootPath,sourceFileName:plan.entries.find(row=>!row.relativePath.replaceAll('\\','/').includes('/'))?.relativePath||'',pendingSubOrderDetails:result.draftFolderDetails||{},extracted:true})
 form.wordCountMatrix=aggregatePendingStatistics(pendingChildRows(form));applying=false;persist()
}
const inspectTree=(path,config)=>api.get('/consultations/translation-folder/tree',{...config,params:{storage_path:path}}).then(value=>mapDraftKeys(value,true))
async function applyDefaults(){
 if(form.statementExplicit||converted.value)return
 const sequence=++defaultsSequence;const client=props.clientId
 let required=form.customerType!=='个人客户'
 if(client)try{const data=await getStatementPreference(client);if(sequence!==defaultsSequence||client!==props.clientId||form.statementExplicit)return;if(data.statement_default!=='unknown')required=data.statement_default==='required'}catch{}
 form.statementRequired=required
}
watch(()=>[props.clientId,props.subClientId,props.customerType],(value,previous=[])=>{if(converted.value)return;const changed=previous.length&&(value[0]!==previous[0]||value[1]!==previous[1]);if(changed)form.customerType=props.customerType||null;else if(!form.customerType&&props.customerType)form.customerType=props.customerType;void applyDefaults()},{immediate:true})
defineExpose({prepareSubmit(){const ready=matrixRef.value?.prepareSubmit?.()!==false;if(ready)persist();return ready}})
</script>
<style scoped>
.temporary-order-mode-tabs :deep(.el-tabs__item) {
  height: auto;
  min-height: 40px;
  padding: 10px 16px !important;
  margin-right: 8px;
  border-radius: 6px 6px 0 0;
  line-height: 1.5;
  white-space: normal;
  transition: background-color 0.15s, color 0.15s;
}
.temporary-order-mode-tabs :deep(.el-tabs__item.is-active) {
  background-color: var(--el-color-primary);
  color: var(--el-color-white, #fff);
}
.temporary-order-mode-tabs :deep(.el-tabs__active-bar) { display: none; }
.consultation-translation-orders{width:100%;min-width:0}.folder-intro{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:16px}.consultation-translation-orders .el-select{width:100%}.consultation-translation-orders .el-table{margin-bottom:16px}.consultation-translation-orders .el-alert{margin-bottom:12px}
</style>
