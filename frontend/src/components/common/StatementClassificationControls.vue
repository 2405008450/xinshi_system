<template>
 <div class="statement-classification-controls">
  <div class="statement-classification-buttons"><slot /></div>
  <p v-if="hint" class="statement-classification-hint">{{hint}}</p>
 </div>
</template>
<script setup>
defineProps({hint:String})
</script>
<style scoped>
.statement-classification-controls{min-width:0;max-width:100%}.statement-classification-buttons{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px}.statement-classification-buttons :deep(.el-radio-group){min-width:0;max-width:100%}.statement-classification-buttons :deep(.el-button){margin-left:0}.statement-classification-hint{max-width:440px;margin:6px 0 0;font-size:12px;line-height:1.6;color:var(--el-text-color-secondary);overflow-wrap:anywhere}
</style>
