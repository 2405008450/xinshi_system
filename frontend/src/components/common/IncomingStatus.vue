<template>
  <el-popover title="进账核对状态" v-if="note" placement="left" trigger="click" :width="340">
    <template #reference>
      <el-button link :type="pending?'danger':'primary'" @click.stop>{{(row.paymentStatus||row.payment_status||row.payload?.settlement?.payment_status)==='deposit'?'已付定金':['mid','partial'].includes(row.paymentStatus||row.payment_status||row.payload?.settlement?.payment_status)?'已付进度款':'已付全款'}}{{pending?' · 需人工核对':''}}</el-button>
    </template>
    {{note}}
  </el-popover>
  <slot v-else/>
</template>
<script setup>
import {computed} from 'vue'
const props=defineProps({row:Object})
const note=computed(()=>{
  const row=props.row||{}
  const text=row.incomingNote||row.incoming_note||row.payload?.payment_registration?.confirmation?.receipt_proofs
  return text?.includes(' · 交易时间 ')?text:''
})
const pending=computed(()=>note.value.includes('需人工核对'))
</script>
