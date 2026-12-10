<template><el-select :model-value="modelValue||'all'" :aria-label="module==='recruitment'?'人数显示':'工作量显示'" style="width:185px" @update:model-value="emit('update:modelValue',$event)"><el-option label="数字及统计方式" value="all"/><el-option label="仅数字（隐藏统计方式）" value="quantity"/><el-option label="仅统计方式（隐藏数字）" value="basis"/><el-option label="均不显示" value="hidden"/></el-select></template>
<script setup>
defineProps({modelValue:String,module:String})
const emit=defineEmits(['update:modelValue'])
</script>
