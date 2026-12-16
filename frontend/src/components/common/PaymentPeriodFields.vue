<template>
  <el-form-item ref="field" :label="range?'付款区间':'付款时间'" :prop="path" :rules="rules">
    <div class="payment-period">
      <el-radio-group :model-value="range" size="small" @update:model-value="switchMode">
        <el-radio-button :value="false">付款时间</el-radio-button>
        <el-radio-button :value="true">付款区间</el-radio-button>
      </el-radio-group>
      <el-date-picker v-if="range" type="daterange" value-format="YYYY-MM-DD" range-separator="至"
        :model-value="value.start?[value.start,value.end]:null" start-placeholder="开始日期" end-placeholder="结束日期"
        @update:model-value="dates=>update({start:dates?.[0],end:dates?.[1]})"/>
      <template v-else>
        <el-date-picker type="date" value-format="YYYY-MM-DD" :model-value="value.date" placeholder="选择付款日期"
          @update:model-value="date=>update({date,time:date?value.time:null})"/>
        <el-time-picker :model-value="value.time" :disabled="!value.date" value-format="HH:mm:ss" placeholder="时间（选填）"
          @update:model-value="time=>update({time})"/>
      </template>
    </div>
  </el-form-item>
</template>
<script setup>
import {ref,watch} from 'vue'
import {validPaymentPeriod} from '@/utils/paymentTiming'
const props=defineProps({value:{type:Object,required:true},path:String})
const emit=defineEmits(['change'])
const range=ref(!!props.value.start),field=ref()
watch(()=>props.value,v=>{
  if(v.start||v.date)range.value=!!v.start
  if(validPaymentPeriod(v))field.value?.clearValidate()
})
function update(fields){emit('change',{...props.value,...fields})}
function switchMode(next){
  range.value=next
  update({date:null,time:null,start:null,end:null})
}
const rules=[{required:true,validator:(_rule,_value,done)=>{
  if(validPaymentPeriod(props.value))return done()
  const panel=field.value?.$el?.closest('.transfer-panel')
  if(panel)panel.open=true
  done(new Error('请选择付款日期或完整的付款区间'))
}}]
</script>
<style scoped>
.payment-period{display:flex;align-items:center;flex-wrap:wrap;gap:8px;width:100%}
.payment-period :deep(.el-date-editor){flex:1 1 155px;min-width:0;max-width:100%}
.payment-period :deep(.el-date-editor--daterange){flex-basis:260px}
</style>
