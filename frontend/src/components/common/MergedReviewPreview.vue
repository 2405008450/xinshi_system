<template>
  <slot :visible="expanded ? items : items.slice(0, 2)" />
  <el-button v-if="items.length > 2" link type="primary" class="review-toggle"
    :aria-expanded="expanded" @click="expanded = !expanded">
    {{ expanded ? '收起' : `展开其余 ${items.length - 2} ${unit}` }}
  </el-button>
</template>

<script setup>
import { ref, watch } from 'vue'
const props = defineProps({
  items: { type: Array, required: true },
  unit: { type: String, default: '条' },
})
const expanded = ref(false)
watch(() => props.items, () => { expanded.value = false })
</script>

<style scoped>
.review-toggle { margin-inline-start: 4px; white-space: nowrap; }
</style>
