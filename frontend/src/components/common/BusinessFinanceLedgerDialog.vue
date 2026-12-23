<template>
  <DraggableFormDialog :model-value="modelValue" :before-close="closeLedger" help-scope="module" class="business-finance-ledger ledger-compact-dialog" width="min(1450px, calc(100vw - 32px))" top="4vh" append-to-body @update:model-value="emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="查账追账" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template #actions><FinanceManagerFilterButton v-show="tab!=='incoming'" v-model="managerSelection" scope-key="all.audit" @change="load"/><FinanceWindowManagers v-if="tab!=='incoming'" hide-owner :rows="rows"/></template></DialogFieldSearchHeader></template>
    <div ref="body" v-loading="loading && tab==='audit'"><el-alert v-if="error && ledgerActive" type="error" :title="error" :closable="false" />
      <div v-if="tab!=='incoming'" class="ledger-type"><span>项目类型</span>
        <el-select v-model="module" aria-label="项目类型" style="width:170px">
          <el-option v-for="(name,key) in ledgerTypes" :key="key" :value="key" :label="name"/>
        </el-select>

      </div>
      <el-tabs v-model="tab"><el-tab-pane v-if="canViewIncoming" label="进账核对" name="incoming"/><el-tab-pane label="查账" name="audit" /><el-tab-pane label="追账" name="collection" /><el-tab-pane label="财务流程查询" name="process"/></el-tabs>
      <PaymentScreenshotsButton v-if="canManageHr()" ref="receipts" :assignments-active="modelValue&&tab==='incoming'" v-show="tab==='incoming'" @saved="incomingChanged" @statement="openLedgerStatement($event,true)" @price="openPrice"/>
      <el-tabs v-else-if="canReceiveIncoming()&&tab==='incoming'" model-value="summary" class="app-secondary-tabs">
        <el-tab-pane label="核对汇总" name="summary"><IncomingAssignments :active="modelValue" @saved="incomingChanged"/></el-tab-pane>
      </el-tabs>
      <template v-if="tab==='incoming'"></template>
      <FinanceProcessQuery v-else-if="tab==='process'" :module="module" :query="{...query,...managerSelection}" @price="openPrice($event)" @statement="openLedgerStatement"/><template v-else>
      <AppForm v-if="tab==='audit'" :model="filters" inline data-auto-draft="off" @submit.prevent="search">
        <el-form-item label="账单月份"><el-date-picker v-model="filters.months" type="months" value-format="YYYY-MM" clearable placeholder="全部月份"/></el-form-item>
        <el-form-item label="付款状态"><el-select v-model="filters.statuses" multiple collapse-tags collapse-tags-tooltip clearable placeholder="全部状态（可多选）" style="width:240px">
          <el-option v-for="option in paymentStatusFilterOptions" :key="option.value" :label="option.label" :value="option.value"/>
        </el-select></el-form-item>
        <el-form-item>
          <el-button @click="search">查询</el-button><el-button @click="resetAuditFilters">重置</el-button>
          <AdvancedFilterPopover v-model:visible="advanced" :count="[filters.mode,filters.issue,filters.pricing].filter(Boolean).length" @clear="clearAdvanced">
            <el-form-item label="检查条件"><el-select v-model="filters.issue" clearable placeholder="全部条件" style="width:210px"><el-option v-for="row in issues" :key="row.value" v-bind="row"/></el-select></el-form-item>
            <el-form-item label="结算模式"><el-select v-model="filters.mode" clearable placeholder="全部模式" style="width:210px"><el-option v-for="n in (module==='all'||module==='recruitment'?12:0)" :key="'dispatch-'+n" :value="'dispatch-'+n" :label="n+'个月付款'"/><el-option v-for="(text,key) in modes"  :key="key" :value="key" :label="text"/></el-select></el-form-item>
            <el-form-item label="计价方式"><el-select v-model="filters.pricing" clearable placeholder="全部方式" style="width:210px">
              <el-option value="metric" :label="module==='recruitment'?'人数':'工作量／人数'"/><el-option value="fixed" label="固定收费"/><el-option value="aggregate" label="子订单汇总"/>
            </el-select></el-form-item>
          </AdvancedFilterPopover>
        </el-form-item>
      </AppForm>
      <CollapsibleHint v-if="tab!=='collection'"><p>有独立有效对账单时按单内金额及付款统计，其余按项目计费口径统计；不同货币分别小计。跨负责人单据按整单核对。点击项目或客户查看项目明细。</p></CollapsibleHint>
      <div v-if="tab!=='collection'" class="business-ledger-search"><el-input v-model="filters.keyword" clearable @keyup.enter="search" placeholder="搜索客户简称、对账单编号、合并序号、项目名称" aria-label="搜索对账单和项目"/><TableColumnSettings v-if="tab==='audit'" v-model="auditSelectedKeys" :columns="auditColumnChoices" :settings-key="auditSettingsKey" @reset="resetAuditColumns"/></div>
      <FinanceAuditTable v-if="tab==='audit'" :rows="pageRows" :offset="offset" :columns="auditVisibleColumns" :settings-key="auditSettingsKey" :module="module" :can-write="canWrite" :column-filters="auditFieldFilters" @filter="({key,value})=>auditFieldFilters[key]=value" @sort="auditSort={prop:$event.prop,order:$event.order}" @price="openPrice($event)" @statement="openLedgerStatement"/>
      <CollectionLedgerTable v-else :key="module" :module="module" :query="{...query,...managerSelection}" :ledger-clients="ledgerClients" :rows="collectionTableRows" :incomplete="!complete" :can-write="canWrite" @price="openPrice($event)" @statement="openLedgerStatement"/>
      <p v-if="!complete&&!error">{{loading?'正在加载首批客户':'已加载 '+loadedCount+' / '+batchTotal+' 组客户，正在汇总其余客户'}}，筛选结果和合计将在加载完成后更新。</p>

      <FinanceAuditStatistics :client-id="summaryClientId" v-if="tab==='audit'&&complete" :amount-rows="groupAmounts" :counts="financeAuditCounts(auditTableRows)" :module="summaryModule">
        <p><span v-for="item in groupAmounts" :key="item.label" class="ledger-subtotal">{{item.label}}小计 {{money(item)}}</span></p>
      </FinanceAuditStatistics>

      <el-pagination v-if="tab==='audit'" v-model:current-page="page" v-model:page-size="size" :total="customerIds.length" :page-sizes="[10,20,50]" layout="total,sizes,prev,pager,next"/>
      </template>
    </div><template #footer><el-button v-if="tab!=='incoming'" @click="load">重新加载</el-button><el-button @click="closeLedger(()=>emit('update:modelValue',false))">关闭</el-button></template>
  </DraggableFormDialog>
  <LedgerStatement v-if="statementRow" model-value :module="statementRow.module" :project-id="statementRow.billing_root_id||statementRow.id" :projects="[statementRow]" :focus-board-id="statementRow.statementBoardId" :initial-months="statementRow.billing_month?[statementRow.billing_month]:[]" :initial-mode="statementRow.auditStatementMode||statementRow.settlement_mode" :query="statementQuery" @update:model-value="statementRow=null" @saved="saved"/>
  <TranslationEditor v-if="translationTarget" editor-only ref="translationEditor" @saved="saved"/>
  <InterpretationFinanceEditor v-if="oralId" ref="oral" :target-id="oralId" :can-write="canWrite" hide-trigger @saved="saved"/>
  <BusinessEditor v-if="businessRow" editor-only :key="businessRow.module" :module-override="businessRow.module" :editor-row="businessRow" @saved="saved"/>
</template>
<script setup>
import {nextTick} from 'vue'
import {ElMessage} from 'element-plus'
import AdvancedFilterPopover from './AdvancedFilterPopover.vue'
import PaymentScreenshotsButton from './PaymentScreenshotsButton.vue'
import InterpretationFinanceEditor from './InterpretationFinanceEditor.vue'
import {getLedgerCustomerPage} from '@/api/translationCustomerFinance'
import {ledgerTypes,selectedModules} from '@/utils/ledgerTypes'
import {financeManagerSelection,incomingStatementQuery} from '@/utils/financeManagerSelection'
import FinanceWindowManagers from './FinanceWindowManagers.vue'
import FinanceManagerFilterButton from './FinanceManagerFilterButton.vue'

import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'

import '@/styles/financeLedger.css'
import FinanceAuditTable from './FinanceAuditTable.vue'
import FinanceAuditStatistics from './FinanceAuditStatistics.vue'
import TableColumnSettings from './TableColumnSettings.vue'
import {useFinanceAuditColumns} from '@/composables/useFinanceAuditColumns'
import {buildFinanceAuditRows,arrangeFinanceAuditRows,financeAuditCounts,auditMoneyRows} from '@/utils/financeAuditRows'
import FinanceProcessQuery from './FinanceProcessQuery.vue'
import CollectionLedgerTable from './CollectionLedgerTable.vue'
import {paymentStatusFilterOptions} from '@/utils/paymentConfirmation'

import {formatFinanceMoney,financeSummaryModule} from '@/utils/financeAmountDisplay'
import {formatFinanceGapMoney} from '@/utils/financeGap'
import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'
const resetRememberedFilters = useFilterSessionReset("components/common/BusinessFinanceLedgerDialog.vue")

import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,defineAsyncComponent,onBeforeUnmount,reactive,ref,watch} from 'vue'
import IncomingAssignments from './IncomingAssignments.vue'
import {canManageHr,canReceiveIncoming,hasPermission} from '@/utils/permission'
import {translationSettlementModeLabels as modes} from '@/utils/settlementModes'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'

const props=defineProps({modelValue:Boolean,query:{type:Object,default:()=>({})}})
const emit=defineEmits(['update:modelValue','saved'])
const canViewIncoming=computed(()=>canManageHr()||canReceiveIncoming())
const module=ref('all'),tab=ref(canViewIncoming.value?'incoming':'audit'),receipts=ref(),body=ref(),loading=ref(false),error=ref('')
const auditFieldFilters=reactive({}),auditSort=ref({}),sources=ref([])
const rows=computed(()=>ledgerActive.value?sources.value.flatMap(s=>s.units.flatMap(u=>u.auditProjects||u.audit_projects||[u])):[])
const managerSelection=ref(financeManagerSelection(props.query))
const canWrite=hasPermission('projects:write')
const filters=reactive({keyword:'',months:[],issue:'',mode:'',pricing:'',statuses:[]})
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const {auditColumnChoices,auditSelectedKeys,auditSettingsKey,auditVisibleColumns,resetAuditColumns}=useFinanceAuditColumns('all')
useFilterSession("components/common/BusinessFinanceLedgerDialog.vue",{filters})
const advanced=ref(false)
function clearAdvanced(){Object.assign(filters,{mode:'',issue:'',pricing:''})}
function search(){clearTimeout(timer);keyword.value=filters.keyword;page.value=1}
function resetAuditFilters(){resetRememberedFilters(['filters']);for(const key of Object.keys(auditFieldFilters))delete auditFieldFilters[key];auditSort.value={}}
const issues=computed(()=>[{value:'quantity',label:module.value==='recruitment'?'人数未填写':'工作量未填写'},{value:'price',label:'单价未填写'},{value:'invoice',label:'需发票但未开'},{value:'invoice_required',label:'需要发票'},{value:'unpaid',label:'尚未付全款'},{value:'fixed',label:'固定收费'},{value:'workload',label:module.value==='recruitment'?'按人数计费':'按工作量计费'}])
const money=item=>(item.gap?formatFinanceGapMoney:formatFinanceMoney)(item.amounts,summaryModule.value,'待填写',summaryClientId.value,item.kind)
const keyword=ref(filters.keyword)
let timer
watch(()=>filters.keyword,value=>{
  clearTimeout(timer)
  if(!value?.trim())keyword.value=''
  else timer=setTimeout(()=>keyword.value=value,400)
})
function matchesExtra(row,filter){
  if(filter.pricing&&!row.pricingModes.some(mode=>(mode==='workload'?'metric':mode)===filter.pricing))return false
  if(!['invoice','invoice_required'].includes(filter.issue))return true
  return row.units.some(unit=>[...(unit.auditProjects||unit.audit_projects||[]),unit].some(project=>{
    const required=project.invoiceRequired??project.invoice_required
    const status=project.invoiceStatus??project.invoice_status??unit.invoiceStatus??unit.invoice_status
    return required===true&&(filter.issue==='invoice_required'||['unissued','partial'].includes(status))
  }))
}
function combined(filter){
  return sources.value.flatMap(({type,units})=>buildFinanceAuditRows(units,{...filter,module:type}).filter(row=>matchesExtra(row,filter)).map(row=>({
    ...row,id:type+':'+row.id,projects:row.projects.map(project=>({...project,module:type}))
  })))
}
const collectionTableRows=computed(()=>arrangeFinanceAuditRows(combined({})))
const auditTableRows=computed(()=>arrangeFinanceAuditRows(combined({...filters,months:filters.months||[],statuses:filters.statuses||[],keyword:keyword.value}),auditFieldFilters,auditSort.value))
const groupAmounts=computed(()=>auditMoneyRows(auditTableRows.value))
const page=ref(1),size=ref(20)
const customerIds=computed(()=>[...new Set(auditTableRows.value.map(r=>r.customerId))])
const summaryClientId=computed(()=>customerIds.value.length===1?customerIds.value[0]:null)
const summaryModule=computed(()=>financeSummaryModule(auditTableRows.value,module.value))
watch([filters,keyword,auditFieldFilters,auditSort,size],()=>page.value=1,{deep:true})
const offset=computed(()=>Math.max(0,auditTableRows.value.findIndex(r=>r.customerId===customerIds.value[(page.value-1)*size.value])))
const pageRows=computed(()=>{
  const ids=new Set(customerIds.value.slice((page.value-1)*size.value,page.value*size.value))
  return auditTableRows.value.filter(r=>ids.has(r.customerId))
})
const TranslationEditor=defineAsyncComponent(()=>import('@/views/project/translation/CustomerFinance.vue'))
const BusinessEditor=defineAsyncComponent(()=>import('@/views/project/BusinessFinance.vue'))
const LedgerStatement=defineAsyncComponent(()=>import('./InterpretationStatementDialog.vue'))
const statementRow=ref(),businessRow=ref(),oralId=ref(''),oral=ref(),translationTarget=ref(),translationEditor=ref()
async function onTranslationMounted(){
  const {method,row}=translationTarget.value
  try{await translationEditor.value[method](row)}
  catch(e){ElMessage.error(getLocalizedErrorMessage(e,method==='editPaymentProject'?'价格与付款加载失败':'对账单加载失败'))}
}
watch(translationEditor,value=>{if(value)onTranslationMounted()})
function translation(method,row){
  translationTarget.value={method,row}
  if(translationEditor.value)onTranslationMounted()
}
const statementQuery=computed(()=>{
  const query={...props.query,...managerSelection.value}
  return statementRow.value?.fromIncoming ? incomingStatementQuery(query) : query
})
function openLedgerStatement(row,fromIncoming=false){
  if(row.module==='translation')return translation('openInvoiceStatement',{...row,fromIncoming})
  statementRow.value={...row,fromIncoming,order_no:row.orderNo||row.order_no,project_name:row.projectName||row.project_name,client_id:row.clientId||row.client_id,billing_month:row.billingMonth||row.billing_month,settlement_mode:row.auditStatementMode||row.paymentMethod||row.settlement_mode}
}
async function openPrice(row){
  if(!row?.id||!selectedModules('all').includes(row.module))return ElMessage.warning('请先选择有效的项目')
  businessRow.value=null
  if(row.module==='translation'&&!canWrite)return ElMessage.warning('当前账号没有编辑笔译价格与付款的权限')
  if(row.module==='translation')return translation('editPaymentProject',row)
  if(row.module==='interpretation'){
    oralId.value=row.id
    await nextTick()
    return oral.value.open()
  }
  businessRow.value={id:row.id,module:row.module}
}
const ledgerActive=computed(()=>tab.value==='audit'||tab.value==='collection')
const complete=ref(false),loadedCount=ref(0),batchTotal=ref(0),ledgerClients=ref([])
const scopeKey=computed(()=>JSON.stringify([module.value,props.query,managerSelection.value]))
let controller,loadedScope
function closeLedger(done){if(receipts.value)receipts.value.close(done);else done()}
function incomingChanged(){emit('saved');void load()}
async function load(){
  controller?.abort()
  loadedScope=null
  if(!ledgerActive.value)return
  const request=controller=new AbortController()
  const key=scopeKey.value,params={...props.query,...managerSelection.value,module:module.value}
  loading.value=true;complete.value=false;page.value=1
  error.value=''
  sources.value=[]
  ledgerClients.value=[]
  const batches=new Map(),clients=new Map()
  try{
    let skip=0
    do{
      const data=await getLedgerCustomerPage({...params,skip,limit:skip?100:size.value},request.signal)
      if(request.signal.aborted||key!==scopeKey.value)return
      for(const client of data.clients||[])clients.set(client.id,client)
      ledgerClients.value=[...clients.values()]
      for(const {type,units} of data.sources){
        if(!batches.has(type))batches.set(type,new Map())
        for(const unit of units)batches.get(type).set(unit.id,unit)
      }
      sources.value=Array.from(batches,([type,units])=>({type,units:[...units.values()]}))
      skip=data.next_skip
      loadedCount.value=Math.min(skip,data.total);batchTotal.value=data.total
      loading.value=false
    }while(skip<batchTotal.value&&!request.signal.aborted)
    complete.value=true;loadedScope=key
  }catch(e){
    if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'台账加载失败')+'，统计不完整，请重新加载'
  }finally{if(!request.signal.aborted)loading.value=false}
}
function saved(){
  emit('saved')
  if(tab.value==='incoming')receipts.value?.refreshPayments()
  void load()
}
watch(module,load)
watch(canViewIncoming,allowed=>{if(!allowed&&tab.value==='incoming')tab.value='audit'})
watch(ledgerActive,active=>{
  if(!active){controller?.abort();return}
  if(loadedScope!==scopeKey.value)void load()
},{immediate:true})
usePrimaryManagerRefresh(load,()=>props.modelValue)
onBeforeUnmount(()=>{controller?.abort();clearTimeout(timer)})
</script>
<style scoped>
.ledger-subtotal{display:inline-block;margin-inline-end:1.5em}
.ledger-type{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
.ledger-type :deep(.el-button){margin-left:auto}
</style>
<style>.business-ledger-search{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:0 0 10px}.business-ledger-search .el-input{width:min(420px,100%)}.business-finance-ledger{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.business-finance-ledger>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.business-finance-ledger>.el-dialog__header,.business-finance-ledger>.el-dialog__footer{flex:none}.business-finance-ledger>.el-dialog__footer{border-top:1px solid var(--el-border-color)}</style>
