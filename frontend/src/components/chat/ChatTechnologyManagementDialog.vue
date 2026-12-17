<template>
  <el-config-provider :z-index="100010">
    <DraggableFormDialog :model-value="true" help-scope="module" title="技术管理" width="min(1600px, calc(100vw - 32px))" top="5vh" class="chat-technology-management-dialog" append-to-body :z-index="100010" @closed="$emit('close')" @update:model-value="value => { if (!value) $emit('close') }">
      <el-tabs v-model="tab"><el-tab-pane label="技术开发" name="development"><TechnicalDevelopment /></el-tab-pane><el-tab-pane label="模型与Agent" name="research" lazy><TechnicalDevelopment research-mode /></el-tab-pane><el-tab-pane label="其他研究与测试" name="other" lazy><TechnicalDevelopment research-mode other-research-mode /></el-tab-pane><el-tab-pane label="AI 订阅与用量" name="ai" lazy><AiUsage /></el-tab-pane><el-tab-pane label="开发须知" name="notices" lazy><TechnicalNotices /></el-tab-pane></el-tabs>
      <template #footer><el-button @click="$emit('close')">关闭</el-button></template>
    </DraggableFormDialog>
  </el-config-provider>
</template>
<script setup>
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import TechnicalDevelopment from '@/views/technology/TechnicalDevelopment.vue'
import TechnicalNotices from '@/views/technology/TechnicalNotices.vue'
import AiUsage from '@/views/technology/AiUsage.vue'
import { ref } from 'vue'
const tab=ref('development')
defineEmits(['close'])
</script>
<style>
.chat-technology-management-dialog.el-dialog{display:flex;flex-direction:column;height:90vh;max-height:90vh;overflow:hidden}
.chat-technology-management-dialog>.el-dialog__header,.chat-technology-management-dialog>.el-dialog__footer{flex-shrink:0}
.chat-technology-management-dialog>.el-dialog__body{flex:1;min-height:0;overflow:auto}
.chat-technology-management-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}
</style>
