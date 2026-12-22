<template>
  <section class="finance-process-query">
    <AppForm :model="filters" inline data-auto-draft="off" @submit.prevent="load">
      <el-form-item>
        <FinanceManagerFilterButton v-model="localManagerQuery" :scope-key="module+'.process'" @change="load"/>
        <el-button v-if="managerOverride" link @click="managerOverride=null;load()">沿用当前经理范围</el-button>
      </el-form-item>
      <el-form-item label="客户简称／项目"><el-input v-model="filters.keyword" clearable placeholder="客户简称、订单号或项目名称" @input="queue" @keyup.enter="apply"/></el-form-item>
      <el-form-item :label="module==='recruitment'?'人数':'工作量'"><el-select style="width:130px" v-model="filters.workload" clearable placeholder="全部"><el-option label="已填写" value="filled"/><el-option label="未填写" value="missing"/></el-select></el-form-item><el-form-item label="单价"><el-select style="width:130px" v-model="filters.price" clearable placeholder="全部"><el-option label="含税已填" value="incl_tax"/><el-option label="不含税已填" value="excl_tax"/><el-option label="全部已填" value="both"/><el-option label="未填写" value="missing"/></el-select></el-form-item><el-form-item label="有效对账单"><el-select style="width:240px" v-model="filters.statement" clearable placeholder="全部"><el-option label="需对账单且已有有效单" value="present"/><el-option label="需对账单但尚无有效单" value="missing"/><el-option label="无需对账单" value="not_required"/></el-select></el-form-item><el-form-item label="账单月份"><el-date-picker v-model="filters.months" type="months" value-format="YYYY-MM" clearable/></el-form-item>
      <el-form-item><AdvancedFilterPopover v-model:visible="advancedVisible" :count="advancedCount" popper-class="finance-process-advanced-popper" @clear="clearAdvanced"><div class="finance-process-advanced"><el-form-item label="选用计量单位"><el-select v-model="filters.unitConsistency" clearable placeholder="全部" style="width:155px"><el-option label="完全不符" value="none"/><el-option label="部分相符" value="partial"/><el-option label="全部相符" value="same"/></el-select></el-form-item><el-form-item label="同级统计口径"><el-select v-model="filters.statisticsConsistency" clearable placeholder="全部" style="width:155px"><el-option label="完全不符" value="none"/><el-option label="部分相符" value="partial"/><el-option label="全部相符" value="same"/></el-select></el-form-item><el-form-item label="翻译方向"><el-select v-model="filters.direction" clearable placeholder="全部" style="width:130px"><el-option label="已填写" value="filled"/><el-option label="未填写" value="missing"/></el-select></el-form-item><el-form-item v-for="field in requirementFilters" :key="field.key" :label="field.label"><el-select v-model="filters[field.key]" clearable placeholder="全部" style="width:130px"><el-option label="已填写" value="filled"/><el-option label="未填写" value="missing"/></el-select></el-form-item></div></AdvancedFilterPopover><el-button @click="load">查询</el-button><el-button @click="reset">重置</el-button></el-form-item>
    </AppForm>
    <el-alert v-if="error" type="error" :title="error" :closable="false"/>
    <el-alert v-if="progressError" type="warning" :title="progressError" :closable="false"/>
    <p v-if="pending">正在加载{{pending}}，下方仅统计已加载项目。</p>
    <p>匹配 {{matched.length}} 个项目。<el-button link @click="filters.workload='missing';apply()">未填{{module==='recruitment'?'人数':'工作量'}} {{processed.filter(row=>!row.completion.workload).length}} 项</el-button><el-button link @click="filters.price='missing';apply()">未填单价 {{processed.filter(row=>!row.completion.price).length}} 项</el-button></p>
    <el-table ref="processTable" v-loading="loading" :data="pageRows" :cell-style="cellBorder" @expand-change="expandRow" @sort-change="changeColumnSort" border row-key="id">
      <el-table-column type="index" label="序号" width="65" align="center" fixed="left" :index="index=>(page-1)*unifiedPageSize+index+1"/>
      <el-table-column v-if="module==='all'" label="项目类型" width="100"><template #default="{row}">{{ledgerTypes[row.module]}}</template></el-table-column>
      <el-table-column v-for="column in processColumns"  :key="column.key" :prop="column.key" :label="column.label" :min-width="column.width" sortable="custom">
        <template #header><ConfiguredColumnHeaderFilter :definition="columnDefinition(column)" :model-value="columnFilterDraft[column.key]" @update:model-value="value=>changeColumnFilter(column.key,value)" @change="applyColumnFilters" /></template>
        <template #default="{row}">
          <template v-if="['order_no','project_name','client_name','manager_name'].includes(column.key)">
            {{row[column.key]||'-'}}<FinancePageSplitHint v-if="column.key==='order_no'" :row="row" />
          </template>
          <template v-else-if="column.key==='boards'"><span v-if="!row.statement_required">无需对账单</span><span v-else-if="!row.statement_known">待核对</span><el-button v-else-if="!row.boards.length" link type="warning" @click="emit('statement',row)">尚无有效对账单 · 打开</el-button><el-button v-for="(board,index) in row.boards" :key="board.id||board.boardId||index" link type="primary" @click="emit('statement',{...row,statementBoardId:board.id||board.boardId})">{{board.number||board.boardName||board.name||'有效对账单 '+(index+1)}}</el-button></template>
          <template v-else><FinanceProcessCompletionCell :module="row.module" :row="row" :field="column.key" @price="emit('price',$event)"/><FinanceWorkloadConsistencyCell v-if="column.key==='workload'" :module="row.module" :row="row" @price="emit('price',$event)"/></template>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right"><template #default="{row}"><el-button v-if="(row.effective_settlement_mode||row.settlement_mode||row.paymentMethod)==='special'" link @click="emit('statement',{...row,auditStatementMode:'special'})">特殊结算</el-button><el-button v-else link @click="emit('price',row)">价格与付款</el-button></template></el-table-column>
    </el-table><el-pagination :page-sizes="[10,20,50]" v-model:current-page="page" :total="matched.length" v-model:page-size="unifiedPageSize" @size-change="page=1" layout="sizes, total,prev,pager,next"/>
  </section>
</template>
<script setup>
import {ledgerTypes,selectedModules} from '@/utils/ledgerTypes'
import FinancePageSplitHint from './FinancePageSplitHint.vue'
import ConfiguredColumnHeaderFilter from './ConfiguredColumnHeaderFilter.vue'
import {financeProcessColumns,financeProcessFieldValue,arrangeFinanceProcessRows} from '@/utils/financeProcessTable'
import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'
import {financeCustomerCellBorder} from '@/utils/financeCustomerBorders'

import {ref as paginationRef} from 'vue'
const unifiedPageSize=paginationRef(20)

import {computed,onBeforeUnmount,onMounted,reactive,ref,watch} from 'vue'
import api from '@/api'
import {getCustomerFinancePage} from '@/api/translationCustomerFinance'
import {normalizeFinanceProcessRows,financeProcessSearchFields,financeWorkloadMatch,financeProcessPriceMatch} from '@/utils/financeProcessStatus'
import {matchesSearchFields} from '@/utils/searchMatching'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {financeClientShortName} from '@/utils/financeClientShortName'
import AppForm from './AppForm.vue'
import AdvancedFilterPopover from './AdvancedFilterPopover.vue'
import FinanceWorkloadConsistencyCell from './FinanceWorkloadConsistencyCell.vue'
import FinanceProcessCompletionCell from './FinanceProcessCompletionCell.vue'
import FinanceManagerFilterButton from './FinanceManagerFilterButton.vue'
const props=defineProps({module:{type:String,default:'translation'},query:{type:Object,default:()=>({})}})
const managerOverride=ref(null)
const localManagerQuery=computed({
  get:()=>managerOverride.value||props.query,
  set:value=>{managerOverride.value=value},
})
const scopedParams=()=>managerOverride.value?{...props.query,...managerOverride.value,fixed_manager_name:undefined}:props.query

const emit=defineEmits(['price','statement'])
const requirementFilters=[{key:'quotation',label:'报价单需求'},{key:'statementRequirement',label:'对账单需求'},{key:'tax',label:'发票（是否含税）'}]
const advancedVisible=ref(false)
const advancedKeys=['unitConsistency','statisticsConsistency','direction',...requirementFilters.map(field=>field.key)]
const advancedCount=computed(()=>advancedKeys.filter(key=>!!filters[key]).length)
const filters=reactive({keyword:'',workload:'',price:'',statement:'',unitConsistency:'',statisticsConsistency:'',direction:'',quotation:'',statementRequirement:'',tax:'',months:[]}),rows=ref([]),loading=ref(false),error=ref(''),progressError=ref(''),page=ref(1),keyword=ref('')
const processColumns=computed(()=>financeProcessColumns.map(column=>column.key==='workload'&&props.module==='recruitment'?{...column,label:'人数填写'}:column))
const processed=computed(()=>rows.value.flatMap(({values,module,known,documents})=>
  normalizeFinanceProcessRows(values.filter(row=>!row.billed_by_parent),module,row=>({
    ...row,module,client_name:financeClientShortName(row),
    statement_required:module==='translation'?(row.statementRequired??row.statement_required)===true:row.payload?.settlement?.statement_required!==false,
    statement_known:module==='translation'?Array.isArray(row.statementStatus??row.statement_status):known,
    boards:module==='translation'?(row.statementStatus??row.statement_status??[]):documents.filter(board=>board.status==='active'&&board.project_ids.includes(row.billing_root_id||row.rootId||row.id))
  }))))
const baseMatched=computed(()=>processed.value.filter(row=>matchesSearchFields(financeProcessSearchFields(row),keyword.value)&&(!filters.months.length||filters.months.includes(row.billing_month))&&financeWorkloadMatch(row,'units',filters.unitConsistency)&&financeWorkloadMatch(row,'statistics',filters.statisticsConsistency)&&requirementFilters.every(field=>!filters[field.key]||row.requirements[field.key]===(filters[field.key]==='filled'))&&(!filters.direction||row.directionFilled===(filters.direction==='filled'))&&(!filters.workload||row.completion.workload===(filters.workload==='filled'))&&financeProcessPriceMatch(row,row.module,filters.price)&&(!filters.statement||(filters.statement==='not_required'?!row.statement_required:row.statement_required&&row.statement_known&&(row.boards.length>0)===(filters.statement==='present')))))
const processTable=ref(),columnFilters=reactive({}),columnFilterDraft=reactive({}),columnSort=ref({});let columnTimer
const matched=computed(()=>arrangeFinanceProcessRows(baseMatched.value,columnFilters,columnSort.value))
function columnDefinition(column){if(['order_no','project_name','client_name','manager_name','boards'].includes(column.key))return {...column,type:'text'};const values=new Set();const visit=rows=>rows.forEach(row=>{values.add(financeProcessFieldValue(row,column.key));visit(row.children||[])});visit(processed.value);return {...column,type:'select',multiple:true,options:[...values].sort().map(value=>({label:value,value}))}}
function applyColumnFilters(){clearTimeout(columnTimer);Object.assign(columnFilters,columnFilterDraft);page.value=1}
function changeColumnFilter(key,value){columnFilterDraft[key]=value;clearTimeout(columnTimer);const apply=applyColumnFilters;if(typeof value==='string'&&value.trim())columnTimer=setTimeout(apply,400);else apply()}
function changeColumnSort(value){columnSort.value={prop:value.prop,order:value.order};page.value=1}
const pageRows=computed(()=>matched.value.slice((page.value-1)*unifiedPageSize.value,page.value*unifiedPageSize.value))
const expandedRows=ref(new Set())
function expandRow(row,expanded){const ids=new Set(expandedRows.value);if(expanded)ids.add(row.id);else ids.delete(row.id);expandedRows.value=ids}
const visibleRows=computed(()=>{const result=[];function visit(row){result.push(row);if(expandedRows.value.has(row.id))for(const child of row.children||[])visit(child)}for(const row of pageRows.value)visit(row);return result})
const rowPositions=computed(()=>new Map(visibleRows.value.map((row,index)=>[row.id,index])))
function cellBorder({row}){return financeCustomerCellBorder(visibleRows.value,rowPositions.value.get(row.id)??0)}
let controller,sequence=0,timer
function apply(){keyword.value=filters.keyword;page.value=1}
function queue(){clearTimeout(timer);if(!filters.keyword.trim())apply();else timer=setTimeout(apply,400)}
function clearAdvanced(){for(const key of advancedKeys)filters[key]='';apply()}
function reset(){managerOverride.value=null;clearTimeout(columnTimer);for(const key of Object.keys(columnFilters))delete columnFilters[key];for(const key of Object.keys(columnFilterDraft))delete columnFilterDraft[key];columnSort.value={};processTable.value?.clearSort();Object.assign(filters,{keyword:'',workload:'',price:'',statement:'',months:[]});advancedVisible.value=false;clearAdvanced();void load()}
watch(()=>[filters.workload,filters.price,filters.statement,filters.unitConsistency,filters.statisticsConsistency,filters.direction,filters.quotation,filters.statementRequirement,filters.tax,JSON.stringify(filters.months)],()=>page.value=1)
const pending=ref('')
async function loadModule(module,params,signal,publish){
  const values=[],documents=[]
  for(let skip=0;!signal.aborted;){
    const limit=skip?100:Math.min(100,unifiedPageSize.value||20)
    const query={...params,skip,limit}
    const data=module==='translation'
      ?await getCustomerFinancePage({...query,load_stage:'process',group_clients:false,expand_all_orders:true},{signal})
      :await api.get(module==='interpretation'?'/interpretation-customer-finance/page':'/business-finance/'+module+'/page',{params:query,paramsSerializer:{indexes:null},signal,timeout:60000})
    values.push(...data.items)
    skip+=limit
    if(!data.items.length||skip>=data.total)break
    publish({module,values:[...values],known:module==='translation',documents:[]})
  }
  if(module!=='translation'){
    const clients=[...new Set(values.map(row=>row.client_id).filter(Boolean))]
    try{
      for(let i=0;i<clients.length&&!signal.aborted;i+=100){
        const data=await api.get('/business-finance/document-workspace/'+module+'/progress',{params:{client_ids:clients.slice(i,i+100)},paramsSerializer:{indexes:null},signal,timeout:60000})
        if(data.warning_client_ids?.length)throw Error('部分历史账单不完整')
        documents.push(...data.documents)
      }
    }catch{return {module,values,known:false,documents:[]}}
  }
  return {module,values,known:true,documents}
}
async function load(){
  controller?.abort()
  const request=controller=new AbortController(),current=++sequence
  loading.value=true
  error.value=progressError.value=''
  rows.value=[]
  apply()
  const types=selectedModules(props.module),waiting=new Set(types),results=new Map()
  const update=()=>{pending.value=[...waiting].map(t=>ledgerTypes[t]).join('、')}
  update()
  function publish(result){
    if(current!==sequence||request.signal.aborted)return
    results.set(result.module,result)
    rows.value=types.filter(type=>results.has(type)).map(type=>results.get(type))
    if(result.values.length)loading.value=false
  }
  const responses=await Promise.allSettled(types.map(async type=>{
    try{publish(await loadModule(type,scopedParams(),request.signal,publish))}
    finally{if(current===sequence){waiting.delete(type);update()}}
  }))
  if(current!==sequence||request.signal.aborted)return
  loading.value=false
  const failed=types.filter((_,i)=>responses[i].status==='rejected')
  if(failed.length)error.value=failed.map(t=>ledgerTypes[t]).join('、')+'加载失败，统计不完整。'+getLocalizedErrorMessage(responses[types.indexOf(failed[0])].reason,'请重新查询')
  if(rows.value.some(r=>!r.known))progressError.value='部分有效对账单尚未核对，请重新查询'
}
watch(()=>[props.module,JSON.stringify(props.query)],()=>{managerOverride.value=null;void load()},{immediate:true})
const refreshEvents=['translation-word-count-saved','translation-statements-changed','customer-order-finance-saved','invoice-parties-changed']
function refreshSaved(){void load()}
onMounted(()=>refreshEvents.forEach(event=>window.addEventListener(event,refreshSaved)))
defineExpose({reload:load})
onBeforeUnmount(()=>{sequence++;controller?.abort();clearTimeout(timer);clearTimeout(columnTimer);refreshEvents.forEach(event=>window.removeEventListener(event,refreshSaved))})
usePrimaryManagerRefresh(load)
</script>
<style scoped>.finance-process-query{min-width:0}.el-pagination{margin-top:12px}.finance-process-query :deep(.el-table__cell .el-button){white-space:normal}p{font-size:12px;color:var(--el-text-color-secondary)}</style>

<style>.finance-process-advanced{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}.finance-process-advanced .el-form-item{margin:0;display:block}.finance-process-advanced .el-form-item__label{display:block;float:none}.finance-process-advanced .el-select{width:100%!important}</style>
