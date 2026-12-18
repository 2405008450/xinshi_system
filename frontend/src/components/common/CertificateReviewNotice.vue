<template>
  <span v-if="certificate?.review" class="certificate-review-notice">
    <strong>需人工核实</strong>
    <span v-for="reason in reasons" :key="reason">{{ reason }}</span>
    <span v-if="!reasons.length">历史记录未保存触发原因</span>
  </span>
</template>

<script setup>
import { computed } from 'vue'
import { certificateReviewReasons } from '@/utils/translationCertificate'

const props = defineProps({ certificate: Object })
const reasons = computed(() => certificateReviewReasons(props.certificate))
</script>

<style scoped>
.certificate-review-notice {
  display: block;
  max-width: 100%;
  margin-top: 3px;
  white-space: normal;
  overflow-wrap: anywhere;
  color: #c62828;
  font-size: 13px;
  line-height: 1.5;
}
.certificate-review-notice > span { display: block; font-size: 12px; }
</style>
