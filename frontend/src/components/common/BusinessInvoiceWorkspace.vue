<template>
  <DraggableFormDialog :model-value="modelValue" class="business-invoice-workspace" invoice-guidance width="min(1680px, calc(100vw - 32px))" top="4vh" append-to-body @update:model-value="emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="发票开具" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template #actions><div class="document-manager" @mousedown.stop><span>客户经理：</span><el-select v-model="manager.mode" aria-label="发票客户经理" @change="load"><el-option :label="'本人（'+selfName+'）'" value="self"/><el-option label="全部客户经理" value="all"/><el-option label="指定客户经理" value="name"/></el-select><FinanceManagerNameSelect :scope-key="module+'.invoice'" v-if="manager.mode==='name'" v-model="manager.name" @change="load"/></div></template></DialogFieldSearchHeader></template>
    <div ref="body">
      <el-tabs v-if="delegatedAllowed" v-model="workspaceTab"><el-tab-pane name="invoice" label="发票"/><el-tab-pane name="delegated" label="代开发票"/></el-tabs>
      <DelegatedInvoiceWorkspace v-if="delegatedAllowed&&workspaceTab==='delegated'" :module="module"/>
      <template v-else>
      <AppForm :model="filters" inline class="document-filter-bar" data-auto-draft="off" @submit.prevent="apply">
        <el-form-item label="账单月份"><el-date-picker v-model="filters.months" type="months" value-format="YYYY-MM" clearable placeholder="全部时间（可多选月份）" @change="apply"/></el-form-item>
        <el-form-item label="客户"><el-input v-model="filters.client" clearable placeholder="客户或子客户名称" @input="queue" @keyup.enter="apply"/></el-form-item>
        <el-form-item label="是否需发票"><el-select v-model="filters.required" clearable placeholder="全部开票需求" @change="apply"><el-option label="需" value="yes"/><el-option label="无需" value="no"/><el-option label="待判断" value="unknown"/></el-select></el-form-item>
        <el-form-item label="发票状态"><el-select v-model="filters.status" clearable placeholder="全部状态" @change="apply"><el-option v-for="option in invoiceStatusOptions" :key="option.value" v-bind="option"/></el-select></el-form-item>
        <el-form-item label="项目状态"><el-select v-model="filters.projectStatuses" multiple collapse-tags collapse-tags-tooltip clearable placeholder="全部项目状态" aria-label="发票项目状态" @change="apply"><el-option v-for="option in projectStatusOptions" :key="option.value" :label="option.label" :value="option.value"/></el-select></el-form-item>
        <el-form-item><el-popover trigger="click" placement="bottom-start" title="客户筛选" :width="350"><template #reference><el-button :type="filters.clients.length?'primary':undefined">客户筛选{{filters.clients.length?'（'+filters.clients.length+'）':''}}</el-button></template><el-select v-model="filters.clients" multiple filterable clearable aria-label="选择开票客户" :filter-method="value=>clientKeyword=value" style="width:100%" @change="apply"><el-option v-for="client in clientOptions" :key="client.key" :value="client.key" :label="client.label"/></el-select></el-popover><el-button :type="filters.statementMode==='include'?'primary':undefined" :aria-pressed="filters.statementMode==='include'" @click="toggleStatement('include')">对账单客户</el-button><el-button :type="filters.statementMode==='exclude'?'primary':undefined" :aria-pressed="filters.statementMode==='exclude'" @click="toggleStatement('exclude')">排除对账单客户</el-button><el-button @click="apply">查询</el-button><el-button @click="reset">重置</el-button></el-form-item>
      </AppForm>
      <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重新加载</el-button></el-alert>
      <p class="document-summary">匹配 {{matchedCount}} 个项目</p>
      <el-input v-model="filters.keyword" class="document-keyword" clearable placeholder="搜索订单号、项目名称" aria-label="搜索开票项目" @input="queue" @keyup.enter="apply"/>
      <div class="document-actions"><el-button v-if="canWrite" type="primary" :disabled="loading||!selected.length||selected.length>500" @click="openRequest">开票需求</el-button><span v-if="selected.length">已选 {{selected.length}} 个项目</span><el-button v-if="hasChildren" class="document-tree-toggle" :type="expanded?'primary':undefined" :plain="expanded" :aria-pressed="expanded" @click="expanded=!expanded">{{expanded?'折叠子订单/子编号':'展开子订单/子编号'}}</el-button></div>
      <el-table ref="table" v-loading="loading" data-manual-tree-tools="true" :data="pagedRows" row-key="id" border max-height="510" :expand-row-keys="expanded?expandedKeys:[]" @selection-change="selected=$event" @sort-change="sort=$event">
        <el-table-column v-if="canWrite" type="selection" width="46" :selectable="canSelectInvoiceRow"/>
        <el-table-column prop="order_no" label="订单号" min-width="180"/>
        <el-table-column label="账单月份／账期" min-width="220"><template #default="{row}"><ProjectBillingPeriods :value="row" :module="module" :editable="canWrite" @saved="load"/></template></el-table-column><el-table-column prop="project_name" label="项目名称" min-width="250" show-overflow-tooltip/>
        <el-table-column prop="client_name" label="客户简称" min-width="200" sortable="custom"><template #default="{row}"><ClientManagementLink :value="row.client_name||row.client_short_name" :row="row" show-sub-client/></template></el-table-column>
        <el-table-column prop="client_manager_name" label="客户经理" min-width="135" sortable="custom"><template #default="{row}">{{documentManager(row)||'未分配'}}</template></el-table-column>
        <el-table-column label="是否需发票" min-width="130"><template #default="{row}">{{invoiceRequired(row)==null?'待判断':invoiceRequired(row)?'需':'无需'}}<small v-if="row.billed_by_parent">随母订单结算</small></template></el-table-column>
        <el-table-column label="发票状态" min-width="120"><template #default="{row}">{{invoiceRequired(row)===false?'无需':invoiceStatusOptions.find(item=>item.value===invoiceState(row))?.label||'未开票'}}</template></el-table-column>
        <el-table-column label="含税开票金额" min-width="165"><template #default="{row}">{{money(row.totals_incl_tax)}}</template></el-table-column>
        <el-table-column label="操作" fixed="right" width="110"><template #default="{row}"><el-button link type="primary" @click="detailId=row.billing_root_id||row.id">开具</el-button></template></el-table-column>
      </el-table>
      <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10,20,50]" :total="filteredRows.length" layout="total, sizes, prev, pager, next" @change="clearSelection"/>
      </template>
    </div>
    <template #footer><el-button @click="emit('update:modelValue',false)">关闭</el-button></template>
  </DraggableFormDialog>
  <InvoiceDetail v-if="detailId" :model-value="true" :project-id="detailId" :module="module" :can-write="canWrite" @update:model-value="value=>{if(!value)detailId=''}" @saved="saved"/>
  <BusinessInvoiceRequestDialog v-if="requestVisible" v-model="requestVisible" :module="module" :project-id="requestIds[0]" :project-ids="requestIds" @saved="saved"/>
</template>

<script setup>
import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'

import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import DelegatedInvoiceWorkspace from './DelegatedInvoiceWorkspace.vue'
import {useDelegatedInvoiceAccess} from '@/composables/useDelegatedInvoiceAccess'
import {formatFinanceMoney} from '@/utils/financeAmountDisplay'
import {computed,defineAsyncComponent,nextTick,onBeforeUnmount,reactive,ref,watch} from 'vue'
import api from '@/api'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {getProjectStatusOptions} from '@/utils/projectStatus'
import {defaultInterpretationStatementStatuses} from '@/utils/interpretationStatementStatuses'
import {invoiceStatusOptions} from '@/utils/documentRequirements'
import {matchesSearchFields} from '@/utils/searchMatching'
import {canSelectInvoiceRow,documentClients,documentClientFields,documentManager,filterDocumentRows,flattenDocumentRows,invoiceRequired,invoiceState} from '@/utils/businessDocumentWorkspace'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import AppForm from './AppForm.vue'
import ClientManagementLink from './ClientManagementLink.vue'
import FinanceManagerNameSelect from './FinanceManagerNameSelect.vue'
import BusinessInvoiceRequestDialog from './BusinessInvoiceRequestDialog.vue'
const InvoiceDetail=defineAsyncComponent(()=>import('./InterpretationInvoiceDialog.vue'))
const props=defineProps({modelValue:Boolean,module:{type:String,required:true},query:{type:Object,default:()=>({})}})
const emit=defineEmits(['update:modelValue','saved'])
const workspaceTab=ref('invoice'),delegatedAllowed=useDelegatedInvoiceAccess(()=>props.modelValue)
watch(()=>props.modelValue,()=>workspaceTab.value='invoice')
const body=ref(),table=ref(),rows=ref([]),loading=ref(false),error=ref(''),selected=ref([]),page=ref(1),pageSize=ref(20),expanded=ref(true),detailId=ref(''),requestVisible=ref(false),requestIds=ref([]),clientKeyword=ref(''),sort=ref({})
const canWrite=hasPermission('projects:write'),selfName=localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前用户'
const manager=reactive({mode:props.query.client_manager?'name':props.query.only_mine===false?'all':'self',name:props.query.client_manager||''})
const projectStatusOptions=computed(()=>getProjectStatusOptions(props.module))
const defaultProjectStatuses=()=>props.module==='interpretation'?defaultInterpretationStatementStatuses():[]
const filters=reactive({projectStatuses:defaultProjectStatuses(),months:[],client:'',required:'',status:'',clients:[],statementMode:'',keyword:''}),applied=ref({...filters})
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const clientOptions=computed(()=>documentClients(rows.value).filter(row=>matchesSearchFields([row.label],clientKeyword.value)))
const filteredRows=computed(()=>{const result=filterDocumentRows(rows.value,applied.value,{invoice:true,module:props.module});if(sort.value.order){const key=sort.value.prop,direction=sort.value.order==='ascending'?1:-1;result.sort((a,b)=>String(key==='client_manager_name'?documentManager(a):a[key]||a.client_short_name||'').localeCompare(String(key==='client_manager_name'?documentManager(b):b[key]||b.client_short_name||''),'zh-CN',{numeric:true})*direction)}return result})
const pagedRows=computed(()=>filteredRows.value.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
const matchedCount=computed(()=>flattenDocumentRows(filteredRows.value).filter(row=>row._documentMatch).length)
const expandedKeys=computed(()=>flattenDocumentRows(pagedRows.value).filter(row=>row.children?.length).map(row=>row.id))
const hasChildren=computed(()=>rows.value.some(row=>row.children?.length))
const money=value=>formatFinanceMoney(value,props.module)
let controller,timer,sequence=0
function clearSelection(){selected.value=[];table.value?.clearSelection()}
function apply(){clearTimeout(timer);applied.value=JSON.parse(JSON.stringify(filters));page.value=1;void nextTick(clearSelection)}
function queue(){clearTimeout(timer);if(!filters.client.trim()&&!filters.keyword.trim())apply();else timer=setTimeout(apply,400)}
function toggleStatement(mode){filters.statementMode=filters.statementMode===mode?'':mode;apply()}
function reset(){Object.assign(filters,{projectStatuses:defaultProjectStatuses(),months:[],client:'',required:'',status:'',clients:[],statementMode:'',keyword:''});apply()}
function openRequest(){requestIds.value=selected.value.filter(canSelectInvoiceRow).map(row=>row.id);if(requestIds.value.length)requestVisible.value=true}
async function load(){
  controller?.abort();const request=controller=new AbortController(),seq=++sequence;loading.value=true;error.value='';clearSelection()
  try{const values=[];let skip=0,total=0;const limit=props.module==='interpretation'?100:1000;do{const data=await api.get(props.module==='interpretation'?'/interpretation-customer-finance/page':`/business-finance/${props.module}/page`,{params:{...props.query,only_mine:manager.mode==='self',client_manager:manager.mode==='name'?manager.name:'',skip,limit},signal:request.signal});values.push(...data.items);total=data.total;skip+=limit}while(skip<total&&seq===sequence);if(seq===sequence){rows.value=values;page.value=1}}
  catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'发票项目加载失败')}
  finally{if(seq===sequence)loading.value=false}
}
function saved(){emit('saved');void load()}
watch(()=>props.module,()=>{filters.projectStatuses=defaultProjectStatuses();apply()})
watch(()=>[props.modelValue,props.module],([opened])=>{if(opened){clearFieldSearch();void load()}else controller?.abort()},{immediate:true})
onBeforeUnmount(()=>{sequence++;controller?.abort();clearTimeout(timer)})
usePrimaryManagerRefresh(load,()=>props.modelValue)
</script>

<style scoped>
.document-manager{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:14px;font-weight:400}.document-manager>.el-select{width:200px}.document-manager>.finance-manager-name-select{width:210px}.document-filter-bar{margin-top:12px}.document-filter-bar :deep(.el-input),.document-filter-bar :deep(.el-select){width:190px}.document-filter-bar :deep(.el-date-editor){width:260px}.document-summary{margin:4px 0 12px;color:var(--el-text-color-secondary);font-size:13px}.document-keyword{max-width:330px;margin-bottom:12px}.document-actions{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:0 0 12px}.document-tree-toggle{margin-left:auto}.el-table small{display:block;color:var(--el-text-color-secondary)}.el-pagination{margin-top:14px}
:global(.business-invoice-workspace){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.business-invoice-workspace>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.business-invoice-workspace>.el-dialog__header),:global(.business-invoice-workspace>.el-dialog__footer){flex:none}:global(.business-invoice-workspace>.el-dialog__footer){border-top:1px solid var(--el-border-color)}
@media(max-width:650px){.document-filter-bar :deep(.el-form-item){display:flex;margin-right:0}.document-filter-bar :deep(.el-form-item__content){min-width:0}.document-filter-bar :deep(.el-input),.document-filter-bar :deep(.el-select),.document-filter-bar :deep(.el-date-editor){width:100%}.document-manager>.el-select{width:180px}}
</style>
