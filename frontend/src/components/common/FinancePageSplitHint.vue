<template>
  <small v-if="split?.label" class="finance-page-split-hint" :data-split-role="split.role">
    <span v-if="withOrderNo && (row.order_no || row.orderNo)">{{ row.order_no || row.orderNo }} · </span>{{ split.label }}
  </small>
</template>

<script setup>
import {computed} from 'vue'
import {financeSplitNotice} from '@/utils/financePageSplit'

const props = defineProps({ row: Object, withOrderNo: Boolean })
const split = computed(() => financeSplitNotice(props.row))
</script>

<style scoped>
.finance-page-split-hint {
  display: block;
  margin: 3px 0;
  padding-inline-start: 6px;
  border-inline-start: 3px solid #d97706;
  color: #92400e;
  font-size: 12px;
  line-height: 1.5;
  white-space: normal;
  overflow-wrap: anywhere;
  text-align: left;
}
</style>
