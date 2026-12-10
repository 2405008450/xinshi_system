<template>
 <div class="oral-table-documents" v-loading="saving">
  <div><span>报价单：</span><el-checkbox :model-value="setting.quotation_required" :disabled="disabled||saving||!ready" :aria-label="row.order_no+' 是否需报价单'" @change="value=>change('quotation_required',value)">{{setting.quotation_required?'需':'无需'}}</el-checkbox></div>
  <div><span>对账单：</span><el-checkbox :model-value="special||setting.statement_required!==false" :disabled="disabled||saving||!ready||special" :aria-label="row.order_no+' 是否需对账单'" @change="value=>change('statement_required',value)">{{special||setting.statement_required!==false?'需':'无需'}}</el-checkbox></div>
  <div><span>发票：</span><el-select :model-value="setting.invoice_requirement_override??'auto'" size="small" :disabled="disabled||saving||!ready" :aria-label="row.order_no+' 是否需发票'" @change="value=>change('invoice_requirement_override',value==='auto'?null:value)"><el-option label="需" :value="true"/><el-option label="无需" :value="false"/><el-option :label="setting.tax_basis==='incl_tax'?'需（按计费口径）':setting.tax_basis==='excl_tax'?'无需（按计费口径）':'待判断（按计费口径）'" value="auto"/></el-select></div>
  <el-button v-if="row.client_id" link type="primary" @click="settings">客户单据设置</el-button>
  <small v-if="error" class="oral-document-error">{{error}}</small>
 </div>
</template>
<script setup>
import {computed,ref} from 'vue'
import api from '@/api'
import {businessDocumentPayload} from '@/utils/businessDocumentRequirements'
import {saveInterpretationFinance} from '@/api/interpretationCustomerFinance'
import {financeDraft,interpretationFinancePayload} from '@/utils/interpretationCustomerFinance'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {clientManagementTarget} from '@/utils/clientManagementWindow'
import {notifyInvoiceParties} from '@/api/invoiceParties'
const props=defineProps({row:Object,disabled:Boolean,module:{type:String,default:'interpretation'},prepare:Function})
const emit=defineEmits(['saved'])
const saving=ref(false),error=ref('')
const ready=computed(()=>props.module!=='interpretation'||props.row.ready)
const setting=computed(()=>props.row.payload?.settlement||{})
const special=computed(()=>(props.row.effective_settlement_mode||props.row.settlement_mode||setting.value.payment_method)==='special')
function settings(){clientManagementTarget.value={client_id:String(props.row.client_id),...(props.row.sub_client_id&&props.row.settlement_party!=='client'?{sub_client_id:String(props.row.sub_client_id)}:{}),financeSection:'settings',financeModule:props.module}}
async function change(key,value){if(saving.value||props.disabled)return;saving.value=true;error.value='';try{await props.prepare?.();if(props.module!=='interpretation'){const updated=await api.put(`/business-finance/${props.module}/project/${props.row.id}`,businessDocumentPayload(props.row,key,value));Object.assign(props.row,updated);notifyInvoiceParties({kind:'statement-subject',clientId:props.row.client_id});emit('saved');return}const draft=financeDraft(props.row.payload);draft.settlement[key]=value;if(key==='invoice_requirement_override')draft.settlement.invoice_required=value??draft.settlement.tax_basis==='incl_tax';const payload=interpretationFinancePayload(draft),fields=['rates','has_overtime','overtime','adjusted_totals','fixed_totals','settlement_adjustments','explanation','settlement'];const updated=await saveInterpretationFinance('project',props.row.id,{revision:props.row.revision,...Object.fromEntries(fields.map(field=>[field,payload[field]]))});Object.assign(props.row,updated);notifyInvoiceParties({kind:'statement-subject',clientId:props.row.client_id});emit('saved')}catch(cause){error.value=getLocalizedErrorMessage(cause,'客户单据设置保存失败')}finally{saving.value=false}}
</script>
<style scoped>.oral-table-documents{display:grid;gap:6px;min-width:0}.oral-table-documents>div{display:flex;align-items:center;gap:4px}.oral-table-documents .el-select{width:145px;min-width:0}.oral-document-error{color:var(--el-color-danger);white-space:normal}</style>
