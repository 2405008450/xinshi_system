<template>
  <div class="document-extraction-options">
    <el-radio-group v-model="mode" :disabled="disabled" aria-label="提取内容">
      <el-radio value="full">A：{{ folder ? '文件夹名、' : '' }}文件名、页数和字数</el-radio>
      <el-radio value="pages_only">B：{{ folder ? '文件夹名、' : '' }}文件名和页数，不提取字数</el-radio>
    </el-radio-group>
    <div class="document-count-extras">
      <el-checkbox :disabled="disabled || pagesOnly" :model-value="!pagesOnly && !!options.includeHidden"
        @update:model-value="options = { ...options, includeHidden: $event }">计入 Excel 隐藏内容</el-checkbox>
      <el-checkbox :disabled="disabled || pagesOnly" :model-value="!pagesOnly && !!options.includeExtra"
        @update:model-value="options = { ...options, includeExtra: $event }">计入备注、页眉页脚等额外内容</el-checkbox>
    </div>
  </div>
</template>
<script setup>
import { computed } from 'vue'
defineProps({ folder: Boolean, disabled: Boolean })
const mode = defineModel({ type: String, default: 'full' })
const options = defineModel('countOptions', { type: Object, default: () => ({}) })
const pagesOnly = computed(() => mode.value === 'pages_only')
</script>
<style scoped>
.document-extraction-options { min-width: 0 }
.el-radio-group, .document-count-extras { display: flex; flex-wrap: wrap; gap: 4px 22px }
.el-radio, .el-checkbox { height: auto; min-height: 30px; margin: 0; white-space: normal }
.document-extraction-options :deep(.el-checkbox__label) { line-height: 1.5; white-space: normal }
</style>
