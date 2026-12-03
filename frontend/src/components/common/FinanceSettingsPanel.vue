<template>
  <section v-if="embedded" :class="$attrs.class" class="finance-settings-panel" data-auto-draft="off" style="max-height:none;overflow:visible;display:block">
    <slot />
    <div v-if="$slots.footer" class="finance-settings-panel__actions"><slot name="footer" /></div>
  </section>
  <DraggableFormDialog v-else v-bind="$attrs">
    <template v-if="$slots.header" #header><slot name="header" /></template>
    <slot />
    <template v-if="$slots.footer" #footer><slot name="footer" /></template>
  </DraggableFormDialog>
</template>
<script setup>
import DraggableFormDialog from './DraggableFormDialog.vue'
defineOptions({inheritAttrs:false})
defineProps({embedded:Boolean})
</script>
<style scoped>
.finance-settings-panel{min-width:0;padding:8px 4px 4px}.finance-settings-panel__actions{position:sticky;bottom:0;z-index:2;background:var(--el-bg-color,#fff);display:flex;justify-content:flex-end;flex-wrap:wrap;gap:8px;padding:16px 0 4px;margin-top:12px;border-top:1px solid var(--el-border-color-light)}.finance-settings-panel__actions :deep(.el-button+.el-button){margin-left:0}
</style>
