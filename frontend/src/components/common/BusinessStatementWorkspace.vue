<template>
  <component :class="{'business-statement-embedded':embedded}" :is="embedded?'section':DraggableFormDialog" :model-value="modelValue" class="business-statement-workspace" width="min(1550px, calc(100vw - 32px))" top="4vh" append-to-body @update:model-value="emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="special?'特殊结算':'对账单'" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template #actions><div class="statement-manager" @mousedown.stop><FinanceManagerFilterButton v-model="managerSelection" :scope-key="module+(special?'.special':'.statement')" @change="load"/><FinanceWindowManagers hide-owner :rows="rows"/></div></template></DialogFieldSearchHeader></template>
    <div ref="body" v-loading="loading||saving">
      <AppForm :model="filters" inline class="statement-client-filters" data-auto-draft="off" @submit.prevent="apply">
        <el-form-item label="账单月份"><el-date-picker v-model="filters.months" type="months" value-format="YYYY-MM" :clearable="false" @change="apply"/></el-form-item>

        <el-form-item label="客户分类"><StatementClassificationControls :hint="special?'特殊结算独立保存；可多次制作，单内金额与备注调整不回写项目收费。非特殊结算项目请先在价格与付款中调整结算模式。':'可拖动客户在两栏之间调整对账单需求，保存后自动同步对应客户或子客户的结算设置。'"><el-radio-group v-model="filters.kind"><el-radio-button value="required">{{special?'特殊结算客户':'需对账单客户'}}</el-radio-button><el-radio-button value="optional">{{special?'非特殊结算客户':'无需对账单客户'}}</el-radio-button><el-radio-button value="both">并列打开</el-radio-button></el-radio-group><el-button @click="reset">重置</el-button></StatementClassificationControls></el-form-item>
        <el-form-item :label="special?'特殊结算进度':'对账单进度'"><el-select v-model="filters.progress" clearable placeholder="全部进度"><el-option label="未开始" value="not_started"/><el-option label="部分完成" value="partial"/><el-option label="全部完成" value="completed"/></el-select></el-form-item>
        <el-form-item label="展示方式"><el-radio-group v-model="filters.layout"><el-radio-button value="month">月份 → 客户</el-radio-button><el-radio-button value="client">客户 → 月份</el-radio-button></el-radio-group></el-form-item>
        <el-form-item><el-button @click="apply">查询</el-button></el-form-item>
      </AppForm>
      <el-input v-model="filters.client" clearable placeholder="搜索客户、子客户、订单号或项目名称" class="statement-client-search" @input="queue" @keyup.enter="apply"/>
      <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重新加载</el-button></el-alert>
      <el-alert v-if="progressError" :title="progressError" type="warning" :closable="false"><el-button link @click="load">重新核对账单进度</el-button></el-alert>
      <p v-if="progressLoading" role="status">客户列表已加载，正在核对账单生成进度…</p>
      <div class="statement-client-panes" :class="{'is-split':filters.kind==='both'}">
        <section v-for="required in visibleKinds" :key="String(required)" class="statement-client-pane" @dragover.prevent @drop.prevent="dropClient($event,required)">
          <header><strong>{{special?(required?'特殊结算客户':'非特殊结算客户'):(required?'需对账单客户':'无需对账单客户')}} · {{groups.filter(group=>group.required===required).length}}</strong><div><el-button link @click="expanded=groups.filter(group=>group.required===required).map(group=>group.key)">全部展开</el-button><el-button link @click="expanded=[]">全部收起</el-button></div></header>
          <el-empty v-if="!groups.some(group=>group.required===required)&&!loading" description="当前月份没有匹配客户" :image-size="65"/>
          <el-collapse v-model="expanded">
            <el-collapse-item v-for="group in groups.filter(group=>group.required===required)" :key="group.key" :name="group.key">
              <template #title><div class="statement-client-title" :draggable="canWrite&&!special" @dragstart="startDrag($event,group)"><strong>{{group.name}}</strong><span v-if="group.month">{{group.month}}</span><el-tag size="small" :type="group.progress==='completed'?'success':'info'">{{progressLabel(group.progress)}}</el-tag><el-button v-if="!special||required" size="small" :disabled="!group.clientId" @mousedown.stop @keydown.stop @dragstart.prevent.stop @click.stop="openGroupInvoice(group)">发票</el-button><small>{{group.items.length}} 个项目 · 客户经理：{{group.managers.join('、')||'未分配'}}</small></div></template>
              <div class="statement-client-actions"><span>项目金额：{{formatFinanceMoney(group.amounts,module,'待填写',group.clientId)}}</span></div>
              <CustomerStatementSubClientWorkspaces v-if="!special" :client="subClientWorkspace(group)" :month="group.month" :manager-query="effectiveManagerQuery"><template #workspace="{child}"><StatementDetail :model-value="true" embedded :module="module" :project-id="child.scope.id" :projects="child.items" :query="effectiveManagerQuery" initial-mode="sub_client" :initial-months="group.month?[group.month]:filters.months" @saved="saved(group)" @payment-state="value=>{paymentStates[group.key+':'+child.id]=value;emitPaymentState()}"/></template></CustomerStatementSubClientWorkspaces><section v-for="scope in statementScopes(group).filter(item=>special||item.settlement_mode!=='sub_client')" :key="scope.id+':'+scope.settlement_mode" class="statement-inline-scope"><h4 v-if="statementScopes(group).length>1">{{scope.dispatch_cycle?scope.dispatch_cycle.months+'个月付款':modes[scope.settlement_mode]}}<template v-if="scope.settlement_mode==='individual'"> · {{scope.order_no}}</template></h4><StatementDetail :model-value="true" embedded :module="module" :project-id="scope.id" :projects="group.items" :query="effectiveManagerQuery" :initial-project-statuses="filters.statuses" :initial-mode="special?'special':scope.settlement_mode" :initial-months="group.month?[group.month]:filters.months" @saved="saved(group)" @payment-state="value=>{paymentStates[group.key]=value;emitPaymentState()}"><template #client-actions><el-button v-if="!special&&canWrite" link :disabled="saving" @click="moveClient(group,!required)">{{required?'移至无需对账单':'移至需对账单'}}</el-button></template></StatementDetail></section>
            </el-collapse-item>
          </el-collapse>
        </section>
      </div>
    </div>
    <template #footer><el-button @click="load">重新加载</el-button><el-button @click="emit('update:modelValue',false)">关闭</el-button></template>
  </component>
  <FinanceInvoiceWorkspace v-if="invoiceFilter" :model-value="true" :module="module" :query="effectiveManagerQuery" :statement-filter="invoiceFilter" @update:model-value="value=>{if(!value)invoiceFilter=null}" @saved="load"/>
  <StatementDetail v-if="target" :model-value="true" :module="module" :project-id="target.id" :projects="[target]" :query="effectiveManagerQuery" :initial-project-statuses="filters.statuses" :initial-mode="special?'special':undefined" :initial-months="targetMonths" @update:model-value="value=>{if(!value)target=null}" @saved="saved"/>
</template>

<script setup>
import {financeManagerSelection} from '@/utils/financeManagerSelection'
import FinanceWindowManagers from './FinanceWindowManagers.vue'
import FinanceManagerFilterButton from './FinanceManagerFilterButton.vue'

import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'

import CustomerStatementSubClientWorkspaces from './CustomerStatementSubClientWorkspaces.vue'
import StatementClassificationControls from './StatementClassificationControls.vue'
import {formatFinanceMoney} from '@/utils/financeAmountDisplay'
import {computed,defineAsyncComponent,onBeforeUnmount,reactive,ref,watch} from 'vue'
import api from '@/api'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {hasPermission} from '@/utils/permission'
import {businessDateTimeInputValue} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {matchesSearchFields} from '@/utils/searchMatching'
import {translationSettlementModeLabels as modes} from '@/utils/settlementModes'
import {getProjectStatusLabel} from '@/utils/projectStatus'
import {defaultInterpretationStatementStatuses,interpretationStatementStatusOptions,matchesInterpretationStatementStatus} from '@/utils/interpretationStatementStatuses'
import {documentClientFields,documentManager,flattenDocumentRows} from '@/utils/businessDocumentWorkspace'
import {quotationLineCents,quotationMoney} from '@/utils/quotation'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import AppForm from './AppForm.vue'
import FinanceManagerNameSelect from './FinanceManagerNameSelect.vue'
import FinanceNoteCell from './FinanceNoteCell.vue'
const FinanceInvoiceWorkspace=defineAsyncComponent(()=>import('./FinanceInvoiceWorkspace.vue'))
const invoiceFilter=ref(null)
function openGroupInvoice(group){
  invoiceFilter.value={clientId:group.clientId,name:group.name,months:group.month?[group.month]:[...filters.months]}
}
const StatementDetail=defineAsyncComponent(()=>import('./InterpretationStatementDialog.vue'))
const props=defineProps({modelValue:Boolean,module:{type:String,required:true},query:{type:Object,default:()=>({})},initialMode:String,embedded:Boolean})
const emit=defineEmits(['manager-rows','update:modelValue','saved','payment-state','invoice'])
const body=ref(),rows=ref([]),documents=ref([]),progressReady=ref(false),loading=ref(false),saving=ref(false),error=ref(''),expanded=ref([]),target=ref(null),targetMonths=ref([])
const progressLoading=ref(false),progressError=ref('')
const canWrite=hasPermission('projects:write'),selfName=localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前用户',special=computed(()=>props.initialMode==='special')
const managerSelection=ref(financeManagerSelection(props.query))
const effectiveManagerQuery=computed(()=>({...props.query,...(props.embedded?{}:managerSelection.value)}))
const manager=reactive({mode:props.query.client_manager?'name':props.query.only_mine===false?'all':'self',name:props.query.client_manager||''})
const filters=reactive({months:[props.query.month||businessDateTimeInputValue().slice(0,7)],kind:'required',layout:'month',progress:'',client:'',statuses:[]}),keyword=ref('')
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const visibleKinds=computed(()=>filters.kind==='both'?[true,false]:[filters.kind==='required'])
const progressLabel=value=>({not_started:'未开始',partial:'部分完成',completed:'全部完成',unknown:'待核对'}[value])
const groups=computed(()=>{
  const result=new Map()
  for(const row of flattenDocumentRows(rows.value).filter(row=>!row.dispatch_cycle?.is_parent&&!row.billed_by_parent&&row.client_id)){
    if(props.module==='interpretation'&&!matchesInterpretationStatementStatus(row,filters.statuses))continue
    if(filters.months?.length&&!filters.months.includes(row.billing_month)||!matchesSearchFields([...documentClientFields(row),row.order_no,row.project_name],keyword.value))continue
    const key=row.client_id+(filters.layout==='month'?':'+row.billing_month:'')
    if(!result.has(key))result.set(key,{key,clientId:row.client_id,name:row.client_name||row.client_short_name||row.client_full_name||'未填写客户',month:filters.layout==='month'?row.billing_month:'',items:[],amounts:{}})
    result.get(key).items.push({...row,children:[]})
  }
  for(const group of result.values()){
    group.required=group.items.some(row=>special.value?row.settlement_mode==='special':row.payload?.settlement?.statement_required!==false)
    group.managers=[...new Set(group.items.map(documentManager).filter(Boolean))]
    const boards=documents.value.filter(board=>board.client_id===group.clientId&&board.status==='active'&&(special.value?board.mode==='special':board.mode!=='special')&&board.months.some(month=>group.month?month===group.month:filters.months.includes(month)))
    const represented=new Set(boards.flatMap(board=>board.project_ids)),count=group.items.filter(row=>represented.has(row.id)).length
    group.progress=!progressReady.value?'unknown':!count?'not_started':count===group.items.length?'completed':'partial'
    const sums={};for(const row of group.items)for(const [currency,value] of Object.entries(row.billing_totals||{}))sums[currency]=(sums[currency]||0n)+quotationLineCents({quantity:1,unit_price:value},6)
    group.amounts=Object.fromEntries(Object.entries(sums).map(([code,value])=>[code,quotationMoney(value)]))
  }
  return [...result.values()].filter(group=>!filters.progress||group.progress===filters.progress).sort((a,b)=>(a.month||'').localeCompare(b.month||'')||a.name.localeCompare(b.name,'zh-CN'))
})
const paymentStates=reactive({})
function emitPaymentState(){emit('payment-state',{dirty:Object.values(paymentStates).some(item=>item.dirty),busy:Object.values(paymentStates).some(item=>item.busy)})}
let controller,timer,sequence=0
const clientRequests=new Map()
function apply(){clearTimeout(timer);if(!filters.months?.length)filters.months=[businessDateTimeInputValue().slice(0,7)];keyword.value=filters.client}
function queue(){clearTimeout(timer);if(!filters.client.trim())apply();else timer=setTimeout(apply,400)}
function reset(){Object.assign(filters,{months:[businessDateTimeInputValue().slice(0,7)],kind:'required',layout:'month',progress:'',client:'',statuses:[]});apply()}
function subClientWorkspace(group){const children=new Map();for(const row of group.items){if(row.settlement_mode!=='sub_client'||!row.sub_client_id)continue;if(!children.has(row.sub_client_id))children.set(row.sub_client_id,{id:row.sub_client_id,name:row.sub_client_name||'未命名子客户',code:row.sub_client_code||'',scope:row,items:[],statementProjectCount:0});const child=children.get(row.sub_client_id);child.items.push(row);child.statementProjectCount++}return {id:group.clientId,subClients:[...children.values()]}}
function statementScopes(group){const result=new Map();for(const row of group.items){if(row.dispatch_cycle?.is_parent||special.value&&row.settlement_mode!=='special')continue;const mode=special.value?'special':row.settlement_mode||'individual';const key=mode==='individual'?(row.dispatch_cycle?.units[0]?.key||row.id):mode==='sub_client'?mode+':'+row.sub_client_id:mode;if(!result.has(key))result.set(key,{...row,settlement_mode:mode})}return [...result.values()]}

function open(row,group){target.value=row;targetMonths.value=group.month?[group.month]:[...filters.months]}
function startDrag(event,group){event.dataTransfer.setData('application/x-business-statement-client',group.key)}
function dropClient(event,required){if(special.value)return;const group=groups.value.find(group=>group.key===event.dataTransfer.getData('application/x-business-statement-client'));if(group&&group.required!==required)void moveClient(group,required)}
async function moveClient(group,required){
  if(!canWrite||saving.value)return;saving.value=true
  try{const items=flattenDocumentRows(rows.value).filter(row=>row.client_id===group.clientId);await api.patch(`/business-finance/document-workspace/${props.module}/statement-requirements`,{project_ids:items.map(row=>row.id),revisions:Object.fromEntries(items.map(row=>[row.id,row.revision])),required});await load();emit('saved')}
  catch(e){error.value=getLocalizedErrorMessage(e,'对账单需求调整失败')}
  finally{saving.value=false}
}
async function load(){
  controller?.abort();const request=controller=new AbortController(),seq=++sequence;loading.value=true;progressReady.value=false;progressError.value='';documents.value=[];error.value='';let listLoaded=false
  try{const values=[];let skip=0,total=0;const limit=props.module==='interpretation'?100:1000;do{const data=await api.get(props.module==='interpretation'?'/interpretation-customer-finance/page':`/business-finance/${props.module}/page`,{params:{...effectiveManagerQuery.value,skip,limit,summary_only:true},paramsSerializer:{indexes:null},signal:request.signal,timeout:60000});values.push(...data.items);total=data.total;skip+=limit}while(skip<total&&seq===sequence);if(seq!==sequence)return;rows.value=values;emit('manager-rows',values);listLoaded=true;loading.value=false;progressLoading.value=true
    const clients=[...new Set(flattenDocumentRows(values).map(row=>row.client_id).filter(Boolean))],boards=[]
    const warningClients=[]
    for(let index=0;index<clients.length;index+=100){const data=await api.get(`/business-finance/document-workspace/${props.module}/progress`,{params:{client_ids:clients.slice(index,index+100)},paramsSerializer:{indexes:null},signal:request.signal,timeout:60000});boards.push(...data.documents);warningClients.push(...(data.warning_client_ids||[]))}
    if(seq===sequence){documents.value=boards;progressReady.value=!warningClients.length;if(warningClients.length)progressError.value='客户列表已加载，部分历史账单资料不完整，生成进度待核对。'}
  }catch(e){if(!request.signal.aborted){if(listLoaded)progressError.value='客户列表已加载，账单生成进度暂未核对：'+getLocalizedErrorMessage(e,'请重试');else error.value=getLocalizedErrorMessage(e,'对账单客户加载失败')}}
  finally{if(seq===sequence){loading.value=false;progressLoading.value=false}}
}
async function saved(group){
  emit('saved')
  const clientId=group?.clientId||target.value?.client_id
  if(!clientId){void load();return}
  clientRequests.get(clientId)?.abort()
  const request=new AbortController(),version=sequence;clientRequests.set(clientId,request)
  try{
    const values=[];let skip=0,total=0;const limit=props.module==='interpretation'?100:1000
    do{const data=await api.get(props.module==='interpretation'?'/interpretation-customer-finance/page':`/business-finance/${props.module}/page`,{params:{...effectiveManagerQuery.value,client_id:clientId,skip,limit,summary_only:true},signal:request.signal});values.push(...data.items);total=data.total;skip+=limit}while(skip<total&&!request.signal.aborted)
    const progress=await api.get(`/business-finance/document-workspace/${props.module}/progress`,{params:{client_ids:[clientId]},paramsSerializer:{indexes:null},signal:request.signal})
    if(request.signal.aborted||version!==sequence)return
    rows.value=[...rows.value.filter(row=>row.client_id!==clientId),...values]
    documents.value=[...documents.value.filter(board=>board.client_id!==clientId),...(progress.documents||[])]
  }catch(cause){if(!request.signal.aborted)progressError.value=getLocalizedErrorMessage(cause,'该客户汇总刷新失败，请重新加载')}
  finally{if(clientRequests.get(clientId)===request)clientRequests.delete(clientId)}
}
watch(()=>[props.modelValue,props.module,props.initialMode],([opened])=>{if(opened){clearFieldSearch();void load()}else controller?.abort()},{immediate:true})
onBeforeUnmount(()=>{sequence++;controller?.abort();for(const request of clientRequests.values())request.abort();clientRequests.clear();clearTimeout(timer)})
usePrimaryManagerRefresh(load,()=>props.modelValue)
</script>

<style scoped>
.statement-client-filters :deep(.el-form-item){vertical-align:top;max-width:100%}.statement-client-filters :deep(.el-form-item__content){min-width:0;max-width:100%}
.statement-manager{display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:14px;font-weight:400}.statement-manager>.el-select{width:190px}.statement-manager>.finance-manager-name-select{width:200px}.statement-client-search{max-width:430px;margin-bottom:12px}.statement-workspace-hint{font-size:12px;color:var(--el-text-color-secondary);line-height:1.7}.statement-client-panes{display:grid;grid-template-columns:minmax(0,1fr);gap:16px}.statement-client-panes.is-split{grid-template-columns:repeat(2,minmax(0,1fr))}.statement-client-pane{border:1px solid var(--el-border-color);border-radius:8px;padding:14px;min-width:0}.statement-client-pane>header{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:10px}.statement-client-title{display:flex;align-items:center;gap:10px;flex-wrap:wrap;line-height:1.6;padding:8px 0}.statement-client-title small{flex-basis:100%;color:var(--el-text-color-secondary)}.statement-client-actions{display:flex;align-items:center;gap:14px;margin-bottom:12px}.statement-client-pane:deep(.el-collapse-item__header){height:auto;min-height:60px}.el-form-item:deep(.el-select){width:145px}.el-form-item:deep(.el-date-editor){max-width:100%;width:250px}
:global(.business-statement-workspace){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.business-statement-workspace>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.business-statement-workspace>.el-dialog__header),:global(.business-statement-workspace>.el-dialog__footer){flex:none}:global(.business-statement-workspace>.el-dialog__footer){border-top:1px solid var(--el-border-color)}
@media(max-width:850px){.statement-client-panes.is-split{grid-template-columns:minmax(0,1fr)}}
</style>

<style scoped>.business-statement-embedded{display:block;max-height:none;overflow:visible}</style>
