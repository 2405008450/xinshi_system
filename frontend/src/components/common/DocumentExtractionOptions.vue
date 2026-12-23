<template>
  <div class="document-extraction-options" :class="{ 'is-compact': compact }">
    <el-radio-group v-model="mode" :disabled="disabled" aria-label="提取内容">
      <el-radio value="full">A：{{ folder ? '文件夹名、' : '' }}文件名、份数、页数和字数</el-radio>
      <el-radio value="pages_only">B：{{ folder ? '文件夹名、' : '' }}文件名、份数和页数，不提取字数</el-radio>
    </el-radio-group>
    <div class="document-count-extras">
      <el-checkbox :disabled="disabled || pagesOnly" :model-value="!pagesOnly && !!options.includeHidden"
        @update:model-value="options = { ...options, includeHidden: $event }">计入 Excel 隐藏内容</el-checkbox>
      <el-checkbox :disabled="disabled || pagesOnly" :model-value="!pagesOnly && !!options.includeExtra"
        @update:model-value="options = { ...options, includeExtra: $event }">计入备注、页眉页脚等额外内容</el-checkbox>
      <el-checkbox :disabled="disabled || pagesOnly" :model-value="!pagesOnly && imageMode !== 'off'"
        @update:model-value="setImages($event ? 'detect' : 'off')">检测文档内嵌图片</el-checkbox>
      <el-checkbox :disabled="disabled || pagesOnly || imageMode === 'off'" :model-value="!pagesOnly && recognize"
        @update:model-value="setImages($event ? 'ocr' : 'detect')">OCR 识别内嵌图片文字</el-checkbox>
      <el-checkbox :disabled="disabled || pagesOnly || !recognize" :model-value="!pagesOnly && imageMode === 'include'"
        @update:model-value="setImages($event ? 'include' : 'ocr')">图片文字计入工作量</el-checkbox>
    </div>
    <small v-if="!pagesOnly && (!compact || recognize)">{{ recognize ? '逐图识别，请核对图片字数和文字层重复情况。' : '适用于 Word 和 PDF。扫描件仍按原规则自动识别。' }}</small>
  </div>
</template>
<script setup>
import { computed } from 'vue'
defineProps({ folder: Boolean, disabled: Boolean, compact: Boolean })
const mode = defineModel({ type: String, default: 'full' })
const options = defineModel('countOptions', { type: Object, default: () => ({}) })
const imageMode = computed(() => options.value.imageMode ?? 'detect')
const recognize = computed(() => ['ocr', 'include'].includes(imageMode.value))
function setImages(imageMode) {
  options.value = { ...options.value, imageMode }
}
const pagesOnly = computed(() => mode.value === 'pages_only')
</script>
<style scoped>
.document-extraction-options { min-width: 0; display: grid; gap: 2px }
.el-radio-group, .document-count-extras { display: flex; flex-wrap: wrap; gap: 2px 16px }
.el-radio, .el-checkbox { height: auto; min-height: 26px; margin: 0; white-space: normal }
.is-compact .el-radio, .is-compact .el-checkbox { min-height: 24px }
.document-extraction-options :deep(.el-radio__label),
.document-extraction-options :deep(.el-checkbox__label) { font-size: 12px; line-height: 1.4; white-space: normal }
.document-extraction-options small { font-size: 12px; color: var(--el-text-color-secondary); line-height: 1.4 }
</style>
