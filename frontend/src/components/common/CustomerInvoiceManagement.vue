<template>
  <section :key="clientId" class="customer-invoice-management">
    <details open>
      <summary>客户开（专）票信息</summary>
      <CustomerInvoiceProfile :client-id="clientId" :can-write="canWrite" hide-title />
    </details>
    <el-alert v-if="buyerError" type="error" :closable="false" :title="buyerError">
      <el-button link @click="loadBuyers">重试</el-button>
    </el-alert>
    <small v-else-if="loadingBuyers">正在加载子客户名单…</small>
    <small v-else-if="clientId && !subClients.length">暂无子客户</small>
    <details v-for="buyer in subClients" :key="buyer.id" @toggle="onToggle($event,buyer.id)">
      <summary>子客户开票信息 · {{ buyerLabel(buyer) }}</summary>
      <CustomerInvoiceProfile v-if="visited.has(buyer.id)" :client-id="clientId"
        :sub-client-id="buyer.id" :can-write="canWrite" hide-title />
    </details>
    <details @toggle="onToggle($event,'records')">
      <summary>项目开票记录</summary>
      <CustomerInvoiceRecords v-if="visited.has('records')" :client-id="clientId" :can-write="canWrite"
        :invoice-buyers="buyers" hide-heading @open-invoice="openInvoice" />
    </details>
    <ProjectInvoiceDialog v-model="visible" :context="context" :special="context.special" />
  </section>
</template>
<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import {buyerLabel,getClientInvoiceBuyers} from '@/api/invoiceParties'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import CustomerInvoiceProfile from './CustomerInvoiceProfile.vue'
import CustomerInvoiceRecords from './CustomerInvoiceRecords.vue'
import ProjectInvoiceDialog from './ProjectInvoiceDialog.vue'
const props=defineProps({clientId:{type:[String,Number],default:''},canWrite:Boolean})
const visible=ref(false),context=ref({})
const buyers = ref(null)
const subClients = computed(() => buyers.value?.sub_clients || [])
// 客户编辑窗口位于表单内，按首次展开挂载，避免一次请求全部子客户和项目明细。
const visited = ref(new Set())
function onToggle(event, key) {
  if (event.currentTarget.open) visited.value.add(key)
}
const loadingBuyers = ref(false)
const buyerError = ref('')
let controller

async function loadBuyers() {
  controller?.abort()
  if (!props.clientId) return
  const request = controller = new AbortController()
  loadingBuyers.value = true
  buyerError.value = ''
  try {
    const result = await getClientInvoiceBuyers(props.clientId, { signal: request.signal })
    if (!request.signal.aborted) {
      buyers.value = result
    }
  } catch (error) {
    if (!request.signal.aborted) buyerError.value = getLocalizedErrorMessage(error, '加载开票对象失败')
  } finally {
    if (!request.signal.aborted) loadingBuyers.value = false
  }
}

watch(() => props.clientId, () => {
  buyers.value = null
  visited.value.clear()
  loadingBuyers.value = false
  void loadBuyers()
}, { immediate: true })
onBeforeUnmount(() => controller?.abort())
function openInvoice(row){context.value={projectId:row.root_id||row.id,orderId:row.id,special:row.special};visible.value=true}
</script>
<style scoped>
.customer-invoice-management > details { margin: 12px 0; padding: 0 14px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; }
.customer-invoice-management > details[open] { padding-bottom: 12px; }
.customer-invoice-management > details > summary { padding: 12px 0; cursor: pointer; font-weight: 600; overflow-wrap: anywhere; }
.customer-invoice-management > details > summary:hover { color: var(--el-color-primary); }
.customer-invoice-management > small { color: var(--el-text-color-secondary); }
.customer-invoice-management .customer-invoice-profile { margin: 0; }
</style>
