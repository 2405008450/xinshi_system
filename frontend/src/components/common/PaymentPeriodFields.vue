<template>
  <el-form-item ref="field" :label="labelPrefix+(range===true?'付款区间':'付款时间')" :prop="path" :rules="rules">
    <div class="payment-period">
      <el-radio-group :model-value="range" size="small" :disabled="disabled" @update:model-value="switchMode">
        <el-radio-button :value="false">付款时间</el-radio-button>
        <el-radio-button :value="true">付款区间</el-radio-button>
        <el-radio-button v-if="allowPending" value="pending">待定</el-radio-button>
      </el-radio-group>
      <el-date-picker v-if="range===true" :disabled="disabled" :validate-event="false" type="daterange" value-format="YYYY-MM-DD" range-separator="至"
        :model-value="value.start?[value.start,value.end]:null" start-placeholder="开始日期" end-placeholder="结束日期"
        @update:model-value="dates=>update({start:dates?.[0],end:dates?.[1]})"/>
      <template v-else-if="range===false">
        <el-date-picker type="date" :disabled="disabled" :validate-event="false" value-format="YYYY-MM-DD" :model-value="value.date" placeholder="选择付款日期"
          @update:model-value="date=>update({date})"/>
        <slot name="date-review"/>
        <el-time-picker :model-value="value.time" :validate-event="false" :disabled="disabled||(allowPending&&!value.date)" value-format="HH:mm:ss" placeholder="时间（选填）"
          @update:model-value="time=>update({time})"/>
        <slot name="time-review"/>
        <small v-if="value.time&&!value.date" class="missing-day">请补填付款日期</small>
      </template>
    </div>
  </el-form-item>
</template>
<script setup>
import {nextTick,ref,watch} from 'vue'
import {validPaymentPeriod,paymentPeriodError,updatePaymentPeriod} from '@/utils/paymentTiming'
const props=defineProps({labelPrefix:{type:String,default:''},value:{type:[Object,String],required:true},path:String,allowPending:Boolean,disabled:Boolean})
const emit=defineEmits(['change'])
const pending=v=>props.allowPending&&v==='pending'
const range=ref(pending(props.value)?'pending':!!props.value.start),field=ref()
watch(()=>props.value,v=>{
  if(pending(v))range.value='pending'
  else if(v.start||v.date||v.time||range.value==='pending')range.value=!!v.start
  if(pending(v)||validPaymentPeriod(v))field.value?.clearValidate()
})
let editing
function update(fields){
  if(props.allowPending && 'date' in fields && !fields.date)fields={...fields,time:null}
  // 同一轮内日期和时钟可能接连触发，后一个更新不能覆盖刚选择的日期。
  editing=updatePaymentPeriod(editing??(pending(props.value)?{}:props.value),fields)
  emit('change',editing)
  nextTick(()=>{editing=undefined})
}
function switchMode(next){
  range.value=next
  if(next==='pending')return emit('change','pending')
  update({date:null,time:null,start:null,end:null})
}
const rules=[{required:true,validator:(_rule,_value,done)=>{
  if(pending(props.value)||validPaymentPeriod(props.value))return done()
  const panel=field.value?.$el?.closest('.transfer-panel')
  if(panel)panel.open=true
  const section=props.allowPending?'付款计划':props.labelPrefix||'实际付款'
  done(new Error(section+'：'+paymentPeriodError(props.value)+(props.allowPending?'，也可选择待定':'')))
}}]
</script>
<style scoped>
.payment-period{display:flex;align-items:center;flex-wrap:wrap;gap:8px;width:100%}
.missing-day{color:#b42318}
.payment-period :deep(.el-date-editor){flex:1 1 155px;min-width:0;max-width:100%}
.payment-period :deep(.el-date-editor--daterange){flex-basis:260px}
</style>
