<template>
  <DraggableFormDialog :model-value="modelValue" help-scope="module" :title="multi?'多类项目':'发票'" invoice-guidance invoice-opening-notice invoice-guidance-placement="custom" width="min(1680px, calc(100vw - 32px))" top="4vh" append-to-body class="settlement-invoice-workspace" :before-close="beforeClose" @update:model-value="emit('update:modelValue',$event)">
    <template #header>
      <div class="invoice-header">
        <strong>{{multi?'多类项目':'发票'}}</strong>
        <span v-if="statementFilter" @mousedown.stop style="user-select:text;cursor:text">{{statementFilter.name}} · {{statementFilter.months.join('、')||'全部月份'}} · {{statementFilter.periodNumber?'第'+statementFilter.periodNumber+'期':'全部期次'}}</span>
        <FinanceManagerFilterButton v-model="managers" :before-change="confirmClose" :scope-key="module+'.invoice'" @change="load"/>
        <FinanceWindowManagers hide-owner :rows="managerRows"/>
      </div>
    </template>
    <div class="invoice-tab-toolbar">
      <el-tabs v-if="multi||(delegatedAllowed&&!statementFilter)" v-model="tab">
        <el-tab-pane name="invoice" label="发票"/>
        <el-tab-pane v-if="!multi" name="delegated" label="代开发票"/>
      </el-tabs>
      <span v-else class="invoice-tab-title">发票</span>
      <el-popover trigger="click" placement="bottom-end" title="税费与开票说明" width="min(860px, calc(100vw - 48px))" popper-class="invoice-tax-popover">
        <template #reference><el-button link class="invoice-tax-trigger">税费与开票说明</el-button></template>
        <div class="invoice-tax-popover-content"><InvoiceTaxGuidance embedded/></div>
      </el-popover>
    </div>
    <DelegatedInvoiceWorkspace v-if="tab==='delegated'" :module="module"/>
    <template v-else>
      <AppForm class="invoice-query-form" :model="filters" inline data-auto-draft="off" @submit.prevent="apply">
        <el-form-item v-if="multi" label="项目类型">
          <el-select v-model="filters.modules" multiple clearable collapse-tags collapse-tags-tooltip :max-collapse-tags="2"
            aria-label="项目类型" placeholder="全部项目" style="width:185px" @change="apply">
            <el-option v-for="type in moduleKeys" :key="type" :value="type" :label="ledgerTypes[type]"/>
          </el-select>
        </el-form-item>
        <el-form-item label="客户">
          <el-input v-model="filters.client" clearable placeholder="客户或子客户名称" @input="queue($event)" @keyup.enter="apply"/>
        </el-form-item>
        <el-form-item label="账单月份">
          <el-date-picker v-model="filters.months" type="months" value-format="YYYY-MM" clearable @change="apply"/>
        </el-form-item>
        <el-form-item class="invoice-keyword">
          <el-input v-model="filters.keyword" clearable :placeholder="multi?'搜索对账单、订单号、项目名称、类型':'搜索对账单、订单号、项目名称'" @input="queue($event)" @keyup.enter="apply"/>
        </el-form-item>
        <el-form-item label="结算范围">
          <el-select v-model="filters.settlementScope" clearable placeholder="全部结算" style="width:168px" @change="apply">
            <el-option label="普通结算" value="standard"/>
            <el-option label="特殊结算" value="special"/>
          </el-select>
        </el-form-item>
        <el-form-item label="发票状态" class="invoice-status-filter">
          <el-select v-model="filters.status" class="invoice-status-select" style="width:168px;min-width:168px" clearable placeholder="全部状态" @change="apply">
            <el-option v-for="row in invoiceStatusOptions" :key="row.value" v-bind="row"/>
          </el-select>
        </el-form-item>
        <el-button @click="apply">查询</el-button>
        <el-button @click="reset">重置</el-button>
        <AdvancedFilterPopover v-model:visible="advancedVisible" :count="advancedCount" @clear="clearAdvanced">
          <el-form-item label="是否需要发票">
            <el-select v-model="filters.required" clearable @change="apply">
              <el-option label="需" value="yes"/>
              <el-option label="无需" value="no"/>
              <el-option label="待判断" value="unknown"/>
            </el-select>
          </el-form-item>
          <el-form-item label="客户／子客户">
            <el-select v-model="filters.clients" multiple filterable clearable @change="apply">
              <el-option v-for="row in customerOptions" :key="row.value" v-bind="row"/>
            </el-select>
          </el-form-item>
          <el-form-item label="项目状态">
            <el-select v-model="filters.projectStatuses" multiple collapse-tags clearable @change="apply">
              <el-option v-for="row in projectStatusOptions" :key="row.value" v-bind="row"/>
            </el-select>
          </el-form-item>
          <el-form-item label="对账单需求">
            <el-select v-model="filters.statementMode" clearable @change="apply">
              <el-option label="对账单客户" value="include"/>
              <el-option label="排除对账单客户" value="exclude"/>
            </el-select>
          </el-form-item>
        </AdvancedFilterPopover>
      </AppForm>
      <el-alert v-if="error" :title="error" type="error" :closable="false">
        <el-button link @click="load">重新加载</el-button>
      </el-alert>
      <div class="invoice-batch-toolbar" v-if="canWrite">
        <el-button type="primary" :disabled="!canIssue||loading||selected.size>100" @click="sendSelected">开票需求</el-button>
        <el-button :loading="openingAdjustment" @click="sendAdjustment">作废与红冲</el-button>
        <span v-if="adjustmentHint" class="invoice-selection-warning" role="status">{{adjustmentHint}}</span>
        <span>已选 {{selected.size}} 个结算单元</span>
        <span v-if="selected.size>100" class="invoice-selection-warning">一次最多处理 100 个结算单元</span>
        <template v-if="multi">
          <template v-if="selection.length">
            <strong class="combined-amount">{{selection[0].customerName}} · 合计 {{formatFinanceAmounts(combinedInvoiceTotal(selection),financeSummaryModule(selection),selection)}}</strong>
            <el-popover trigger="click" placement="bottom-start" :width="520" :popper-style="{maxWidth:'calc(100vw - 32px)'}" title="已选结算单元">
              <template #reference><el-button link type="primary">查看已选</el-button></template>
              <div class="combined-selection">
                <div v-for="item in selection" :key="item.id">
                  <span>{{ledgerTypes[item.module]}} · {{item.label}} · {{formatFinanceAmounts(item.amounts,item.module,item)}}</span>
                  <el-button link @click="selectRow(item,false)">移除</el-button>
                </div>
              </div>
            </el-popover>
            <el-button link @click="selected.clear()">清空已选</el-button>
          </template>
          <span v-else class="combined-hint">同一客户、同一币种可跨项目合开，子客户不限。可跨页勾选。</span>
        </template>
      </div>
      <div v-if="loading||reading" role="status" class="invoice-loading">
        {{reading?'正在读取发票详情…':units.length?'已加载 '+units.length+' 个结算单元，正在补齐其余项目…':'正在核算结算单元及开票金额…'}}
      </div>
      <div v-if="showPreview" class="invoice-preview">
        <strong>项目预览（合并结算前）</strong>
        <div v-for="item in preview" :key="item.id">{{item.order_no}} · {{item.project_name}}</div>
      </div>
      <FinanceAuditTable v-else v-loading="loading&&!units.length"  :rows="paged" :columns="columns" :settings-key="module+'.invoice.settlement'" :module="multi?'all':module" :offset="(page-1)*size" custom-operations :column-filters="columnFilters" @filter="setColumnFilter" @sort="sort=$event" @price="openByProject" @statement="openByStatement">
        <template #amount="{row}">
          <div class="invoice-amount-label">{{row.unit.invoice_scope==='special'?'实际结算金额':'应收金额'}}</div>
          <ReadonlyField :model-value="formatFinanceAmounts(row.amounts,row.module,row)" source="auto"/>
          <small v-if="row.unit.ledger_pending" class="invoice-amount-pending">部分金额待补</small>
        </template>
        <template #sub-client="{row}">
          <div v-for="child in row.subClients.slice(0,row.subClients.length>4?3:4)" :key="child.id">{{child.name}}</div>
          <details v-if="row.subClients.length>4" :key="row.id" class="invoice-subclients">
            <summary>其余 {{row.subClients.length-3}} 个子客户</summary>
            <div v-for="child in row.subClients.slice(3)" :key="child.id">{{child.name}}</div>
          </details>
          <span v-if="!row.subClients.length">-</span>
        </template>
        <template #index-header>
          <el-checkbox v-if="canWrite" :model-value="allPageSelected" :indeterminate="somePageSelected&&!allPageSelected" :disabled="!canSelectPage" :title="multi&&!canSelectPage?'请先勾选一条以确定客户和币种':''" aria-label="选择本页需开票单元" @change="selectPage"/>
          序号
        </template>
        <template #index="{row,index}">
          <el-checkbox v-if="canWrite" :model-value="selected.has(row.id)" :disabled="!selectable(row)" :title="selectionHint(row)" :aria-label="'选择 '+row.label" @change="value=>selectRow(row,value)"/>
          {{index}}
        </template>
        <template #operations>
          <el-table-column label="是否需要发票" width="145">
            <template #default="{row}">{{row.unit.invoice_required==null?'待判断':row.unit.invoice_required?'需':'无需'}}</template>
          </el-table-column>
          <el-table-column label="发票状态" width="120">
            <template #default="{row}">
              <el-button link @click="showHistory(row)">{{row.unit.invoice_required===false&&!['voided','red_credited','reissued_void','reissued_red'].includes(invoiceStatusBase(row.unit.unit_invoice?.invoice_status))?'无需':statusLabel(row)}}</el-button>
            </template>
          </el-table-column>
          <el-table-column label="是否发客户" width="130">
            <template #default="{row}">{{row.unit.unit_invoice?.customer_sent?'是':'否'}}</template>
          </el-table-column>
          <el-table-column label="开票需求编号" min-width="200">
            <template #default="{row}">
              <el-button v-if="row.unit.unit_invoice?.request_number||row.unit.invoice_request_records?.[0]?.request_number" link @click="showHistory(row)">{{row.unit.unit_invoice.request_number||row.unit.invoice_request_records?.[0]?.request_number}}</el-button>
              <span v-else>-</span>
            </template>
          </el-table-column>
        </template>
      </FinanceAuditTable>
      <el-pagination v-model:current-page="page" v-model:page-size="size" :page-sizes="[10,20,50]" :total="displayed.length" layout="total,sizes,prev,pager,next"/>
      <section ref="editor" v-if="opened" v-show="paged.some(row=>row.id===opened.id)" class="invoice-editor">
        <h3>发票 · {{opened.label}}</h3>
        <FinancePageSplitHint :row="opened" />
        <p>
          <template v-if="multi">{{ledgerTypes[opened.module]}} · </template>
          客户：
          {{opened.customerName}}
           ·
          {{opened.projects.map(project=>project.orderNo).join('、')}}
        </p>
        <p v-if="opened.unit.unit_invoice?.multi_request_id" class="combined-hint">合开需求 {{opened.unit.unit_invoice.request_number}}，修改将同步到该发票关联的 {{opened.unit.unit_invoice.multi_unit_count}} 个结算单元。</p>
        <AppForm :model="draft" label-position="top" data-auto-draft="off">
          <el-form-item label="发票状态">
            <ReadonlyField v-if="invoiceReadOnly" :model-value="statusLabel(opened)" source="auto"/>
            <el-select v-else v-model="draft.invoice_status" :disabled="!canWrite">
              <el-option v-for="row in editableStatusOptions" :key="row.value" v-bind="row"/>
            </el-select>
          </el-form-item>
          <el-form-item label="是否发客户">
            <el-switch v-model="draft.customer_sent" :disabled="!canWrite||invoiceReadOnly"/>
          </el-form-item>
          <el-form-item label="发票截图及附件">
            <ScreenshotInput v-model="draft.proofs" type="textarea" :rows="3" :disabled="!canWrite||invoiceReadOnly" allow-invoice-files :invoice-order-no="opened.projects[0]?.orderNo" @uploading-change="invoiceUploading" @attachment-added="attachmentAdded=true"/>
            <ScreenshotText v-if="draft.proofs" :text="draft.proofs"/>
            <InvoiceProofDelete v-if="canWrite&&!invoiceReadOnly&&draft.proofs" :multi="!!opened.unit.unit_invoice?.multi_request_id" :disabled="loading||uploading||saving||dirty" @confirm="deleteProofs"/>
          </el-form-item>
        </AppForm>
        <small v-if="canWrite" class="invoice-auto-save" role="status">{{uploading?'附件上传中':saving?'正在保存…':dirty?'修改尚未保存':'修改后自动保存'}}</small>
      </section>
    </template>
    <template #footer>
      <el-button @click="beforeClose(()=>emit('update:modelValue',false))">关闭</el-button>
    </template>
  </DraggableFormDialog>
  <InvoiceRequestDialog v-if="requestVisible&&module==='translation'" :unit-ref="requestUnit" :unit-refs="requestUnits" :project-ids="requestIds" :merged-settlement="requestIds.length>1" @close="requestVisible=false" @sent="load"/>
  <BusinessInvoiceRequestDialog v-if="requestVisible&&module!=='translation'" v-model="requestVisible" :module="module" :project-id="multi?undefined:requestIds[0]" :unit-ref="requestUnit" :unit-refs="requestUnits" :project-ids="multi?[]:requestIds" @saved="afterRequest"/>
  <RelatedTranslationStatement v-if="relatedStatement&&relatedStatement.module==='translation'" model-value title="对账单" :settlement-scope="relatedStatement.invoiceScope||'standard'" :client-context="{id:relatedStatement.clientId,name:relatedStatement.clientShortName,clientPrimaryManagerNames:relatedStatement.clientPrimaryManagerNames,clientManager:relatedStatement.clientManager,month:relatedStatement.billingMonth,boardId:relatedStatement.statementBoardId}" :focus-board-id="relatedStatement.statementBoardId" :manager-query="managers" @update:model-value="relatedStatement=null"/>
  <RelatedBusinessStatement v-if="relatedStatement&&relatedStatement.module!=='translation'" model-value :module="relatedStatement.module" :project-id="relatedStatement.id" :projects="[relatedStatement]" :focus-board-id="relatedStatement.statementBoardId" :initial-mode="relatedStatement.auditStatementMode" :query="managers" @update:model-value="relatedStatement=null"/>
  <InvoiceLifecycleDialog v-if="historyRow" :delete-disabled="loading||uploading||saving||dirty" @deleted="afterRequest" :row="historyRow" :module="historyRow.module" @close="historyRow=null" @open-invoice="toggle(historyRow);historyRow=null" @saved="load"/>
  <InvoiceAdjustmentDialog v-if="adjustmentRefs" :module="module" :refs="adjustmentRefs" @close="adjustmentRefs=null" @saved="afterRequest"/>
</template>
<script setup>
import { matchesStatementInvoiceUnit } from '../../utils/statementInvoiceScope.js'
import {ElMessage} from 'element-plus'
import FinancePageSplitHint from './FinancePageSplitHint.vue'
import {computed,defineAsyncComponent,nextTick,onBeforeUnmount,reactive,ref,shallowRef,watch} from 'vue'
import api from '@/api'
import DraggableFormDialog from './DraggableFormDialog.vue'
import AppForm from './AppForm.vue'
import InvoiceTaxGuidance from './InvoiceTaxGuidance.vue'
import AdvancedFilterPopover from './AdvancedFilterPopover.vue'
import {getProjectStatusOptions,normalizeProjectStatus} from '@/utils/projectStatus'
import FinanceManagerFilterButton from './FinanceManagerFilterButton.vue'
import FinanceWindowManagers from './FinanceWindowManagers.vue'
import FinanceAuditTable from './FinanceAuditTable.vue'
import ReadonlyField from './ReadonlyField.vue'
import {formatFinanceAmounts} from '@/utils/interpretationCustomerFinance'
import {financeSummaryModule} from '@/utils/financeAmountDisplay'
import ScreenshotInput from './ScreenshotInput.vue'
import ScreenshotText from './ScreenshotText.vue'
import InvoiceProofDelete from './InvoiceProofDelete.vue'
import DelegatedInvoiceWorkspace from './DelegatedInvoiceWorkspace.vue'
import {financeManagerSelection} from '@/utils/financeManagerSelection'
import {invoiceActionDisabled} from '@/utils/invoiceActions'
import {ledgerTypes,selectedModules} from '@/utils/ledgerTypes'
import {invoiceRows,invoiceRef,loadInvoiceUnits,invoiceCurrency,compatibleInvoice,combinedInvoiceTotal,mergeSavedInvoices} from '@/utils/multiInvoice'
import {financeAuditColumns,auditFieldValue} from '@/utils/financeAuditRows'
import {invoiceStatusOptions,invoiceStatusLabel,invoiceStatusBase} from '@/utils/documentRequirements'
import {matchesSearchFields} from '@/utils/searchMatching'
import {hasPermission} from '@/utils/permission'
import {useDelegatedInvoiceAccess} from '@/composables/useDelegatedInvoiceAccess'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const RelatedTranslationStatement=defineAsyncComponent(()=>import('./CustomerStatementDialog.vue')),RelatedBusinessStatement=defineAsyncComponent(()=>import('./InterpretationStatementDialog.vue'))
const relatedStatement=ref(null),historyRow=ref(null),adjustmentRefs=ref(null),attachmentAdded=ref(false)
const InvoiceLifecycleDialog=defineAsyncComponent(()=>import('./InvoiceLifecycleDialog.vue')),InvoiceAdjustmentDialog=defineAsyncComponent(()=>import('./InvoiceAdjustmentDialog.vue'))
const InvoiceRequestDialog=defineAsyncComponent(()=>import('./InvoiceRequestDialog.vue')),BusinessInvoiceRequestDialog=defineAsyncComponent(()=>import('./BusinessInvoiceRequestDialog.vue'))
const props=defineProps({modelValue:Boolean,module:{type:String,default:'translation'},query:{type:Object,default:()=>({})},scopeOrder:Object,statementFilter:Object,initialSettlementScope:{type:String,default:''}})
const multi=computed(()=>props.module==='multi')
const moduleKeys=selectedModules('all')
const emit=defineEmits(['update:modelValue','saved','invoice-saved'])
const canWrite=hasPermission('projects:write')||hasPermission('finance:write'),delegatedAllowed=useDelegatedInvoiceAccess(()=>props.modelValue&&!multi.value)
const managers=ref(financeManagerSelection(props.query,!props.scopeOrder)),units=shallowRef([]),loading=ref(false),error=ref(''),tab=ref('invoice'),page=ref(1),size=ref(20),sort=ref({}),columnFilters=reactive({}),opened=ref(null),saving=ref(false),uploading=ref(false),requestVisible=ref(false),requestIds=ref([]),requestUnit=ref(null),requestUnits=ref([]),selected=ref(new Set())
const defaultFilters=()=>({modules:[],client:'',keyword:'',months:[],status:'',required:'',clients:[],projectStatuses:[],statementMode:'',settlementScope:''})
const advancedVisible=ref(false),filters=reactive(defaultFilters()),applied=ref({...filters}),draft=reactive({invoice_status:'issued',proofs:'',customer_sent:false})
const original=ref('')
let controller,sequence=0,timer,saveTimer,detailController
const preview=shallowRef([]),reading=ref(false)
const showPreview=computed(()=>loading.value&&!units.value.length&&preview.value.length&&
  !Object.values(applied.value).some(v=>Array.isArray(v)?v.length:v)&&!Object.keys(columnFilters).length)
const invoiceReadOnly=computed(()=>!!opened.value&&['voided','red_credited'].includes(opened.value.unit.unit_invoice?.invoice_status)&&!opened.value.unit.unit_invoice?.pending_issue_request)
const editableStatusOptions=invoiceStatusOptions.filter(item=>['unissued','partial','issued'].includes(item.value))
const dirty=computed(()=>!!opened.value&&JSON.stringify(draft)!==original.value),columns=financeAuditColumns.slice(0,6)
const projectStatusOptions=computed(()=>multi.value
  ? moduleKeys.flatMap(type=>getProjectStatusOptions(type).map(item=>({label:ledgerTypes[type]+' · '+item.label,value:type+':'+item.value})))
  : getProjectStatusOptions(props.module))
const advancedCount=computed(()=>[filters.required,filters.clients.length,filters.projectStatuses.length,filters.statementMode].filter(Boolean).length)
const customerOptions=computed(()=>{const values=new Map();for(const unit of units.value){if(unit.client_id)values.set('client:'+unit.client_id,{value:'client:'+unit.client_id,label:unit.client_short_name||unit.client_name||'客户'});for(const row of unit.audit_projects||[])if(row.sub_client_id)values.set('sub:'+row.sub_client_id,{value:'sub:'+row.sub_client_id,label:row.sub_client_short_name||row.sub_client_name||'子客户'})}return [...values.values()]})
function matchesAdvanced(row){
  const query=applied.value
  if (query.required==='unknown'&&row.unit.invoice_required!=null) return false
  if (query.required==='yes'&&row.unit.invoice_required!==true) return false
  if (query.required==='no'&&row.unit.invoice_required!==false) return false
  if (query.clients.length&&!query.clients.some(key=>key==='client:'+row.customerId||row.subClients.some(child=>key==='sub:'+child.id))) return false
  if (query.projectStatuses.length){
    const matches=(row.unit.audit_projects||[]).some(member=>{
      const status=normalizeProjectStatus(row.module,member.project_status)
      if (multi.value) return query.projectStatuses.includes(row.module+':'+status)
      return query.projectStatuses.some(value=>normalizeProjectStatus(row.module,value)===status)
    })
    if (!matches) return false
  }
  return !query.statementMode||(query.statementMode==='include')===row.projects.some(project=>project.statementRequired)
}
const managerRows=computed(()=>units.value.flatMap(row=>row.audit_projects||row.items||[row]))
const allRows=computed(()=>invoiceRows(units.value,props.module))
const displayed=computed(()=>{
  const query=applied.value
  const rows=allRows.value.filter(row=>{
    if (query.modules.length&&!query.modules.includes(row.module)) return false
    if (props.scopeOrder&&!row.projects.some(item=>item.id===String(props.scopeOrder.rootId||props.scopeOrder.id))) return false
    if (query.settlementScope&&(row.unit.invoice_scope||'standard')!==query.settlementScope) return false
    if (!matchesAdvanced(row)) return false
    const names=[row.customerName,row.unit.client_name,row.unit.client_full_name,...row.subClients.map(item=>item.name)]
    for (const item of row.unit.audit_projects||[]) names.push(item.client_name,item.client_full_name,item.sub_client_name,item.sub_client_full_name)
    if (!matchesSearchFields(names,query.client)) return false
    const fields=[row.label,...row.projects.flatMap(item=>[item.orderNo,item.projectName])]
    if (multi.value) fields.push(ledgerTypes[row.module])
    if (!matchesSearchFields(fields,query.keyword)) return false
    if (query.months?.length&&!row.months.some(month=>query.months.includes(month))&&!row.projects.some(item=>query.months.includes(item.billingMonth))) return false
    if (query.status&&invoiceStatusBase(row.unit.unit_invoice?.invoice_status)!==query.status) return false
    return columns.every(column=>{
      const condition=columnFilters[column.key]
      if (!condition) return true
      const value=auditFieldValue(row,column.key)
      return condition.op==='is_empty'?!String(value).trim():matchesSearchFields([value],condition.value??condition)
    })
  })
  if (sort.value.prop&&sort.value.order) rows.sort((a,b)=>auditFieldValue(a,sort.value.prop).localeCompare(auditFieldValue(b,sort.value.prop),'zh-CN',{numeric:true})*(sort.value.order==='ascending'?1:-1))
  return rows
})
const paged=computed(()=>displayed.value.slice((page.value-1)*size.value,page.value*size.value))
const selection=computed(()=>(multi.value?allRows.value:displayed.value).filter(row=>selected.value.has(row.id)))
const issued=row=>['issued','partial','reissued_void','reissued_red'].includes(invoiceStatusBase(row.unit.unit_invoice?.invoice_status))
function selectionHint(row){
  if(!multi.value) return ''
  if(!row.unit.client_id) return '请先关联客户'
  if(!invoiceCurrency(row)) return '需有完整的单一币种开票金额'
  const first=selection.value[0]
  if(first&&row.customerId!==first.customerId) return '只能合开同一客户的项目'
  if(first&&invoiceCurrency(row)!==invoiceCurrency(first)) return '不同币种请分开发送'
  return ''
}
const selectable=row=>(row.unit.invoice_required===true||issued(row))&&!selectionHint(row)
const canIssue=computed(()=>selection.value.length>0&&selection.value.every(row=>
  row.unit.invoice_required===true&&(!multi.value||compatibleInvoice(row,selection.value[0]))))
const eligible=computed(()=>paged.value.filter(selectable))
const canSelectPage=computed(()=>eligible.value.length>0&&(!multi.value||eligible.value.every(row=>compatibleInvoice(row,eligible.value[0]))))
const allPageSelected=computed(()=>eligible.value.length>0&&eligible.value.every(row=>selected.value.has(row.id)))
const somePageSelected=computed(()=>eligible.value.some(row=>selected.value.has(row.id)))
function selectRow(row,value){if(!value)selected.value.delete(row.id);else if(selectable(row))selected.value.add(row.id)}
function selectPage(value){if(!value||canSelectPage.value)for(const row of eligible.value)selectRow(row,value)}
const openingAdjustment=ref(false)
const adjustmentHint=computed(()=>{
  if(loading.value)return '发票正在加载'
  if(!selection.value.length)return '作废或红冲前，请先勾选已开票或部分开票的结算单元'
  if(selected.value.size>100)return '一次最多处理 100 个结算单元'
  if(uploading.value||saving.value)return '发票正在上传或保存，请稍候'
  const pending=selection.value.find(row=>row.unit.unit_invoice?.pending_adjustment)
  if(pending){
    const invoice=pending.unit.unit_invoice
    const events=(invoice.events||[]).filter(e=>e.request_id===invoice.pending_adjustment)
    const received=events.find(e=>e.kind==='adjustment_received')
    const request=events.find(e=>e.kind==='red_requested'||e.kind==='void_requested')
    const label=request?.kind==='red_requested'?'红冲':request?.kind==='void_requested'?'作废':'作废或红冲'
    return [pending.unit.ledger_label,'已有'+label+'需求',request?.request_number,
      received?received.name+'已接收，待完成':'等待开票人接收','请查看发票流程，勿重复发起'].filter(Boolean).join(' · ')
  }
  if(!selection.value.every(issued))return '所选项目含未开票或已作废、已红冲的发票，请重新勾选'
  return ''
})
async function sendAdjustment(){
  if(openingAdjustment.value)return
  if(adjustmentHint.value){ElMessage.warning(adjustmentHint.value);return}
  openingAdjustment.value=true
  try{
    if(!await confirmClose()){ElMessage.warning(error.value||'发票变更尚未保存，请先完成保存');return}
    if(adjustmentHint.value){ElMessage.warning(adjustmentHint.value);return}
    adjustmentRefs.value=selection.value.map(row=>invoiceRef(row,multi.value))
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'打开作废与红冲需求失败'))}
  finally{openingAdjustment.value=false}
}
async function sendSelected(){
  if(loading.value||!canIssue.value||!await confirmClose())return
  const rows=selection.value
  requestUnit.value=null
  requestUnits.value=rows.map(row=>invoiceRef(row,multi.value))
  requestIds.value=[...new Set(rows.map(row=>row.projects[0].id))]
  requestVisible.value=!!requestUnits.value.length
}
watch([page,size],()=>{if(!multi.value)selected.value.clear()})
const statusLabel=row=>invoiceStatusLabel(row.unit.unit_invoice?.invoice_status)
function apply(){clearTimeout(timer);if(!multi.value)selected.value.clear();applied.value=JSON.parse(JSON.stringify(filters));page.value=1}
function queue(text){clearTimeout(timer);if(!text?.trim())apply();else timer=setTimeout(apply,400)}
function clearAdvanced(){Object.assign(filters,{required:'',clients:[],projectStatuses:[],statementMode:''});apply()}
function reset(){selected.value.clear();Object.assign(filters,defaultFilters());for(const key of Object.keys(columnFilters))delete columnFilters[key];apply()}
function setColumnFilter({key,value}){if(!multi.value)selected.value.clear();columnFilters[key]=value;page.value=1}
async function confirmClose(){clearTimeout(saveTimer);if(uploading.value||saving.value)return false;if(dirty.value){await save();return !dirty.value}return true}
const editor=ref(null)
function readParams(){
  return {...managers.value,client_id:props.statementFilter?.clientId||props.scopeOrder?.clientId||props.query.client_id,
    months:props.statementFilter?.months,period_number:props.statementFilter?.periodNumber||undefined}
}
async function fullRow(row){
  detailController?.abort()
  const request=detailController=new AbortController()
  reading.value=true
  try{
    const data=await api.get('/invoice-parties/settlement-units/'+row.module,{
      params:{...readParams(),view:'detail',unit_id:row.unit.id,client_id:row.unit.client_id||readParams().client_id},
      paramsSerializer:{indexes:null},signal:request.signal,timeout:300000,
    })
    if(request.signal.aborted)return
    const unit=data.items.find(item=>item.id===row.unit.id)
    if(!unit||unit.invoice_version!==row.unit.invoice_version){
      ElMessage.warning('结算范围或金额已变更，请重新加载后查看')
      return
    }
    return invoiceRows([{...unit,module:row.module}],props.module)[0]
  }catch(e){
    if(!request.signal.aborted)ElMessage.error(getLocalizedErrorMessage(e,'发票详情读取失败'))
  }finally{if(detailController===request)reading.value=false}
}
async function showHistory(row){
  const full=await fullRow(row)
  if(full)historyRow.value=full
}
async function toggle(row){
  if(loading.value){ElMessage.info('正在补齐发票列表，请稍候');return}
  if(reading.value)return
  let invoice=row.unit.unit_invoice||{}
  const active=opened.value?.id===row.id
  const state=row.unit.invoice_required===false?'not_required':invoice.invoice_status
  if (!invoice.multi_request_id&&invoiceActionDisabled(state,active)) return
  if (!await confirmClose()) return
  if (active){opened.value=null;return}
  if(row.unit.invoice_summary){
    row=await fullRow(row)
    if(!row)return
    invoice=row.unit.unit_invoice||{}
  }
  opened.value=row
  const reissue=['voided','red_credited'].includes(invoice.invoice_status)&&invoice.pending_issue_request
  const issuedAgain=['reissued_void','reissued_red'].includes(invoiceStatusBase(invoice.invoice_status))
  Object.assign(draft,{
    invoice_status:reissue?'unissued':issuedAgain?'issued':invoice.invoice_status||'unissued',
    proofs:reissue?'':invoice.proofs||'',
    customer_sent:!!invoice.customer_sent,
  })
  original.value=JSON.stringify(draft)
  await nextTick()
  editor.value?.scrollIntoView({block:'nearest'})
}
function openByProject(project){const row=paged.value.find(item=>item.projects.some(value=>value.id===project.id));if(row)void toggle(row)}
function openByStatement(value){relatedStatement.value=value}
function afterRequest(){
  opened.value=null
  emit('saved')
  void load()
}
async function load(){
  controller?.abort()
  const request=controller=new AbortController(),seq=++sequence
  detailController?.abort()
  loading.value=true;error.value='';selected.value.clear()
  preview.value=[]
  if(!dirty.value)units.value=[]
  const params=readParams()
  const options={params,paramsSerializer:{indexes:null},signal:request.signal,timeout:300000}
  const current=()=>seq===sequence&&!request.signal.aborted
  function publish(items){
    if(!current())return
    units.value=props.statementFilter?items.filter(unit=>matchesStatementInvoiceUnit(unit,props.statementFilter)):items
  }
  try{
    if(!props.statementFilter&&!props.scopeOrder&&!multi.value&&!props.initialSettlementScope){
      api.get('/invoice-parties/settlement-units/'+props.module,{...options,params:{...params,view:'preview'}})
        .then(data=>{if(current()&&loading.value)preview.value=data.items}).catch(()=>{})
    }
    const items=await loadInvoiceUnits(api,props.module,options,publish)
    if(!current())return
    publish(items)
    if(historyRow.value){
      const previous=historyRow.value
      const row=allRows.value.find(row=>row.id===previous.id)
      const refreshed=row?await fullRow(row):null
      if(!current())return
      if(historyRow.value===previous)historyRow.value=refreshed
    }
    if(!dirty.value)opened.value=null
    page.value=1
  }catch(e){
    if(!request.signal.aborted&&seq===sequence){
      error.value=getLocalizedErrorMessage(e,'发票结算范围加载失败')
      if(!dirty.value)units.value=[]
    }
  }finally{if(seq===sequence)loading.value=false}
}
async function save(){
  if(!canWrite||!opened.value||saving.value||uploading.value||!dirty.value)return
  const savedDraft=JSON.stringify(draft)
  saving.value=true;error.value=''
  try{
    const row=opened.value,requestId=row.unit.unit_invoice?.multi_request_id
    let changes
    if(requestId){
      const result=await api.put('/interpretation-customer-finance/invoice-requests/multi/request/'+requestId+'/invoice',
        {...JSON.parse(savedDraft),unit_refs:[invoiceRef(row,true)]},{timeout:60000})
      changes=result.items
    }else{
      const updated=await api.put('/invoice-parties/settlement-units/'+row.module+'/'+row.customerId,
        {...JSON.parse(savedDraft),unit_id:row.unit.id,version:row.unit.invoice_version})
      changes=[{...updated,module:row.module}]
    }
    units.value=mergeSavedInvoices(units.value,changes)
    opened.value=allRows.value.find(item=>item.id===row.id)||row
    original.value=savedDraft
    emit('saved')
    emit('invoice-saved',opened.value.unit)
  }catch(e){error.value=getLocalizedErrorMessage(e,'发票保存失败')}
  finally{saving.value=false;if(!error.value&&dirty.value)queueSave()}
}
async function deleteProofs(){
  if(!opened.value||!canWrite||invoiceReadOnly.value||dirty.value||uploading.value||saving.value)return
  const previous=draft.proofs
  draft.proofs=''
  await save()
  if(error.value && !draft.proofs)draft.proofs=previous
}
function invoiceUploading(value){uploading.value=value;if(!value&&attachmentAdded.value){attachmentAdded.value=false;draft.invoice_status='issued';queueSave()}}
function queueSave(){clearTimeout(saveTimer);if(canWrite&&dirty.value&&!uploading.value&&!saving.value)saveTimer=setTimeout(save,400)}
watch(()=>JSON.stringify(draft),queueSave)
watch(uploading,value=>{if(!value)queueSave()})
async function beforeClose(done){if(await confirmClose())done()}
watch(()=>[props.modelValue,props.module],([value])=>{if(value){tab.value='invoice';Object.assign(filters,defaultFilters(),{settlementScope:props.initialSettlementScope});apply();void load()}else {controller?.abort();detailController?.abort()}},{immediate:true})
onBeforeUnmount(()=>{sequence++;controller?.abort();detailController?.abort();clearTimeout(timer);clearTimeout(saveTimer)})
defineExpose({confirmClose})
</script>
<style>.settlement-invoice-workspace{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.settlement-invoice-workspace>.el-dialog__body{flex:1;min-height:0;overflow:auto}.settlement-invoice-workspace>.el-dialog__header,.settlement-invoice-workspace>.el-dialog__footer{flex:none}.settlement-invoice-workspace>.el-dialog__footer{border-top:1px solid var(--el-border-color-light)}</style>
<style scoped>
.invoice-loading{color:var(--el-color-primary);padding:6px 0}
.invoice-preview{max-height:48vh;overflow:auto;line-height:2.3;color:var(--el-text-color-secondary)}
.invoice-preview div{border-bottom:1px solid var(--el-border-color-light)}
.invoice-selection-warning{color:var(--el-color-danger)}
.combined-amount{color:var(--el-color-primary)}
.combined-hint{font-size:13px;color:var(--el-text-color-secondary)}
.combined-selection{max-height:min(360px,48vh);overflow:auto}
.combined-selection>div{display:flex;justify-content:space-between;gap:10px;align-items:center;padding:6px 0;overflow-wrap:anywhere}
.invoice-batch-toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:14px;margin:8px 0 14px}.invoice-header{display:flex;align-items:center;gap:14px;flex-wrap:wrap}.invoice-editor{border:1px solid var(--el-border-color-light);border-radius:8px;padding:16px;margin-top:20px}.invoice-editor .el-select{max-width:220px}.el-pagination{margin-top:14px}</style>

<style>
.settlement-invoice-workspace>.el-dialog__header{display:flex;align-items:center;gap:20px}
.settlement-invoice-workspace>.el-dialog__header .app-window-header-main{flex:1;min-width:0}
.settlement-invoice-workspace>.el-dialog__header .app-window-header-meta{flex:none;margin:0;justify-content:flex-end}
.invoice-tax-popover-content{max-height:min(560px,calc(100vh - 180px));overflow-y:auto}
.invoice-tax-popover-content .invoice-tax-guidance{margin:0;border:0;background:transparent;padding:0}
@media(max-width:640px){.settlement-invoice-workspace>.el-dialog__header{flex-wrap:wrap}.settlement-invoice-workspace>.el-dialog__header .app-window-header-meta{margin-left:auto}}
</style>
<style scoped>
.invoice-tab-toolbar{display:flex;align-items:center;justify-content:space-between;gap:16px;border-bottom:2px solid var(--el-border-color-light);margin-bottom:14px}
.invoice-tab-toolbar .el-tabs{flex:1;min-width:0}
.invoice-tab-toolbar :deep(.el-tabs__header){margin:0}
.invoice-tab-toolbar :deep(.el-tabs__nav-wrap::after){display:none}
.invoice-tab-title{padding:12px 0;border-bottom:2px solid var(--el-color-primary)}
.invoice-tax-trigger{flex:none}
.invoice-query-form{display:flex;align-items:flex-start;flex-wrap:wrap;gap:0 16px}
.invoice-query-form :deep(.el-form-item){margin-right:0;margin-bottom:14px}
.invoice-query-form :deep(.el-form-item__content){min-width:0}
.invoice-query-form .el-input{width:220px}
.invoice-query-form .invoice-keyword .el-input{width:300px}
.invoice-query-form .el-select{width:140px}
.invoice-query-form .invoice-status-filter{flex:0 0 auto}
.invoice-query-form .invoice-status-select{width:168px;min-width:168px}
.invoice-query-form .invoice-status-filter :deep(.el-form-item__label){white-space:nowrap}
.invoice-query-form :deep(.el-date-editor){width:240px}
.invoice-subclients summary{cursor:pointer;color:var(--el-color-primary);white-space:normal}
@media(max-width:640px){.invoice-query-form .el-input,.invoice-query-form .invoice-keyword .el-input,.invoice-query-form :deep(.el-date-editor){width:min(300px,calc(100vw - 100px))}}
</style>

<style scoped>.invoice-amount-label{font-size:12px;color:var(--el-text-color-secondary);margin-bottom:8px}.invoice-amount-pending{display:block;margin-top:6px;color:var(--el-color-warning)}</style>
