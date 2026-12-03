<template>
  <div class="project-billing-periods" data-dialog-field-search-label="第一账单月份与账期、第二账单月份与账期">
    <span>第一：{{label(periods.first)}}<small v-if="!periods.first?.locked">（账期待首次保存）</small></span>
    <span v-if="periods.second">第二：{{label(periods.second)}}</span>
    <el-button v-if="editable&&id" link type="primary" @click.stop="open=true">{{periods.first?.locked?'调整第二账期':'设置账期'}}</el-button>
    <OrderBillingPeriodDialog v-if="open" :project-id="id" :module="module" :month="periods.second?.month||periods.first?.month" :version="version||value.version" @close="open=false" @saved="saved" />
  </div>
</template>
<script setup>
import {computed,ref} from 'vue'
import OrderBillingPeriodDialog from './OrderBillingPeriodDialog.vue'
const orderStatementMonth=value=>{const m=String(value||'').match(/^[A-Z]+-(\d{8}|\d{6})-/i);if(!m)return '';const d=m[1];return d.length===8?`${d.slice(0,4)}-${d.slice(4,6)}`:`20${d.slice(0,2)}-${d.slice(2,4)}`}
const props=defineProps({value:{type:Object,default:()=>({})},module:{type:String,default:'translation'},projectId:String,editable:Boolean,version:String})
const emit=defineEmits(['saved'])
const open=ref(false)
const id=computed(()=>String(props.projectId||props.value.billing_root_id||props.value.rootId||props.value.root_id||props.value.id||''))
const periods=computed(()=>{
  const row=props.value,stored=row.payload?._billing_periods||row.billingPeriod?.billingPeriods||row.billing_period?.billing_periods
  const first=row.first_billing_period||row.firstBillingPeriod||stored?.first||{month:orderStatementMonth(row.order_no||row.orderNo),number:row.payload?.settlement?.period_number,locked:false}
  return {first,second:row.second_billing_period||row.secondBillingPeriod||stored?.second}
})
const label=value=>`${value?.month||'未设置'} · ${value?.number?`第${value.number}期`:'整月（不分期）'}`
function saved(){open.value=false;emit('saved')}
</script>
<style scoped>.project-billing-periods{display:flex;flex-direction:column;align-items:flex-start;gap:4px;white-space:normal;font-size:12px}.project-billing-periods small{color:var(--el-text-color-secondary)}</style>
