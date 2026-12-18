<template>
  <span class="statement-editable-cell" :data-dialog-field-search-label="label">
    <el-input v-if="multiline" type="textarea" :model-value="modelValue??''" :aria-label="label" :rows="2" maxlength="5000" @update:model-value="emit('update:modelValue',$event)" />
    <input v-else :value="displayValue" :aria-label="label" :type="type" :maxlength="5000" @focus="beginEdit" @blur="editing=false" @input="emit('update:modelValue',$event.target.value)" />
  </span>
</template>
<script setup>
import {computed,nextTick,ref} from 'vue'
import {formatAmountDecimals} from '@/utils/financeAmountDisplay'
const props=defineProps({modelValue:[String,Number],label:{type:String,required:true},type:{type:String,default:'text'},multiline:Boolean,digits:Number})
const emit=defineEmits(['update:modelValue'])
const editing=ref(false)
// 单据使用字符串保存单价和小计。仅改变非编辑态的显示，校验错误时仍展示原文。
const displayValue=computed(()=>{
  const raw=props.modelValue??''
  return editing.value||props.digits==null?raw:formatAmountDecimals(raw,props.digits,raw)
})
function beginEdit(event){
  if(props.digits==null)return
  const field=event.target,formatted=displayValue.value!==String(props.modelValue??'')
  editing.value=true
  if(formatted)nextTick(()=>{if(field===document.activeElement)field.select()})
}
</script>
<style scoped>.statement-editable-cell{display:inline-block;width:100%;min-width:0}.statement-editable-cell input,.statement-editable-cell textarea{box-sizing:border-box;width:100%;min-width:60px;border:1px solid transparent;background:#fff;color:inherit;font:inherit;text-align:inherit;border-radius:3px;padding:4px;outline:none}.statement-editable-cell textarea{resize:vertical;vertical-align:middle}.statement-editable-cell input:hover,.statement-editable-cell textarea:hover{border-color:#cbd5e1}.statement-editable-cell input:focus,.statement-editable-cell textarea:focus{border-color:var(--el-color-primary);box-shadow:0 0 0 1px var(--el-color-primary)}.statement-editable-cell input:disabled,.statement-editable-cell textarea:disabled{cursor:wait}</style>
