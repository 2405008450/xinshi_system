<template>
  <el-popover title="进账核对状态" v-if="note" placement="left" trigger="click" :width="340">
    <template #reference>
      <el-button link class="incoming-status" :type="pending||refund?'danger':'primary'" @click.stop>
        {{label}}{{pending?' · 需人工核对':''}}
      </el-button>
    </template>
    {{note}}
  </el-popover>
  <strong v-else-if="refund" class="refund-warning">{{fullDepositRefundOption.label}}</strong>
  <slot v-else/>
</template>
<script setup>
import {computed} from 'vue'
import {possibleDepositRefund,fullDepositRefundOption,paymentStatusLabels} from '@/utils/paymentConfirmation'
const props=defineProps({row:Object})
const refund=computed(()=>possibleDepositRefund(props.row))
const label=computed(()=>{
  if(refund.value)return fullDepositRefundOption.label
  const row=props.row||{}
  const state=row.paymentStatus||row.payment_status||row.payload?.settlement?.payment_status
  return paymentStatusLabels[state==='partial'?'mid':state]||paymentStatusLabels.full
})
const note=computed(()=>{
  const row=props.row||{}
  const confirmation=row.paymentConfirmation||row.payment_confirmation||row.payment_registration?.confirmation||row.payload?.payment_registration?.confirmation
  const text=row.incomingNote||row.incoming_note||confirmation?.receiptProofs||confirmation?.receipt_proofs
  return text?.includes(' · 交易时间 ')?text:''
})
const pending=computed(()=>note.value.includes('需人工核对'))
</script>
<style scoped>
.incoming-status,.refund-warning{white-space:normal;line-height:1.45;text-align:left;height:auto}
.refund-warning{color:var(--el-color-danger)}
</style>
