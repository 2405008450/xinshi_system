<template>
  <DraggableFormDialog :model-value="modelValue" class="translation-ai-sync-dialog" width="min(1040px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close @update:model-value="$emit('update:modelValue', $event)">
    <template #header>
      <DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="AI 翻译平台" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" />
    </template>
    <div ref="bodyRef"><TranslationAiSyncPanel :key="projectId" v-if="modelValue && projectId" :project-id="projectId" :can-write="canWrite" @changed="$emit('changed')" /></div>
    <template #footer><el-button @click="$emit('update:modelValue', false)">关闭</el-button></template>
  </DraggableFormDialog>
</template>

<script setup>
import { ref } from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import TranslationAiSyncPanel from './TranslationAiSyncPanel.vue'
defineProps({ modelValue: Boolean, projectId: { type: String, default: '' }, canWrite: Boolean })
defineEmits(['update:modelValue', 'changed'])
const bodyRef = ref(null)
const { fieldSearchRef, fieldSearchKeyword, fetchFieldSuggestions, locateDialogField, clearFieldSearch } = useDialogFieldSearch(bodyRef)
</script>

<style>
.translation-ai-sync-dialog { display:flex; flex-direction:column; max-height:90vh; max-width:calc(100vw - 32px) !important; overflow:hidden; }
.translation-ai-sync-dialog > .el-dialog__header, .translation-ai-sync-dialog > .el-dialog__footer { flex:none; }
.translation-ai-sync-dialog > .el-dialog__body { flex:1; min-height:0; overflow-y:auto; }
.translation-ai-sync-dialog > .el-dialog__footer { border-top:1px solid var(--el-border-color-lighter); background:var(--el-fill-color-light); }
</style>
