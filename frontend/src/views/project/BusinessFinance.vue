<template>
  <el-card v-show="!editorOnly" shadow="never">
    <template #header><div class="business-finance-heading"><strong>{{label}}</strong><div><el-button @click="quotationVisible=true">报价单</el-button><el-button @click="open('statement')">对账单</el-button><el-button @click="open('invoice')">发票</el-button><el-button @click="open('special')">特殊结算</el-button><TableColumnSettings v-model="selectedKeys" :settings-key="financeTableKey" :columns="columns" @reset="resetColumns" /></div></div></template>
    <AppForm :model="filters" inline data-auto-draft="off" @submit.prevent="search">
      <FinanceBillingFilters v-model:month="filters.month" v-model:period="filters.billingPeriod" :periods="periods" @change="page=1">
        <template #keyword>
          <el-form-item label="关键词"><el-input style="width:260px;max-width:100%" v-model="filters.keyword" placeholder="订单号、项目名称、客户名称" clearable @input="queueSearch" @keyup.enter="search" /></el-form-item>
        </template>
      </FinanceBillingFilters>
      <el-form-item label="客户经理"><FinanceManagerFilterButton v-model="managerSelection" :scope-key="module+'.main'" @change="search"/></el-form-item><el-form-item><el-button type="primary" @click="search">查询</el-button><el-button @click="reset">重置</el-button><AdvancedFilterPopover v-model:visible="advancedVisible" :count="advancedCount" @clear="clearAdvanced" @reset="reset"><el-form-item label="客户"><FinanceCustomerMultiSelect v-model="filters.selectedClientIds" :options="customerChoices.clients" @change="page=1" /></el-form-item><el-form-item label="子客户"><FinanceCustomerMultiSelect v-model="filters.selectedSubClientIds" :options="customerChoices.subClients" placeholder="选择当前筛选结果中的子客户（可多选）" @change="page=1" /></el-form-item></AdvancedFilterPopover></el-form-item></AppForm>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <p>{{module==='development'?'可按项目、阶段或工时分别计费。点击订单号查看财务详情。':module==='annotation'?'语言方向与项目管理一致；客户单价和工作量统计可直接维护，点击订单号查看财务详情。':'薪资倍数计价引用候选人已保存薪资，按薪资类型分组显示人数；点击人数可查看相应候选人。每位候选人按选定的月薪或年薪计费一次。'}} 缺少单价或{{module==='recruitment'?'人数':'验收工作量'}}时小计显示待填写。</p>
    <el-table :data="pagedRows" border v-loading="loading" max-height="650" row-key="id" default-expand-all>
      <el-table-column type="index" label="序号" width="65" :index="index=>(page-1)*listPageSize+index+1" />
      <el-table-column v-for="column in visibleColumns" :key="column.key" :prop="column.key" :min-width="column.width||170">
        <template #header><ConfiguredColumnHeaderFilter v-model="columnFilters[column.key]" :definition="column.key==='payment_status'?{...column,type:'select',multiple:true,options:paymentStatusFilterOptions}:{key:column.key,label:column.label,type:'text'}" @update:model-value="page=1" /></template>
        <template #default="{row}"><el-popover v-if="column.key==='order_no'" placement="left" :width="760" trigger="click" :title="row.order_no+' · 财务详情'"><template #reference><el-button link type="primary" :aria-label="'查看财务详情 '+row.order_no">{{row.order_no}}</el-button></template><BusinessFinanceDetailContent :module="module" :row="row" :columns="columns" :cell="cell"/></el-popover><InterpretationTableDocuments v-else-if="column.key==='documents'" :row="row" :module="module" :disabled="!canWrite||saving||inlineRates.stateFor(row).saving" :prepare="()=>prepareDocuments(row)" @saved="load"/><span v-else-if="row.dispatch_summary&&column.key==='pricing_mode'">子订单汇总</span><el-select v-else-if="column.key==='pricing_mode'"  :model-value="row.price_aggregate?'aggregate':row.payload.settlement.pricing_mode==='fixed'?'fixed':'metric'" :disabled="!canWrite||saving||row.billed_by_parent||inlineRates.stateFor(row).saving" :aria-label="row.order_no+' 计价方式'" @change="changeTablePricing(row,$event)"><el-option :label="module==='recruitment'?'人数':'工作量'" value="metric"/><el-option label="固定收费" value="fixed"/><el-option label="子订单汇总" value="aggregate" :disabled="!row.children?.length"/></el-select><FinanceManagerRolesCell v-else-if="column.key==='client_manager_name'" :row="row"/><template v-else-if="row.dispatch_summary && ['pricing','quantity','payment_status','tax_prices'].includes(column.key)">{{cell(row,column.key)}}</template><BusinessInlineRates v-else-if="column.key==='pricing'" :row="row" :state="inlineRates.stateFor(row)" :module="module" :disabled="!canWrite||saving" @commit="inlineRates.commit(row)" @reload="inlineRates.reload(row)" @candidates="price=>openSalaryGroup(row,price)"/><FinanceAmountCell :module="module" :client-id="row.client_id" v-else-if="column.key==='tax_prices'" :discount-order="row" :excl="row.totals_excl_tax" :incl="row.totals_incl_tax" :project="row.billing_totals"/><BusinessInlineRates v-else-if="column.key==='quantity'&&row.payload.settlement.pricing_mode!=='fixed'" field="quantity" :row="row" :state="inlineRates.stateFor(row)" :module="module" :disabled="!canWrite||saving" @commit="inlineRates.commit(row)" @reload="inlineRates.reload(row)" @candidates="price=>openSalaryGroup(row,price)"/><template v-else-if="column.key==='quantity'"><el-button v-if="module==='recruitment'" link @click="openSalaryGroup(row,{salary_candidate_ids:(row.candidate_salaries||[]).filter(p=>p.onboarded).map(p=>p.id)})">{{(row.candidate_salaries||[]).filter(p=>p.onboarded).length}} 人</el-button><span v-else>固定收费</span></template><template v-else-if="column.key==='settlement_mode'"><DispatchCycle v-if="row.dispatch_cycle" :cycle="row.dispatch_cycle" editable :disabled="!canWrite||saving" @change="saveCycle(row,$event)"/><span v-else-if="row.billed_by_parent" >随母订单：{{modes[row.effective_settlement_mode||row.settlement_mode]}}</span><el-select v-else :model-value="row.settlement_mode" :disabled="!canWrite||saving||inlineRates.stateFor(row).saving" :aria-label="row.order_no+' 结算模式'" @change="saveMode(row,$event)"><el-option v-for="(text,key) in modes" :key="key" :value="key" :label="text" :disabled="key==='sub_client'&&!row.sub_client_id" /></el-select></template><FinanceNoteCell v-else-if="column.key==='notes'" :row="row" :module="module" :editable="canWrite" :disabled="saving" :save-field="(kind,value)=>saveNote(row,kind==='internal'?'explanation':'customer_explanation',value)" @conflict="load" /><span v-else-if="column.key==='billing_month'&&row.dispatch_cycle">{{row.dispatch_cycle.month||'随子订单'}}</span><ProjectBillingPeriods v-else-if="column.key==='billing_month'" :value="row" :module="module" :editable="canWrite" @saved="load"/><IncomingStatus v-else-if="column.key==='payment_status'" :row="row">{{cell(row,column.key)}}</IncomingStatus><template v-else>{{cell(row,column.key)}}</template></template>
      </el-table-column>

      <el-table-column label="操作" fixed="right" width="110"><template #default="{row}"><el-dropdown @command="command=>open(command,row)"><el-button link type="primary">操作 ▾</el-button><template #dropdown><el-dropdown-menu><el-dropdown-item v-if="settlementMode(row)!=='special'" command="edit">价格与付款</el-dropdown-item><el-dropdown-item v-if="settlementMode(row)==='special'" command="special">特殊结算</el-dropdown-item><template v-else-if="!row.dispatch_cycle?.is_parent"><el-dropdown-item command="statement">对账单</el-dropdown-item><el-dropdown-item command="invoice">发票／开票需求</el-dropdown-item></template><el-dropdown-item command="history">修改记录</el-dropdown-item></el-dropdown-menu></template></el-dropdown></template></el-table-column>
    </el-table>
    <details><summary style="cursor:pointer;font-weight:600">当前筛选金额小计</summary><p>筛选后项目计费金额小计：{{subtotal('billing_totals')}}；已付小计：{{subtotal('received_totals')}}；付款差额（实收－应收）：{{subtotal('payment_difference')}}</p></details>
    <el-pagination v-model:current-page="page" v-model:page-size="listPageSize" :page-sizes="[10, 20, 50]" :total="filteredRows.length" layout="sizes, total, prev, pager, next"  @size-change="page=1"/>
    <FinanceChangeHistoryDialog :client-id="historyOrder?.client_id" v-model="historyVisible" :module="module" :project-id="historyOrder?.id" :order-no="historyOrder?.order_no"/>
    <CustomerQuotationDialog :client-id="editVisible?editing?.client_id:actionRow?.client_id" v-if="quotationVisible" v-model="quotationVisible" :module="module" :projects="editVisible&&editing?[editing]:filteredRows" :query="query" @saved="load"/>
    <InterpretationStatementDialog v-if="statementVisible" v-model="statementVisible" :module="module" :project-id="actionRow?.billing_root_id||actionRow?.id" :projects="documentProjects" :focus-board-id="actionRow?.statementBoardId" :query="query" :initial-mode="special?'special':undefined" @saved="load" />
    <OrderBillingPeriodDialog v-if="billingTarget" :module="module" :project-id="String(billingTarget.id)" :month="billingTarget.billing_month" @close="billingTarget=null" @saved="billingTarget=null;load()" />
    <RecruitmentCandidateFinanceDialog :dispatch="salaryGroupProject.project_subtype==='全职外派'" v-if="salaryGroupVisible" v-model="salaryGroupVisible" :project-id="salaryGroupProject.id" :project-name="salaryGroupProject.project_name" :candidate-ids="salaryGroupIds" :can-write="canWrite" @salary-saved="load"/>
    <FinanceInvoiceWorkspace v-if="invoiceVisible" v-model="invoiceVisible" :module="module" :scope-order="actionRow?{id:invoiceId,clientId:actionRow.client_id}:undefined" :query="query" :can-write="canWrite" @saved="load" />
    <DraggableFormDialog v-model="editVisible" price-opening-notice @closed="emit('editor-closed')" help-scope="module" class="business-finance-editor" width="min(1280px, calc(100vw - 32px))" top="5vh" append-to-body :close-on-click-modal="false" :before-close="beforeEditClose">
      <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="label+'价格与付款 · '+(editing?.order_no||'')" copyable-title :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"><template v-if="editing" #actions><span class="recruitment-finance-meta" @mousedown.stop><span>{{editing.project_name}}</span><span>客户简称：{{editing.client_name||'-'}}</span><FinanceWindowManagers :rows="[editing]"/></span></template></DialogFieldSearchHeader></template>
      <div ref="editBody"><AppForm v-if="editing&&editVisible" ref="editForm" :model="draft" label-position="top" :disabled="!canWrite||saving" data-auto-draft="off">
        <el-button v-if="editing.dispatch_cycle&&!editing.dispatch_cycle.is_parent" link type="primary"
          :disabled="saving" @click="switchDispatchOrder(editing.dispatch_cycle.parent_id)">查看母订单结算汇总</el-button>
        <section v-if="editing.dispatch_cycle?.is_parent">
        <h3>子订单结算汇总</h3>
        <p>母订单不参与进账核对。按生成顺序分组，点击结算单元可查看子订单、对账和开票。</p>
        <DispatchCycle :cycle="editing.dispatch_cycle" :summary="editing.dispatch_summary" editable :disabled="!canWrite||saving" :months="draft.dispatch_cycle?.months" @change="draft.dispatch_cycle={months:$event,revision:editing.dispatch_cycle.revision}">
          <template #actions="{unit}">
            <el-button link type="primary" @click="openUnit('statement',unit)">对账单</el-button>
            <el-button link type="primary" @click="openUnit('invoice',unit)">发票／开票需求</el-button>
          </template>
        </DispatchCycle>
        <div v-for="unit in editing.dispatch_cycle.units" :key="unit.key" class="dispatch-price-links">
          <strong>第 {{unit.number}} 组</strong>
          <el-button v-for="item in unit.items" :key="item.id" link type="primary" :disabled="saving"
            @click="switchDispatchOrder(item.id)">{{item.order_no}} · 价格与付款</el-button>
        </div>
      </section><BusinessFinanceFields v-else :key="editing.id" v-model="draft"  :module="module" :project="editing" :source-price="sourcePrice(editing)" :disabled="!canWrite||saving" :document-disabled="!editing.id||saving||JSON.stringify(draft)!==baseline" :aggregating="aggregating" :aggregate-children="aggregateChildren" @payment-state="Object.assign(childPaymentState,$event)" @project="openAuditPrice($event)" @saved="load()" @quotation="quotationVisible=true" @statement="open('statement',editing)" @invoice="open('invoice',editing)" />
      </AppForm></div><template #footer><el-button :disabled="saving" @click="closeEdit">取消</el-button><span v-if="childPaymentState.dirty">请先保存对账单付款</span><el-button v-if="canWrite" type="primary" :disabled="childPaymentState.dirty||childPaymentState.busy" :loading="saving" @click="save">{{ editing?.id ? '保存并记录' : '暂存到项目' }}</el-button></template>
    </DraggableFormDialog>
  </el-card>
</template>
<script setup>
import {confirmParentCharge} from '@/utils/parentCharge'
import DispatchCycle from '@/components/common/DispatchCycle.vue'
import {paymentStatusFilterOptions,possibleDepositRefund,fullDepositRefundOption} from '@/utils/paymentConfirmation'
import {matchesLedgerPaymentStatus} from '@/utils/ledgerPaymentStatus'
import IncomingStatus from '@/components/common/IncomingStatus.vue'
import InterpretationTableDocuments from '@/components/common/InterpretationTableDocuments.vue'
import FinanceWindowManagers from '@/components/common/FinanceWindowManagers.vue'
import FinanceManagerFilterButton from '@/components/common/FinanceManagerFilterButton.vue'
import BusinessInlineRates from '@/components/common/BusinessInlineRates.vue'
import {useBusinessInlineRates} from '@/composables/useBusinessInlineRates'
import FinanceAmountCell from '@/components/common/FinanceAmountCell.vue'
import FinanceManagerRolesCell from '@/components/common/FinanceManagerRolesCell.vue'
import {financeManagerRoleText} from '@/utils/financeManagerRoles'
import CustomerQuotationDialog from '@/components/common/CustomerQuotationDialog.vue'
import BusinessFinanceDetailContent from '@/components/common/BusinessFinanceDetailContent.vue'
import RecruitmentCandidateFinanceDialog from './recruitment/RecruitmentCandidateFinanceDialog.vue'
import {salaryForm,breakdown} from '@/utils/dispatchSalary'
import {initializeSalaryGroups,salaryDescription,salaryQuote,salaryUnit} from '@/utils/recruitmentSalaryPricing'
import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'

import ProjectBillingPeriods from '@/components/common/ProjectBillingPeriods.vue'
import {formatFinanceGapMoney} from '@/utils/financeGap'
import {formatFinanceMoney,formatFinanceAmount,formatFinanceUnitPrice,formatFinanceTaxPrice} from '@/utils/financeAmountDisplay'
import { useFilterSession } from '@/composables/useFilterSession'


const listPageSize = ref(20)
import {computed,onBeforeUnmount,reactive,ref,watch} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {useRoute} from 'vue-router'
import api from '@/api'
import {taxPriceForm,taxPricePayload,taxPriceSummary} from '@/utils/taxPrices'
import {businessAmounts,flattenFinance} from '@/utils/businessFinanceAmounts'
import {getProjectStatusLabel} from '@/utils/projectStatus'
import {annotationProjectTypeOptions as annotationTypes} from '@/utils/annotationCatalog'
import BusinessFinanceFields from '@/components/common/BusinessFinanceFields.vue'
import FinanceChangeHistoryDialog from '@/components/common/FinanceChangeHistoryDialog.vue'
import FinanceNoteCell from '@/components/common/FinanceNoteCell.vue'
import {notifyInvoiceParties,invoicePartiesEvent,connectInvoiceParties} from '@/api/invoiceParties'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {financeSaveError} from '@/utils/financeSaveError'
import {matchesSearch} from '@/utils/searchMatching'
import {quotationLineCents,quotationMoney} from '@/utils/quotation'
import {translationSettlementModeLabels as modes} from '@/utils/settlementModes'
import {useTableColumns} from '@/composables/useTableColumns'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import ConfiguredColumnHeaderFilter from '@/components/common/ConfiguredColumnHeaderFilter.vue'
import AdvancedFilterPopover from '@/components/common/AdvancedFilterPopover.vue'
import FinanceCustomerMultiSelect from '@/components/common/FinanceCustomerMultiSelect.vue'
import FinanceBillingFilters from '@/components/common/FinanceBillingFilters.vue'
import {financeCustomerOptions,matchesFinanceCustomers,matchesFinancePeriod} from '@/utils/financeCustomerOptions'
import OrderBillingPeriodDialog from '@/components/common/OrderBillingPeriodDialog.vue'
const billingTarget=ref(null)
function openBilling(row){billingTarget.value=flattenFinance(rows.value).find(item=>item.id===(row.billing_root_id||row.id))||row}
import FinanceManagerNameSelect from '@/components/common/FinanceManagerNameSelect.vue'
import InterpretationStatementDialog from '@/components/common/InterpretationStatementDialog.vue'
import FinanceInvoiceWorkspace from '@/components/common/FinanceInvoiceWorkspace.vue'
import {businessPaymentForm,businessPaymentPayload} from '@/utils/businessFinancePayment'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
const props=defineProps({editorOnly:Boolean,moduleOverride:String,editorRow:Object})
const emit=defineEmits(['saved', 'draft-saved', 'editor-closed'])
const route=useRoute(),module=computed(()=>props.moduleOverride||route.params.module),label=computed(()=>module.value==='development'?'开发/AI':module.value==='annotation'?'标注':'招聘'),canWrite=hasPermission('projects:write')
const advancedVisible=ref(false)
const filters=reactive({keyword:'',manager:'self',name:'',month:'',billingPeriod:undefined,selectedClientIds:[],selectedSubClientIds:[]}),rows=ref([]),page=ref(1),columnFilters=reactive({}),loading=ref(false),error=ref('')
useFilterSession("views/project/BusinessFinance.vue", { filters, page, columnFilters })
filters.selectedClientIds=Array.isArray(filters.selectedClientIds)?filters.selectedClientIds:[]
filters.selectedSubClientIds=Array.isArray(filters.selectedSubClientIds)?filters.selectedSubClientIds:[]
filters.billingPeriod=undefined

const existingColumns=[{key:'order_no',label:'订单号'},{key:'project_name',label:'项目名称',width:250},{key:'client_name',label:'客户名称'},{key:'client_manager_name',label:'客户经理/项目登记经理',width:230},{key:'source_price',label:module.value==='annotation'?'客户单价（初步）':'客户单价（项目管理）',width:220},{key:'pricing_mode',label:'计价方式',width:150},{key:'pricing',label:'客户单价',width:220},{key:'quantity',label:module.value==='recruitment'?'入职人数':'验收工作量'},{key:'tax_prices',label:'总价／项目计费金额',width:270},{key:'project_status',label:'项目状态'},{key:'notes',label:'说明',width:260},{key:'settlement_mode',label:'结算模式'},{key:'billing_month',label:'账单月份'},{key:'received_totals',label:'实收金额'},{key:'payment_difference',label:'付款差额（实收－应收）'},{key:'invoice',label:'发票需求／状态'}]
const annotationColumns=[
 {key:'order_no',label:'订单号',width:170},
 {key:'client_name',label:'客户简称'},
 {key:'client_manager_name',label:'客户经理/项目登记经理',width:230},
 {key:'project_name',label:'项目名称',width:250},
 {key:'project_status',label:'项目状态'},
 {key:'language_items_display',label:'语言方向',width:210},
 {key:'pricing_mode',label:'计价方式',width:150},
 {key:'settlement_mode',label:'结算模式'},
 {key:'documents',label:'客户单据',width:230},
 {key:'billing_month',label:'账单月份',width:200},
 {key:'source_price',label:module.value==='annotation'?'客户单价（初步）':'客户单价（项目管理）',width:220},
 {key:'pricing',label:'客户单价',width:220},
 {key:'quantity',label:'工作量统计'},
 {key:'tax_prices',label:'总价／项目计费金额',width:270},
 {key:'notes',label:'内部/客户说明',width:260},
 {key:'payment_status',label:'付款状态'},
 {key:'received_totals',label:'实收金额'},
 {key:'payment_difference',label:'付款差额（实收－应收）'},
]
const recruitmentColumns=[
 {key:'order_no',label:'订单号',width:170},
 {key:'client_name',label:'客户简称'},
 {key:'client_manager_name',label:'客户经理/项目登记经理',width:230},
 {key:'project_name',label:'项目名称',width:250},
 {key:'project_status',label:'项目状态'},
 {key:'language_items_display',label:'外语/翻译方向',width:210},
 {key:'pricing_mode',label:'计价方式',width:150},
 {key:'settlement_mode',label:'结算模式'},
 {key:'documents',label:'客户单据',width:230},
 {key:'billing_month',label:'账单月份',width:200},
 {key:'pricing',label:'客户单价',width:220},
 {key:'quantity',label:'人数',width:180},
 {key:'tax_prices',label:'总价／项目计费金额',width:270},
 {key:'notes',label:'内部/客户说明',width:260},
 {key:'payment_status',label:'付款状态'},
 {key:'received_totals',label:'实收金额'},
 {key:'payment_difference',label:'付款差额（实收－应收）'},
]
const developmentColumns=annotationColumns.filter(c=>c.key!=='source_price').map(c=>
 c.key==='language_items_display'?{key:'project_subtype',label:'项目子类型',width:190}:c)
const columns=module.value==='development'?developmentColumns:module.value==='annotation'?annotationColumns:recruitmentColumns
const financeTableKey=module.value==='annotation'?'annotation-finance-main-v2':module.value+'-finance'
const legacyDefaultKeys=['order_no','project_name','client_name','source_price','pricing','quantity','billing_totals']
const {selectedKeys,isVisible,reset:resetColumns}=useTableColumns(financeTableKey,columns,columns.map(column=>column.key),{legacyDefaultKeys:[[...legacyDefaultKeys,'client_manager_name','pricing_mode','billing_month','tax_prices','settlement_mode','project_status','notes'],[...legacyDefaultKeys,'billing_month','tax_prices','settlement_mode','project_status','notes'],legacyDefaultKeys,[...legacyDefaultKeys,'notes'],[...legacyDefaultKeys,'explanation','customer_explanation'],[...legacyDefaultKeys,'tax_prices','settlement_mode','project_status','notes']],keyAliases:{billing_totals:'tax_prices',explanation:'notes',customer_explanation:'notes'}})
const visibleColumns=computed(()=>columns.filter(row=>isVisible(row.key)))
const feeLabels={fixed:'固定金额',annual_salary_rate:'年薪比例',monthly_salary_multiple:'月薪倍数',other:'其他'}
const managerSelection=ref({only_mine:true,manager_ids:[],manager_basis:'customer'})
const query=computed(()=>({...managerSelection.value}))
function sourcePrice(row){if(module.value==='recruitment'&&row.payload?.salary_pricing)return salaryQuote(row.payload,value=>formatFinanceAmount(value,module.value,null,'待填','total',row));return row.module==='annotation'?(row.source_price?.prices||[]).map(price=>`${annotationTypes.find(type=>type.value===price.project_type)?.label||price.project_type||'未关联类型'} · ${price.language_display||'未关联语种'} · ${price.currency} ${formatFinanceUnitPrice(price.amount,module.value,'待填',row)}/${price.unit||'未填单位'}`).join('；'):[feeLabels[row.service_fee_type],formatFinanceUnitPrice(row.source_price?.legacy_amount,module.value,'',row),row.service_fee_rate?row.service_fee_rate+'%':'',row.service_fee_multiplier?row.service_fee_multiplier+'倍':''].filter(Boolean).join(' ')}
const money=(value,row)=>formatFinanceMoney(value,module.value,'待填写',row)
const subtotalRows=computed(()=>flattenFinance(filteredRows.value).filter(row=>!row.billed_by_parent))
const subtotal=key=>(key==='payment_difference'?formatFinanceGapMoney:formatFinanceMoney)(sum(subtotalRows.value,key),module.value,'待填写',subtotalRows.value,'subtotal')
function noteValue(row,key){return key==='explanation'?row.payload.explanation||'':row.payload.settlement?.customer_explanation||''}
async function changeTablePricing(row,mode){
 const current=row.price_aggregate?'aggregate':row.payload.settlement.pricing_mode==='fixed'?'fixed':'metric'
 if(current===mode)return
 try{await ElMessageBox.confirm('切换计价方式将清空本订单的收费明细、折扣和调整后金额；下级订单、候选人薪资及已有付款记录保留。是否继续？','切换计价方式',{type:'warning',confirmButtonText:'继续并清空',cancelButtonText:'取消'})}catch{return}
 saving.value=true
 try{const fields=['settlement','explanation','salary_basis','salary_pricing','salary_period','salary_multiplier','additional_fees','workload_counts'];const payload=Object.fromEntries(fields.map(key=>[key,row.payload[key]]));payload.settlement={...row.payload.settlement,pricing_mode:mode==='fixed'?'fixed':'time'};payload.rates=[];payload.settlement_adjustments=[];payload.aggregate_children=mode==='aggregate';payload.aggregate_version=row.aggregate_version;if(module.value==='recruitment')payload.salary_pricing=row.project_subtype!=='全职外派'&&mode==='metric'&&['annual_salary_rate','monthly_salary_multiple'].includes(row.service_fee_type);await api.put(`/business-finance/${module.value}/project/${row.id}`,{revision:row.revision,...payload});await load();ElMessage.success('计价方式已保存')}catch(e){ElMessage.error(getLocalizedErrorMessage(e,'计价方式保存失败'))}finally{saving.value=false}
}
const inlineRates=useBusinessInlineRates(module,load)
async function prepareDocuments(row){await inlineRates.commit(row);const state=inlineRates.stateFor(row);if(state.error)throw Error(state.error)}
async function saveNote(row,key,value){const updated=await api.patch(`/business-finance/${module.value}/project/${row.id}/notes`,{revision:row.revision,[key]:value});Object.assign(row,updated);return updated}
async function saveCycle(row,months){
  saving.value=true
  try{
    await api.patch('/business-finance/recruitment/project/'+row.id+'/dispatch-cycle',{months,revision:row.dispatch_cycle.revision})
    await load()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'付款周期保存失败'))}
  finally{saving.value=false}
}
async function saveMode(row,payment_method){saving.value=true;try{await api.patch(`/business-finance/${module.value}/project/${row.id}/settlement`,{revision:row.revision,payment_method});await load();ElMessage.success('结算模式已保存')}catch(e){ElMessage.error(getLocalizedErrorMessage(e,'结算模式保存失败'))}finally{saving.value=false}}
function unitPriceText(price,model,row){if(module.value==='recruitment'&&model.salary_pricing)return `${price.currency} ${salaryDescription(price,model,value=>formatFinanceAmount(value,module.value,null,'待填','total',row))} = ${formatFinanceUnitPrice(salaryUnit(price,model),module.value,'待填',row)} / 人`;return taxPriceSummary(price.tax_prices,price.currency,price.unit,true,(value,key)=>formatFinanceTaxPrice(value,module.value,key,row))||`${price.currency} ${formatFinanceUnitPrice(price.amount,module.value,'待填',row)} / ${price.unit}`}
function cell(row,key){
 if(row.dispatch_cycle&&key==='settlement_mode')return row.dispatch_cycle.months+'个月付款'
 if(row.dispatch_summary){
   if(key==='pricing'||key==='pricing_mode')return '子订单汇总'
   if(key==='quantity')return row.dispatch_cycle.units.reduce((n,u)=>n+u.items.length,0)+' 张子订单'
   if(key==='tax_prices')return money(row.dispatch_summary.total,row)
   if(key==='payment_status')return '已付 '+(Object.keys(row.dispatch_summary.paid).length?money(row.dispatch_summary.paid,row):'0.00')+' · 未付 '+(Object.keys(row.dispatch_summary.unpaid).length?money(row.dispatch_summary.unpaid,row):'0.00')
 }
 if(key==='pricing_mode')return row.price_aggregate?'子订单汇总':row.payload.settlement.pricing_mode==='fixed'?'固定收费':module.value==='recruitment'?'人数':'工作量';if(key==='client_name')return row.client_short_name||row.client_name||'—';if(key==='language_items_display')return row.language_items_display||'—';if(key==='documents')return '报价单：'+(row.payload.settlement.quotation_required?'需':'无需')+'；对账单：'+(row.payload.settlement.statement_required?'需':'无需')+'；发票：'+(row.payload.settlement.invoice_required?'需':'无需');if(key==='payment_status')return possibleDepositRefund(row)?fullDepositRefundOption.label:({unpaid:'未付款',unrecorded:'未付款',deposit:'已付定金',mid:'已付进度款',partial:'部分已付款',full:'已付全款'})[row.payload.settlement.payment_status]||'未付款';if(key==='client_manager_name')return financeManagerRoleText(row);if(key==='project_status')return getProjectStatusLabel(module.value,row.project_status);if(key==='tax_prices')return '不含税 '+money(row.totals_excl_tax,row)+'；含税 '+money(row.totals_incl_tax,row);if(key==='notes')return [noteValue(row,'explanation'),noteValue(row,'customer_explanation')].filter(Boolean).join('；')||'-';if(key==='source_price')return sourcePrice(row);if(key==='payment_difference')return formatFinanceGapMoney(row[key],module.value,'待填写',row);if(['billing_totals','received_totals'].includes(key))return money(row[key],row);if(key==='pricing')return (row.price_lines||row.payload.rates).map(price=>unitPriceText(price,row.payload,row)).join('；');if(key==='quantity')return row.payload.rates.map(price=>(price.quantity??'待填')+' '+price.unit).join('；');if(key==='settlement_mode')return (row.billed_by_parent?'随母订单：':'')+modes[row.effective_settlement_mode||row[key]];if(key==='invoice')return (row.payload.settlement.invoice_required?'需发票':'无需发票')+' / '+({issued:'已开票',partial:'部分开票'}[row.payload.invoice?.invoice_status]||'未开票');return row[key]||'-'}
function matchesColumns(item){
  return columns.every(({key})=>{
    const value=columnFilters[key]
    if(key==='payment_status'&&Array.isArray(value)){
      const payment_status=item.payment_status||item.payload?.settlement?.payment_status
      return matchesLedgerPaymentStatus({...item,payment_status},value)
    }
    return matchesSearch(cell(item,key),value)
  })
}
const baseRows=computed(()=>rows.value.filter(row=>flattenFinance([row]).some(item=>matchesFinancePeriod(item,filters.month,filters.billingPeriod)&&matchesColumns(item))))
const customerChoices=computed(()=>financeCustomerOptions(flattenFinance(baseRows.value).filter(item=>matchesFinancePeriod(item,filters.month,filters.billingPeriod)&&matchesColumns(item))))
const billingPeriodNumber=row=>(row.effective_settlement_mode||row.settlement_mode)==='special'?null:row.billed_by_parent?row.effective_period_number:row.payload?.settlement?.period_number
const periods=computed(()=>[...new Set(flattenFinance(rows.value).filter(row=>!filters.month||row.billing_month===filters.month).map(billingPeriodNumber).filter(value=>Number.isInteger(value)))].sort((a,b)=>a-b))
const advancedCount=computed(()=>Number(filters.selectedClientIds.length>0)+Number(filters.selectedSubClientIds.length>0))
function clearAdvanced(){filters.selectedClientIds=[];filters.selectedSubClientIds=[];page.value=1}
const filteredRows=computed(()=>baseRows.value.filter(row=>flattenFinance([row]).some(item=>matchesFinancePeriod(item,filters.month,filters.billingPeriod)&&matchesFinanceCustomers(item,filters.selectedClientIds,filters.selectedSubClientIds)&&matchesColumns(item))))
const pagedRows=computed(()=>filteredRows.value.slice((page.value-1)*listPageSize.value,page.value*listPageSize.value))
function sum(items,key){const values={};for(const row of items)for(const [code,amount] of Object.entries(row[key]||{})){const cents=quotationLineCents({quantity:1,unit_price:amount},6);if(cents!=null)values[code]=(values[code]||0n)+cents}return Object.fromEntries(Object.entries(values).map(([code,cents])=>[code,quotationMoney(cents)]))}
let controller,timer,seq=0
async function load(){if(props.editorOnly){emit('saved');return}const number=++seq;controller?.abort();controller=new AbortController();loading.value=true;error.value='';try{const collected=[];let skip=0,total=0;do{const data=await api.get(`/business-finance/${module.value}/page`,{params:{...query.value,keyword:filters.keyword,skip,limit:100},paramsSerializer:{indexes:null},signal:controller.signal});collected.push(...data.items);total=data.total;skip+=100}while(skip<total&&number===seq);if(number===seq)rows.value=collected}catch(e){if(number===seq&&e.code!=='ERR_CANCELED')error.value=getLocalizedErrorMessage(e,'财务加载失败')}finally{if(number===seq)loading.value=false}}
function search(){clearTimeout(timer);page.value=1;void load()}
function queueSearch(){clearTimeout(timer);controller?.abort();seq++;if(!filters.keyword.trim())search();else timer=setTimeout(search,400)}
function reset(){managerSelection.value={only_mine:true,manager_ids:[],manager_basis:'customer',client_manager:''};Object.assign(filters,{keyword:'',manager:'self',name:'',month:'',billingPeriod:undefined,selectedClientIds:[],selectedSubClientIds:[]});for(const key of Object.keys(columnFilters))delete columnFilters[key];search()}
const statementVisible=ref(false),special=ref(false),invoiceVisible=ref(false),invoiceId=ref(''),actionRow=ref(null),documentProjects=computed(()=>actionRow.value?[flattenFinance(rows.value).find(row=>row.id===(actionRow.value.billing_root_id||actionRow.value.id))||actionRow.value]:filteredRows.value)
async function openAuditPrice(row){return open('edit',row)}
const settlementMode=row=>row.effective_settlement_mode||row.settlement_mode||row.payload?.settlement?.payment_method
async function open(action,row=null){
  if(action==='history'){historyOrder.value=row;historyVisible.value=true;return}
  if(row){
    // 外部入口可能只提供订单 ID，仅对财务表里实际存在的行提交行内修改。
    const listed=flattenFinance(rows.value).find(item=>item.id===row.id)
    if(listed){
      await inlineRates.commit(listed)
      if(inlineRates.stateFor(listed).error)return
      row=flattenFinance(rows.value).find(item=>item.id===row.id)||row
    }
  }
  if(action==='edit')return edit(row)
  actionRow.value=row
  if(action==='invoice'){invoiceId.value=row?.billing_root_id||row?.id||'';invoiceVisible.value=true;return}
  special.value=action==='special'||row?.auditStatementMode==='special'||(row&&settlementMode(row)==='special')
  statementVisible.value=true
}
const salaryGroupVisible=ref(false),salaryGroupProject=ref({}),salaryGroupIds=ref([])
function openSalaryGroup(row,price){salaryGroupProject.value=row;salaryGroupIds.value=price.salary_candidate_ids||[];salaryGroupVisible.value=true}
const historyVisible=ref(false),historyOrder=ref(null)
const quotationVisible=ref(false)
const childPaymentState=reactive({dirty:false,busy:false})
const editing=ref(null),editVisible=ref(false),draft=ref({}),editBody=ref(),editForm=ref(),saving=ref(false);let baseline=''
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(editBody)
let editRequest
const editBusy=ref(false)
function cancelEditRequest(){
  editRequest?.abort()
  editRequest=null
  editBusy.value=false
}
onBeforeUnmount(cancelEditRequest)
watch(editBusy,(busy,_,cleanup)=>{
  if(!busy)return
  const message=ElMessage.info({message:'正在加载价格与付款，请稍候…',duration:0})
  cleanup(()=>message.close())
})
watch(module,cancelEditRequest)
watch(editVisible,visible=>{if(!visible)cancelEditRequest()},{flush:'sync'})
async function switchDispatchOrder(id){
  if(!id||!await allowClose())return
  return open('edit',{id})
}
async function edit(row){
  if(editRequest&&editRequest.orderId===row.id)return
  cancelEditRequest()
  if(!row.id)return populateEditor(row)
  // 财务表、项目编辑、对账单和查账入口都以同一份项目详情为准。
  const request=editRequest=new AbortController()
  request.orderId=row.id
  editBusy.value=true
  try{
    const current=await api.get(`/business-finance/${module.value}/project/${row.id}`,{signal:request.signal,timeout:60000})
    if(request.signal.aborted)return
    actionRow.value=current
    populateEditor(current)
  }catch(error){
    if(!request.signal.aborted)ElMessage.error(getLocalizedErrorMessage(error,'价格与付款加载失败'))
  }finally{if(editRequest===request){editRequest=null;editBusy.value=false}}
}
function populateEditor(row){Object.assign(childPaymentState,{dirty:false,busy:false});editing.value=row;draft.value=JSON.parse(JSON.stringify(row.payload));Object.assign(draft.value,businessPaymentForm(row.payload.payment_registration));for(const price of draft.value.rates){price.taxPrices=taxPriceForm(price.tax_prices);if(price.tax_prices==null&&draft.value.settlement.tax_basis!=='legacy')price.taxPrices[draft.value.settlement.tax_basis==='incl_tax'?'unitPriceInclTax':'unitPriceExclTax']=price.amount==null?undefined:Number(price.amount);price.amount=price.amount==null?undefined:Number(price.amount);price.quantity=price.quantity==null?undefined:Number(price.quantity)}draft.value.salary_basis=draft.value.salary_basis==null?undefined:Number(draft.value.salary_basis);if(module.value==='recruitment'){draft.value.salary_pricing??=['annual_salary_rate','monthly_salary_multiple'].includes(row.service_fee_type);draft.value.salary_period??=row.service_fee_type==='annual_salary_rate'?'annual':'monthly';const multiple=draft.value.salary_multiplier??(row.service_fee_type==='annual_salary_rate'&&row.service_fee_rate!=null?Number(row.service_fee_rate)/100:row.service_fee_multiplier);draft.value.salary_multiplier=multiple==null?undefined:Number(multiple);for(const price of draft.value.rates){price.unit='人';price.quantity??=row.headcount_min??row.headcount_max??undefined}if(row.project_subtype==='全职外派'){
  const model=draft.value
  model.dispatchPricing=model.rates.some(r=>r.dispatch_salary)||model.salary_pricing||(!row.revision&&!model.rates.some(r=>r.amount!=null||Object.values(r.taxPrices).some(v=>v!=null)))
  model.salary_pricing=false
  for(const rate of model.rates){
    if(model.dispatchPricing)rate.dispatch_salary=salaryForm(rate.dispatch_salary,rate.amount)
    if(rate.salary_group&&!rate.dispatch_salary)rate.salary_candidate_ids=[]
    rate.salary_group=false
  }
}else if(draft.value.salary_pricing)initializeSalaryGroups(draft.value)}draft.value.settlement.payments=draft.value.settlement.payments.map(payment=>({...payment,amount:Number(payment.amount)}));draft.value.aggregate_version=row.aggregate_version;draft.value.aggregate_children=row.payload.aggregate_children!==false;draft.value.fixed_totals=[];draft.value.adjusted_totals=[];draft.value.has_overtime=false;baseline=JSON.stringify(draft.value);clearFieldSearch();editVisible.value=true}
const aggregating=computed(()=>module.value==='annotation'&&draft.value.aggregate_children!==false&&(editing.value?.children||[]).some(row=>row.client_id===editing.value.client_id&&row.sub_client_id===editing.value.sub_client_id))
const aggregateChildren=computed(()=>aggregating.value?(editing.value.children||[]).filter(row=>row.client_id===editing.value.client_id&&row.sub_client_id===editing.value.sub_client_id):null)
function rateTotal(price,basis,model){return businessAmounts({...model,rates:[{...price,taxPrices:taxPriceForm(price.tax_prices)}],settlement_adjustments:[]},basis)}
async function allowClose(){if(saving.value||childPaymentState.busy)return false;if(JSON.stringify(draft.value)===baseline&&!childPaymentState.dirty)return true;try{await ElMessageBox.confirm('价格或付款修改未保存，是否放弃？','确认关闭');return true}catch{return false}}
async function closeEdit(){if(await allowClose())editVisible.value=false}
async function beforeEditClose(done){if(await allowClose())done()}
async function openUnit(action,unit){
  if(draft.value.dispatch_cycle)return ElMessage.warning('请先保存付款周期')
  try{
    const row=await api.get('/business-finance/recruitment/project/'+unit.items[0].id)
    await open(action,row)
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'子订单加载失败'))}
}
async function save(){
  if(saving.value)return
  if(editing.value.dispatch_cycle?.is_parent){
    if(draft.value.dispatch_cycle){
      saving.value=true
      try{
        await api.patch('/business-finance/recruitment/project/'+editing.value.id+'/dispatch-cycle',draft.value.dispatch_cycle)
        await load()
      }catch(e){return ElMessage.error(getLocalizedErrorMessage(e,'付款周期保存失败'))}
      finally{saving.value=false}
    }
    editVisible.value=false
    return
  }
  const dispatch=draft.value.dispatchPricing&&draft.value.settlement.pricing_mode!=='fixed'
  const fixedPeople=editing.value.project_subtype==='全职外派'&&!draft.value.dispatchPricing&&draft.value.settlement.pricing_mode!=='fixed'&&draft.value.rates.some(rate=>rate.salary_candidate_ids?.length)
  if(dispatch&&(!draft.value.rates.length||draft.value.rates.some(r=>breakdown(r.dispatch_salary).total==null)))return ElMessage.warning('请完整填写客户薪资和加班费')
  if(!await editForm.value.validate().catch(()=>false)||saving.value)return
  saving.value=true
  let committed=false
  try{const fields=['dispatch_cycle','rates','settlement','settlement_adjustments','explanation','salary_basis','salary_pricing','salary_period','salary_multiplier','aggregate_version','aggregate_children','additional_fees','workload_counts'];const payload=Object.fromEntries(fields.map(key=>[key,draft.value[key]]));if(dispatch||fixedPeople)payload.settlement_adjustments=[];payload.payment_registration=businessPaymentPayload(draft.value);payload.rates=payload.rates.map(({taxPrices,dispatch_salary,...price})=>({...price,...(dispatch?{dispatch_salary}:draft.value.dispatchPricing!=null&&!fixedPeople?{salary_candidate_ids:[]}:{}),tax_prices:taxPricePayload(taxPrices),amount:price.amount??null,quantity:price.quantity??null}));if (!editing.value.id) {
    emit('draft-saved', JSON.parse(JSON.stringify({revision:0,...payload})))
    editVisible.value=false
    return
  }
  if(module.value==='annotation'&&editing.value.billed_by_parent&&editing.value.parent_project_id){
    const original=JSON.parse(baseline)
    const changed=['rates','settlement_adjustments','additional_fees','workload_counts','aggregate_children'].some(k=>JSON.stringify(original[k])!==JSON.stringify(draft.value[k]))
      ||original.settlement.tax_basis!==draft.value.settlement.tax_basis||original.settlement.pricing_mode!==draft.value.settlement.pricing_mode
    if(changed){
      const parent=await api.get('/business-finance/annotation/project/'+editing.value.parent_project_id)
      if(parent.price_aggregate&&parent.payload.settlement_adjustments?.some(a=>a.excl_amount!=null||a.incl_amount!=null||a.legacy_amount!=null)){
        const reset=await confirmParentCharge(parent.order_no)
        if(reset==null)return
        if(reset)payload.reset_parent_revision=parent.revision
      }
    }
  }
  await api.put(`/business-finance/${module.value}/project/${editing.value.id}`,{revision:editing.value.revision,...payload},{timeout:60000,retry:false})
  committed=true
  editVisible.value=false
  notifyInvoiceParties({kind:'statement-subject',clientId:editing.value.client_id})
  ElMessage.success('财务已保存并记录')
  void load()
  }catch(e){ElMessage.error(committed?'财务已保存，请重新打开核实最新数据。':financeSaveError(e,getLocalizedErrorMessage(e,'财务保存失败')))}finally{saving.value=false}}
connectInvoiceParties()
async function subjectChanged(event){
  if(saving.value||!event.detail?.clientId)return
  const clean=editVisible.value&&!childPaymentState.dirty&&!childPaymentState.busy&&baseline===JSON.stringify(draft.value)
  await load()
  if(!editVisible.value||String(editing.value?.client_id)!==String(event.detail.clientId))return
  if(clean)await edit(editing.value)
  else ElMessage.warning(event.detail?.kind==='billing-period'?'账单月份与账期已在其他窗口更新，请保留当前修改并重新打开财务表单。':'主体已在其他窗口更新，请保留当前修改并重新打开财务表单。')
}
window.addEventListener(invoicePartiesEvent,subjectChanged)
onBeforeUnmount(()=>window.removeEventListener(invoicePartiesEvent,subjectChanged))
watch(()=>props.editorRow,row=>{if(props.editorOnly&&row)open('edit',row)},{immediate:true})
watch(()=>module.value,(_value,previous)=>{if(props.editorOnly)return;advancedVisible.value=false;if(previous)reset();else search()},{immediate:true});onBeforeUnmount(()=>{controller?.abort();clearTimeout(timer)})
usePrimaryManagerRefresh(search,()=>!props.editorOnly)
defineExpose({reloadProjects:load})
</script>
<style scoped>.business-finance-heading{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}.business-finance-heading>div{display:flex;gap:8px;flex-wrap:wrap}.business-finance-heading .el-button+.el-button{margin-left:0}.business-finance-details{max-height:560px;overflow-y:auto;white-space:pre-wrap;overflow-wrap:anywhere}.business-finance-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:10px;margin:12px 0;padding:10px;border:1px solid var(--el-border-color)}p{font-size:13px;color:var(--el-text-color-secondary)}</style>
<style>.dispatch-price-links{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:12px}.business-finance-editor{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.business-finance-editor>.el-dialog__body{min-height:0;overflow-y:auto;flex:1}.business-finance-editor>.el-dialog__header,.business-finance-editor>.el-dialog__footer{flex:none}.business-finance-editor>.el-dialog__footer{border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}</style>

<style scoped>.business-finance-notes{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}@media(max-width:640px){.business-finance-notes{grid-template-columns:minmax(0,1fr);gap:0}}</style>

<style scoped>.business-finance-grid>.tax-price-fields{grid-column:1/-1}</style>

<style scoped>.recruitment-finance-meta{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--el-text-color-secondary);font-weight:400;min-width:0}.recruitment-finance-meta>span{overflow-wrap:anywhere;user-select:text;cursor:text}</style>

<style scoped>:deep(.dialog-field-search-header__heading:has(.recruitment-finance-meta)){min-width:0;flex:1}.recruitment-finance-meta{max-width:100%}</style>
