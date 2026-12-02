<template>
 <details class="collapsible-hint" :open="expanded" @toggle="expanded=$event.target.open">
  <summary><span>{{title}}</span><small>{{expanded?'收起':'展开'}}</small></summary>
  <div class="collapsible-hint__body"><slot /></div>
 </details>
</template>
<script setup>
import {inject,ref,watch} from 'vue'
defineProps({title:{type:String,default:'操作提示'}})
const expanded=ref(false)
const dialogVisible=inject(Symbol.for('xinshi-hint-dialog-visible'),null)
if(dialogVisible)watch(dialogVisible,()=>{expanded.value=false})
</script>
<style scoped>
.collapsible-hint{min-width:0;max-width:100%;margin:6px 0;color:#64748b;font-size:13px;line-height:1.7}.collapsible-hint>summary{cursor:pointer;user-select:none;overflow-wrap:anywhere;padding:4px 0}.collapsible-hint>summary>small{margin-left:12px;font-size:12px;color:#475569}.collapsible-hint>summary:focus-visible{outline:2px solid #64748b;outline-offset:3px;border-radius:3px}.collapsible-hint__body{padding-top:4px;overflow-wrap:anywhere}.collapsible-hint__body :deep(p){margin:4px 0}.collapsible-hint__body :deep(.el-alert){margin-bottom:0}@media print{.collapsible-hint>summary{display:none}.collapsible-hint__body{display:block!important}}
</style>
