<template>
  <template v-for="(field, i) in fields" :key="field">
    <span v-if="i"> / </span>
    <button type="button" class="incoming-sort" :class="order(field)" :title="hint(field)"
      :aria-label="hint(field)" @click.stop="sort=nextIncomingSort(sort, field)">
      {{ labels[field] }}<span class="caret-wrapper" aria-hidden="true">
        <i class="sort-caret ascending"></i><i class="sort-caret descending"></i>
      </span>
    </button>
  </template>
</template>

<script setup>
import { nextIncomingSort } from '@/utils/incomingEntrySort'

defineProps({ fields: { type: Array, required: true } })
const sort = defineModel({ type: Object, default: null })
const labels = { payer: '对方户名', amount: '收入', unit: '结算单元', result: '核对结果', extracted_at: '提取时间' }
const order = field => sort.value?.field === field ? sort.value.order : ''
function hint(field) {
  const state = order(field)
  return labels[field] + (state === 'ascending' ? '已升序，点击降序' : state === 'descending' ? '已降序，点击恢复默认顺序' : '，点击升序')
}
</script>

<style scoped>
.incoming-sort {
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  white-space: nowrap;
  cursor: pointer;
}
.incoming-sort:hover { color: var(--el-color-primary); }
</style>
