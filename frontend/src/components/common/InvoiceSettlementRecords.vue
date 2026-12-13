<template><section class="invoice-records"><h3>客户项目开票记录</h3><AppForm :model="filters" inline data-auto-draft="off" @submit.prevent><el-form-item label="发票状态"><el-select v-model="filters.status" clearable placeholder="全部状态"><el-option v-for="row in invoiceStatusOptions" :key="row.value" v-bind="row"/></el-select></el-form-item><el-form-item label="搜索"><el-input v-model="filters.keyword" clearable placeholder="客户、对账单、订单号"/></el-form-item><el-button @click="filters.status='issued';filters.keyword=''">重置</el-button></AppForm><el-table :data="records" border max-height="400"><el-table-column type="index" label="序号" width="65"/><el-table-column label="客户" min-width="180"><template #default="{row}">{{row.client_short_name||row.client_name}}</template></el-table-column><el-table-column label="对账单/合并/项目" min-width="250"><template #default="{row}">{{row.ledger_label||row.project_name}}<FinancePageSplitHint :row="row" /><div>{{(row.audit_projects||[]).map(project=>project.order_no).join('、')}}</div></template></el-table-column><el-table-column label="发票状态" width="120"><template #default="{row}">{{invoiceStatusLabel(row.unit_invoice.invoice_status)}}</template></el-table-column><el-table-column label="发票截图及附件" min-width="300"><template #default="{row}"><ScreenshotText v-if="row.unit_invoice.proofs" :text="row.unit_invoice.proofs"/><span v-else>尚未登记附件</span></template></el-table-column></el-table></section></template>
<script setup>
import FinancePageSplitHint from './FinancePageSplitHint.vue'
import {computed,reactive} from 'vue'
import AppForm from './AppForm.vue'
import ScreenshotText from './ScreenshotText.vue'
import {invoiceStatusOptions,invoiceStatusBase,invoiceStatusLabel} from '@/utils/documentRequirements'
import {matchesSearchFields} from '@/utils/searchMatching'
const props=defineProps({units:{type:Array,default:()=>[]},clientIds:{type:Array,default:()=>[]}})
const filters=reactive({status:'issued',keyword:''})
const records=computed(()=>props.units.filter(row=>props.clientIds.includes(String(row.client_id))&&(!filters.status||invoiceStatusBase(row.unit_invoice?.invoice_status)===filters.status)&&matchesSearchFields([row.client_short_name,row.client_name,row.ledger_label,...(row.audit_projects||[]).flatMap(project=>[project.project_name,project.order_no])],filters.keyword)))
</script>
<style scoped>.invoice-records{margin-top:22px;padding:16px;border:1px solid var(--el-border-color-light);border-radius:8px}.invoice-records h3{margin:0 0 14px}</style>
