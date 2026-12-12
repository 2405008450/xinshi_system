<template>
  <el-form-item label="提取内容" data-dialog-field-search-aliases="提取模式 页数 字数 工作表数量">
    <div class="folder-extraction-options">
      <DocumentExtractionOptions v-model="mode" v-model:count-options="countOptions" :folder="!single" :disabled="disabled" />
      <small>Excel（含 .et）返回可见工作表数量，非打印页数。勾选隐藏内容只影响字数。PPT（含 .dps）返回幻灯片数量。Word／WPS 页数读取文档属性，无法取得时留空。B 模式不提取正文、不运行 OCR。</small>
    </div>
  </el-form-item>
</template>
<script setup>
import DocumentExtractionOptions from '@/components/common/DocumentExtractionOptions.vue'
defineProps({ disabled: Boolean, single: Boolean })
const mode = defineModel({ type: String, default: 'full' })
const countOptions = defineModel('countOptions', { type: Object, default: () => ({}) })
</script>
<style scoped>
.folder-extraction-options{display:grid;gap:6px;min-width:0}
.folder-extraction-options small{color:var(--el-text-color-secondary);line-height:1.6}
</style>
