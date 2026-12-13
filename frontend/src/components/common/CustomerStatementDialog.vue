<template>
  <DraggableFormDialog :model-value="modelValue" help-scope="module" class="customer-statement-dialog" width="min(1280px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close
    :before-close="beforeClose" @update:model-value="emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="clientContext?.subClientId && settlementScope==='standard' ? `${title} · 子客户合并结算` : title" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template #actions>
      <FinanceWindowManagers hide-owner :rows="clientContext?[clientContext]:managerRows"/>
      <FinanceManagerControl><el-button class="statement-manager-button" @mousedown.stop @click="openManagerPicker">
        客户经理：{{selectedManagerLabel}}
      </el-button></FinanceManagerControl>
      <FinanceCustomerExclusion :model-value="selectedManagerQuery.excluded_customers" :before-change="confirmClose" @change="changeExclusions"/>
    </template></DialogFieldSearchHeader></template>
    <div ref="body">
      <div class="statement-section-heading"><strong>{{title}}管理</strong><el-button v-if="settlementScope==='special'" class="special-invoice-button" @click="openClientInvoice()">发票</el-button><el-dropdown trigger="click" @command="refreshData"><el-button>更多操作 ▾</el-button><template #dropdown><el-dropdown-menu><el-dropdown-item command="history">{{settlementScope==='special'?'刷新特殊结算记录':'刷新历史对账单'}}</el-dropdown-item><el-dropdown-item command="clients">刷新客户</el-dropdown-item><el-dropdown-item command="reload">重新加载</el-dropdown-item></el-dropdown-menu></template></el-dropdown></div>
      <template v-if="modelValue&&clientContext?.id">
        <AppForm data-auto-draft="off" :model="clientFilters" inline @submit.prevent>
          <el-form-item label="账单月份">
            <el-date-picker :model-value="clientFilters.month" type="month" value-format="YYYY-MM" :clearable="false" style="width:160px" @update:model-value="changeClientMonth" />
          </el-form-item>
          <el-form-item v-if="settlementScope && settlementScope!=='special'" label="账期"><StatementPeriodSelect v-model="clientFilters.period" :month="clientFilters.month" :client-id="clientContext.id" :settlement-scope="settlementScope" /></el-form-item>
        </AppForm>
        <h4 class="statement-client-context">{{[clientContext.name||clientName,clientContext.subClientName,clientFilters.month].filter(Boolean).join(' · ')}}</h4>
        <CustomerStatementWorkspace :key="`${clientContext.id}:${clientContext.subClientId||''}:${clientFilters.month}`" :client-id="clientContext.id" :manager-query="selectedManagerQuery" :sub-client-id="clientContext.subClientId" :period-number="clientFilters.period" :settlement-scope="settlementScope" :billing-month="clientFilters.month" :focus-board-id="focusedBoardId" :visible-board-ids="focusedBoardId?[focusedBoardId]:[]" lock-month :enforce-statement-requirement="settlementScope!=='special'" :project-selection="options=>contextProjects?.statementSelection(options)" :project-reload="()=>contextProjects?.reloadProjects()" :project-preview="()=>contextProjects?.previewProjects()" @loaded="clientName=$event.client_name||clientName">
          <template #customer-projects="{months,mode,reload,selectionChanged,previewChanged}">
            <StatementClientFinance ref="contextProjects" :manager-query="selectedManagerQuery" :client-id="clientContext.id" :sub-client-id="clientContext.subClientId" :period-number="clientFilters.period" :settlement-scope="settlementScope" hide-special-payment client-scope statement-client-view hide-statement-preview :require-statement-for-selection="settlementScope!=='special'" :initial-month="clientFilters.month" :preview-months="months" :preview-mode="mode" @statement-selection-change="selectionChanged" @statement-preview-change="previewChanged" @special-payment-saved="reload" @saved="$event?.id && emit('saved',$event)" />
          </template>
          <template v-if="settlementScope==='special'" #payment-region="{reload}"><SpecialSettlementPayment :client-id="clientContext.id" :month="clientFilters.month" :period-number="clientFilters.period" :original-totals="contextProjects?.specialOriginalTotals" @saved="reload" /></template>
          <template #client-actions="{reload}">
            <CustomerStatementActions :client="clientContext" :settlement-scope="settlementScope" @merged="reload" />
          </template>
        </CustomerStatementWorkspace>
      </template>
      <CustomerStatementClients @manager-rows="managerRows=$event" @invoice="openClientInvoice" ref="clientsRef" v-else-if="modelValue" :billing-month="billingMonth" :settlement-scope="settlementScope" :manager-query="selectedManagerQuery" @saved="emit('saved',$event)" />
    </div>
    <template #footer><el-button @click="beforeClose(()=>emit('update:modelValue',false))">关闭</el-button></template>
  </DraggableFormDialog>
  <InvoiceWorkspace v-if="invoiceVisible" ref="invoiceWorkspace" v-model="invoiceVisible" module="translation" :query="selectedManagerQuery" initial-settlement-scope="special" @saved="emit('invoice-saved',$event)"/>
  <DraggableFormDialog v-model="managerPickerVisible" title="客户经理筛选" append-to-body
    class="statement-manager-dialog" width="min(560px, calc(100vw - 32px))" top="10vh" :close-on-click-modal="false">
    <el-radio-group v-model="managerDraftScope" data-auto-draft="off" class="statement-manager-choices">
      <el-radio value="self">本人（{{selfName}}）</el-radio>
      <el-radio value="all">不指定人（全部订单）</el-radio>
      <el-radio value="name">指定客户经理</el-radio>
    </el-radio-group>
      <FinanceManagerBasisSelect v-model="managerDraftBasis"/>
    <CustomerDepartmentManagerSelect :scope-key="settlementScope==='special'?'translation.special':'translation.statement'" v-if="managerDraftScope==='name'" v-model="managerDraftIds"
      data-auto-draft="off" @options="cacheManagers" />
    <template #footer>
      <el-button @click="cancelManagerPicker">取消</el-button>
      <el-button type="primary" :disabled="!managerDraftValid" @click="applyManager">确定</el-button>
    </template>
  </DraggableFormDialog>
</template>
<script setup>
import FinanceCustomerExclusion from '@/components/common/FinanceCustomerExclusion.vue'

import FinanceManagerBasisSelect from './FinanceManagerBasisSelect.vue'
import FinanceManagerControl from './FinanceManagerControl.vue'
import {financeManagerBasisLabel} from '@/utils/financeManagerSelection'
import FinanceWindowManagers from './FinanceWindowManagers.vue'
import SpecialSettlementPayment from './SpecialSettlementPayment.vue'
import { useFilterSession } from '@/composables/useFilterSession'

import {computed,defineAsyncComponent,reactive,ref,watch} from 'vue'
import { useManagerFilterDraft } from '@/composables/useManagerFilterDraft'
import AppForm from './AppForm.vue'
import StatementPeriodSelect from './StatementPeriodSelect.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import CustomerStatementClients from './CustomerStatementClients.vue'
import CustomerStatementWorkspace from './CustomerStatementWorkspace.vue'
import CustomerStatementActions from './CustomerStatementActions.vue'
import CustomerDepartmentManagerSelect from './CustomerDepartmentManagerSelect.vue'
import {currentStatementMonth} from '@/utils/statementRequirementMonth'
const StatementClientFinance=defineAsyncComponent(()=>import('@/views/project/translation/CustomerFinance.vue'))
const InvoiceWorkspace=defineAsyncComponent(()=>import('./FinanceInvoiceWorkspace.vue'))
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
const props=defineProps({modelValue:Boolean,billingMonth:String,clientContext:Object,
  settlementScope:String,title:{type:String,default:'对账单'},
  managerLabel:{type:String,default:'全部'},managerQuery:{type:Object,default:()=>({})}})
const clientsRef=ref(),contextProjects=ref(),clientName=ref('')
const invoiceVisible=ref(false)
async function openClientInvoice(){if(!await confirmClose())return;invoiceVisible.value=true}


const invoiceWorkspace=ref()
const selfName=localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前用户'
const managerNames=ref({})
useFilterSession("components/common/CustomerStatementDialog.vue", { managerNames })

const managerRows=ref([])
const managerOverride=ref(null)
const selectedManagerQuery=computed(()=>managerOverride.value?.query ?? props.managerQuery)
const { managerDraftBasis, managerDraftValid, managerPickerVisible, managerDraftScope, managerDraftIds, resetManagerDraft, cancelManagerPicker, getManagerSelection } = useManagerFilterDraft(() => selectedManagerQuery.value)
const selectedManagerLabel=computed(()=>managerOverride.value?.label ?? props.managerLabel)
function cacheManagers(people) {
  managerNames.value={...managerNames.value,...Object.fromEntries(people.map(person=>[
    person.id,`${person.name}${person.username&&person.username!==person.name?`（${person.username}）`:''}`,
  ]))}
}
function changeExclusions(value){
  managerOverride.value={query:{...selectedManagerQuery.value,excluded_customers:value},label:selectedManagerLabel.value}
}
function openManagerPicker() {
  managerPickerVisible.value=true
}
async function applyManager() {
  if(!managerDraftValid.value)return
  if (!await confirmClose()) return
  const selection = getManagerSelection()
  if(!selection)return
  const { scope, ids } = selection
  const label=scope==='self'?`本人（${selfName}）`:scope==='all'?'不指定人（全部订单）':
    `指定（${ids.length}人）：${ids.map(id=>managerNames.value[id]||'已选人员').join('、')}`
  managerOverride.value={query:{excluded_customers:selectedManagerQuery.value.excluded_customers,manager_ids:scope==='name'?ids:undefined,only_mine:scope==='self',manager_basis:managerDraftBasis.value},label:label+(scope==='all'?'':'｜'+financeManagerBasisLabel(managerDraftBasis.value))}
  resetManagerDraft()
  managerPickerVisible.value=false
}
watch(()=>props.modelValue,()=>{managerOverride.value=null;cancelManagerPicker()})
watch(()=>props.managerQuery,()=>{managerOverride.value=null},{deep:true})
function confirmClose(){return invoiceWorkspace.value?.confirmClose() ?? true}
async function beforeClose(done){if(await confirmClose())done()}
const clientFilters=reactive({month:'',period:undefined})
useFilterSession("components/common/CustomerStatementDialog.vue", { clientFilters })

const focusedBoardId=computed(()=>clientFilters.month===props.clientContext?.month&&clientFilters.period===props.clientContext?.period
  ? props.clientContext?.boardId : undefined)
watch(()=>[props.modelValue,props.clientContext?.id,props.clientContext?.month,props.clientContext?.period,props.clientContext?.boardId],([visible,,month,period])=>{
  clientFilters.month=month||props.billingMonth||currentStatementMonth()
  clientFilters.period=visible?period:undefined
},{immediate:true})
async function changeClientMonth(month){
  if(!month||month===clientFilters.month)return
  const projects=contextProjects.value
  if(projects&&!await projects.flushTableEdits())return
  if(props.modelValue&&projects===contextProjects.value){clientFilters.period=undefined;clientFilters.month=month}
}
function refreshData(command){if(command==='clients'){if(props.clientContext)void contextProjects.value?.reloadProjects();else clientsRef.value?.refresh()}else if(command==='reload')window.dispatchEvent(new CustomEvent('customer-statement-workspace-reload'));else refreshHistory()}
function refreshHistory(){window.dispatchEvent(new CustomEvent('customer-statement-history-refresh'));window.dispatchEvent(new CustomEvent('translation-statements-changed'))}
const emit=defineEmits(['update:modelValue','saved','invoice-saved'])
const body=ref()
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
watch(()=>props.modelValue,visible=>{clearFieldSearch();if(!visible)invoiceVisible.value=false})
</script>
<style scoped>
.special-invoice-button{margin-left:auto;margin-right:12px}
.statement-manager-button{max-width:min(460px,42vw);height:auto;white-space:normal;overflow-wrap:anywhere;text-align:left}
.statement-manager-choices{display:flex;flex-direction:column;align-items:flex-start;margin-bottom:12px}
.statement-client-context{margin:6px 0;font-size:14px}.statement-section-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:8px;border-bottom:1px solid var(--el-border-color-lighter)}.statement-section-heading>strong{font-size:16px;font-weight:500;padding:6px 0;border-bottom:2px solid var(--el-color-primary)}.statement-section-heading .el-dropdown{margin-bottom:4px}.statement-manager-label{display:inline-block;max-width:min(460px,42vw);font-size:14px;font-weight:400;line-height:1.5;color:var(--el-text-color-secondary);white-space:normal;overflow-wrap:anywhere;user-select:text;cursor:text}
:global(.customer-statement-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.customer-statement-dialog .el-dialog__header),:global(.customer-statement-dialog .el-dialog__footer){flex:none}
:global(.customer-statement-dialog .el-dialog__body){flex:1;min-height:0;overflow-y:auto}
:global(.customer-statement-dialog .el-dialog__footer){border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}
:global(.customer-statement-dialog .el-dialog__footer){padding:8px 16px}:global(.customer-statement-dialog .el-dialog__footer .el-button){height:28px;padding:6px 14px;font-size:13px}
</style>
