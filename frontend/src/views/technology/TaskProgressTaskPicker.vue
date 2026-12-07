<template>
  <div class="task-progress-task-picker">
    <label>{{ scoped ? '子任务' : '项目／任务' }}</label>
    <el-input :model-value="keyword" clearable :disabled="disabled" :placeholder="scoped ? '搜索子任务编号、名称、具体任务' : '搜索任务编号、名称、具体任务'" aria-label="搜索进度任务" @update:model-value="$emit('update:keyword',$event)" />
    <el-select :model-value="modelValue" filterable :disabled="disabled" :filter-method="value=>$emit('update:keyword',value)" :placeholder="scoped ? '选择子任务，或返回本任务' : '选择项目／任务'" aria-label="选择进度子任务" @change="$emit('change',$event)">
      <el-option v-for="row in options" :key="row.id" :value="row.id" :label="`${row.id === rootId ? '本任务 · ' : ''}${row.task_no} · ${row.name}${row.research?.subtask ? ' · ' + row.research.subtask : ''}`" />
    </el-select>
    <small v-if="!options.length">没有符合条件的任务，请调整搜索或执行人。</small>
  </div>
</template>
<script setup>
defineProps({modelValue:String,keyword:String,rootId:String,scoped:Boolean,disabled:Boolean,options:{type:Array,default:()=>[]}})
defineEmits(['update:keyword','change'])
</script>
<style scoped>
.task-progress-task-picker{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:10px;margin:0 0 16px}.task-progress-task-picker label,.task-progress-task-picker small{grid-column:1/-1}.task-progress-task-picker label{font-weight:600}.task-progress-task-picker small{color:var(--el-text-color-secondary)}@media(max-width:680px){.task-progress-task-picker{grid-template-columns:1fr}}
</style>
