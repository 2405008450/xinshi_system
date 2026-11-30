<template>
 <div class="report-project-filter">
  <el-input :model-value="modelValue" placeholder="筛选项目名称或订单号" clearable aria-label="工作报告项目筛选" @update:model-value="value=>emit('update:modelValue',value)" />
  <el-checkbox v-if="showLunch" :model-value="onlyLunch" @update:model-value="value=>emit('update:onlyLunch',value)">仅看中午加班</el-checkbox>
  <span>筛选只影响查看，保存仍包含全部工作记录。</span>
 </div>
</template>
<script setup>
defineProps({modelValue:{type:String,default:''},onlyLunch:Boolean,showLunch:Boolean})
const emit=defineEmits(['update:modelValue','update:onlyLunch'])
</script>
<style scoped>.report-project-filter{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0}.report-project-filter .el-input{width:260px;max-width:100%}.report-project-filter>span{font-size:12px;color:#64748b}</style>
