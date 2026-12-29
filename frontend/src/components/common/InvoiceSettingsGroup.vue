<template>
  <el-collapse v-model="expanded" class="invoice-settings-group" @change="rememberPanels">
    <el-collapse-item v-for="item in sections" :key="item.key" :name="item.key" :title="item.title"
      :data-dialog-field-search-label="item.title" data-dialog-field-search-group :data-dialog-field-search-group-title="item.title">
      <component :is="item.component" v-if="visited.includes(item.key)" :ref="instance => setPanel(item.key, instance)"
        v-bind="item.props || {}" embedded @close="closePanel(item.key)" />
    </el-collapse-item>
  </el-collapse>
</template>

<script setup>
import {defineAsyncComponent, ref} from 'vue'

const sections = [
  {key:'subjects', title:'开票主体', component:defineAsyncComponent(() => import('./InvoiceSubjectSettingsDialog.vue'))},
  {key:'recipients', title:'开票接收人', component:defineAsyncComponent(() => import('./InvoiceSettingsDialog.vue'))},
  {key:'adjustments', title:'红冲、作废接收人', props:{adjustment:true}, component:defineAsyncComponent(() => import('./InvoiceSettingsDialog.vue'))},
]
const expanded = ref([]), visited = ref([])
const panels = new Map()
function setPanel(key, instance) { if (instance) panels.set(key, instance); else panels.delete(key) }
function rememberPanels(keys) { visited.value = [...new Set([...visited.value, ...keys])] }
function closePanel(key) {
  expanded.value = expanded.value.filter(value => value !== key)
  visited.value = visited.value.filter(value => value !== key)
}
// 折叠只隐藏内容，保留尚未保存的输入；关闭整个财务设置仍检查子面板。
async function canClose() {
  for (const item of sections) if (await panels.get(item.key)?.canClose?.() === false) return false
  return true
}
defineExpose({canClose})
</script>
