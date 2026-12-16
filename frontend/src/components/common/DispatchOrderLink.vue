<template>
  <TranslationOrderDetailPopover
    v-if="assignment?.dispatch_order_no && source"
    :order="source"
    :reference-label="assignment.dispatch_order_no"
    :extra-items="dispatchNumberItems(assignment)"
  />
  <span v-else>{{ assignment?.dispatch_order_no || (assignment?.status === 'draft' ? '确认后自动生成' : '-') }}</span>
</template>

<script setup>
import { computed } from 'vue'
import TranslationOrderDetailPopover from './TranslationOrderDetailPopover.vue'
import { dispatchSourceOrder, dispatchNumberItems } from '@/utils/dispatchOrder'

const props = defineProps({
  assignment: Object,
  order: Object,
})
const source = computed(() => props.order || dispatchSourceOrder(props.assignment))
</script>
