<template>
  <el-popover v-if="entityId" placement="left" trigger="click" width="min(440px, calc(100vw - 32px))"
    title="人工核实记录" @show="load">
    <template #reference>
      <el-button type="primary" link size="small" @click.stop>核实记录</el-button>
    </template>
    <div class="review-list" aria-live="polite">
      <div v-if="loading">正在读取核实记录…</div>
      <div v-else-if="failed">核实记录加载失败 <el-button link type="primary" @click="load">重试</el-button></div>
      <div v-else-if="!items.length">暂无人工核实记录</div>
      <article v-for="item in items" :key="item.id">
        <strong>{{ item.actor_name }} · {{ formatBusinessDateTime(item.occurred_at) }}</strong>
        <div>{{ item.order_no }} · {{ item.project_name }}</div>
        <div>已核实 · {{ item.category }} {{ item.variant || '' }}</div>
        <div v-for="reason in item.review_reasons" :key="reason" class="reason">{{ reason }}</div>
      </article>
    </div>
  </el-popover>
</template>

<script setup>
import { ref, watch } from 'vue'
import { getCertificateReviews } from '@/api/wordCountMatrices'
import { formatBusinessDateTime } from '@/utils/dateTime'

const props = defineProps({ entityType: String, entityId: String })
const items = ref([])
const loading = ref(false)
const failed = ref(false)
let request = 0
watch(() => [props.entityType, props.entityId], () => {
  request++
  items.value = []
  loading.value = failed.value = false
})
async function load() {
  const current = ++request
  loading.value = true
  failed.value = false
  items.value = []
  try {
    const response = await getCertificateReviews(props.entityType, props.entityId)
    if (request === current) items.value = (response.data ?? response).items
  } catch {
    if (request === current) failed.value = true
  } finally {
    if (request === current) loading.value = false
  }
}
</script>

<style scoped>
.review-list { max-height: min(420px, 55vh); overflow: auto; overflow-wrap: anywhere; line-height: 1.65 }
article + article { margin-top: 10px; border-top: 1px solid var(--el-border-color); padding-top: 10px }
.reason { color: var(--el-text-color-regular); padding-left: 10px; border-left: 2px solid var(--el-color-warning); margin-top: 4px }
</style>
