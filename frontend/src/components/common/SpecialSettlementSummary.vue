<template>
  <section v-if="summary" class="special-summary" @mousedown.stop @click.stop>
    <div><strong>费用汇总</strong><small>原项目计费金额合计</small>{{amounts(summary.original)}}</div>
    <div><strong>实际结算金额</strong>{{amounts(summary.actual)}}<small v-if="summary.pending">金额待核对</small></div>
    <div :class="{'has-difference':hasDifference}">
      <strong>结算差额</strong>{{summary.pending?'待核对':formatFinanceGapMoney(summary.difference,module,'—',clientId)}}
      <small v-if="hasDifference">差额原因：{{summary.reason||'待填写'}}</small>
      <el-button v-if="hasDifference&&editable" link type="danger" @click="emit('reason')">{{summary.reason?'修改':'填写'}}差额原因</el-button>
    </div>
  </section>
</template>
<script setup>
import {computed} from 'vue'
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
import {formatFinanceGapMoney} from '@/utils/financeGap'
const props=defineProps({summary:Object,editable:Boolean,module:{type:String,default:'translation'},clientId:String})
const emit=defineEmits(['reason'])
const hasDifference=computed(()=>Object.values(props.summary?.difference||{}).some(value=>Number(value)!==0))
function amounts(values){
  return Object.entries(values||{}).map(([code,value])=>code+' '+formatFinanceAmount(value,props.module,null,'—','total',props.clientId)).join(' · ')||'—'
}
</script>
<style scoped>
.special-summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr));gap:10px;margin:12px 0}
.special-summary>div{border:1px solid var(--el-border-color);border-radius:8px;padding:12px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.special-summary strong,.special-summary small{display:block;margin-bottom:5px}
.special-summary .has-difference{background:var(--el-color-danger-light-9);border-color:var(--el-color-danger);color:var(--el-color-danger-dark-2)}
@media print{.special-summary{display:none}}
</style>
