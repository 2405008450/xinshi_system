<template>
 <div class="business-customer-settlement-settings">
  <ClientSettlementSettings :client-id="project.client_id" :module="module" :disabled="actionsDisabled" heading="客户自身设置"/>
  <FinanceSubjectSelect v-model="settlement.statement_subject_key" :special="settlement.payment_method==='special'" :disabled="disabled"/>
  <TranslationDocumentRequirements :module="module" :model-value="documents" editable-invoice :actions-disabled="actionsDisabled" @update:model-value="updateDocuments" @customer-settings="openSettings" @quotation="emit('quotation')" @statement="emit('statement')" @invoice="emit('invoice')"/>
  <small v-if="actionsDisabled" class="settings-help">请先保存当前收费修改，再打开单据或调整客户／子客户共享设置。</small>
  <SubClientFinancePreferences default-collapsed v-if="project.sub_client_id" :module="module" :sub-client-id="project.sub_client_id" :month="project.billing_month||settlement.billing_month" :period="project.effective_period_number??settlement.period_number" :can-write="!disabled&&!actionsDisabled">
   <template #document-action="{kind}"><el-button v-if="documentNeeded(kind)" link type="primary" :disabled="actionsDisabled" @click="emit(kind==='quotation'?'quotation':kind==='statement'?'statement':'invoice')">{{ ({quotation:'打开报价单',statement:'打开对账单',invoice:'发票'})[kind] }}</el-button></template>
   <template #settings-link><el-button link type="primary" :disabled="actionsDisabled" @click="openSettings(true)">客户管理 · 子客户结算设置</el-button><small class="settings-help">修改后自动同步</small></template>
  </SubClientFinancePreferences>
 </div>
</template>
<script setup>
import {computed} from 'vue'
import ClientSettlementSettings from './ClientSettlementSettings.vue'
import FinanceSubjectSelect from './FinanceSubjectSelect.vue'
import TranslationDocumentRequirements from './TranslationDocumentRequirements.vue'
import SubClientFinancePreferences from './SubClientFinancePreferences.vue'
import {clientManagementTarget} from '@/utils/clientManagementWindow'
const settlement=defineModel({type:Object,required:true})
const props=defineProps({project:{type:Object,required:true},module:{type:String,required:true},disabled:Boolean,actionsDisabled:Boolean})
const emit=defineEmits(['quotation','statement','invoice'])
const documents=computed(()=>({id:props.project.id,rootId:props.project.id,clientId:props.project.client_id,subClientId:props.project.sub_client_id,settlementParty:props.project.settlement_party,
 quotationRequired:!!settlement.value.quotation_required,statementRequired:settlement.value.statement_required!==false,
 invoiceRequired:settlement.value.invoice_requirement_override??(settlement.value.tax_basis==='incl_tax'),invoiceRequirementOverride:settlement.value.invoice_requirement_override??null,
 paymentMethod:settlement.value.payment_method,billingTaxMode:settlement.value.tax_basis,documentNotes:settlement.value.document_notes||{}}))
function updateDocuments(value){settlement.value={...settlement.value,quotation_required:value.quotationRequired,statement_required:value.statementRequired,invoice_requirement_override:value.invoiceRequirementOverride,
 invoice_required:value.invoiceRequirementOverride??(settlement.value.tax_basis==='incl_tax'),document_notes:value.documentNotes}}
function documentNeeded(kind){return documents.value[{quotation:'quotationRequired',statement:'statementRequired',invoice:'invoiceRequired'}[kind]]}
function openSettings(subClient=false){if(props.actionsDisabled||!props.project.client_id)return;clientManagementTarget.value={client_id:props.project.client_id,
 ...((subClient||props.project.sub_client_id&&props.project.settlement_party!=='client')?{sub_client_id:props.project.sub_client_id}:{}),financeSection:'settings',financeModule:props.module}}
</script>
<style scoped>.settings-help{display:block;margin:6px 0;color:var(--el-text-color-secondary);line-height:1.6}.business-customer-settlement-settings{min-width:0}</style>
