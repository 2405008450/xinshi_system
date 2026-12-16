<template>
  <button type="button" class="section-toggle-title" :aria-expanded="expanded" :disabled="disabled" @click="$emit('toggle')">
    <span class="section-toggle-title__arrow" aria-hidden="true">{{ expanded ? '▾' : '▸' }}</span>
    <span><slot /></span>
  </button>
</template>
<script setup>
defineProps({ expanded: Boolean, disabled: Boolean })
defineEmits(['toggle'])
</script>
<style scoped>
.section-toggle-title{display:inline-flex;align-items:center;gap:6px;max-width:100%;padding:0;border:0;background:transparent;color:inherit;font:inherit;text-align:left;cursor:pointer;white-space:normal}
.section-toggle-title__arrow{flex:none;font-size:.85em}
.section-toggle-title:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:4px;border-radius:2px}
.section-toggle-title:disabled{cursor:not-allowed;color:var(--el-text-color-placeholder)}
</style>
