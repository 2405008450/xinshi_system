<template>
  <div class="mine-statuses">
    <div v-for="type in visibleTypes" :key="type.key" class="mine-statuses__row">
      <span>{{ type.label }}状态</span>
      <el-select
        :model-value="modelValue[type.key] || []"
        :aria-label="type.label + '项目状态'"
        popper-class="chat-mine-status-options" placeholder="全部状态" multiple clearable filterable collapse-tags collapse-tags-tooltip
        size="small" :fit-input-width="false" :teleported="true"
        @update:model-value="values => emit('update:modelValue', { ...modelValue, [type.key]: values })"
      >
        <el-option v-for="option in type.options" :key="option.value" :label="option.label" :value="option.value" />
      </el-select>
    </div>
  </div>
</template>
<script setup>
import { computed } from 'vue'
import { mineProjectTypes } from '@/utils/chatMineStatuses'

const props = defineProps({ modules: { type: Array, required: true }, modelValue: { type: Object, required: true } })
const emit = defineEmits(['update:modelValue'])
const visibleTypes = computed(() => mineProjectTypes.filter(type => props.modules.includes(type.key)))
</script>
<style>
.chat-mine-status-options.el-popper { z-index:100030!important }
</style>
<style scoped>
.mine-statuses { display:grid; gap:6px; min-width:0 }
.mine-statuses__row { display:grid; grid-template-columns:auto minmax(0,1fr); align-items:center; gap:8px; font-size:12px; color:var(--el-text-color-regular) }
.mine-statuses__row :deep(.el-select) { width:100%; min-width:0 }
</style>
