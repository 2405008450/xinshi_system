<template>
  <section class="word-count-inline" data-dialog-field-search-label="工作量统计">
    <strong>工作量统计</strong>
    <p v-if="aggregated">此订单由下级汇总，请在末级子订单修改统计。</p>
    <p v-else>字数类、份数、页数与时长可同时填写；分钟和小时选择一种。预统计不用于计算费用。</p>
    <el-form-item v-if="certificateClient && !aggregated" label="文件类型二级">
      <CertificateField v-model="certificate" :disabled="disabled" :entity-type="entityType" :entity-id="entityId"
        :confirm-hint="confirmHint" />
    </el-form-item>
    <small v-if="sourceIsSummary && !aggregated">汇总订单请在下级文件订单提取工作量。</small>
    <DocumentWordCounter :certificate="certificateClient" :current-certificate="certificateClient ? certificate : null"
      :source-path="sourcePath === '同上一级订单' ? inheritedPath : sourcePath || defaultSourcePath || sourcePath"
      :registered-path="sourcePath === '同上一级订单' ? inheritedPath : sourcePath"
      :can-sync-source-path="sourcePath !== undefined && sourcePath !== '同上一级订单'"
      @update:source-path="sourcePath = $event"
      @clear-split="certificate = withoutIdentitySplit(certificate)"
      @bank-variant="variant => certificate = certificateSelection({...certificate,variant})"
      @certificate="applyCertificate" v-if="!disabled && !aggregated && !sourceIsSummary" :current-matrix="matrix" @apply="applyFileCount" @file-name="applyFileName" />
    <div class="word-count-inline-scroll"><table><thead><tr><th>统计维度</th><th v-for="metric in WORD_COUNT_METRICS" :key="metric.key">{{ metric.label }}</th></tr></thead><tbody>
      <tr v-for="dimension in dimensions" :key="dimension.key">
        <th>
          {{ dimension.label }}
          <el-button v-if="!disabled && !aggregated && ['company','customer'].includes(dimension.key) && Object.values(matrix[dimension.key]).some(value => value != null)" link @click="clearRow(dimension.key)">清空本行</el-button>
        </th>
        <td v-for="metric in WORD_COUNT_METRICS" :key="metric.key">
          <el-input-number :key="locked(dimension.key,metric.key)" :model-value="matrix[dimension.key][metric.key]" :disabled="locked(dimension.key,metric.key)" :aria-label="dimension.label+' '+metric.label" :min="0" :precision="['minutes','hours'].includes(metric.key)?4:0" :controls="false" style="width:100%" @update:model-value="value=>change(dimension.key,metric.key,value)" />
        </td>
      </tr>
    </tbody></table></div>
  </section>
</template>
<script setup>
import {computed, watch} from 'vue'
import DocumentWordCounter from './DocumentWordCounter.vue'
import {WORD_COUNT_METRICS,applyFileWordCountValue,createEmptyWordCountValues,normalizeWordCountMatrix,isWordCountRegionLocked} from '@/utils/wordCountMatrix'
const fileName = defineModel('fileName', { type: String })
const sourcePath = defineModel('sourcePath', { type: String })
let lastAutoName = ''
function applyFileName(name) {
  if (props.entityId || fileName.value == null || (fileName.value.trim() && fileName.value !== lastAutoName)) return
  lastAutoName = name
  fileName.value = name
}
function applyFileCount({dimension, metric, value, documents, values}) {
  const next = normalizeWordCountMatrix(props.modelValue)
  if(values)Object.assign(next[dimension],values)
  else next[dimension] = applyFileWordCountValue(next[dimension], dimension, metric, value, documents)
  emit('update:modelValue', next)
}
import CertificateField from './CertificateField.vue'
import { certificateSelection, identitySplit, withoutIdentitySplit } from '@/utils/translationCertificate'
const certificate = defineModel('certificate', {type:Object})
let certificateSource
watch([fileName, sourcePath], ([name, path], [, previousPath]) => {
  const split = identitySplit(certificate.value)
  if (split && (path !== previousPath || (name != null && name.trim().toLowerCase() !== split.file_name?.trim().toLowerCase()))) {
    certificate.value = withoutIdentitySplit(certificate.value)
  }
})
function applyCertificate(value, sourceKey) {
  const variant = sourceKey === certificateSource ? certificate.value?.variant : null
  certificateSource = sourceKey
  certificate.value = certificateSelection({ ...value, variant })
  if(value.documents==null)return
  const next = normalizeWordCountMatrix(props.modelValue)
  next.company.documents = value.documents
  emit('update:modelValue', next)
}
const props=defineProps({
  inheritedPath:String, defaultSourcePath:String, sourceIsSummary:Boolean, certificateClient:Boolean,
  entityType:String, entityId:String, confirmHint:String, modelValue:Object, disabled:Boolean, aggregated:Boolean,
})
const emit=defineEmits(['update:modelValue'])
const matrix=computed(()=>normalizeWordCountMatrix(props.modelValue))
const dimensions=[{key:'company',label:'我司统计'},{key:'customer',label:'客户统计'},{key:'preliminary',label:'预统计'},{key:'translatorEstimate',label:'译员预定'}]
function locked(dimension, key) {
  if (props.disabled || props.aggregated) return true
  const values = matrix.value[dimension]
  if ((key === 'minutes' && values.hours != null) || (key === 'hours' && values.minutes != null)) return true
  return ['company', 'customer'].includes(dimension) && isWordCountRegionLocked(values, key)
}
function change(dimension, key, value) {
  if (locked(dimension, key)) return
  const next = normalizeWordCountMatrix(props.modelValue)
  next[dimension][key] = Number.isFinite(value) ? value : null
  emit('update:modelValue', next)
}
function clearRow(dimension) {
  emit('update:modelValue', { ...matrix.value, [dimension]: createEmptyWordCountValues() })
}
</script>
<style scoped>
.word-count-inline{margin:16px 0}.word-count-inline p{font-size:12px;color:#64748b}.word-count-inline-scroll{overflow-x:auto}.word-count-inline table{border-collapse:collapse;width:100%;min-width:900px}.word-count-inline th,.word-count-inline td{border:1px solid #dce4ef;padding:6px;min-width:90px}.word-count-inline th{background:#f1f5f9;font-size:12px}.word-count-inline th:first-child{min-width:95px}
</style>
