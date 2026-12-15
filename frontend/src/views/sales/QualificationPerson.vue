<template>
  <el-select :model-value="modelValue" :multiple="multiple" :collapse-tags="multiple" :collapse-tags-tooltip="multiple" filterable remote clearable :loading="loading"
    :remote-method="search" placeholder="输入姓名或账号" @visible-change="open => open && search('')"
    @update:model-value="choose">
    <el-option v-for="user in options" :key="user.id" :value="user.id" :label="user.display_name">
      {{ user.display_name }} {{ user.username ? '（' + user.username + '）' : '' }}
    </el-option>
  </el-select>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { getUserOptions } from '@/api/users'

const props = defineProps({ modelValue: [String, Array], initialName: String, multiple: Boolean, initialPeople: {type:Array,default:()=>[]} })
const emit = defineEmits(['update:modelValue'])
const users = ref([]), known = ref({}), loading = ref(false)
const selectedIds = computed(() => Array.isArray(props.modelValue) ? props.modelValue : props.modelValue ? [props.modelValue] : [])
watch(() => [props.modelValue, props.initialName, props.initialPeople], () => {
  for (const person of props.initialPeople) known.value[person.id] = person
  if (!props.multiple && props.modelValue && props.initialName) known.value[props.modelValue] = {id:props.modelValue,display_name:props.initialName}
}, {immediate:true,deep:true})
const options = computed(() => {
  const items = new Map(users.value.map(user=>[user.id,user]))
  for(const id of selectedIds.value) if(!items.has(id))items.set(id,known.value[id] || {id,display_name:id})
  return [...items.values()]
})
let controller
function choose(value) {
  for(const person of options.value)known.value[person.id]=person
  emit('update:modelValue', props.multiple ? value || [] : value || null)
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
