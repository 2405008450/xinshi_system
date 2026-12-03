<template>
  <el-popover title="高级筛选" retain-on-selection :draft-filter="false"
    v-model:visible="visibleModel"
    trigger="click"
    placement="bottom-end"
    :width="popoverWidth"
    :popper-class="['common-advanced-filter-popover', compact ? 'is-compact' : '', popperClass].filter(Boolean).join(' ')"
  >
    <template #reference>
      <span ref="referenceHost" class="advanced-filter-reference"><slot name="reference">
        <el-button>
          高级筛选<span v-if="count" class="advanced-filter-count">（{{ count }}）</span>
        </el-button>
      </slot></span>
    </template>

    <div class="advanced-filter-shell" data-auto-draft="off">
      <div class="advanced-filter-header">

        <div class="advanced-filter-actions">
          <el-button type="primary" @click="confirm">确定</el-button>
          <el-button type="primary" link @click="cancelFilters">重置</el-button>
          <el-button v-if="count" type="primary" link @click="$emit('clear')">清空高级条件</el-button>
          <el-button link @click="visibleModel = false">关闭</el-button>
        </div>
      </div>
      <div class="advanced-filter-body" :class="{ 'is-compact': compact }">
        <FilterDraftScope ref="draftScope" :active="visible">
          <AdvancedFilterFieldSearch :active="visible" :anchor="referenceHost" :scope="popperClass"><slot /></AdvancedFilterFieldSearch>
        </FilterDraftScope>
      </div>
    </div>
  </el-popover>
</template>

<script setup>
import { computed, ref, getCurrentInstance } from 'vue'
import FilterDraftScope from './FilterDraftScope'
import AdvancedFilterFieldSearch from './AdvancedFilterFieldSearch.vue'

const props = defineProps({
  visible: { type: Boolean, default: false },
  count: { type: Number, default: 0 },
  popperClass: { type: String, default: '' },
  compact: { type: Boolean, default: true },
})

const emit = defineEmits(['update:visible', 'clear', 'reset'])
const referenceHost=ref()
const draftScope=ref()
const instance=getCurrentInstance()
function confirm(){draftScope.value?.apply();visibleModel.value=false}
function cancelFilters(){
  if(instance.vnode.props?.onReset){draftScope.value?.discard();emit('reset')}
  else draftScope.value?.cancel()
  visibleModel.value=false
}

const visibleModel = computed({
  get: () => props.visible,
  set: (value) => emit('update:visible', value),
})

const popoverWidth = 'min(760px, calc(100vw - 32px))'
</script>

<style scoped>
.advanced-filter-shell {
  display: flex;
  flex-direction: column;
  width: 100%;
  max-height: calc(100vh - 32px);
  overflow: hidden;
}

.advanced-filter-header {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.advanced-filter-title {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.advanced-filter-actions {
  display: flex;
  flex: none;
  align-items: center;
}

.advanced-filter-body {
  flex: 1;
  min-height: 0;
  max-height: min(560px, calc(100vh - 120px));
  padding-top: 16px;
  overflow-y: auto;
  overflow-x: hidden;
}

.advanced-filter-body.is-compact {
  padding-top: 12px;
}

:global(.common-advanced-filter-popover.is-compact) {
  padding: 12px !important;
}

.advanced-filter-count {
  margin-left: 2px;
}

@media (max-width: 640px) {
  .advanced-filter-header {
    gap: 8px;
  }

  .advanced-filter-actions {
    gap: 0;
  }
}
</style>
