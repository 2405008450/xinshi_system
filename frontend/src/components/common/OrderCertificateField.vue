<template>
  <span v-if="row.certificateReadState" class="certificate-read-state" role="status">
    <template v-if="row.certificateReadState === 'loading'">正在读取分类…</template>
    <template v-else>
      分类读取失败
      <el-button link type="primary" size="small" @click.stop="emit('retry', row.rootId || row.id)">重试</el-button>
    </template>
  </span>
  <span v-else-if="row.folderInfo">—</span>
  <CertificateField v-else :model-value="current" :clearable="!mother" :category-locked="split"
    :entity-type="mother ? 'project' : 'suborder'" :entity-id="row.id" auto-save
    :disabled="disabled || saving || locked" @update:model-value="save" />
</template>
<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import CertificateField from './CertificateField.vue'
import { patchWordCountMatrix } from '@/api/wordCountMatrices'
import { applyOrderCertificate, notifyOrderCertificateSaved } from '@/utils/orderCertificateSync'
import { certificateReviewReasons } from '@/utils/translationCertificate'
import { financePageSplit } from '@/utils/financePageSplit'
import { hasPermission } from '@/utils/permission'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'

const props = defineProps({ row:{type:Object,required:true}, disabled:Boolean })
const emit = defineEmits(['retry'])
const saving = ref(false)
const mother = computed(() => props.row.id === props.row.rootId && !!props.row.rootId)
const splitInfo = computed(() => financePageSplit(props.row))
const split = computed(() => ['source', 'child'].includes(splitInfo.value?.role))
const current = computed(() => {
  if (split.value && 'certificate' in splitInfo.value) return splitInfo.value.certificate
  if (props.row.certificate || (!mother.value && props.row.certificate !== undefined)) return props.row.certificate
  return props.row.certificateCategory ? {category:props.row.certificateCategory} : null
})
const locked = computed(() => (mother.value && !hasPermission('project_files:write')) ||
  (split.value && !splitInfo.value.certificate?.category))

async function save(certificate) {
  if (saving.value || locked.value || props.disabled || props.row.certificateReadState) return
  if (split.value && certificate?.category !== current.value?.category) return
  const row = props.row
  saving.value = true
  try {
    const result = await patchWordCountMatrix(mother.value ? 'project' : 'suborder', row.id, {
      changes: [], certificate, expected_category: current.value?.category || null,
      ...(current.value?.category === '银行流水' ? {expected_variant:current.value.variant || null} : {}),
      ...(certificate?.review_confirmed ? {expected_review_reasons:certificateReviewReasons(current.value)} : {}),
      ...(mother.value ? {project_file_id:row.projectFileId || null} : {}),
    })
    if (result?.project_file_id) row.projectFileId = result.project_file_id
    applyOrderCertificate(row, { id:row.id, certificate })
    notifyOrderCertificateSaved(row)
    if (certificate?.review_confirmed) ElMessage.success('已核实并保存，可在“核实记录”中查看。')
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, certificate?.review_confirmed
      ? '核实记录保存失败，请刷新后重试' : '文件类型二级保存失败，请刷新后重试'))
  } finally {
    saving.value = false
  }
}
</script>
<style scoped>
.certificate-read-state{color:var(--el-color-danger);font-size:12px}
</style>
