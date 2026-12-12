<template>
 <DraggableFormDialog :model-value="modelValue" class="business-special-settlement-dialog" width="min(1450px,calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close :before-close="beforeClose" @update:model-value="emit('update:modelValue',$event)">
  <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="特殊结算" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template #actions><FinanceManagerFilterButton v-model="appliedQuery" :scope-key="module+'.special'" :before-change="allowLeave" @change="paymentState={dirty:false,busy:false};reloadKey++"/><FinanceWindowManagers hide-owner :rows="managerRows.length?managerRows:projects"/></template></DialogFieldSearchHeader></template>
  <div ref="body">
    <div class="special-heading"><strong>特殊结算管理</strong><el-button class="special-invoice-button" @click="openClientInvoice()">发票</el-button><el-dropdown trigger="click" @command="reload"><el-button>更多操作 ▾</el-button><template #dropdown><el-dropdown-menu><el-dropdown-item command="history">刷新特殊结算记录</el-dropdown-item><el-dropdown-item command="clients">刷新客户</el-dropdown-item><el-dropdown-item command="reload">重新加载</el-dropdown-item></el-dropdown-menu></template></el-dropdown></div>
    <StatementDetail v-if="projectId" ref="statementDetail" :key="reloadKey" :model-value="true" embedded :module="module" :project-id="projectId" :projects="projects" :query="appliedQuery" initial-mode="special" :initial-months="resolvedMonths" :focus-board-id="focusBoardId" @loaded="loadedClientId=$event.client_id" @saved="emit('saved')" @payment-state="paymentState=$event"/>
    <BusinessStatementWorkspace @manager-rows="managerRows=$event" @invoice="openClientInvoice" v-else :key="reloadKey" embedded :model-value="true" :module="module" :query="appliedQuery" initial-mode="special" @saved="emit('saved')" @payment-state="paymentState=$event"/>
  </div>
  <template #footer><el-button @click="close">关闭</el-button></template>
 </DraggableFormDialog>
 <FinanceInvoiceWorkspace v-if="invoiceVisible" ref="invoiceWorkspace" v-model="invoiceVisible" :module="module" :query="appliedQuery" initial-settlement-scope="special" @saved="emit('saved')"/>
 <DraggableFormDialog v-model="managerPickerVisible" title="客户经理筛选" width="min(560px,calc(100vw - 32px))" append-to-body>
  <el-radio-group v-model="managerDraftScope" class="manager-choices"><el-radio value="self">本人（{{selfName}}）</el-radio><el-radio value="all">不指定人（全部订单）</el-radio><el-radio value="name">指定客户经理</el-radio></el-radio-group>
  <CustomerDepartmentManagerSelect v-if="managerDraftScope==='name'" :scope-key="module+'.special'" v-model="managerDraftIds" @options="people=$event"/>
  <template #footer><el-button @click="cancelManagerPicker">取消</el-button><el-button type="primary" @click="applyManager">确定</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import FinanceWindowManagers from './FinanceWindowManagers.vue'
import FinanceManagerFilterButton from './FinanceManagerFilterButton.vue'

import {computed,defineAsyncComponent,ref,watch} from 'vue'
import {ElMessageBox} from 'element-plus'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import CustomerDepartmentManagerSelect from './CustomerDepartmentManagerSelect.vue'
const FinanceInvoiceWorkspace=defineAsyncComponent(()=>import('./FinanceInvoiceWorkspace.vue'))
import {useManagerFilterDraft} from '@/composables/useManagerFilterDraft'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
const StatementDetail=defineAsyncComponent(()=>import('./InterpretationStatementDialog.vue'))
const BusinessStatementWorkspace=defineAsyncComponent(()=>import('./BusinessStatementWorkspace.vue'))
const props=defineProps({modelValue:Boolean,module:{type:String,default:'interpretation'},projectId:String,projects:{type:Array,default:()=>[]},query:{type:Object,default:()=>({})},initialMonths:{type:Array,default:()=>[]},focusBoardId:String})
const managerRows=ref([])
const emit=defineEmits(['update:modelValue','saved'])
const invoiceVisible=ref(false)
watch(()=>props.modelValue,visible=>{if(!visible)invoiceVisible.value=false})
async function openClientInvoice(){if(!await allowLeave())return;invoiceVisible.value=true}
const body=ref(),reloadKey=ref(0),invoiceWorkspace=ref(),statementDetail=ref(),loadedClientId=ref(''),paymentState=ref({dirty:false,busy:false}),override=ref(null),people=ref([])
const selfName=localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前用户'
const resolvedMonths=computed(()=>props.initialMonths.length?props.initialMonths:[props.projects.find(row=>String(row.id)===String(props.projectId))?.billing_month||props.query.month].filter(Boolean))
const clientId=computed(()=>loadedClientId.value||props.projects.find(row=>row.id===props.projectId)?.client_id)
const appliedQuery=computed({get:()=>override.value||props.query,set:value=>override.value={...props.query,...value}})
const managerLabel=computed(()=>appliedQuery.value.only_mine?`本人（${selfName}）`:appliedQuery.value.manager_ids?.length?`指定（${appliedQuery.value.manager_ids.length}人）：${appliedQuery.value.manager_ids.map(id=>people.value.find(item=>item.id===id)?.name||'已选人员').join('、')}`:appliedQuery.value.client_manager||'不指定人（全部订单）')
const {managerPickerVisible,managerDraftScope,managerDraftIds,cancelManagerPicker,getManagerSelection}=useManagerFilterDraft(()=>appliedQuery.value)
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
async function allowLeave(){if(statementDetail.value?.confirmClose){if(!await statementDetail.value.confirmClose())return false}else{if(paymentState.value.busy)return false;if(paymentState.value.dirty){try{await ElMessageBox.confirm('特殊结算有修改尚未保存，是否放弃修改？','确认离开',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})}catch{return false}}}return await invoiceWorkspace.value?.confirmClose?.()??true}
async function close(){if(await allowLeave())emit('update:modelValue',false)}
async function beforeClose(done){if(await allowLeave())done()}
async function reload(){if(await allowLeave()){paymentState.value={dirty:false,busy:false};reloadKey.value++}}
async function applyManager(){if(!await allowLeave())return;const {scope,ids}=getManagerSelection();override.value={...props.query,only_mine:scope==='self',manager_ids:scope==='name'?ids:undefined,client_manager:undefined};cancelManagerPicker();paymentState.value={dirty:false,busy:false};reloadKey.value++}
</script>
<style scoped>.special-invoice-button{margin-left:auto;margin-right:12px}.special-heading{display:flex;align-items:center;justify-content:space-between;margin:12px 0}.manager-choices{display:flex;flex-direction:column;align-items:flex-start;margin-bottom:16px}:global(.business-special-settlement-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.business-special-settlement-dialog>.el-dialog__header),:global(.business-special-settlement-dialog>.el-dialog__footer){flex:none}:global(.business-special-settlement-dialog>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}</style>
