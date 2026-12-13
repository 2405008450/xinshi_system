<template>
  <div class="document-extraction-options">
    <el-radio-group v-model="mode" :disabled="disabled" aria-label="提取内容">
      <el-radio value="full">A：{{ folder ? '文件夹名、' : '' }}文件名、份数、页数和字数</el-radio>
      <el-radio value="pages_only">B：{{ folder ? '文件夹名、' : '' }}文件名、份数和页数，不提取字数</el-radio>
    </el-radio-group>
    <div class="document-count-extras">
      <el-checkbox :disabled="disabled || pagesOnly" :model-value="!pagesOnly && !!options.includeHidden"
        @update:model-value="options = { ...options, includeHidden: $event }">计入 Excel 隐藏内容</el-checkbox>
      <el-checkbox :disabled="disabled || pagesOnly" :model-value="!pagesOnly && !!options.includeExtra"
        @update:model-value="options = { ...options, includeExtra: $event }">计入备注、页眉页脚等额外内容</el-checkbox>
    </div>
    <div class="document-count-extras">
      <el-checkbox :disabled="disabled || pagesOnly" :model-value="!pagesOnly && imageMode !== 'off'"
        @update:model-value="setImages($event ? 'detect' : 'off')">检测文档内嵌图片</el-checkbox>
      <el-checkbox :disabled="disabled || pagesOnly || imageMode === 'off'" :model-value="!pagesOnly && recognize"
        @update:model-value="setImages($event ? 'ocr' : 'detect')">OCR 识别内嵌图片文字</el-checkbox>
      <el-checkbox :disabled="disabled || pagesOnly || !recognize" :model-value="!pagesOnly && imageMode === 'include'"
        @update:model-value="setImages($event ? 'include' : 'ocr')">图片文字计入工作量</el-checkbox>
    </div>
    <small v-if="!pagesOnly">适用于 Word 和 PDF。{{ recognize ? '逐图识别，请核对图片字数和文字层重复情况。' : '扫描件仍按原规则自动识别。' }}</small>
  </div>
</template>
<script setup>
import { computed } from 'vue'
defineProps({ folder: Boolean, disabled: Boolean })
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
.document-extraction-options { min-width: 0 }
.el-radio-group, .document-count-extras { display: flex; flex-wrap: wrap; gap: 4px 22px }
.el-radio, .el-checkbox { height: auto; min-height: 30px; margin: 0; white-space: normal }
.document-extraction-options :deep(.el-checkbox__label) { line-height: 1.5; white-space: normal }
</style>
