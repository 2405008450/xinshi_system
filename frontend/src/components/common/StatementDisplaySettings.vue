<template>
  <StatementDisplayFields v-if="inline" v-model="options" :module="module" inline />
  <el-popover v-else title="显示设置" trigger="click" placement="bottom-end" :width="'min(640px, calc(100vw - 32px))'">
    <template #reference><el-button>显示设置</el-button></template>
    <StatementDisplayFields v-model="options" :module="module" />
  </el-popover>
</template>

<script setup>
import StatementDisplayFields from './StatementDisplayFields.vue'
defineProps({module:{type:String,default:'translation'},inline:Boolean})
const options=defineModel({type:Object,required:true})
</script>
