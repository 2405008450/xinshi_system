<template>
  <DraggableFormDialog :model-value="modelValue" help-scope="module" class="business-finance-ledger ledger-compact-dialog" width="min(1450px, calc(100vw - 32px))" top="4vh" append-to-body @update:model-value="emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="label+'查账追账'" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template #actions><FinanceManagerFilterButton v-model="managerSelection" :scope-key="module+'.audit'" @change="load"/><FinanceWindowManagers hide-owner :rows="rows"/></template></DialogFieldSearchHeader></template>
    <div ref="body" v-loading="loading"><el-alert v-if="error" type="error" :title="error" :closable="false" />
      <el-tabs v-model="tab"><el-tab-pane label="查账" name="audit" /><el-tab-pane label="追账" name="collection" /><el-tab-pane label="财务流程查询" name="process"/></el-tabs>
      <FinanceProcessQuery v-if="tab==='process'" :module="module" :query="{...query,...managerSelection}" @price="emit('price',$event)" @statement="openLedgerStatement"/><template v-else>
      <AppForm v-if="tab!=='collection'" :model="filters" inline data-auto-draft="off"><el-form-item label="月份"><el-date-picker v-model="filters.months" type="months" value-format="YYYY-MM" clearable /></el-form-item><el-form-item><el-button @click="resetAuditFilters">重置</el-button></el-form-item><el-form-item label="付款状态"><el-select v-model="filters.statuses" multiple collapse-tags collapse-tags-tooltip clearable placeholder="全部状态（可多选）" style="width:240px"><el-option v-for="option in paymentStatusFilterOptions" :key="option.value" :label="option.label" :value="option.value"/></el-select></el-form-item><el-form-item label="检查条件"><el-select v-model="filters.issue" clearable style="width:220px"><el-option v-for="row in issues" :key="row.value" v-bind="row" /></el-select></el-form-item><el-form-item label="结算模式"><el-select v-model="filters.mode" clearable><el-option v-for="(text,key) in modes" :key="key" :value="key" :label="text" /></el-select></el-form-item></AppForm>
      <CollapsibleHint v-if="tab!=='collection'"><p>有独立有效对账单时按单内金额及付款统计，其余按项目计费口径统计；不同货币分别小计。跨负责人单据按整单核对。点击项目或客户查看项目明细。</p></CollapsibleHint>
      <div v-if="tab!=='collection'" class="business-ledger-search"><el-input v-model="filters.keyword" clearable placeholder="搜索客户简称、对账单编号、合并序号、项目名称" aria-label="搜索对账单和项目"/><TableColumnSettings v-if="tab==='audit'" v-model="auditSelectedKeys" :columns="auditColumnChoices" :settings-key="auditSettingsKey" @reset="resetAuditColumns"/></div>
      <FinanceAuditTable v-if="tab==='audit'" :rows="auditTableRows" :columns="auditVisibleColumns" :settings-key="auditSettingsKey" :module="module" :can-write="canWrite" :column-filters="auditFieldFilters" @filter="({key,value})=>auditFieldFilters[key]=value" @sort="auditSort={prop:$event.prop,order:$event.order}" @price="emit('price',$event)" @statement="openLedgerStatement"/>
      <CollectionLedgerTable v-else :module="module" :query="{...query,...managerSelection}" :rows="collectionTableRows" :can-write="canWrite" @price="emit('price',$event)" @statement="openLedgerStatement"/>

      <FinanceAuditStatistics v-if="tab==='audit'" :amount-rows="[{label:'项目计费金额',amounts:sum(groupAmounts,'billing_totals')},{label:'实际付款',amounts:sum(groupAmounts,'received_totals')},{label:'付款差额',amounts:sum(groupAmounts,'payment_difference')}]" :counts="financeAuditCounts(auditTableRows)" :module="module"><p>项目金额小计：{{money(sum(groupAmounts,'billing_totals'))}}；实际付款小计：{{money(sum(groupAmounts,'received_totals'))}}；差异小计：{{money(sum(groupAmounts,'payment_difference'))}}</p></FinanceAuditStatistics>

      </template>
    </div><template #footer><el-button @click="load">重新加载</el-button><el-button @click="emit('update:modelValue',false)">关闭</el-button></template>
  </DraggableFormDialog>
  <DraggableFormDialog :model-value="!!detail" title="客户简称／结算项目明细" width="min(1100px, calc(100vw - 32px))" top="5vh" append-to-body @update:model-value="detail=null"><el-table :data="detail||[]" row-key="id" default-expand-all border max-height="500"><el-table-column type="index" label="序号" width="65" align="center" fixed="left"/><el-table-column prop="order_no" label="订单号" min-width="160" /><el-table-column prop="project_name" label="项目名称" min-width="250" /><el-table-column label="账单月份／账期" min-width="220"><template #default="{row}"><ProjectBillingPeriods :value="row" :module="module" :editable="canWrite" @saved="load"/></template></el-table-column><el-table-column label="说明" min-width="260"><template #default="{row}"><FinanceNoteCell :row="row" :module="module" /></template></el-table-column><el-table-column label="操作" width="230" fixed="right"><template #default="{row}"><el-button v-if="(row.effective_settlement_mode||row.settlement_mode)==='special'" link @click="openLedgerStatement(row)">特殊结算</el-button><template v-else><el-button link @click="emit('price',row)">价格与付款</el-button><el-button link @click="openLedgerStatement(row)">对账单</el-button><el-button link @click="emit('invoice',row)">开具</el-button></template></template></el-table-column><el-table-column label="项目金额" min-width="170"><template #default="{row}">{{money(row.billing_totals)}}</template></el-table-column></el-table><template #footer><el-button @click="detail=null">关闭</el-button></template></DraggableFormDialog>
  <LedgerStatement v-if="statementRow" model-value :module="module" :project-id="statementRow.billing_root_id||statementRow.id" :projects="[statementRow]" :focus-board-id="statementRow.statementBoardId" :initial-months="statementRow.billing_month?[statementRow.billing_month]:[]" :initial-mode="statementRow.auditStatementMode||statementRow.settlement_mode" :query="{...query,...managerSelection}" @update:model-value="statementRow=null" @saved="load"/>
</template>
<script setup>
import {financeManagerSelection} from '@/utils/financeManagerSelection'
import FinanceWindowManagers from './FinanceWindowManagers.vue'
import FinanceManagerFilterButton from './FinanceManagerFilterButton.vue'

import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'

import '@/styles/financeLedger.css'
import {financeClientShortName} from '@/utils/financeClientShortName'
import FinanceAuditTable from './FinanceAuditTable.vue'
import FinanceAuditStatistics from './FinanceAuditStatistics.vue'
import TableColumnSettings from './TableColumnSettings.vue'
import {useFinanceAuditColumns} from '@/composables/useFinanceAuditColumns'
import {buildFinanceAuditRows,arrangeFinanceAuditRows,financeAuditCounts} from '@/utils/financeAuditRows'
import LedgerOrderNumbers from './LedgerOrderNumbers.vue'
import FinanceProcessQuery from './FinanceProcessQuery.vue'
import CollectionLedgerTable from './CollectionLedgerTable.vue'
import {ledgerPaymentState,matchesLedgerPaymentStatus} from '@/utils/ledgerPaymentStatus'
import {paymentStatusFilterOptions,paymentStatusLabels} from '@/utils/paymentConfirmation'

import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import {formatFinanceMoney} from '@/utils/financeAmountDisplay'
import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'
const resetRememberedFilters = useFilterSessionReset("components/common/BusinessFinanceLedgerDialog.vue")

import FinanceNotesList from './FinanceNotesList.vue'
import FinanceNoteCell from './FinanceNoteCell.vue'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,defineAsyncComponent,onBeforeUnmount,reactive,ref,watch} from 'vue'
import api from '@/api'
import {readOralPreferences,saveOralPreferences} from '@/api/interpretationSettlementSettings'
import {hasPermission} from '@/utils/permission'
import {matchesSearchFields} from '@/utils/searchMatching'
import {translationSettlementModeLabels as modes} from '@/utils/settlementModes'
import {quotationLineCents,quotationMoney} from '@/utils/quotation'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
const props=defineProps({modelValue:Boolean,module:{type:String,default:'interpretation'},query:{type:Object,default:()=>({})}}),emit=defineEmits(['update:modelValue','price','invoice','statement'])
const auditUnits=ref([]),auditFieldFilters=reactive({}),auditSort=ref({})
const {auditColumnChoices,auditSelectedKeys,auditSettingsKey,auditVisibleColumns,resetAuditColumns}=useFinanceAuditColumns(props.module)
function resetAuditFilters(){resetRememberedFilters(['filters']);for(const key of Object.keys(auditFieldFilters))delete auditFieldFilters[key];auditSort.value={}}
const LedgerStatement=defineAsyncComponent(()=>import('./InterpretationStatementDialog.vue'))
const statementRow=ref(null)
function openLedgerStatement(row){statementRow.value={...row,order_no:row.orderNo||row.order_no,project_name:row.projectName||row.project_name,client_id:row.clientId||row.client_id,billing_month:row.billingMonth||row.billing_month,settlement_mode:row.auditStatementMode||row.paymentMethod||row.settlement_mode}}
const body=ref(),loading=ref(false),error=ref(''),rows=ref([]),units=ref([]),covered=ref([]),detail=ref(null),tab=ref('audit'),filters=reactive({keyword:'',months:[],issue:'',mode:'',statuses:[]})
useFilterSession("components/common/BusinessFinanceLedgerDialog.vue", { tab, filters })

const label=computed(()=>({interpretation:'口译',annotation:'标注',recruitment:'招聘'}[props.module]))
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const managerSelection=ref(financeManagerSelection(props.query))
const canWrite=hasPermission('projects:write'),termsSaving=reactive(new Set())
async function saveTerms(row,value){if(!canWrite||!row.client_id||termsSaving.has(row.client_id))return;termsSaving.add(row.client_id);try{const current=await readOralPreferences('client',row.client_id);await saveOralPreferences('client',row.client_id,{revision:current.revision,collection_terms:value});for(const item of rows.value)if(item.client_id===row.client_id)item.collection_terms=value}catch(e){error.value=getLocalizedErrorMessage(e,'客户付款账期保存失败')}finally{termsSaving.delete(row.client_id)}}
const issues=[{value:'quantity',label:props.module==='recruitment'?'人数未填写':'工作量未填写'},{value:'price',label:'单价未填写'},{value:'invoice',label:'需发票但未开'},{value:'invoice_required',label:'需要发票'},{value:'unpaid',label:'尚未付全款'},{value:'fixed',label:'固定收费'},{value:'workload',label:props.module==='recruitment'?'按人数计费':'按工作量计费'}]
const visible=computed(()=>rows.value.filter(row=>{if(row.billed_by_parent)return false;const setting=row.payload?.settlement||{},rates=row.payload?.rates||[];if(!units.value.length&&tab.value==='collection'&&!filters.statuses?.length&&setting.payment_status==='full'&&!Object.values(row.payment_difference||{}).some(amount=>Number(amount)<0))return false;if(filters.months?.length&&!filters.months.includes(row.billing_month)||filters.mode&&row.settlement_mode!==filters.mode||!matchesSearchFields([row.order_no,row.project_name,financeClientShortName(row)],filters.keyword))return false;return !filters.issue||({quantity:!rates.length||rates.some(item=>item.quantity==null),price:!rates.length||rates.some(item=>item.amount==null),invoice:setting.invoice_required&&(row.invoice||row.payload?.invoice)?.invoice_status!=='issued',invoice_required:setting.invoice_required,unpaid:units.value.length||setting.payment_status!=='full',fixed:setting.pricing_mode==='fixed',workload:setting.pricing_mode!=='fixed'}[filters.issue])}))
const unfilteredGroups=computed(()=>{const ids=new Set(visible.value.map(row=>row.id));const selected=units.value.filter(unit=>unit.project_ids.some(id=>ids.has(id))&&(!filters.months?.length||unit.months.some(month=>filters.months.includes(month)))&&(!filters.mode||unit.mode===filters.mode)&&(!(tab.value==='collection'&&!filters.statuses?.length||filters.issue==='unpaid')||!unit.paid_full||Object.values(unit.payment_difference).some(value=>Number(value)<0))).map(unit=>({...unit,items:rows.value.filter(row=>unit.project_ids.includes(row.id))}));const result=new Map();for(const row of visible.value.filter(row=>!covered.value.includes(row.id))){const mode=row.settlement_mode;const key=['monthly','sub_client'].includes(mode)?[row.client_id,mode,mode==='sub_client'?row.sub_client_id:'',row.billing_month,row.payload?.settlement?.period_number].join(':'):row.id;if(!result.has(key))result.set(key,{client_id:row.client_id,client_name:row.client_name||row.client_short_name,name:['monthly','sub_client'].includes(mode)?`${row.billing_month} · ${modes[mode]}`:row.project_name,mode,items:[]});result.get(key).items.push(row)}return [...selected,...[...result.values()].filter(group=>!(tab.value==='collection'&&!filters.statuses?.length||filters.issue==='unpaid')||group.items.some(row=>row.payload?.settlement?.payment_status!=='full'||Object.values(row.payment_difference||{}).some(value=>Number(value)<0))) ]})
const groups=computed(()=>unfilteredGroups.value.filter(group=>group.id?matchesLedgerPaymentStatus(group,filters.statuses):group.items.some(row=>matchesLedgerPaymentStatus(row,filters.statuses))))
const collectionTableRows=computed(()=>buildFinanceAuditRows(auditUnits.value,{module:props.module}))
const auditTableRows=computed(()=>arrangeFinanceAuditRows(buildFinanceAuditRows(auditUnits.value,{module:props.module,months:filters.months||[],keyword:filters.keyword,statuses:filters.statuses,mode:filters.mode,issue:filters.issue}),auditFieldFilters,auditSort.value))
const amounts=(group,key)=>group[key]||sum(group.items,key)
const groupAmounts=computed(()=>tab.value==='audit'?auditTableRows.value.map(row=>({billing_totals:row.amounts,received_totals:row.received,payment_difference:row.difference})):groups.value.map(group=>Object.fromEntries(['billing_totals','received_totals','payment_difference'].map(key=>[key,amounts(group,key)]))))
function sum(items,key){const result={};for(const row of items)for(const [currency,value] of Object.entries(row[key]||{})){const cents=quotationLineCents({quantity:1,unit_price:value},6);if(cents!=null)result[currency]=(result[currency]||0n)+cents}return Object.fromEntries(Object.entries(result).map(([key,value])=>[key,quotationMoney(value)]))}
const money=value=>formatFinanceMoney(value,props.module)
defineExpose({reload:load})
let controller
async function load(){controller?.abort();controller=new AbortController();loading.value=true;error.value='';try{const request=controller;const data=await api.get(`/business-finance/${props.module}/ledger`,{params:{...props.query,...managerSelection.value},paramsSerializer:{indexes:null},signal:request.signal,timeout:60000});if(!request.signal.aborted){auditUnits.value=data.audit_units||[];rows.value=data.items;units.value=data.units||[];covered.value=data.covered_project_ids||[]}}catch(e){if(e.code!=='ERR_CANCELED')error.value=getLocalizedErrorMessage(e,'查账追账加载失败')}finally{loading.value=false}}
watch(()=>props.modelValue,open=>{if(open){clearFieldSearch();void load()}},{immediate:true});onBeforeUnmount(()=>controller?.abort())
usePrimaryManagerRefresh(load,()=>props.modelValue)
</script>
<style>.business-ledger-search{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:0 0 10px}.business-ledger-search .el-input{width:min(420px,100%)}.business-finance-ledger{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.business-finance-ledger>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.business-finance-ledger>.el-dialog__header,.business-finance-ledger>.el-dialog__footer{flex:none}.business-finance-ledger>.el-dialog__footer{border-top:1px solid var(--el-border-color)}</style>
