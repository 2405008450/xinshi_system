<template>
  <div v-if="assignments.length" class="assigned-translator-cell" :title="formatAssignedTranslators(assignments)">
    <div
      v-for="(item, index) in visibleAssignments"
      :key="item.arrangementId || item.arrangement_id || index"
      class="assigned-translator-name"
    >{{ item.translatorName || item.translator_name || '-' }}</div>
    <button
      v-if="assignments.length > TRANSLATOR_PREVIEW_COUNT"
      type="button"
      class="translator-return-toggle"
      :aria-expanded="expanded"
      @click.stop="expanded = !expanded"
    >{{ expanded ? '收起' : `另 ${assignments.length - TRANSLATOR_PREVIEW_COUNT} 笔派稿` }}</button>
  </div>
  <span v-else>{{ row.translatorName || '-' }}</span>
</template>

<script setup>
import { computed } from 'vue'
import { TRANSLATOR_PREVIEW_COUNT } from '@/utils/translatorAssignmentDetails'
import { formatAssignedTranslators } from '@/utils/translationProjectDetail'

const props = defineProps({ row: { type: Object, required: true } })
const expanded = defineModel('expanded', { type: Boolean, default: false })
const assignments = computed(() => props.row.assignedTranslators || [])
const visibleAssignments = computed(() => expanded.value
  ? assignments.value
  : assignments.value.slice(0, TRANSLATOR_PREVIEW_COUNT))
</script>

<style scoped>
.assigned-translator-cell { display: flex; flex-direction: column; gap: 4px; }
.assigned-translator-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 22px; }
</style>
