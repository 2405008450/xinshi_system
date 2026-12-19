<template>
  <el-form-item label="客户合同路径" prop="contractPath" data-field-key="contractPath" class="project-contract-field">
    <ContractPathInput v-model="path" :disabled="disabled || loading" />
    <div v-if="error" class="contract-tip" role="alert">
      {{ error }} <el-button link type="primary" @click="loadDefault">重试</el-button>
    </div>
    <div v-if="sourcePath && module === 'interpretation' && !path" class="contract-tip">
      <span>客户档案中有合同路径。确认本项目已签署后再带入，保存时将按合同路径判断签署状态。</span>
      <el-button size="small" :disabled="disabled" @click="path = sourcePath">带入客户合同路径</el-button>
      <ContractPathInput :model-value="sourcePath" readonly />
    </div>
    <small v-else-if="module === 'interpretation' && path" class="contract-tip">保存时将按客户合同路径判断签署状态。</small>
  </el-form-item>
  <el-form-item label="客户合同文件" prop="contractFiles" data-field-key="contractFiles" class="project-contract-field">
    <ContractFiles :key="[module,clientId,projectId].join(':')" v-model="files" :disabled="disabled || loading"
      @uploading-change="uploading = $event" />
    <small class="contract-tip">保存项目后，路径和文件会显示在客户档案的「财务信息 → 客户合同」中。</small>
  </el-form-item>
</template>

<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { readCustomerContract } from '@/api/customerContracts'
import ContractPathInput from './ContractPathInput.vue'
import ContractFiles from './ContractFiles.vue'

const props = defineProps({
  module: { type: String, required: true },
  clientId: [String, Number],
  projectId: [String, Number],
  disabled: Boolean,
  inheritDefault: { type: Boolean, default: true },
})
const path = defineModel('path', { type: String, default: '' })
const files = defineModel('files', { type: Array, default: () => [] })
const emit = defineEmits(['uploading-change', 'defaults-loaded'])
const loading = ref(false)
const uploading = ref(false)
const error = ref('')
const sourcePath = ref('')
let controller
watch([loading, uploading], () => emit('uploading-change', loading.value || uploading.value), { flush: 'sync' })

async function loadDefault() {
  controller?.abort()
  error.value = ''
  sourcePath.value = ''
  loading.value = false
  if (props.projectId || !props.inheritDefault || !props.clientId) return
  const { signal } = controller = new AbortController()
  loading.value = true
  try {
    const data = await readCustomerContract(props.clientId, props.module, signal)
    if (signal.aborted) return
    sourcePath.value = data.path || ''
    if (!path.value && props.module !== 'interpretation') path.value = sourcePath.value
    if (!files.value?.length && data.files?.length) files.value = [...data.files]
    emit('defaults-loaded', props.clientId)
  } catch {
    if (!signal.aborted) error.value = '客户合同载入失败，可以重试或手动填写。'
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
watch(() => [props.clientId, props.projectId, props.module, props.inheritDefault], ([client, project], prev) => {
  uploading.value = false
  // 切换新增项目的客户，不能沿用上一位客户的合同。编辑已保存订单只回显该单自己的资料。
  if (!project && prev && !prev[1] && prev[0] && prev[0] !== client) {
    path.value = ''
    files.value = []
  }
  loadDefault()
}, { immediate: true })
onBeforeUnmount(() => {
  controller?.abort()
  emit('uploading-change', false)
})
</script>

<style scoped>
.project-contract-field {min-width:0;grid-column:1 / -1}
.contract-tip {display:flex;align-items:center;gap:5px 12px;flex-wrap:wrap;color:var(--el-text-color-secondary);font-size:12px;line-height:1.6;margin-top:4px}
</style>
