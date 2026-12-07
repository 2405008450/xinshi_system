<template>
  <el-form-item label="提取内容" data-dialog-field-search-aliases="提取模式 页数 字数 工作表数量">
    <div class="folder-extraction-options">
      <el-radio-group :model-value="modelValue" :disabled="disabled" @update:model-value="$emit('update:modelValue', $event)">
        <el-radio value="full">A：文件夹名、文件名、页数和字数</el-radio>
        <el-radio value="pages_only">B：文件夹名、文件名和页数，不提取字数</el-radio>
      </el-radio-group>
      <small>Excel（含 .et）返回可见工作表数量，非打印页数，不含隐藏工作表；PPT（含 .dps）返回幻灯片数量。Word／WPS 页数读取文档属性，无法取得时留空。B 模式不提取正文、不运行 OCR。</small>
    </div>
  </el-form-item>
</template>
<script setup>
defineProps({modelValue:{type:String,default:'full'},disabled:Boolean})
defineEmits(['update:modelValue'])
</script>
<style scoped>
.folder-extraction-options{display:grid;gap:6px;min-width:0}
.folder-extraction-options .el-radio-group{display:flex;flex-wrap:wrap;gap:4px 16px}
.folder-extraction-options .el-radio{height:auto;min-height:30px;margin:0;white-space:normal}
.folder-extraction-options small{color:var(--el-text-color-secondary);line-height:1.6}
</style>
