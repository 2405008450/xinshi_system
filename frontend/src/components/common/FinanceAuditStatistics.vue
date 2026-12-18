<template>
  <details class="ledger-audit-summary">
    <summary>查询统计<span v-if="counts?.total">（{{describe(counts.total)}}）</span></summary>
    <template v-if="counts?.total">
      <p>共匹配 {{counts.total.clientCount}} 个客户、{{counts.total.projectCount}} 个项目，涉及 {{counts.total.unitCount}} 个结算单元。</p>
      <p>已付款：{{describe(counts.paid)}}；其中，部分付款：{{describe(counts.partial)}}；已付全款但有差额：{{describe(counts.fullDifference)}}。</p>
      <p>未付款：{{describe(counts.unpaid)}}。</p>
      <p class="audit-count-note">各分类内客户和项目分别去重；同一客户可同时涉及已付款和未付款的结算单元。</p>
    </template>
    <p v-if="invoiceTotals">需开票金额 {{formatFinanceMoney(invoiceTotals,module)}}；未开票金额 {{formatFinanceMoney(unissuedTotals||{},module)}}</p>
    <StatisticsMoneySummary :module="module" :client-id="effectiveClient" v-if="summaryRows.length" :rows="summaryRows"/>
    <slot/>
    <details v-if="clients"><summary>按客户汇总查看</summary><FinanceAuditCustomerSummary :module="module" :rows="clients"/></details>
  </details>
</template>
<script setup>
import StatisticsMoneySummary from './StatisticsMoneySummary.vue'
import {computed} from 'vue'
import FinanceAuditCustomerSummary from './FinanceAuditCustomerSummary.vue'
import {financeFormatter,financeClientId} from '@/utils/financeAmountDisplay'
const props=defineProps({clientId:[String,Number],amountRows:{type:Array,default:()=>[]},counts:Object,invoiceTotals:Object,unissuedTotals:Object,clients:Array,module:{type:[String,Array],default:'translation'}})
const effectiveClient=computed(()=>props.clientId||financeClientId(props.clients))
const {formatFinanceMoney}=financeFormatter(effectiveClient)
const summaryRows=computed(()=>[
  ...props.amountRows.map(row=>({kind:'subtotal',...row})),
  ...(props.invoiceTotals?[{label:'需开票金额',amounts:props.invoiceTotals},{label:'未开票金额',amounts:props.unissuedTotals||{}}]:[])
])
const describe=value=>`${value?.clientCount||0} 个客户 · ${value?.projectCount||0} 个项目 · ${value?.unitCount||0} 个结算单元`
</script>
<style scoped>
.ledger-audit-summary{margin:8px 0 12px;color:var(--el-text-color-regular)}
summary{cursor:pointer;width:fit-content}.ledger-audit-summary p{margin:8px 0}.audit-count-note{font-size:12px;color:var(--el-text-color-secondary)}
</style>
