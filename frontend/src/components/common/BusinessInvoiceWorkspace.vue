<template><FinanceInvoiceWorkspace v-bind="$attrs" :model-value="modelValue" :module="module" :query="query" @update:model-value="$emit('update:modelValue',$event)" @saved="$emit('saved',$event)"/></template>
<script setup>
import FinanceInvoiceWorkspace from './FinanceInvoiceWorkspace.vue'
defineProps({modelValue:Boolean,module:{type:String,required:true},query:{type:Object,default:()=>({})}})
defineEmits(['update:modelValue','saved'])
</script>
