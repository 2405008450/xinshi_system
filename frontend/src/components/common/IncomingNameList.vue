<template>
  <span v-if="names.length">
    {{ label }}{{ (expanded ? names : names.slice(0, 2)).join('、') }}
    <button v-if="names.length > 2" type="button" :aria-expanded="expanded"
      @click.stop="expanded = !expanded">{{ expanded ? '收起' : '展开其余 ' + (names.length - 2) + ' 人' }}</button>
  </span>
  <slot v-else />
</template>

<script setup>
import { ref } from 'vue'

defineProps({
  names: { type: Array, required: true },
  label: { type: String, default: '' },
})
const expanded = ref(false)
</script>

<style scoped>
button {
  background: none;
  border: 0;
  padding: 0;
  color: var(--el-color-primary);
  font: inherit;
  cursor: pointer;
  text-decoration: underline;
  white-space: nowrap;
}
</style>
