<template>
  <el-select :model-value="modelValue" filterable remote clearable :loading="loading"
    :remote-method="search" placeholder="输入姓名或账号" @visible-change="open => open && search('')"
    @update:model-value="choose">
    <el-option v-for="user in options" :key="user.id" :value="user.id" :label="user.display_name">
      {{ user.display_name }} {{ user.username ? '（' + user.username + '）' : '' }}
    </el-option>
  </el-select>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { getUserOptions } from '@/api/users'

const props = defineProps({ modelValue: String, initialName: String })
const emit = defineEmits(['update:modelValue'])
const selected = ref({ id: props.modelValue, display_name: props.initialName })
const users = ref([])
const loading = ref(false)
const options = computed(() => selected.value?.id && !users.value.some(u => u.id === selected.value.id)
  ? [selected.value, ...users.value] : users.value)
let controller
function choose(id) {
  selected.value = options.value.find(u => u.id === id)
  emit('update:modelValue', id || null)
}
async function search(keyword) {
  controller?.abort()
  controller = new AbortController()
  const { signal } = controller
  loading.value = true
  try {
    const result = await getUserOptions({ keyword, limit: 50 }, signal)
    if (!signal.aborted) users.value = result
  } catch {
    if (!signal.aborted) users.value = []
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
onBeforeUnmount(() => controller?.abort())
</script>
