<template>
  <button type="button" class="department-mention-toggle" :aria-expanded="expanded"
    @mousedown.prevent @click.stop="$emit('toggle')">
    <span aria-hidden="true">{{ expanded ? '▾' : '▸' }}</span> 按部门 · 仅本会话成员
  </button>
</template>

<script setup>
defineProps({ expanded: Boolean })
defineEmits(['toggle'])
</script>

<style scoped>
button.department-mention-toggle {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 5px;
  width: 100%;
  padding: 5px 8px;
  border: 0;
  border-radius: 4px;
  background: #f1f5f9;
  color: #475569;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}
button.department-mention-toggle:hover { background: #e2e8f0 }
</style>
