<template>
  <el-popover trigger="click" placement="left" width="min(760px, calc(100vw - 32px))"
    :title="`${row.client_name} · ${periodLabel}订单明细`" @show="show" @hide="hide">
    <template #reference>
      <el-button link type="primary" class="revenue-order-amount"
        :aria-label="`查看 ${row.client_name} 本期订单明细，营收 ${statisticsMoneyText(row.amount,row,query.project_type)}`">
        {{ statisticsMoneyText(row.amount,row,query.project_type) }}
      </el-button>
    </template>
    <el-alert v-if="error" type="error" :closable="false" :title="error">
      <el-button link @click="load">重试</el-button>
    </el-alert>
    <RevenueOrderTree :client-id="row.client_id" :module="query.project_type" :key="openSequence" v-else v-loading="loading" :orders="orders||[]" height="min(540px, calc(100vh - 140px))" :empty-text="loading?'正在加载订单…':'该客户本期没有订单'"/>

  </el-popover>
</template>

<script setup>
import RevenueOrderTree from './RevenueOrderTree.vue'
import { onBeforeUnmount, ref, watch } from 'vue'
import { getTranslationRevenue } from '@/api/translationRevenue'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import {statisticsMoneyText} from '@/utils/statisticsMoney'

const props = defineProps({
  row: { type: Object, required: true },
  query: { type: Object, required: true },
  periodLabel: { type: String, required: true },
})
const orders = ref(null)
const openSequence = ref(0)
const loading = ref(false)
const error = ref('')
let visible = false
let controller

async function load() {
  controller?.abort()
  const request = new AbortController()
  controller = request
  loading.value = true
  error.value = ''
  try {
    const result = await getTranslationRevenue({ ...props.query, detail_client: props.row.key }, { signal: request.signal })
    if (!request.signal.aborted) orders.value = result.items
  } catch (reason) {
    if (!request.signal.aborted) error.value = getLocalizedErrorMessage(reason, '订单明细加载失败')
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

function show() {
  openSequence.value++
  visible = true
  if (!orders.value) void load()
}

function hide() {
  visible = false
  controller?.abort()
  loading.value = false
}

watch(() => props.query, () => {
  orders.value = null
  error.value = ''
  if (visible) void load()
})
onBeforeUnmount(hide)
</script>

<style scoped>
.revenue-order-amount { line-height: inherit; }
.revenue-order-cell { overflow-wrap: anywhere; }
.revenue-order-rate + .revenue-order-rate { margin-top: 6px; }
</style>
