<template>
 <FinanceManagerControl><el-button :title="label" @click="open">客户经理：{{label}}</el-button></FinanceManagerControl>
 <FinanceCustomerExclusion :model-value="query.excluded_customers" :before-change="beforeChange" @change="exclude"/>
 <DraggableFormDialog v-model="managerPickerVisible" title="客户经理筛选" append-to-body class="finance-manager-filter-dialog" width="min(560px, calc(100vw - 32px))" top="10vh" :close-on-click-modal="false" @closed="resetManagerDraft">
  <el-radio-group v-model="managerDraftScope" data-auto-draft="off" class="manager-choices"><el-radio value="self">本人（{{selfName}}）</el-radio><el-radio value="all">不指定人（全部订单）</el-radio><el-radio value="name">指定客户经理</el-radio></el-radio-group>
  <FinanceManagerBasisSelect v-model="managerDraftBasis"/>
  <CustomerDepartmentManagerSelect v-if="managerDraftScope==='name'" v-model="managerDraftIds" :scope-key="scopeKey" data-auto-draft="off" @options="cacheNames"/>
  <template #footer><el-button @click="cancelManagerPicker">取消</el-button><el-button type="primary" :disabled="!managerDraftValid" @click="apply">确定</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import FinanceCustomerExclusion from '@/components/common/FinanceCustomerExclusion.vue'

import {computed,ref} from 'vue'
import FinanceManagerControl from './FinanceManagerControl.vue'
import FinanceManagerBasisSelect from './FinanceManagerBasisSelect.vue'
import {financeManagerBasisLabel} from '@/utils/financeManagerSelection'
import DraggableFormDialog from './DraggableFormDialog.vue'
import CustomerDepartmentManagerSelect from './CustomerDepartmentManagerSelect.vue'
import {useManagerFilterDraft} from '@/composables/useManagerFilterDraft'
const query=defineModel({type:Object,required:true})
const props=defineProps({scopeKey:{type:String,required:true},beforeChange:Function})
const emit=defineEmits(['change'])
const selfName=localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前用户',names=ref({})
const { managerDraftBasis, managerDraftValid, managerPickerVisible,managerDraftScope,managerDraftIds,resetManagerDraft,cancelManagerPicker,getManagerSelection}=useManagerFilterDraft(()=>query.value)
const baseLabel=computed(()=>query.value.only_mine?`本人（${selfName}）`:query.value.manager_ids?.length?'指定：'+query.value.manager_ids.map(id=>names.value[id]||'已选人员').join('、'):query.value.client_manager||'不指定人（全部订单）')
const label=computed(()=>baseLabel.value+((query.value.only_mine||query.value.manager_ids?.length||query.value.client_manager)?('｜'+financeManagerBasisLabel(query.value.manager_basis)):''))
function cacheNames(items){names.value={...names.value,...Object.fromEntries(items.map(item=>[item.id,item.name||item.username]))}}
function exclude(value){
  query.value={...query.value,excluded_customers:value}
  emit('change')
}
function open(){managerPickerVisible.value=true}
async function apply(){if(!managerDraftValid.value)return;if(props.beforeChange&&await props.beforeChange()===false)return;const selection=getManagerSelection();if(!selection)return;const {scope,ids}=selection;query.value={excluded_customers:query.value.excluded_customers,only_mine:scope==='self',manager_ids:scope==='name'?ids:[],manager_basis:managerDraftBasis.value,client_manager:''};managerPickerVisible.value=false;emit('change')}
</script>
<style scoped>.manager-choices{display:flex;flex-direction:column;align-items:flex-start;margin-bottom:14px}.manager-help{font-size:13px;line-height:1.7;color:var(--el-text-color-secondary)}</style>
