<template>
  <div class="project-supplement-input">
    <strong v-if="marked" class="project-supplement-input__new">新客户</strong>
    <el-input v-bind="$attrs" :model-value="body" type="textarea" @update:model-value="update" />
  </div>
</template>
<script setup>
import {computed} from 'vue'
defineOptions({inheritAttrs:false})
const props=defineProps({modelValue:{type:String,default:''},newCustomer:Boolean})
const emit=defineEmits(['update:modelValue'])
const marked=computed(()=>props.newCustomer||/^新客户(?:\r?\n|$)/.test(props.modelValue||''))
const body=computed(()=>marked.value?(props.modelValue||'').replace(/^新客户(?:\r?\n|$)/,''):props.modelValue)
function update(value){emit('update:modelValue',marked.value?'新客户'+(value?'\n'+value:''):value)}
</script>
<style scoped>.project-supplement-input{width:100%}.project-supplement-input__new{display:block;color:#dc2626;margin:0 0 6px;font-weight:600}</style>
