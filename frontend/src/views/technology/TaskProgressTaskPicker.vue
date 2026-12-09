<template>
  <div class="task-progress-task-picker">
    <el-select :model-value="modelValue" filterable :disabled="disabled" :filter-method="value=>$emit('update:keyword',value)" :placeholder="scoped ? '搜索并选择二级、三级任务，或返回本任务' : '搜索并选择项目／任务'" aria-label="选择进度子任务" @visible-change="$emit('update:keyword','')" @change="value=>{$emit('update:keyword','');$emit('change',value)}">
      <el-option v-for="row in options" :key="row.id" :value="row.id" :label="`${row.id === rootId ? '本任务 · ' : row.level === 3 ? '三级任务 · ' : row.level === 2 ? '二级任务 · ' : ''}${row.task_no} · ${row.name}`" />
    </el-select>
    <small v-if="!options.length">没有符合条件的任务，请调整搜索或执行人。</small>
  </div>
</template>
<script setup>
defineProps({modelValue:String,keyword:String,rootId:String,scoped:Boolean,disabled:Boolean,options:{type:Array,default:()=>[]}})
defineEmits(['update:keyword','change'])
</script>
<style scoped>
.task-progress-task-picker{display:grid;grid-template-columns:minmax(0,1fr);gap:10px;margin:0 0 16px}.task-progress-task-picker small{color:var(--el-text-color-secondary)}
</style>
