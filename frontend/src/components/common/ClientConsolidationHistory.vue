<template>
  <DraggableFormDialog :model-value="true" title="调整/修改记录" help-scope="local"
    class="client-consolidation-dialog consolidation-history" append-to-body
    width="min(940px, calc(100vw - 32px))" top="6vh" @update:model-value="emit('close')">
    <template #usage>这里列出此客户参与的合并和拆分。展开记录可核对每条资料的原归属和保存后的归属。</template>
    <h3>{{ client.client_name || client.client_short_name }} · {{ client.client_code }}</h3>
    <p v-if="loading">正在读取记录…</p>
    <p v-else-if="error" role="alert">{{ error }} <el-button link @click="load(page)">重试</el-button></p>
    <p v-else-if="!items.length">暂无调整记录</p>
    <details v-for="record in items" v-else :key="record.id">
      <summary>
        <strong>{{ record.changes[0]?.section === '客户拆分' ? '客户拆分' : '客户合并' }}　{{ formatBusinessDateTime(record.occurred_at) }}　{{ record.actor_name }}</strong>
        <span>来源　{{ record.sources.map(s => s.client_name + '（' + s.client_code + '）').join('、') }}</span>
        <span>目标　{{ record.target_name }}（{{ record.target_code }}）</span>
      </summary>
      <ClientConsolidationChanges :changes="record.changes" />
    </details>
    <template #footer>
      <el-pagination v-if="total" :current-page="page" :total="total" :page-sizes="[10,20,50]" v-model:page-size="pageSize" @size-change="load(1)" :pager-count="5"
        layout="sizes, total, prev, pager, next" @current-change="load" />
      <el-button @click="emit('close')">关闭</el-button>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { onBeforeUnmount, ref } from 'vue'
import { getConsolidationHistory } from '@/api/clientConsolidation'
import { formatBusinessDateTime } from '@/utils/dateTime'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import ClientConsolidationChanges from './ClientConsolidationChanges.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'

const props = defineProps({ client: { type: Object, required: true } })
const emit = defineEmits(['close'])
const page = ref(1)
const pageSize = ref(10)
const total = ref(0)
const items = ref([])
const error = ref('')
const loading = ref(false)
let request
async function load(next) {
  request?.abort()
  const current = request = new AbortController()
  loading.value = true
  error.value = ''
  page.value = next
  try {
    const result = await getConsolidationHistory({ client_id: props.client.id, page: next, page_size: pageSize.value }, current.signal)
    if (current !== request) return
    items.value = result.items
    total.value = result.total
  } catch (e) {
    if (current === request) error.value = getLocalizedErrorMessage(e)
  } finally {
    if (current === request) loading.value = false
  }
}
load(1)
onBeforeUnmount(() => request?.abort())
</script>

<style scoped>
.el-pagination { flex-wrap: wrap; max-width: 100% }
summary { cursor: pointer; padding: 12px 0; border-top: 1px solid var(--el-border-color-light); line-height: 1.7 }
summary span { display: block; overflow-wrap: anywhere }
h3 { overflow-wrap: anywhere; margin: 0 0 14px }
</style>
