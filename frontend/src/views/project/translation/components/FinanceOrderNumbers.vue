<template>
  <div class="finance-order-numbers">
    <div>
      <small v-if="dispatches.length" class="internal-label">项目订单号</small>
      <TranslationOrderDetailPopover v-if="!row.fixedPricingFrom" :order="row" />
      <span v-else>{{ row.orderNo }}</span>
    </div>
    <div v-for="line in dispatches" :key="line.dispatch_order_no" class="finance-dispatch">
      <small v-if="line.childMatch">匹配子订单 {{ line.order_no_snapshot }}</small>
      <small>译员派稿单号 · <span :class="{ failed: line.status === 'failed' }">{{ line.deliveryLabel }}</span></small>
      <DispatchOrderLink :assignment="line" />
      <small v-if="line.translator_name_snapshot">{{ line.translator_name_snapshot }}</small>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import DispatchOrderLink from '@/components/common/DispatchOrderLink.vue'
import TranslationOrderDetailPopover from '@/components/common/TranslationOrderDetailPopover.vue'
import { financeDispatchOrders } from '@/utils/dispatchOrder'

const props = defineProps({ row: { type: Object, required: true }, visibleOrderIds: [Set, Map] })
const dispatches = computed(() => financeDispatchOrders(props.row, props.visibleOrderIds))
</script>

<style scoped>
.finance-order-numbers { line-height: 1.45; overflow-wrap: anywhere; }
.finance-order-numbers small { display: block; color: var(--el-text-color-regular); font-size: 12px; }
.finance-dispatch { border-top: 1px solid var(--el-border-color-lighter); margin-top: 5px; padding-top: 5px; }
.finance-dispatch .failed { color: var(--el-color-danger); }
@media print {
  .finance-dispatch, .internal-label { display: none !important; }
}
</style>
