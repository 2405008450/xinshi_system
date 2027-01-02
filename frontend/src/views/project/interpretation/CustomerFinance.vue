<template>
  <el-card shadow="never">
    <template #header>
      <div class="heading">
        <strong v-if="!embeddedProjects">{{clientScope?'口译项目收费':'口译'}}</strong>
        <div class="heading-actions">
          <template v-if="canReadProjects">
            <el-button @click="openDocument('quotation')">报价单</el-button>
            <el-button @click="openDocument('statement')">对账单</el-button>
            <el-button @click="openInvoice">发票</el-button><el-button @click="openSpecial">特殊结算</el-button>
          </template>
          <TableColumnSettings v-model="selectedKeys" settings-key="interpretation-customer-finance" :columns="columns" @reset="resetColumns" />
        </div>
      </div>
    </template>
    <CustomerQuotationDialog :client-id="actionRow?.client_id||clientId" v-if="quotationVisible" v-model="quotationVisible" module="interpretation" :projects="documentProjects" :focus-board-id="actionRow?.statementBoardId" :query="queryParams()" @saved="saved" />
    <InterpretationStatementDialog v-if="statementVisible" v-model="statementVisible" :project-id="actionRow?.id" :projects="documentProjects" :focus-board-id="actionRow?.statementBoardId" :query="queryParams()" :initial-mode="specialEntry?'special':undefined" />
    <FinanceInvoiceWorkspace module="interpretation" v-if="invoiceVisible" v-model="invoiceVisible" :scope-order="actionRow?{id:actionRow.billing_root_id||actionRow.id,clientId:actionRow.client_id}:undefined" :query="queryParams()"
      :can-write="canWrite" @saved="saved" @statement="openDocument('statement',actionRow)" @price="openPrice(actionRow)" />
    <InterpretationFinanceEditor ref="financeEditor" :target-id="editorTarget" :can-write="canWrite" hide-trigger @saved="saved" />
    <OrderBillingPeriodDialog v-if="billingTarget" module="interpretation" :project-id="String(billingTarget.id)" :month="billingTarget.billing_month" @close="billingTarget=null" @saved="billingTarget=null;saved()" />
    <AppForm data-auto-draft="off" :model="filters" inline @submit.prevent="search">
      <FinanceBillingFilters v-model:month="filters.month" v-model:period="filters.billingPeriod" :periods="periods" @change="search">
        <template #keyword>
          <el-form-item label="关键词"><el-input style="width:260px;max-width:100%" v-model="filters.keyword" placeholder="订单号、项目名称、客户名称" clearable @input="queueSearch" @keyup.enter="search" /></el-form-item>
        </template>
      </FinanceBillingFilters>
      <el-form-item label="客户经理"><FinanceManagerFilterButton v-model="managerSelection" scope-key="interpretation.main" @change="search"/></el-form-item>
      <el-form-item>
        <el-button type="primary" @click="search">查询</el-button><el-button @click="reset">重置</el-button>
        <AdvancedFilterPopover v-model:visible="advancedVisible" :count="advancedCount" @clear="clearAdvanced" @reset="reset">
          <div class="finance-advanced">
            <el-form-item label="客户"><FinanceCustomerMultiSelect v-model="filters.selectedClientIds" :options="customerChoices.clients" :loading="customerChoicesLoading" @change="search" /></el-form-item>
            <el-form-item label="子客户"><FinanceCustomerMultiSelect v-model="filters.selectedSubClientIds" :options="customerChoices.sub_clients" :loading="customerChoicesLoading" placeholder="选择当前筛选结果中的子客户（可多选）" @change="search" /></el-form-item>
            <el-form-item label="金额"><el-checkbox v-model="filters.missingAmount" @change="search">计费金额待填写</el-checkbox></el-form-item>
          </div>
        </AdvancedFilterPopover>
      </el-form-item>
    </AppForm>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-table v-loading="loading" :data="rows" border row-key="id">
      <el-table-column type="index" label="序号" width="65" :index="index=>(page-1)*listPageSize+index+1" />
      <el-table-column v-for="column in visibleColumns" :key="column.key" :label="column.label" show-sub-client :min-width="column.width">
        <template #header>
          <ConfiguredColumnHeaderFilter :definition="headerDefinitions[column.key]" :model-value="columnFilters[column.key]"
            @update:model-value="columnFilters[column.key]=$event" @change="search" @clear="search" />
        </template>
        <template #default="{row}">
          <template v-if="column.key==='order_no'"><el-popover trigger="click" placement="left" :width="760" title="口译客户财务详情"><template #reference><el-button link type="primary" :aria-label="row.order_no+' 查看订单详情'">{{row.order_no}}</el-button></template><div class="finance-detail" style="max-height:560px;overflow-y:auto;overflow-wrap:anywhere"><el-descriptions :column="2" border size="small"><el-descriptions-item v-for="column in columns" :key="column.key" :label="column.label" :client-row="row" show-sub-client><FinanceAmountCell module="interpretation" :client-id="row.client_id||clientId" v-if="column.key==='totals_excl_tax'" :excl="row.totals_excl_tax" :incl="row.totals_incl_tax" :project="row.billing_totals"/><span v-else class="finance-text">{{cell(row,column.key)}}</span></el-descriptions-item></el-descriptions></div></el-popover></template>
          <InterpretationTableDocuments v-else-if="column.key==='documents'" :row="row" :disabled="!canWrite||settlementSaving.has(row.id)" @saved="saved"/>
          <el-select v-else-if="column.key==='pricing_mode'&&canWrite&&row.ready" :model-value="row.pricing_mode==='fixed'?'fixed':'metric'" :disabled="settlementSaving.has(row.id)" :aria-label="row.order_no+' 计价方式'" @change="changeTablePricing(row,$event)"><el-option label="工作量" value="metric"/><el-option label="固定收费" value="fixed"/><el-option label="子订单汇总" value="aggregate" disabled/></el-select><FinanceManagerRolesCell v-else-if="column.key==='manager_roles'" :row="row"/><el-select v-else-if="column.key==='settlement_mode'&&canWrite&&row.ready" :model-value="row.settlement_mode||'individual'"
            :disabled="settlementSaving.has(row.id)" :aria-label="`${row.order_no} 结算模式`" @change="changeSettlement(row,$event)">
            <el-option v-for="(label,value) in settlementModeLabels" :key="value" :label="label" :value="value"
              :disabled="value==='sub_client'&&!row.sub_client_id" />
          </el-select>
          <FinanceAmountCell module="interpretation" :client-id="row.client_id||clientId" v-else-if="column.key==='totals_excl_tax'" :excl="row.totals_excl_tax" :incl="row.totals_incl_tax" :project="row.billing_totals"><template #default="{field}">            <div v-for="currency in amountCurrencies(row,field)" :key="currency" class="finance-amount-cell">
              <strong>{{currency}}</strong><ReadonlyField :model-value="amountText(row,baseAmount(row,currency,field),'待计算')" source="auto" />
              <template v-if="canWrite&&row.ready"><label>折扣（%）<el-input-number :model-value="amountAdjustment(row,currency)[amountPrefix(field)+'_discount']" :min="1" :max="99" :precision="0" :controls="false" placeholder="01–99" :disabled="settlementSaving.has(row.id)" @change="value=>saveAmountCell(row,currency,amountPrefix(field)+'_discount',value)" /></label><label>调整后价格<FinanceNumberInput module="interpretation" :client-id="row.client_id||clientId" :model-value="amountAdjustment(row,currency)[amountPrefix(field)+'_amount']" :min="0" :precision="2" :controls="false" placeholder="选填，优先于折扣" :disabled="settlementSaving.has(row.id)" @change="value=>saveAmountCell(row,currency,amountPrefix(field)+'_amount',value)" /></label></template>
              <template v-else><small>折扣：{{amountAdjustment(row,currency)[amountPrefix(field)+'_discount']??'—'}}%</small><small>调整后价格：{{amountText(row,amountAdjustment(row,currency)[amountPrefix(field)+'_amount'],'—')}}</small></template>
              <small v-if="amountAdjustment(row,currency)[amountPrefix(field)+'_discount']!=null">{{discountPreview(baseAmount(row,currency,field),amountAdjustment(row,currency)[amountPrefix(field)+'_discount'],currency,'interpretation',row.client_id||clientId)}}</small>
              <strong>结算总价：{{amountText(row,row[field]?.[currency],'待填写')}}</strong>
            </div>
</template></FinanceAmountCell>
          <template v-else-if="column.key==='payment_status'"><IncomingStatus :row="row">{{cell(row,column.key)}}</IncomingStatus><el-button v-if="canWrite" link type="primary" @click="(row.effective_settlement_mode||row.settlement_mode)==='special'?openDocument('statement',row):openPrice(row)">登记／修改付款</el-button></template>
          <template v-else-if="column.key==='rates'&&row.pricing_mode==='fixed'"><span class="finance-text">{{cell(row,column.key)}}</span></template>
          <template v-else-if="column.key==='rates'&&row.pricing_mode!=='fixed'"><span class="finance-text">{{financeSummary({rates:row.payload?.rates||[],has_overtime:row.payload?.has_overtime,overtime:row.payload?.overtime},'interpretation',row.client_id||clientId)}}</span><InlineInterpretationRates v-if="canWrite&&row.ready" :row="row" @saved="saved"/></template>
          <template v-else-if="['rates','workload'].includes(column.key)&&row.pricing_mode!=='fixed'&&row.payload?.rates?.length">
            <div v-for="(rate,index) in row.payload.rates" :key="index" class="finance-rate">
              <strong>{{rate.direction}}</strong>
              <span class="finance-text">{{column.key==='rates'?interpretationUnitPrice(rate,'interpretation',row.client_id||clientId):interpretationWorkload(rate)}}</span>
            </div>
          </template>
          <ProjectBillingPeriods v-else-if="column.key==='billing_month'" :value="row" :module="'interpretation'" :editable="canWrite" @saved="load"/><FinanceNoteCell v-else-if="column.key==='explanation'" :row="row" module="interpretation" /><span v-else class="finance-text">{{cell(row,column.key)}}</span>
        </template>
      </el-table-column>

      <el-table-column v-if="canReadProjects" label="操作" fixed="right" align="center" width="68">
        <template #default="{row}">
          <ProjectListRowActions :editable="false" :show-start-request="false"
            :extra-actions="financeRowActions(row)" @extra-command="handleRowAction(row,$event)" />
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" :total="total" v-model:page-size="listPageSize" :page-sizes="[10, 20, 50]" layout="sizes, total, prev, pager, next" @current-change="load"  @size-change="page=1;load()"/>
    <details v-if="!embeddedProjects"><summary style="cursor:pointer;font-weight:600">当前筛选金额小计</summary><el-descriptions :column="3" border>
      <el-descriptions-item label="总价／项目计费金额"><FinanceAmountCell module="interpretation" :client-id="summaryClientId" kind="subtotal" :excl="totalsExclTax" :incl="totalsInclTax" :project="billingTotals"/></el-descriptions-item>
      <el-descriptions-item label="计费合计"><span class="finance-text">{{formatFinanceMoney(billingTotals,'interpretation','待设置',summaryClientId,'subtotal')}}</span></el-descriptions-item>
    </el-descriptions></details>
    <p v-if="!embeddedProjects && incomplete">{{incomplete}} 个项目尚未填写计费金额。</p>
  </el-card>
<FinanceChangeHistoryDialog :client-id="historyOrder?.client_id||clientId" v-model="historyVisible" module="interpretation" :project-id="historyOrder?.id" :order-no="historyOrder?.order_no"/>
</template>
<script setup>
import FinanceNumberInput from '@/components/common/FinanceNumberInput.vue'
import {formatFinanceGapMoney} from '@/utils/financeGap'
import {formatFinanceMoney,formatFinanceAmount} from '@/utils/financeAmountDisplay'
import {discountPreview} from '@/utils/discountPreview'
import {possibleDepositRefund,fullDepositRefundOption} from '@/utils/paymentConfirmation'
import IncomingStatus from '@/components/common/IncomingStatus.vue'
import FinanceManagerFilterButton from '@/components/common/FinanceManagerFilterButton.vue'
import InterpretationTableDocuments from '@/components/common/InterpretationTableDocuments.vue'
import {requestInterpretationPricingModeSwitch} from '@/utils/interpretationPricingModeSwitch'
import FinanceAmountCell from '@/components/common/FinanceAmountCell.vue'
import FinanceManagerRolesCell from '@/components/common/FinanceManagerRolesCell.vue'
import {financeManagerRoleText} from '@/utils/financeManagerRoles'
import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'

import ProjectBillingPeriods from '@/components/common/ProjectBillingPeriods.vue'
import { useFilterSession } from '@/composables/useFilterSession'


const listPageSize = ref(10)
import {useProjectStatusSync} from '@/composables/useProjectStatusSync'
import {computed,nextTick,ref,reactive,onMounted,onBeforeUnmount,watch} from 'vue'
import {saveInterpretationFinance,getInterpretationFinancePage,saveInterpretationSettlementMode} from '@/api/interpretationCustomerFinance'
import FinanceNoteCell from '@/components/common/FinanceNoteCell.vue'
import InlineInterpretationRates from '@/components/common/InlineInterpretationRates.vue'
import {deferredPublicComponent} from '@/components/common/deferredPublicComponent.js'
const InterpretationFinanceEditor=deferredPublicComponent(()=>import('@/components/common/InterpretationFinanceEditor.vue'),['open'])
import FinanceChangeHistoryDialog from '@/components/common/FinanceChangeHistoryDialog.vue'
const historyVisible=ref(false),historyOrder=ref(null)
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import {useTableColumns} from '@/composables/useTableColumns'
import {translationSettlementModeLabels as settlementModeLabels} from '@/utils/settlementModes'
import {financeSummary,financeDraft,interpretationFinancePayload,interpretationFinanceTotals,formatFinanceAmounts,interpretationUnitPrice,interpretationWorkload} from '@/utils/interpretationCustomerFinance'
import {ElMessage,ElMessageBox} from 'element-plus'
import {getProjectStatusLabel,PROJECT_STATUS_OPTIONS} from '@/utils/projectStatus'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import FinanceManagerNameSelect from '@/components/common/FinanceManagerNameSelect.vue'
import CustomerQuotationDialog from '@/components/common/CustomerQuotationDialog.vue'
import InterpretationStatementDialog from '@/components/common/InterpretationStatementDialog.vue'
import FinanceInvoiceWorkspace from '@/components/common/FinanceInvoiceWorkspace.vue'
import ProjectListRowActions from '@/components/common/ProjectListRowActions.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import {createFilterModel,resetFilterModel,serializeFieldFilters} from '@/utils/listFieldFilters'
import FinanceBillingFilters from '@/components/common/FinanceBillingFilters.vue'
import FinanceCustomerMultiSelect from '@/components/common/FinanceCustomerMultiSelect.vue'
import {invoicePartiesEvent,connectInvoiceParties} from '@/api/invoiceParties'
import OrderBillingPeriodDialog from '@/components/common/OrderBillingPeriodDialog.vue'
const billingTarget=ref(null)
import AdvancedFilterPopover from '@/components/common/AdvancedFilterPopover.vue'
const emit=defineEmits(['saved'])
function saved(){emit('saved');void load()}
const props=defineProps({clientId:{type:[String,Number],default:''},clientScope:Boolean,embeddedProjects:Boolean})
const columns=[
  {key:'order_no',label:'订单号',width:155},
  {key:'client_short_name',label:'客户简称',width:170},
  {key:'manager_roles',label:'客户经理/项目登记经理',width:230},
  {key:'project_name',label:'项目名称',width:190},
  {key:'project_status',label:'项目状态',width:112},
  {key:'directions',label:'口译方向',width:155},
  {key:'pricing_mode',label:'计价方式',width:106},
  {key:'settlement_mode',label:'结算模式',width:148},
  {key:'documents',label:'客户单据',width:230},
  {key:'billing_month',label:'账单月份',width:105},
  {key:'rates',label:'客户单价',width:186},
  {key:'workload',label:'工作量统计',width:155},
  {key:'totals_excl_tax',label:'总价／项目计费金额',width:250},
  {key:'explanation',label:'内部/客户说明',width:165},
  {key:'payment_status',label:'付款状态',width:140},
  {key:'received_totals',label:'实收金额',width:155},
  {key:'payment_difference',label:'付款差额（实收－应收）',width:165},
  {key:'totals',label:'原总价（税口径未确认）',width:185},
  {key:'adjusted_totals',label:'调整后总价',width:145},
]
const {selectedKeys,isVisible,reset:resetColumns}=useTableColumns('interpretation-customer-finance',columns,
  ['order_no','project_name','client_short_name','manager_roles','project_status','directions','workload','pricing_mode','billing_month',
    'rates','totals_excl_tax','totals_incl_tax','settlement_mode','documents','payment_status','billing_totals','received_totals','payment_difference','explanation'],{
    keyAliases:{totals_incl_tax:'totals_excl_tax',billing_totals:'totals_excl_tax'},
    legacyDefaultKeys:[columns.filter(column=>!['manager_roles','totals','adjusted_totals'].includes(column.key)).map(column=>column.key),['order_no','project_name','client_short_name','project_status','directions','pricing_mode','billing_month','settlement_mode','rates','totals_excl_tax','totals_incl_tax','billing_totals'],['order_no','project_name','client_short_name','project_status','directions','workload','pricing_mode','billing_month','rates','totals_excl_tax','totals_incl_tax','settlement_mode','documents','payment_status','billing_totals','received_totals','payment_difference']],
  })
const visibleColumns=computed(()=>columns.filter(col=>isVisible(col.key)))
const canWrite=hasPermission('projects:write'),selfName=localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前用户'
const canReadProjects=hasPermission('projects:read')||canWrite
const specialEntry=ref(false)
function openInvoice(){actionRow.value=null;invoiceVisible.value=true}
function openSpecial(){actionRow.value=null;specialEntry.value=true;statementVisible.value=true}
const quotationVisible=ref(false),statementVisible=ref(false),invoiceVisible=ref(false)
const actionRow=ref(null),financeEditor=ref(null),editorTarget=ref('')
const totalsExclTax=ref({}),totalsInclTax=ref({}),billingTotals=ref({})
const pricingModes={time:'按时长计费',fixed:'固定收费'}
const advancedVisible=ref(false),settlementSaving=reactive(new Set())
const defaultAdvanced=()=>({missingAmount:false,selectedClientIds:[],selectedSubClientIds:[]})
const periods=ref([]),customerChoices=ref({clients:[],sub_clients:[]}),customerChoicesLoading=ref(false)
const filters=reactive({month:'',billingPeriod:undefined,keyword:'',manager:props.clientScope?'all':'self',managerName:'',...defaultAdvanced()}),rows=ref([]),incomplete=ref(0),page=ref(1),total=ref(0),loading=ref(false),error=ref('')
useFilterSession("views/project/interpretation/CustomerFinance.vue", { filters, page })
filters.selectedClientIds=Array.isArray(filters.selectedClientIds)?filters.selectedClientIds:[]
filters.selectedSubClientIds=Array.isArray(filters.selectedSubClientIds)?filters.selectedSubClientIds:[]
filters.billingPeriod=undefined

const advancedCount=computed(()=>Number(filters.missingAmount)+Number(filters.selectedClientIds.length>0)+Number(filters.selectedSubClientIds.length>0))
const documentProjects=computed(()=>actionRow.value?[actionRow.value]:rows.value)
async function changeTablePricing(row,mode){
 const draft=financeDraft(row.payload)
 if(!await requestInterpretationPricingModeSwitch(draft,mode==='fixed'?'fixed':'time',message=>ElMessageBox.confirm(message,'切换计价方式',{type:'warning',confirmButtonText:'继续并清空',cancelButtonText:'取消'})))return
 settlementSaving.add(row.id)
 try{await saveInterpretationFinance('project',row.id,{revision:row.revision,...interpretationFinancePayload(draft)});await load();ElMessage.success('计价方式已保存')}catch(e){ElMessage.error(getLocalizedErrorMessage(e,'计价方式保存失败'))}finally{settlementSaving.delete(row.id)}
}
function financeRowActions(row){
  const history={command:'history',label:'修改记录'}
  const mode=row.effective_settlement_mode||row.settlement_mode
  if(mode==='special')return [{command:'special',label:'特殊结算',disabled:!row.client_id},history]
  return [
    {command:'price',label:canWrite?'价格与付款':'查看价格与付款'},
    {command:'statement',label:'对账单',disabled:!row.billing_month},
    {command:'invoice',label:'发票'},
    history,
  ]
}
function openDocument(command,row=null){
  actionRow.value=row;specialEntry.value=row?.auditStatementMode==='special'||(row?.effective_settlement_mode||row?.settlement_mode)==='special'
  if(command==='quotation')quotationVisible.value=true
  if(command==='statement')statementVisible.value=true
}
async function openPrice(row,history=false){
  editorTarget.value=row.id
  await nextTick()
  if(editorTarget.value===row.id)void financeEditor.value?.open({history})
}
function handleRowAction(row,command){
  if(command==='special')return openDocument('statement',row)
  if(command==='history'){historyOrder.value=row;historyVisible.value=true;return}
  if(command==='price')return openPrice(row)
  if(command==='invoice'){
    actionRow.value=row
    invoiceVisible.value=true
    return
  }
  openDocument(command,row)
}
let customerChoicesRequest,customerChoicesSequence=0
watch(advancedVisible,async visible=>{
 if(!visible)return
 const sequence=++customerChoicesSequence;customerChoicesRequest?.abort();const request=new AbortController();customerChoicesRequest=request;customerChoicesLoading.value=true
 try{const data=await getInterpretationFinancePage({...queryParams(),keyword:filters.keyword,customer_options:true},request.signal);if(sequence===customerChoicesSequence)customerChoices.value=data}
 catch(e){if(!request.signal.aborted)ElMessage.error(getLocalizedErrorMessage(e,'客户候选加载失败'))}
 finally{if(sequence===customerChoicesSequence)customerChoicesLoading.value=false}
})
onBeforeUnmount(()=>{customerChoicesSequence++;customerChoicesRequest?.abort()})
let sequence=0,controller,timer
const managerSelection=ref({only_mine:!props.clientScope,manager_ids:[],manager_basis:'customer',client_manager:''})
function queryParams(){return {...managerSelection.value,month:filters.month||undefined,period_number:typeof filters.billingPeriod==='number'?filters.billingPeriod:undefined,unassigned_period:filters.billingPeriod==='unassigned'||undefined,client_ids:filters.selectedClientIds.length?filters.selectedClientIds:undefined,sub_client_ids:filters.selectedSubClientIds.length?filters.selectedSubClientIds:undefined,field_filters:serializeFieldFilters(columnFilters,headerFields),client_id:props.clientId||undefined,missing_amount:filters.missingAmount||undefined,}}
async function load(){const seq=++sequence;controller?.abort();controller=new AbortController();loading.value=true;error.value='';try{const data=await getInterpretationFinancePage({...queryParams(),keyword:filters.keyword,skip:(page.value-1)*listPageSize.value,limit:listPageSize.value},controller.signal);if(seq===sequence){periods.value=data.periods||[];totalsExclTax.value=data.totals_excl_tax||{};totalsInclTax.value=data.totals_incl_tax||{};billingTotals.value=data.billing_totals||{};summaryOwner.value=data.summary_client_id;rows.value=data.items;total.value=data.total;incomplete.value=data.incomplete}}catch(e){if(seq===sequence&&e.code!=='ERR_CANCELED')error.value=getLocalizedErrorMessage(e,'口译财务加载失败')}finally{if(seq===sequence)loading.value=false}}
function search(){clearTimeout(timer);page.value=1;void load()}
function queueSearch(){clearTimeout(timer);controller?.abort();sequence++;if(!filters.keyword.trim())search();else timer=setTimeout(search,400)}
function clearAdvanced(){Object.assign(filters,defaultAdvanced());search()}
function reset(){managerSelection.value={only_mine:!props.clientScope,manager_ids:[],manager_basis:'customer',client_manager:''};resetFilterModel(columnFilters,headerFields);Object.assign(filters,defaultAdvanced());filters.month='';filters.billingPeriod=undefined;filters.keyword='';filters.manager=props.clientScope?'all':'self';filters.managerName='';search()}
async function changeSettlement(row,mode){
  if(settlementSaving.has(row.id)||mode===row.settlement_mode)return
  settlementSaving.add(row.id)
  try{
    const data=await saveInterpretationSettlementMode(row.id,{mode,revision:row.revision})
    const current=rows.value.find(item=>item.id===row.id)
    if(current)Object.assign(current,{settlement_mode:data.settlement_mode,revision:data.revision,payload:data.payload})
    saved()
    ElMessage.success('结算模式已保存')
  }catch(e){
    ElMessage.error(getLocalizedErrorMessage(e,'结算模式保存失败'))
    void load()
  }finally{settlementSaving.delete(row.id)}
}
const amountPrefix=key=>key==='totals_incl_tax'?'incl':'excl'
const amountAdjustment=(row,currency)=>(row.payload?.settlement_adjustments||[]).find(item=>item.currency===currency)||{}
function amountCurrencies(row,key){const result=new Set([...Object.keys(row[key]||{}),...(row.payload?.settlement_adjustments||[]).map(item=>item.currency)]);return result.size?[...result]:['CNY']}
const summaryOwner=ref()
const summaryClientId=computed(()=>{
  if(props.clientId)return props.clientId
  if(summaryOwner.value!==undefined)return summaryOwner.value
  if(filters.selectedClientIds.length===1)return filters.selectedClientIds[0]
  const first=rows.value[0]?.client_id
  return first&&rows.value.length===total.value&&rows.value.every(row=>row.client_id===first)?first:null
})
const amountText=(row,value,empty)=>formatFinanceAmount(value,'interpretation',null,empty,'total',row.client_id||props.clientId)
function baseAmount(row,currency,key){return interpretationFinanceTotals(financeDraft(row.payload),key==='totals_incl_tax'?'incl_tax':'excl_tax',false,false)[currency]??'待计算'}
async function saveAmountCell(row,currency,key,value){if(settlementSaving.has(row.id))return;const data=financeDraft(row.payload);const list=data.settlement_adjustments;let entry=list.find(item=>item.currency===currency);if(!entry){entry={currency};list.push(entry)}if(value==null||value==='')delete entry[key];else entry[key]=value;if(Object.keys(entry).length===1)list.splice(list.indexOf(entry),1);const payload=interpretationFinancePayload(data);const fields=['rates','has_overtime','overtime','adjusted_totals','fixed_totals','settlement_adjustments','explanation','settlement'];settlementSaving.add(row.id);try{const saved=await saveInterpretationFinance('project',row.id,{revision:row.revision,...Object.fromEntries(fields.map(field=>[field,payload[field]]))});Object.assign(row,saved);ElMessage.success('金额已保存并记录');emit('saved');void load()}catch(e){ElMessage.error(getLocalizedErrorMessage(e,'金额保存失败'));void load()}finally{settlementSaving.delete(row.id)}}
const paymentStatus={unrecorded:'未付款',deposit:'已付定金',partial:'已付进度款',full:'已付全款（含尾款）'}
const enumOptions={
  project_status:PROJECT_STATUS_OPTIONS.interpretation,
  pricing_mode:Object.entries(pricingModes).map(([value,label])=>({value,label})),
  settlement_mode:Object.entries(settlementModeLabels).map(([value,label])=>({value,label})),
  payment_status:[...Object.entries(paymentStatus).map(([value,label])=>({value,label})),{value:'paid',label:'已付款（含部分）'},fullDepositRefundOption],
  documents:[{value:'quotation',label:'需报价单'},{value:'invoice',label:'需发票'},{value:'none',label:'均未勾选'}],
}
const amountFields=new Set(['totals_excl_tax','totals_incl_tax','billing_totals','totals','adjusted_totals','received_totals','payment_difference'])
const headerFields=columns.map(column=>({
  key:column.key,label:column.label,
  type:enumOptions[column.key]?'select':amountFields.has(column.key)?'number-range':'text',
  options:enumOptions[column.key],precision:amountFields.has(column.key)?2:undefined,
  headerWidth:amountFields.has(column.key)?300:260,
  placeholder:column.key==='billing_month'?'如 2026-11':column.key==='rates'?'方向、币种、单价或单位':
    column.key==='workload'?'方向、数量或计时单位':undefined,
}))
const headerDefinitions=Object.fromEntries(headerFields.map(field=>[field.key,field]))
const columnFilters=reactive(createFilterModel(headerFields))
useFilterSession("views/project/interpretation/CustomerFinance.vue", { columnFilters })


function cell(row,key){
  if(key==='manager_roles')return financeManagerRoleText(row)
  if(key==='project_status')return getProjectStatusLabel('interpretation',row[key])
  if(key==='directions')return row.directions.map(x=>x.label).join('\n')||'-'
  if(key==='pricing_mode')return pricingModes[row.pricing_mode||'time']
  if(key==='settlement_mode')return settlementModeLabels[row.settlement_mode||'individual']
  if(key==='payment_status')return possibleDepositRefund(row)?fullDepositRefundOption.label:paymentStatus[row.payload?.settlement?.payment_status||'unrecorded']
  if(key==='documents')return ['报价单：'+(row.payload?.settlement?.quotation_required?'需':'无需'),'对账单：'+(row.payload?.settlement?.statement_required===false?'无需':'需'),'发票：'+(row.payload?.settlement?.invoice_requirement_override??(row.payload?.settlement?.tax_basis==='incl_tax')?'需':'无需')].join('；')
  if(key==='rates'||key==='workload'){
    if(row.pricing_mode==='fixed')return '固定收费'
    const format=key==='rates'?interpretationUnitPrice:interpretationWorkload
    return key==='rates'?financeSummary({rates:row.payload?.rates||[],has_overtime:row.payload?.has_overtime,overtime:row.payload?.overtime},'interpretation',row.client_id||props.clientId):(row.payload?.rates||[]).map(rate=>`${rate.direction}\n${format(rate)}`).join('\n')||'待填写'
  }
  if(key==='payment_difference')return formatFinanceGapMoney(row[key],'interpretation','待设置',row.client_id||props.clientId)
  if(['totals','adjusted_totals','totals_excl_tax','totals_incl_tax','billing_totals','received_totals'].includes(key))return formatFinanceAmounts(row[key],'interpretation',row.client_id||props.clientId)
  if(key==='explanation')return [row.payload.explanation,row.payload.settlement?.customer_explanation].filter(Boolean).join('；')||'-'
  return row[key]||'-'
}
function billingPeriodChanged(event){if(event.detail?.kind==='billing-period'&&event.detail?.module==='interpretation')void load()}
connectInvoiceParties()
window.addEventListener(invoicePartiesEvent,billingPeriodChanged)
onBeforeUnmount(()=>window.removeEventListener(invoicePartiesEvent,billingPeriodChanged))
onMounted(()=>void load())
watch(()=>props.clientId,search)
onBeforeUnmount(()=>{sequence++;clearTimeout(timer);controller?.abort()})
useProjectStatusSync('interpretation',rows,{field:'project_status',onChanged:()=>{if(!loading.value)void load()}})
usePrimaryManagerRefresh(search)
const clientSummary = computed(() => ({
  loading: loading.value, error: error.value, projectCount: total.value, incomplete: incomplete.value,
  totalsExclTax: totalsExclTax.value, totalsInclTax: totalsInclTax.value, billingTotals: billingTotals.value,
}))
defineExpose({clientSummary,reloadProjects:load})
</script>
<style scoped>
.heading,.heading-actions{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}.heading-actions>.el-button{margin:0}.finance-rate{display:grid;gap:3px;line-height:1.45}.finance-rate+.finance-rate{margin-top:6px;padding-top:6px;border-top:1px solid var(--el-border-color-lighter)}.finance-rate strong{font-size:12px}.finance-advanced{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:0 12px}.finance-text{white-space:pre-wrap;overflow-wrap:anywhere}.finance-detail{max-height:560px;overflow-y:auto}.el-pagination{margin:16px 0}.el-select{width:100%}.finance-advanced :deep(.el-form-item){margin-right:0}p{font-size:12px;color:#64748b}
</style>

<style scoped>.finance-amount-cell{display:grid;gap:5px;margin-bottom:8px}.finance-amount-cell label{display:grid;grid-template-columns:80px minmax(0,1fr);align-items:center;font-size:12px}.finance-amount-cell small{color:var(--el-text-color-secondary)}.finance-amount-cell :deep(.el-input-number){width:100%}</style>
