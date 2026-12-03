<template>
  <span class="column-header-filter" data-auto-draft="off">
    <span class="column-header-filter__label">
      <slot name="label">{{ label }}</slot>
    </span>
    <el-popover :title="`${label}筛选`" retain-on-selection hide-selection-summary :draft-filter="false"
      v-model:visible="visible"
      trigger="click"
      :placement="placement"
      :width="width"
      :popper-options="viewportPopperOptions"
      popper-class="column-header-filter-popover"
      @window-close="preserveOnClose = true"
    >
      <template #reference>
        <button
          type="button"
          class="column-header-filter__trigger"
          :class="{ 'is-active': active }"
          :aria-label="`${label}筛选`"
          :title="`${label}筛选`"
          @click.stop
        >
          <el-icon><Filter /></el-icon>
          <span v-if="activeCount" class="column-header-filter__count">{{ activeCount }}</span>
        </button>
      </template>
      <div class="column-header-filter__content" data-auto-draft="off">
        <slot />
        <div v-if="!hideDefaultFooter" class="column-header-filter__footer">
          <el-button link type="primary" size="small" :disabled="!active" @click="$emit('clear')">
            重置筛选
          </el-button>
        </div>
      </div>
    </el-popover>
  </span>
</template>

<script setup>

import { ref, watch } from 'vue'
import { Filter } from '@element-plus/icons-vue'

defineProps({
  label: { type: String, required: true },
  active: { type: Boolean, default: false },
  activeCount: { type: Number, default: 0 },
  placement: { type: String, default: 'bottom-start' },
  width: { type: Number, default: 288 },
  hideDefaultFooter: { type: Boolean, default: false },
})

const emit = defineEmits(['clear', 'dismiss'])

const visible = ref(false)
let preserveOnClose = false
watch(visible, (open, wasOpen) => {
  if (!wasOpen || open) return
  if (!preserveOnClose) emit('dismiss')
  preserveOnClose = false
})
// 表格横向滚动或视口缩小时，表头可能移出屏幕；浮层仍须留在视口内。
const viewportPopperOptions = {
  modifiers: [{
    name: 'preventOverflow',
    options: { rootBoundary: 'viewport', altAxis: true, tether: false, padding: 16 },
  }],
}
function close({ preserveDraft = false } = {}) {
  preserveOnClose = preserveDraft
  visible.value = false
}
defineExpose({ close })
</script>

<style>
.column-header-filter {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: 100%;
}

.column-header-filter__label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.column-header-filter__trigger {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  border-radius: 3px;
  background: transparent;
  color: var(--el-text-color-secondary);
  cursor: pointer;
  font-size: 13px;
}

.column-header-filter__count {
  position: absolute;
  top: -9px;
  right: -10px;
  min-width: 14px;
  padding: 0 2px;
  border-radius: 7px;
  background: var(--color-primary);
  color: #fff;
  font-size: 10px;
  line-height: 14px;
}

.column-header-filter__trigger:hover {
  background: var(--el-fill-color);
  color: var(--el-color-primary);
}

.column-header-filter__trigger.is-active {
  background: var(--color-primary);
  color: #fff;
  box-shadow: 0 0 0 2px var(--color-primary-soft);
}

.column-header-filter__trigger.is-active:hover {
  background: var(--color-primary-hover);
  color: #fff;
}

/* 筛选可以在查询期间继续操作，加载遮罩仍保护表格数据行。 */
.el-table:has(> .el-loading-mask):has(
  > .el-table__inner-wrapper > .el-table__header-wrapper .column-header-filter__trigger,
  > .el-table__inner-wrapper > .el-table__body-wrapper .el-table__body-header .column-header-filter__trigger
) {
  isolation: isolate;
  & > .el-loading-mask { z-index: 10; }
  & > .el-table__inner-wrapper > .el-table__header-wrapper {
    position: relative;
    z-index: 11;
  }
  & > .el-table__inner-wrapper > .el-table__body-wrapper .el-table__body-header {
    position: sticky;
    top: 0;
    z-index: 11;
  }
}

.column-header-filter-popover.app-window-popover > .app-window-popover__body {
  padding: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.column-header-filter-popover .column-header-filter__content {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  max-height: min(500px, calc(100vh - 112px));
  overflow: hidden;
}

.column-header-filter-popover .column-header-filter__group-label {
  margin-bottom: 6px;
  color: var(--color-text-muted, #64748b);
  font-size: 12px;
}

.column-header-filter-popover .column-header-filter__footer {
  padding: 8px 14px;
  background: var(--color-page-bg, #f8fafc);
  border-top: 1px solid var(--color-border, #e2e8f0);
  text-align: right;
}

.column-header-filter-popover {
  max-width: calc(100vw - 32px) !important;
}
</style>
