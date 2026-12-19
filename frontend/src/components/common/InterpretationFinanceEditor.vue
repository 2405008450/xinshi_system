<template>
  <span>
    <el-button v-if="!hideTrigger" :disabled="!targetId&&!deferSave" :link="scope==='project'&&!deferSave" type="primary" @click="open()">{{scope==='client'?'口译参考价及调整记录':'价格与付款'}}</el-button>
    <DraggableFormDialog v-model="visible" append-to-body class="interpretation-finance-dialog" width="min(1280px, calc(100vw - 32px))" top="5vh" :before-close="close" :close-on-click-modal="false">
      <template #header>
        <DialogFieldSearchHeader class="interpretation-finance-heading" ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="scope==='client'?'客户口译参考价':`${historyOnly?'修改记录':'价格与付款'}${context.order_no?' · '+context.order_no:''}`" copyable-title :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch">
          <template v-if="scope==='project'" #actions>
            <span class="interpretation-finance-meta" @mousedown.stop>
              <span class="interpretation-finance-project-name">{{context.project_name||'-'}}</span>
              <span>客户简称：<ClientManagementLink :value="context.client_short_name" :row="context" show-sub-client /></span>
              <FinanceWindowManagers :rows="[context]"/>
            </span>
            <SubClientPeriodProjects v-if="visible&&targetId&&context.sub_client_id" module="interpretation" :project-id="String(targetId)" :period-key="`${draft?.settlement.billing_month||context.billing_month}:${draft?.settlement.period_number||0}`" />
          </template>
        </DialogFieldSearchHeader>
      </template>
      <div ref="body" v-loading="loading||saving">
        <el-alert v-if="error" :title="error" type="error" :closable="false" />
        <el-button v-if="loadFailed" link type="primary" @click="open({history:historyOnly})">重新加载财务信息</el-button>
        <CustomerFinanceModuleTabs v-model="financeModule" module="interpretation" :enabled="scope==='project'" :client-id="context.client_id"><template #interpretation>
        <AppForm v-if="draft&&!loading&&!historyOnly" ref="form" :model="draft" label-position="top" :disabled="saving||!canWrite||!context.ready"><el-tabs v-model="settlementTab" aria-label="订单结算信息" :before-leave="leaveSettlementTab"><el-tab-pane :label="scope==='project'?'本订单情况':'客户参考价'" name="order">
          <div v-if="scope==='project'" class="interpretation-order-config">
            <section class="finance-region interpretation-settlement-region" data-dialog-field-search-group data-dialog-field-search-group-title="结算模式">
              <FinanceSettingsDisclosure title="结算模式" :reset-key="`${targetId}:${visible}`">
              <el-form-item prop="settlement.payment_method" data-dialog-field-search-label="结算模式" :rules="[{validator:validateSettlement,trigger:'change'}]">
                <el-radio-group v-model="draft.settlement.payment_method" aria-label="结算模式" class="interpretation-settlement-options">
                  <div v-for="(label,mode) in settlementModeLabels" :key="mode">
                    <el-radio :value="mode" :disabled="mode==='sub_client'&&!context.sub_client_id">{{label}}</el-radio>
                    <p>{{settlementHints[mode]}}</p>
                  </div>
                </el-radio-group>
              </el-form-item>
                          <ProjectBillingPeriods :value="context" module="interpretation"/>
              <el-form-item label="账单月份"><div class="interpretation-billing-period"><ReadonlyField :model-value="[draft.settlement.billing_month||context.billing_month||'保存后自动生成',draft.settlement.period_number?'第'+draft.settlement.period_number+'期':'整月（不分期）'].join(' · ')" source="auto" /><el-button :disabled="!settingsWritable||!targetId" @click="billingPeriodVisible=true">调整账期</el-button></div></el-form-item>
              <small v-if="!settingsWritable&&canWrite">请先保存当前收费修改，再调整共享设置或账期。</small>
            </FinanceSettingsDisclosure>
            <FinanceSettingsDisclosure class="finance-pricing-controls" title="计价方式" :reset-key="`${targetId}:${visible}`">
              <el-form-item data-dialog-field-search-label="计价方式">
                <el-radio-group :model-value="draft.settlement.pricing_mode" :disabled="pricingModeSwitching" aria-label="计价方式" @update:model-value="changePricingMode">
                  <el-radio-button value="time">工作量</el-radio-button>
                  <el-radio-button value="fixed">固定收费</el-radio-button>
                </el-radio-group>
              </el-form-item>
          <div v-if="draft.settlement.pricing_mode==='time'" class="finance-reference-actions">
            <small v-if="scope==='project'" style="color:var(--el-color-danger)">保存项目单价后自动同步客户参考价及匹配项目；工作量、折扣和调整后总价保留。</small>
            <el-form-item label="客户参考价"><el-button :disabled="!context.reference_rates?.length" @click="adopt">采用匹配方向的客户参考价</el-button></el-form-item>
            <el-form-item v-if="canWriteClients&&context.client_id&&context.library_revision!=null" label="同步客户参考价">
              <el-button @click="save(true)">保存并同步单价至客户信息…</el-button>
            </el-form-item>
          </div>
            </FinanceSettingsDisclosure>
            </section>

            <FinanceSettingsDisclosure class="finance-region interpretation-document-region" title="客户结算设置" :reset-key="`${targetId}:${visible}`">
              <FinanceSubjectSelect v-if="scope==='project'" v-model="draft.settlement.statement_subject_key" :special="draft.settlement.payment_method==='special'" /><TranslationDocumentRequirements module="interpretation" :model-value="documentModel" editable-invoice @update:model-value="updateDocuments" @customer-settings="customerSettingsVisible=true" @quotation="quotationVisible=true" @statement="statementVisible=true" @invoice="invoiceVisible=true" />
              <SubClientFinancePreferences default-collapsed :reset-key="`${targetId}:${visible}`" v-if="context.sub_client_id&&targetId" module="interpretation" :sub-client-id="context.sub_client_id" :month="draft.settlement.billing_month||context.billing_month" :period="draft.settlement.period_number" :can-write="settingsWritable">
                <template #document-action="{kind}"><el-button v-if="kind==='quotation'&&draft.settlement.quotation_required" link @click="quotationVisible=true">打开报价单</el-button><el-button v-if="kind==='statement'&&draft.settlement.statement_required" link @click="statementVisible=true">打开对账单</el-button><el-button v-if="kind==='invoice'&&documentModel.invoiceRequired" link @click="invoiceVisible=true">开具</el-button></template>
                <template #settings-link><el-button link @click="customerSettingsVisible=true">客户管理 · 子客户结算设置</el-button><small>修改后自动同步</small></template>
              </SubClientFinancePreferences>

            </FinanceSettingsDisclosure>
          </div>
          <FinancePriceTotalPanel v-if="scope==='project'" :reset-key="`${targetId}:${visible}`"><template #unit><p v-if="draft.settlement.pricing_mode==='fixed'">当前采用固定收费，在下方总价区域填写金额。</p><InterpretationFinanceFields :client-id="financeClientId" v-model="draft" :directions="activeDirections" :project-types="context.project_types||project.projectTypes||[]" compact hide-totals/></template><template #fees><AdditionalServicePrices :client-id="financeClientId" v-model="draft.additional_fees" v-model:workload-counts="draft.workload_counts" module="interpretation" :rates="draft.rates" :tax-basis="draft.settlement.tax_basis" :readonly="saving||!canWrite"/></template><template #total><InterpretationSettlementAmounts :client-id="financeClientId" v-model="draft"/></template></FinancePriceTotalPanel>
          <InterpretationFinanceFields :client-id="financeClientId" v-else v-model="draft" :directions="activeDirections" :project-types="context.project_types||project.projectTypes||[]" reference-only/>
          <template v-if="scope==='project'">
            <InterpretationPaymentRegistration :statement-totals="context.payment_plan_statement_totals" :client-id="financeClientId" v-if="draft.settlement.payment_method==='individual'" v-model="draft" :project-id="targetId?String(targetId):''" :can-write="canWrite" :can-confirm="canManageHr()&&!deferSave&&!!context.revision" :confirm-disabled="saving||signature()!==original" @confirm-payment="confirmPayment" @invoice-saved="refreshQuotationRevision" />
            <p v-else class="finance-region">切换至 <el-button link type="primary" @click="settlementTab='merged'">{{settlementModeLabels[draft.settlement.payment_method]}}</el-button> 选项卡查看结算情况和登记付款。</p>
            <p v-if="deferSave">收费和报价单随项目保存，对账单使用已保存的收费。</p>
          </template>
        </el-tab-pane>
        <el-tab-pane v-if="hasMergedSettlement" :label="settlementModeLabels[draft.settlement.payment_method]" name="merged" lazy>
          <el-alert v-if="!targetId" title="请先保存项目，再查看合并结算情况。" type="info" :closable="false" />
          <el-alert v-else-if="signature()!==original||(deferSave&&pending&&!pendingMatchesSaved)" title="请先保存当前收费修改，再查看对应结算范围。" type="info" :closable="false" />
          <InterpretationMergedSettlement v-else-if="visible&&settlementTab==='merged'" :key="`${targetId}:${draft.settlement.payment_method}:${context.revision}`" :project-id="String(targetId)" :project="documentProjects[0]" :mode="draft.settlement.payment_method" :month="draft.settlement.billing_month||context.billing_month" :can-write="canWrite" @saved="refreshFinanceSubject" @invoice="invoiceVisible=true" @payment-state="mergedPaymentState=$event" />
        </el-tab-pane></el-tabs></AppForm>
        <p v-if="scope==='project'&&!historyOnly">对应税口径未填写的项目不参与该口径合计；未填写不代表零税率。</p>

        <template v-if="scope==='client' && visible">
          <p v-if="signature()!==original" class="finance-text">请先保存或放弃当前修改，再引入项目单价。</p>
          <CustomerRateDifferences module="interpretation" :client-id="targetId" :revision="context.revision||0" :disabled="saving || signature()!==original" @saved="open" />
        </template>
        <div v-if="targetId" class="finance-adjustment-history"><el-button @click="historyDialogVisible=true">修改记录</el-button><FinanceChangeHistoryDialog :client-id="financeClientId" v-model="historyDialogVisible" module="interpretation" :scope="scope" :project-id="String(targetId)" :order-no="context.order_no"/></div>

        </template></CustomerFinanceModuleTabs>
      </div>
      <template #footer><el-button :disabled="saving" @click="close()">关闭</el-button><el-button v-if="canWrite&&!historyOnly&&(scope==='client'||financeModule==='interpretation')" type="primary" :disabled="loading||!draft||!context.ready||mergedPaymentState.dirty||mergedPaymentState.busy" :loading="saving" @click="save()">{{deferSave?'应用到项目':'保存'}}</el-button></template>
    </DraggableFormDialog>
    <DraggableFormDialog class="oral-customer-settings-dialog" v-model="customerSettingsVisible" title="客户管理 · 客户财务设置" width="min(960px,calc(100vw - 32px))" append-to-body>
      <InterpretationCustomerPreferences v-if="context.client_id" module="all" :client-id="context.client_id" :can-write="settingsWritable && canWriteClients" />
      <InterpretationCustomerPreferences v-if="context.client_id" terms-only :client-id="context.client_id" :can-write="settingsWritable" />
      <SubClientFinancePreferences v-if="context.sub_client_id" module="interpretation" :sub-client-id="context.sub_client_id" :month="draft?.settlement.billing_month||context.billing_month" :period="draft?.settlement.period_number" :can-write="settingsWritable" />
      <template #footer><el-button @click="customerSettingsVisible=false">关闭</el-button></template>
    </DraggableFormDialog>
    <OrderBillingPeriodDialog v-if="billingPeriodVisible" module="interpretation" :project-id="String(targetId)" :month="draft?.settlement.billing_month||context.billing_month" @close="billingPeriodVisible=false" @saved="billingPeriodVisible=false;open();emit('saved')" />
    <InterpretationInvoiceDialog v-if="invoiceVisible" v-model="invoiceVisible" :project-id="String(targetId||'')" :can-write="canWrite" @saved="refreshQuotationRevision" />
    <CustomerQuotationDialog :client-id="financeClientId" v-if="quotationVisible" v-model="quotationVisible" module="interpretation" :defer-save="deferSave"
      :projects="documentProjects" :draft-project="quotationProject" :draft="quotationDraft||context.quotation||quotationDefaults"
      @update:draft="quotationDraft=$event" @saved="refreshQuotationRevision" />
    <InterpretationStatementDialog v-if="statementVisible" v-model="statementVisible" :project-id="targetId" :projects="documentProjects" @saved="refreshFinanceSubject" />
  </span>
</template>
<script setup>
import FinancePriceTotalPanel from './FinancePriceTotalPanel.vue'
import AdditionalServicePrices from './AdditionalServicePrices.vue'
import FinanceSettingsDisclosure from './FinanceSettingsDisclosure.vue'
import FinanceWindowManagers from './FinanceWindowManagers.vue'

import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
const listPageSize=ref(10)
import { translationSettlementModeLabels as settlementModeLabels } from '@/utils/settlementModes'
import FinanceSubjectSelect from './FinanceSubjectSelect.vue'
import {notifyInvoiceParties,invoicePartiesEvent,connectInvoiceParties} from '@/api/invoiceParties'
import CustomerQuotationDialog from './CustomerQuotationDialog.vue'
import TranslationDocumentRequirements from './TranslationDocumentRequirements.vue'
import SubClientFinancePreferences from './SubClientFinancePreferences.vue'
import SubClientPeriodProjects from './SubClientPeriodProjects.vue'
import InterpretationCustomerPreferences from './InterpretationCustomerPreferences.vue'
import InterpretationInvoiceDialog from './InterpretationInvoiceDialog.vue'
import OrderBillingPeriodDialog from './OrderBillingPeriodDialog.vue'
import InterpretationStatementDialog from './InterpretationStatementDialog.vue'
import InterpretationMergedSettlement from './InterpretationMergedSettlement.vue'
import ClientManagementLink from './ClientManagementLink.vue'
import CustomerFinanceModuleTabs from './CustomerFinanceModuleTabs.vue'
import {computed,ref,onBeforeUnmount,watch} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import CustomerRateDifferences from './CustomerRateDifferences.vue'
import InterpretationFinanceFields from './InterpretationFinanceFields.vue'
import FinanceChangeHistoryDialog from './FinanceChangeHistoryDialog.vue'
const historyDialogVisible=ref(false)
import InterpretationSettlementAmounts from './InterpretationSettlementAmounts.vue'
import InterpretationPaymentRegistration from './InterpretationPaymentRegistration.vue'
import ReadonlyField from './ReadonlyField.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {getInterpretationFinance,saveInterpretationFinance,getInterpretationFinanceHistory} from '@/api/interpretationCustomerFinance'
import {emptyInterpretationFinance,financeDraft,financeSummary,formatFinanceAmounts,interpretationCurrencies,interpretationFinancePayload,interpretationFinanceTotals} from '@/utils/interpretationCustomerFinance'
import {formatBusinessDateTime as formatTime} from '@/utils/dateTime'
import {getProjectStatusLabel} from '@/utils/projectStatus'
import {hasPermission,canManageHr} from '@/utils/permission'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {requestInterpretationPricingModeSwitch} from '@/utils/interpretationPricingModeSwitch'
const props=defineProps({
  scope:{type:String,default:'project'},targetId:{type:[String,Number],default:''},canWrite:Boolean,
  deferSave:Boolean, hideTrigger:Boolean, project:{type:Object,default:()=>({})}, pending:{type:Object,default:null},
})
const emit=defineEmits(['saved','update:pending'])
const canWriteClients=hasPermission('clients:write')
const financeModule=ref('interpretation')
const settlementTab=ref('order'),mergedPaymentState=ref({dirty:false,busy:false})
async function allowMergedPaymentClose(){if(mergedPaymentState.value.busy)return false;if(!mergedPaymentState.value.dirty)return true;try{await ElMessageBox.confirm('合并结算付款尚未保存，是否放弃？','确认离开',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}}
async function leaveSettlementTab(next,previous){return previous!=='merged'||next==='merged'||await allowMergedPaymentClose()}
const customerSettingsVisible=ref(false),billingPeriodVisible=ref(false),invoiceVisible=ref(false)
const settingsWritable=computed(()=>props.canWrite&&!props.deferSave&&!saving.value&&!!draft.value&&signature()===original.value)
const documentModel=computed(()=>({id:String(props.targetId||''),rootId:String(props.targetId||''),clientId:context.value.client_id,subClientId:context.value.sub_client_id,settlementParty:context.value.settlement_party,
  quotationRequired:!!draft.value?.settlement.quotation_required,statementRequired:draft.value?.settlement.statement_required!==false,
  invoiceRequired:draft.value?.settlement.invoice_requirement_override??(draft.value?.settlement.tax_basis==='incl_tax'),
  invoiceRequirementOverride:draft.value?.settlement.invoice_requirement_override??null,paymentMethod:draft.value?.settlement.payment_method,
  billingTaxMode:draft.value?.settlement.tax_basis,documentNotes:draft.value?.settlement.document_notes||{}}))
function updateDocuments(value){Object.assign(draft.value.settlement,{quotation_required:value.quotationRequired,statement_required:value.statementRequired,
  invoice_requirement_override:value.invoiceRequirementOverride,invoice_required:value.invoiceRequirementOverride??draft.value.settlement.tax_basis==='incl_tax',document_notes:value.documentNotes})}
function onSettingsChanged(event){if(String(event.detail?.clientId)!==String(context.value.client_id)||!visible.value||saving.value)return;if(signature()===original.value)void open();else error.value='客户结算设置已更新，请先保留当前修改并重新加载，避免覆盖其他窗口的调整'}
connectInvoiceParties()
window.addEventListener(invoicePartiesEvent,onSettingsChanged)
onBeforeUnmount(()=>window.removeEventListener(invoicePartiesEvent,onSettingsChanged))
window.addEventListener('interpretation-settlement-settings-changed',onSettingsChanged)
onBeforeUnmount(()=>window.removeEventListener('interpretation-settlement-settings-changed',onSettingsChanged))
const pricingModeSwitching=ref(false)
async function changePricingMode(next){
  if(pricingModeSwitching.value||saving.value||!props.canWrite||!draft.value)return
  const current=draft.value
  pricingModeSwitching.value=true
  try{if(await requestInterpretationPricingModeSwitch(current,next,message=>ElMessageBox.confirm(message,'切换计价方式',{type:'warning',confirmButtonText:'继续并清空',cancelButtonText:'取消',closeOnClickModal:false}))&&draft.value===current)form.value?.clearValidate()}
  finally{pricingModeSwitching.value=false}
}
const historyOnly=ref(false)
const settlementHints={
  individual:'每个项目单独结算。',
  monthly:'同一客户下采用本模式的同期项目合并结算。',
  sub_client:'同一子客户下采用本模式的同期项目合并结算。',
  special:'该项目单独对账，可设置专用账单月份、计费口径和发票需求。',
}
function validateSettlement(_rule,value,done){
  done(value==='sub_client'&&!context.value.sub_client_id?new Error('请先关联子客户，或改用其他结算模式'):undefined)
}
const quotationVisible=ref(false),statementVisible=ref(false),quotationDraft=ref(null)
const visible=ref(false),loading=ref(false),saving=ref(false),error=ref(''),context=ref({}),draft=ref(null),body=ref(),form=ref(),history=ref([]),historyTotal=ref(0),historyPage=ref(1)
const hasMergedSettlement=computed(()=>props.scope==='project'&&['monthly','sub_client','special'].includes(draft.value?.settlement.payment_method))
const pendingMatchesSaved=computed(()=>!props.pending||JSON.stringify(interpretationFinancePayload(financeDraft(props.pending)))===JSON.stringify(interpretationFinancePayload(financeDraft(context.value.payload))))
watch(hasMergedSettlement,value=>{if(!value)settlementTab.value='order'})
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const activeDirections=computed(()=>props.deferSave ? props.project.directions||[] : context.value.directions||[])
const financeClientId=computed(()=>props.scope==='client'?props.targetId:context.value.client_id||props.project?.clientId)
const documentProjects=computed(()=>props.targetId?[{id:props.targetId,client_id:financeClientId.value,order_no:context.value.order_no,
  project_name:context.value.project_name,billing_month:context.value.billing_month,settlement_mode:context.value.settlement_mode,payload:context.value.payload}]:[])
const quotationProject=computed(()=>({orderNo:context.value.order_no,projectName:context.value.project_name,
  clientShortName:context.value.client_short_name,languagePair:activeDirections.value[0]?.label}))
const quotationDefaults=computed(()=>{
  if(!draft.value)return null
  const basis=draft.value.settlement.tax_basis
  const fixed=draft.value.settlement.pricing_mode==='fixed'
  const rows=fixed?draft.value.fixed_totals:draft.value.rates
  if(!rows.length)return null
  return {client_name:props.project.clientFullName||context.value.client_short_name||'',notes:draft.value.settlement.customer_explanation,
    items:rows.map(row=>{
      const key=(fixed?'total':'unitPrice')+(basis==='incl_tax'?'InclTax':'ExclTax')
      return {description:context.value.project_name||'口译服务',language_pair:row.direction,
        quantity:fixed?1:row.quantity,unit:fixed?'项':row.unit,currency:row.currency,
        unit_price:basis==='legacy'?row.amount:row.taxPrices?.[key]}
    })}
})
let sequence=0
let detailRequest,historyRequest
const loadFailed=ref(false),historyLoading=ref(false),historyError=ref('')
const original=ref('')
const signature=()=>JSON.stringify([draft.value,quotationDraft.value])
function stopLoading(){
  sequence++
  detailRequest?.abort()
  historyRequest?.abort()
  loading.value=false
  historyLoading.value=false
}
async function loadHistory(){
  if(!visible.value||!props.targetId)return
  historyRequest?.abort()
  const request=historyRequest=new AbortController()
  const page=historyPage.value
  historyLoading.value=true
  historyError.value=''
  try{
    const data=await getInterpretationFinanceHistory(props.scope,props.targetId,page,request.signal,listPageSize.value)
    if(!request.signal.aborted){history.value=data.items;historyTotal.value=data.total}
  }catch(e){if(!request.signal.aborted)historyError.value=getLocalizedErrorMessage(e,'调整记录加载失败')}
  finally{if(!request.signal.aborted)historyLoading.value=false}
}
async function open({history:showHistory=false,snapshot}={}){
  stopLoading()
  const seq=sequence
  const request=detailRequest=new AbortController()
  const target=props.targetId
  historyOnly.value=showHistory
  settlementTab.value='order'
  financeModule.value='interpretation'
  visible.value=true;loading.value=true;loadFailed.value=false;error.value='';historyError.value=''
  context.value={};draft.value=null;quotationDraft.value=null;history.value=[];historyTotal.value=0;historyPage.value=1
  try{
    clearFieldSearch()
    // The finance list includes the full pricing payload and optimistic-lock revision.
    // Detach it from the list's live synchronization before using it in an editor.
    const local=props.scope==='project'&&!props.deferSave&&snapshot?.id===target&&typeof snapshot.ready==='boolean'&&Number.isInteger(snapshot.revision)&&snapshot.payload
    let data=local ? JSON.parse(JSON.stringify(snapshot)) : target ? await getInterpretationFinance(props.scope,target,request.signal) : {
      ready:true,revision:0,payload:emptyInterpretationFinance(),
    }
    if(props.deferSave){
      const project=props.project
      if(project.clientId && project.clientId!==data.client_id){
        try{
          const reference=await getInterpretationFinance('client',project.clientId,request.signal)
          data={...data,reference_rates:reference.payload.rates,library_revision:reference.revision}
        }catch(e){
          if(e.response?.status!==403)throw e
          data={...data,reference_rates:[],library_revision:undefined}
        }
      }else if(!project.clientId){
        data={...data,reference_rates:[],library_revision:undefined}
      }
      data={...data,client_id:project.clientId,sub_client_id:project.subClientId,client_short_name:project.clientShortName,
        parent_client_short_name:project.parentClientShortName,sub_client_name:project.subClientName,
        order_no:project.orderNo,project_name:project.projectName,project_status:project.projectStatus}
    }
    if(seq!==sequence)return
    context.value=data
    const payload=props.pending||data.payload
    const {revision,update_library,sync_confirmed,library_revision,library_client_id,quotation_draft,...fields}=payload
    quotationDraft.value=quotation_draft||null
    draft.value=financeDraft(fields)
    if(!props.pending&&['individual','monthly','sub_client','special'].includes(data.settlement_mode))draft.value.settlement.payment_method=data.settlement_mode
    if(!props.pending&&!data.revision&&props.scope==='project'&&!draft.value.rates.some(rate=>rate.taxPrices.unitPriceExclTax==null&&rate.taxPrices.unitPriceInclTax==null)){
      draft.value.settlement.tax_basis=draft.value.rates.length&&draft.value.rates.every(rate=>rate.taxPrices.unitPriceExclTax==null)?'incl_tax':'excl_tax'
    }
    if(props.deferSave&&!props.pending&&!data.revision&&!draft.value.rates.length&&matchingRates().length)adopt()
    original.value=signature()
    if(!data.ready)error.value='口译财务数据表尚未初始化'
    if(target)historyOnly.value&&void loadHistory()
  }catch(e){if(seq===sequence){loadFailed.value=true;error.value=getLocalizedErrorMessage(e,'财务信息加载失败')}}
  finally{if(seq===sequence)loading.value=false}
}
function matchingRates(){
  const directions=new Set(activeDirections.value.map(row=>row.label))
  return (context.value.reference_rates||[]).filter(row=>directions.has(row.direction))
}
function adopt(){
  const rates=matchingRates()
  if(!rates.length)return ElMessage.warning('客户参考价没有匹配的口译方向')
  draft.value.rates=financeDraft({...draft.value,rates}).rates
}
async function close(done){
  if(!await allowMergedPaymentClose())return
  if(saving.value||pricingModeSwitching.value)return
  if(draft.value&&signature()!==original.value&&props.canWrite){
    try{await ElMessageBox.confirm('存在未保存的财务调整，确定关闭？','关闭财务表单')}catch{return}
  }
  stopLoading()
  if(typeof done==='function')done();else visible.value=false
}
async function save(syncToClient=false){
  if(saving.value||pricingModeSwitching.value||!props.canWrite||!await form.value?.validate().catch(()=>false))return
  if(syncToClient){
    try{await ElMessageBox.confirm(
      props.deferSave?'确认在保存项目时同步单价至客户管理？':'确认同步单价至客户管理？客户参考价变更会同步至匹配项目，保留工作量及总价调整。',
      '确认同步客户单价',{type:'warning',confirmButtonText:'确认同步',cancelButtonText:'取消'})}
    catch{return}
  }
  const payload={...interpretationFinancePayload(draft.value),revision:props.pending?.revision??context.value.revision,
    update_library:syncToClient,sync_confirmed:syncToClient,
    library_revision:syncToClient?context.value.library_revision:undefined}
  if(props.deferSave){
    if(syncToClient)payload.library_client_id=context.value.client_id
    if(quotationDraft.value)payload.quotation_draft=quotationDraft.value
    emit('update:pending',payload)
    original.value=signature()
    close()
    return
  }
  saving.value=true;error.value=''
  try{
    const data=await saveInterpretationFinance(props.scope,props.targetId,payload)
    context.value=data;draft.value=financeDraft(data.payload);original.value=signature();historyPage.value=1
    historyOnly.value&&void loadHistory()
    emit('saved')
    notifyInvoiceParties({kind:'statement-subject',clientId:data.client_id})
    ElMessage.success('财务调整已保存并记录')
  }catch(e){error.value=getLocalizedErrorMessage(e,'保存失败')}
  finally{saving.value=false}
}
async function confirmPayment(paymentId){
  if(saving.value||props.deferSave||signature()!==original.value)return
  saving.value=true;error.value=''
  try{
    const data=await api.post(`/interpretation-customer-finance/project/${props.targetId}/confirm-payment`,{revision:context.value.revision,payment_id:paymentId})
    context.value=data;draft.value=financeDraft(data.payload);original.value=signature();historyOnly.value&&void loadHistory();emit('saved')
    ElMessage.success('付款已确认并记录')
  }catch(e){error.value=getLocalizedErrorMessage(e,'确认付款失败')}finally{saving.value=false}
}
async function refreshFinanceSubject(){
  notifyInvoiceParties({kind:'statement-subject',clientId:context.value.client_id})
  if(signature()===original.value){const tab=settlementTab.value;await open();if(hasMergedSettlement.value)settlementTab.value=tab}
  else error.value='主体已更新，请保留当前修改并重新加载财务表单。'
  emit('saved')
}
async function refreshQuotationRevision(){
  const seq=sequence
  try{
    const data=await getInterpretationFinance(props.scope,props.targetId)
    if(seq!==sequence)return
    // A quotation-only save increments the shared version. Rebase only when the
    // prices and settlement the editor opened with are still current.
    if(JSON.stringify(data.payload)===JSON.stringify(context.value.payload)){
      context.value={...context.value,revision:data.revision,quotation:data.quotation}
      historyOnly.value&&void loadHistory()
    }
    if(signature()===original.value){context.value=data;draft.value=financeDraft(data.payload);original.value=signature()}
    notifyInvoiceParties({kind:'statement-subject',clientId:data.client_id})
    emit('saved')
  }catch(e){if(seq===sequence)error.value=getLocalizedErrorMessage(e,'报价单已保存，刷新收费版本失败')}
}
watch(()=>props.targetId,()=>{stopLoading();visible.value=false;quotationVisible.value=false;statementVisible.value=false;draft.value=null})
onBeforeUnmount(stopLoading)
defineExpose({open})
</script>
<style scoped>
.finance-region{margin:16px 0;padding:16px;border:1px solid var(--el-border-color);border-radius:8px}.finance-identifiers{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:0 12px}.finance-reference-actions{display:flex;flex-wrap:wrap;gap:0 12px}.finance-documents{display:flex;flex-wrap:wrap;align-items:baseline;column-gap:20px}.finance-documents h3{width:100%}.finance-region h3{margin:0 0 12px;font-size:14px}.settlement-options{display:grid}.settlement-options small{color:var(--el-text-color-secondary)}.finance-receipt{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;border:1px solid var(--el-border-color);padding:12px;margin-bottom:8px}.finance-receipt .el-date-editor{max-width:100%}.finance-text{white-space:pre-wrap;overflow-wrap:anywhere}:global(.interpretation-finance-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.interpretation-finance-dialog .el-dialog__header),:global(.interpretation-finance-dialog .el-dialog__footer){flex-shrink:0}:global(.interpretation-finance-dialog .el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.interpretation-finance-dialog .el-dialog__footer){border-top:1px solid #e2e8f0;background:#f8fafc}

.finance-adjustment-history>summary{cursor:pointer;margin:16px 0;font-size:14px}
</style>

<style scoped>
.interpretation-finance-heading :deep(.dialog-field-search-header__heading){flex:1 1 auto;min-width:0}
.interpretation-finance-heading :deep(.dialog-field-search-header__extra){flex:1 1 180px;min-width:0}
.interpretation-finance-meta{display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px;min-width:0;user-select:text;cursor:text;font-size:13px;font-weight:400;line-height:1.5;color:var(--el-text-color-regular)}
.interpretation-finance-project-name{flex-basis:100%;overflow-wrap:anywhere;font-size:14px}
</style>

<style scoped>
.interpretation-order-config{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:12px;margin:16px 0}
.interpretation-order-config>.finance-region{margin:0;min-width:0}

.interpretation-settlement-options{display:flex;flex-direction:column;align-items:stretch;gap:10px;width:100%}
.interpretation-settlement-options>div{min-width:0}
.interpretation-settlement-options p{margin:0;line-height:1.5;color:var(--el-text-color-secondary);font-size:12px;overflow-wrap:anywhere}
.interpretation-order-config :deep(.el-form-item:last-child){margin-bottom:0}
@media(max-width:880px){.interpretation-order-config{grid-template-columns:minmax(0,1fr)}.interpretation-settlement-region{grid-row:auto}}
</style>

<style scoped>.interpretation-billing-period{display:flex;align-items:center;gap:12px;width:100%}.interpretation-billing-period>.el-input{flex:1}.interpretation-document-region>small{font-size:12px;color:var(--el-text-color-secondary)}</style>

<style>.oral-customer-settings-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.oral-customer-settings-dialog>.el-dialog__body{flex:1;min-height:0;overflow:auto}.oral-customer-settings-dialog>.el-dialog__header,.oral-customer-settings-dialog>.el-dialog__footer{flex:none}
.finance-pricing-controls{min-width:0;margin-top:20px;padding-top:16px;border-top:1px solid var(--el-border-color-lighter)}
</style>
