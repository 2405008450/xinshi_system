<template>
  <el-input-number
    ref="field" v-bind="$attrs" :controls="controls"
    :model-value="displayValue" :precision="displayPrecision"
    @focus="beginEdit" @blur="editing=false"
    @update:model-value="value=>{if(!preview)emit('update:modelValue',value)}"
  >
    <template v-for="(_,name) in $slots" #[name]="slotProps"><slot :name="name" v-bind="slotProps||{}"/></template>
  </el-input-number>
</template>
<script setup>
import {computed,nextTick,ref} from 'vue'
import {financeAmountDigits,formatAmountDecimals} from '@/utils/financeAmountDisplay'

defineOptions({inheritAttrs:false})
const props=defineProps({
  modelValue:[Number,String],precision:Number,controls:{type:Boolean,default:false},
  module:String,clientId:[String,Number],kind:{type:String,default:'total'},
})
const emit=defineEmits(['update:modelValue'])
const field=ref(),editing=ref(false)
// 展示用数值不能触发输入框的自动校正回写。聚焦编辑以及使用步进按钮时保留原始数值及录入精度。
const preview=computed(()=>Boolean(props.module)&&!editing.value&&!props.controls)
const displayPrecision=computed(()=>preview.value
  ?financeAmountDigits(props.module,props.kind,props.clientId)
  :props.precision)
const displayValue=computed(()=>{
  if(!preview.value||props.modelValue==null||props.modelValue==='')return props.modelValue
  const shown=formatAmountDecimals(props.modelValue,displayPrecision.value,'')
  return shown===''?null:Number(shown)
})
function beginEdit(event){
  const restoreSelection=preview.value&&displayPrecision.value!==props.precision
  editing.value=true
  if(restoreSelection)nextTick(()=>{
    if(event.target===document.activeElement)event.target.select()
  })
}
defineExpose({focus:()=>field.value?.focus(),blur:()=>field.value?.blur()})
</script>
