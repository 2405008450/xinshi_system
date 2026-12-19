<template>
  <details @toggle="onToggle">
    <summary>合并结算订单明细（{{ orders.length }}）</summary>
    <template v-if="visited">
      <slot :rows="rows" />
      <el-pagination v-if="orders.length > 10" v-model:current-page="page"
        v-model:page-size="pageSize" :page-sizes="[10, 20, 50]" @size-change="page=1"
        :total="orders.length" layout="total, sizes, prev, pager, next" size="small" />
    </template>
  </details>
</template>

<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({ orders: { type: Array, required: true } })
const visited = ref(false)
const page = ref(1)
const pageSize = ref(10)
function onToggle(event) {
  if (event.currentTarget.open) visited.value = true
}
// 只对展示的母订单分页，保留子订单树，汇总、校验和付款仍使用全部订单。
const rows = computed(() => props.orders.slice((page.value - 1) * pageSize.value, page.value * pageSize.value))
watch(() => props.orders.length, count => {
  page.value = Math.min(page.value, Math.max(1, Math.ceil(count / pageSize.value)))
})
</script>

<style scoped>
summary { cursor: pointer; padding: 8px 0; font-weight: 600; color: var(--el-color-primary); }
.el-pagination { margin-top: 8px; }
</style>
