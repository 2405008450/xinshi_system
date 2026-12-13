<template>
  <el-form-item label="提取内容" data-dialog-field-search-aliases="提取模式 份数 页数 字数 外文字数 工作表数量">
    <div class="folder-extraction-options">
      <DocumentExtractionOptions v-model="mode" v-model:count-options="countOptions" :folder="!single" :disabled="disabled" />
      <small>常规文件每个计 1 份，证件按客户规则识别份数，文件夹不计。A 模式单列外文字数，B 模式不提取正文、不运行 OCR。Excel（含 .et）按可见工作表计页，勾选隐藏内容只影响字数。PPT（含 .dps）按幻灯片计页。Word／WPS 页数读取文档属性，无法取得时留空。</small>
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
