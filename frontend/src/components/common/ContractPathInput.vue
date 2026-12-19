<template>
  <div v-if="readonly" class="saved-contract-path">
    <span>{{ value || '未填写' }}</span>
    <PathActionButtons v-if="value" @open="openPath" @copy="copyPath" />
  </div>
  <PathInput v-else v-model="value" :disabled="disabled" placeholder="请输入客户合同文件或文件夹路径"
    @open="openPath" @copy="copyPath" />
</template>

<script setup>
import { ElMessage } from 'element-plus'
import { launchOpenPath } from '@/utils/openPath'
import { copyTextToClipboard } from '@/utils/clipboard'
import PathInput from './PathInput.vue'
import PathActionButtons from './PathActionButtons.vue'

defineProps({ readonly: Boolean, disabled: Boolean })
const value = defineModel({ type: String, default: '' })
function openPath() {
  const path = value.value?.trim()
  if (!path) return ElMessage.warning('请先填写合同路径')
  if (!launchOpenPath(path)) ElMessage.error('该路径不在企业允许的网络目录中，已阻止打开')
}
async function copyPath() {
  const path = value.value?.trim()
  if (!path) return ElMessage.warning('请先填写合同路径')
  if (await copyTextToClipboard(path).catch(() => false)) ElMessage.success('路径已复制')
  else ElMessage.error('复制失败，请手工复制')
}
</script>

<style scoped>
.saved-contract-path {display:flex;align-items:center;gap:8px;width:100%;overflow-wrap:anywhere;line-height:1.6}
</style>
