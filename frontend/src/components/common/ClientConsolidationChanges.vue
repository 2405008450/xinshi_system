<template>
  <el-pagination v-if="changes.length > 10" v-model:current-page="page"
    class="change-pages" :total="changes.length" :page-sizes="[10,20,50]" v-model:page-size="pageSize" @size-change="page=1" :pager-count="5"
    size="small" layout="sizes, total, prev, pager, next" />
  <table class="changes">
    <thead><tr><th>资料项</th><th>来源编号</th><th>合并前</th><th>合并后</th></tr></thead>
    <tbody>
      <tr v-for="(item, index) in rows" :key="index">
        <td><small>{{ item.section }}</small>{{ item.label }}</td>
        <td>{{ item.source_code }}</td>
        <td>{{ item.before || '未填写' }}</td>
        <td>{{ item.after || '未填写' }}</td>
      </tr>
    </tbody>
  </table>
</template>

<script setup>
import { computed, ref } from 'vue'

const props = defineProps({ changes: { type: Array, required: true } })
const page = ref(1)
const pageSize = ref(20)
const rows = computed(() => props.changes.slice((page.value - 1) * pageSize.value, page.value * pageSize.value))
</script>

<style scoped>
.change-pages { padding: 8px 0; flex-wrap: wrap }
.changes { width: 100%; border-collapse: collapse; table-layout: fixed; text-align: left; line-height: 1.6; color: var(--el-text-color-primary) }
th, td { padding: 10px 12px; vertical-align: top; border-bottom: 1px solid var(--el-border-color-light); white-space: pre-wrap; overflow-wrap: anywhere }
th { background: var(--el-fill-color-light) }
th:nth-child(1), th:nth-child(2) { width: 17% }
td:last-child { background: var(--el-color-success-light-9) }
small { display: block; font-size: 12px; color: var(--el-text-color-secondary) }
@media (max-width: 650px) {
  th, td { font-size: 13px; padding: 6px 4px }
}
</style>
