<template>
  <span v-if="row.certificateReadState" class="certificate-read-state" role="status">
    <template v-if="row.certificateReadState === 'loading'">正在读取分类…</template>
    <template v-else>
      分类读取失败
      <el-button link type="primary" size="small" @click.stop="emit('retry', row.rootId || row.id)">重试</el-button>
    </template>
  </span>
  <span v-else-if="row.folderInfo">—</span>
  <CertificateField v-else :model-value="current" :clearable="!mother"
    :disabled="disabled || saving || locked" @update:model-value="save" />
</template>
<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import CertificateField from './CertificateField.vue'
import { patchWordCountMatrix } from '@/api/wordCountMatrices'
import { notifyOrderCertificateSaved } from '@/utils/orderCertificateSync'
import { hasPermission } from '@/utils/permission'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'

const props = defineProps({ row:{type:Object,required:true}, disabled:Boolean })
const emit = defineEmits(['retry'])
const saving = ref(false)
const mother = computed(() => props.row.id === props.row.rootId && !!props.row.rootId)
const locked = computed(() => mother.value ? !hasPermission('project_files:write')
  : ['source','child'].includes(props.row.pageSplit?.role))
const current = computed(() => {
  if (props.row.certificate || (!mother.value && props.row.certificate !== undefined)) return props.row.certificate
  return props.row.certificateCategory ? {category:props.row.certificateCategory} : null
})

async function save(certificate) {
  if (saving.value || locked.value || props.disabled || props.row.certificateReadState) return
  const row = props.row
  saving.value = true
  try {
    const result = await patchWordCountMatrix(mother.value ? 'project' : 'suborder', row.id, {
      changes: [], certificate, expected_category: current.value?.category || null,
      ...(current.value?.category === '银行流水' ? {expected_variant:current.value.variant || null} : {}),
      ...(mother.value ? {project_file_id:row.projectFileId || null} : {}),
    })
    if (result?.project_file_id) row.projectFileId = result.project_file_id
    row.certificate = certificate
    row.certificateCategory = certificate?.category || null
    notifyOrderCertificateSaved(row)
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, '文件类型二级保存失败，请刷新后重试'))
  } finally {
    saving.value = false
  }
}
</script>
<style scoped>
.certificate-read-state{color:var(--el-color-danger);font-size:12px}
</style>
