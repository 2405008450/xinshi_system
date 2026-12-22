<template>
  <span v-if="row.assigned_client && row.assigned_client!==row.payer" :class="{pending:uncertain}">
    {{uncertain?'候选客户':'归属客户'}}：{{row.assigned_client}}{{uncertain?'（待核实）':''}}
  </span>
  <span v-else-if="uncertain" class="pending">户名待核实</span>
</template>
<script setup>
import {computed} from 'vue'
import {payerUncertain} from '@/utils/incomingOcr'
const props=defineProps({row:{type:Object,required:true}})
const uncertain=computed(()=>!props.row.target&&!props.row.legacy_project&&
  (payerUncertain(props.row)||props.row.payer?.includes('*')))
</script>
<style scoped>
span{display:block;white-space:normal}
.pending{color:var(--el-color-danger)}
</style>
