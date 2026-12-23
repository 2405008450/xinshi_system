<template>
  <el-popover :title="title"
    ref="popoverRef"
    :persistent="opened"
    v-model:visible="visible"
    trigger="click"
    :virtual-triggering="!!anchor"
    :virtual-ref="anchor"
    placement="bottom-end"
    width="min(960px, calc(100vw - 32px))"
    popper-class="word-count-matrix-popper"
    :teleported="true"
    :popper-options="popperOptions"
    @show="loadMatrix"
    @hide="suspendDraft"
    @after-leave="dismissIfClosed"
  >
    <template v-if="!anchor" #reference>
      <slot name="reference" :summary="summary">
        <el-button type="primary" link>工作量统计</el-button>
      </slot>
    </template>

    <div class="word-count-matrix" data-auto-draft="off">
      <CollapsibleHint v-if="Object.keys(draft?.simpleRequirementWordCountMatrix||{}).length"><el-alert  type="info" :closable="false" :title="'本单统计已加入简单需求工作量：'+formatWordCountMatrix(draft.simpleRequirementWordCountMatrix)" /></CollapsibleHint>
      <div class="word-count-matrix__header">
        <div class="word-count-matrix__header-main">
          <strong>{{ readOnly ? '当前统计仅供查看' : '填写当前订单统计数量' }}</strong>
          <el-tooltip
            content="各级订单独立填报。字数类、份数、页数与时长可同时填写，分钟和小时可切换。0 表示已登记为零，预统计不用于计算费用。"
            placement="bottom-start"
          >
            <span class="word-count-matrix__tip">填报说明</span>
          </el-tooltip>
        </div>
        <el-tag size="small" :type="hasChanges ? 'warning' : 'info'">{{ readOnly ? '只读查看' : hasChanges ? '未保存修改' : (aggregated ? '文件夹汇总' : (localMode ? '随项目保存' : '已保存统计')) }}</el-tag>
      </div>
      <div class="word-count-matrix__scroll">
        <OrderWordCountSource :order="draft" />
        <IdentitySplitNotice v-if="draft?.pendingSplit" :certificate="draft.pendingSplit.certificate" />

        <el-alert v-if="hasDuration" title="本项目可能属于标注项目，请与标注项目部沟通。" type="warning" :closable="false" show-icon />
        <el-alert v-if="pathChange" type="warning" :closable="false" show-icon
          :title="'保存工作量时将同步原文路径至 ' + pathChange.source_path + (entityType === 'project' ? '，并更新原目录下匹配的子订单路径。' : '')" />
        <small v-if="!readOnly && aggregated" class="word-count-matrix__inline-note">请在下级文件订单提取工作量。打开时自动核对已保存的下级合计，确认后覆盖原值。</small>
        <FolderSummaryRefresh v-if="visible && aggregated && !loading && !readOnly && !localMode && !splitLocked"
          :id="entityId" :type="entityType" :disabled="saving || hasChanges" @saving="saving=$event" @saved="summarySaved" />
        <el-collapse v-if="!readOnly && draft && !aggregated && !splitLocked && !loading" class="file-counter-collapse" @change="refreshPopperPosition">
          <el-collapse-item title="选择文件／UNC 共享路径自动统计" name="files">
            <DocumentWordCounter compact :certificate="certificateClient || !!savedOrder || !!currentCertificate" :current-certificate="certificateDraft || currentCertificate"
              :source-path="counterPath" :can-sync-source-path="canSyncPath" @update:source-path="selectSourcePath"
              :registered-path="props.entityId ? (draft.nextSourcePath ?? draft.sourcePath) : undefined"
              @bank-variant="setBankVariant" @certificate="applyCertificate" @clear-split="clearPendingSplit"
              :key="matrixOwner" :current-matrix="draft" @apply="applyFileCount" />
          </el-collapse-item>
        </el-collapse>
        <div ref="matrixBody" v-loading="loading" :inert="saving || loading" class="word-count-matrix__body">
          <table>
            <thead>
              <tr>
                <th class="word-count-matrix__row-title">统计维度</th>
                <th v-for="metric in regularMetrics" :key="metric.key">{{ metric.label }}</th>
                <th class="word-count-time-col">分钟／小时</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in rows" :key="row.key">
                <th class="word-count-matrix__row-title">
                  <div class="word-count-matrix__row-head">
                    <span>{{ row.label }}</span>
                    <el-button v-if="!rowReadonly(row) && rowHasValues(row)" link type="primary" size="small" @click="clearRow(row)">清空</el-button>
                  </div>
                  <div class="word-count-matrix__row-meta">
                    <small v-if="row.hint">{{ row.hint }}</small>
                    <small>{{ rowReadonly(row) ? '只读' : rowMetricHint(row) }}</small>
                  </div>
                </th>
                <td
                  v-for="metric in regularMetrics"
                  :key="metric.key"
                  :data-word-count-cell="`${row.key}-${metric.key}`"
                  :class="{ 'is-word-count-target': row.scope === 'entity' && row.dimension === initialDimension && metric.key === initialMetricType }"
                >
                  <ReadonlyField
                    v-if="cellDisabled(row, metric.key)"
                    :model-value="row.values[metric.key] ?? ''"
                    :source="rowReadonly(row) ? 'auto' : 'locked'"
                    :placeholder="rowReadonly(row) ? '—' : '已锁定'"
                    :tooltip="cellHint(row)"
                    :aria-label="`${row.label}-${metric.label}`"
                    size="small"
                  />
                  <el-input-number
                    v-else
                    :key="`${row.key}-${metric.key}-${cellDisabled(row,metric.key)}`"
                    v-model="row.values[metric.key]"
                    :disabled="cellDisabled(row,metric.key)"
                    size="small"
                    :min="0"
                    :step="1"
                    :precision="0"
                    :controls="false"
                    :aria-label="`${row.label}-${metric.label}`"
                    placeholder="填写"
                  />
                  <el-button v-if="row.key === 'entity-company' && metric.key === 'words' && draft?.pageFileName"
                    class="word-count-pages-btn" type="primary" size="small" link :disabled="saving" @click.stop="openPages">逐页字数</el-button>
                </td>
                <td class="word-count-time-cell">
                  <div class="word-count-time-inline">
                    <template v-if="cellDisabled(row,timeMetric(row))">
                      <small class="word-count-time-unit">{{ timeMetric(row) === 'hours' ? '小时' : '分钟' }}</small>
                      <ReadonlyField :model-value="row.values[timeMetric(row)] ?? ''" :source="rowReadonly(row) ? 'auto' : 'locked'" :placeholder="rowReadonly(row) ? '—' : '已锁定'" :tooltip="cellHint(row)" size="small" :aria-label="`${row.label}-时长`" />
                    </template>
                    <template v-else>
                      <select :value="timeMetric(row)" :aria-label="`${row.label}-时长单位`" @change="changeTimeUnit(row,$event.target.value)"><option value="minutes">分钟</option><option value="hours">小时</option></select>
                      <el-input-number v-model="row.values[timeMetric(row)]" :min="0" :precision="4" :controls="false" placeholder="时长" size="small" :aria-label="`${row.label}-时长`" />
                    </template>
                  </div>
                </td>
              </tr>
              <tr v-if="!rows.length">
                <td :colspan="WORD_COUNT_METRICS.length + 1" class="word-count-matrix__empty">暂无可编辑的统计维度</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="word-count-matrix__footer">
        <span>{{ !hasEditableRows ? '当前为工作量统计只读视图' : hybridMode ? '项目统计立即保存；新译员统计随稿件安排保存' : (localMode ? '统计随项目保存；关闭后保留本账号未保存的修改' : '保存后同步项目；未保存的修改仅当前账号可见') }}</span>
        <div>
          <el-button @click="visible = false">关闭</el-button>
          <el-button v-if="hasEditableRows" type="primary" :loading="saving" :disabled="loading || !draft" @click="saveMatrix">
            保存
          </el-button>
        </div>
      </div>
    </div>
  </el-popover>
  <PageSplitDialog v-if="pageRow" v-model="pagesOpen" :entity-type="entityType" :row="pageRow"
    :editable="!readOnly && !dispatchId" @saved="pagesSaved" />
</template>

<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, toRef, watch } from 'vue'
import { ElMessage } from 'element-plus'
import ReadonlyField from './ReadonlyField.vue'
import DocumentWordCounter from './DocumentWordCounter.vue'
import FolderSummaryRefresh from './FolderSummaryRefresh.vue'
import IdentitySplitNotice from './IdentitySplitNotice.vue'
import { getWordCountMatrix, patchWordCountMatrix } from '@/api/wordCountMatrices'
import { getProjectFilesByProject } from '@/api/projectFiles'
import { sameWorkloadPath } from '@/utils/workloadSourcePath'
import { certificateChange, certificateSelection, identitySplit, projectCertificate, sameCertificate } from '@/utils/translationCertificate'
import { notifyOrderCertificateSaved } from '@/utils/orderCertificateSync'
import { focusFormTarget, scrollFormTarget } from '@/utils/formNavigation'
import { useFormDraft } from '@/composables/useFormDraft'
import OrderWordCountSource from './OrderWordCountSource.vue'
import {
  WORD_COUNT_METRICS,
  applyFileWordCountValue,
  createEmptyWordCountMatrix,
  createEmptyWordCountValues,
  formatWordCountMatrix,
  isWordCountRegionLocked,
  normalizeWordCountMatrix,
  normalizeWordCountValues
} from '@/utils/wordCountMatrix'

const props = defineProps({
  anchor: Object,
  sourcePath: String,
  canSyncSourcePath: Boolean,
  sourceIsSummary: Boolean,
  certificateClient:Boolean,
  currentCertificate:Object,
  bankOrder:Object,
  entityType: { type: String, default: 'project' },
  entityId: { type: [String, Number], default: '' },
  dispatchId: { type: [String, Number], default: '' },
  local: { type: Boolean, default: false },
  translators: { type: Array, default: () => [] },
  modelValue: { type: Object, default: () => createEmptyWordCountMatrix() },
  title: { type: String, default: '工作量统计' },
  initialDimension: { type: String, default: '' },
  initialMetricType: { type: String, default: '' },
  readOnly: { type: Boolean, default: false },
  pendingDraft: { type: Object, default: undefined },
  draftScope: { type: String, default: '' }
})

function applyFileCount({dimension,metric,value,documents,values}) {
  const row=rows.value.find(row=>row.scope==='entity' && row.dimension===dimension)
  if(!row || rowReadonly(row))return
  draft.value.fromFile = true
  Object.assign(row.values,values || applyFileWordCountValue(row.values,dimension,metric,value,documents))
  ElMessage.success('已回填，请保存工作量统计')
}

function applyCertificate(value, sourceKey) {
  if (!draft.value || props.readOnly) return
  if (savedOrder.value) {
    certificateDraft.value = certificateSelection({ ...value, variant: certificateDraft.value?.variant })
    if (identitySplit(certificateDraft.value)) {
      draft.value.pendingSplit = { before:savedOrder.value.certificate, certificate:certificateDraft.value }
    } else delete draft.value.pendingSplit
    return
  }
  if (!props.certificateClient) return
  if(value.documents!=null)draft.value.company.documents=value.documents
  emit('certificate',value,sourceKey)
}
function clearPendingSplit() {
  if (!savedOrder.value && identitySplit(props.currentCertificate)) return emit('clear-split')
  if (!draft.value?.pendingSplit) return
  certificateDraft.value = certificateSelection(savedOrder.value?.certificate)
  delete draft.value.pendingSplit
}
const emit = defineEmits(['update:modelValue', 'update:translators', 'saved', 'update:pendingDraft','certificate','bank-variant','update:sourcePath','clear-split','dismiss'])
const visible = ref(false)
// 首次点击前不创建整张统计矩阵。关闭时保留已挂载的控件及进行中的文件统计。
const opened = ref(false)
const loading = ref(false)
const saving = ref(false)
const draftState = reactive({ matrix: null, baseline: null })
const draft = toRef(draftState, 'matrix')
const PageSplitDialog = defineAsyncComponent(() => import('@/views/project/translation/components/PageSplitDialog.vue'))
const pagesOpen = ref(false)
onMounted(() => { if (props.anchor) visible.value = true })
function dismissIfClosed() {
  if (props.anchor && !visible.value && !pagesOpen.value) emit('dismiss')
}
watch(pagesOpen, dismissIfClosed)
const pageRow = shallowRef(null)
const splitLocked = computed(() => ['source', 'child'].includes(draft.value?.pageSplit?.role))
const aggregated = computed(() => props.sourceIsSummary || draft.value?.sourceIsSummary || draft.value?.source === 'suborder_aggregate')
function openPages() {
  if (hasChanges.value) return ElMessage.warning('请先保存当前工作量，再查看逐页字数。')
  pageRow.value = { id: props.entityId, orderNo: draft.value.pageOrderNo, projectName: draft.value.pageFileName }
  visible.value = false
  pagesOpen.value = true
}
async function pagesSaved() {
  notifySavedCounts([{ scope: 'entity' }])
  try {
    const saved = normalizeResponse(await getWordCountMatrix(props.entityType, props.entityId))
    publishMatrix(saved)
    emit('saved', saved, { pageSplitChanged: true })
  } catch {
    ElMessage.warning('拆页操作已保存，请刷新列表查看最新统计。')
  }
}
const original = ref(null)
const matrixBody = ref(null)
const popoverRef = ref(null)
const popperOptions = {
  modifiers: [{ name: 'preventOverflow', options: { altAxis: true, tether: false, padding: 16 } }]
}
let loadSequence = 0
let matrixOwner = ''
const editing = ref(false)
const controlledDraft = computed(() => props.pendingDraft !== undefined)
const scopeKey = () => JSON.stringify([props.draftScope || location.pathname, props.entityType, props.entityId || 'create', props.dispatchId || '', props.local ? 'local' : 'record'])
const validPending = value => value?.version === 'word-count-matrix-v2' && value.ownerId === localStorage.getItem('user_id') && value.scope === scopeKey() && value.matrix && value.baseline
const {beginDraft,pauseDraft,clearDraft}=useFormDraft({
  namespace:'word-count-matrix',form:draftState,requireUserId:true,retentionMs:null,draftVersion:'word-count-matrix-v2',
  createDefault:()=>({matrix:null,baseline:null}),
  applyDraft:snapshot=>{
    if(!snapshot.matrix||!snapshot.baseline||!original.value)return
    draft.value=rebaseDraft(snapshot.baseline,snapshot.matrix,original.value)
    draftState.baseline=clone(original.value)
  },
})
const localMode = computed(() => props.local || !props.entityId)
const counterPath = computed(() => draft.value?.nextSourcePath ?? props.sourcePath ?? draft.value?.sourcePath)
const canSyncPath = computed(() => !aggregated.value && (props.entityId ? !!draft.value?.canSyncPath : props.canSyncSourcePath))
const pathChange = computed(() => {
  const matrix = draft.value
  if (!props.entityId || !canSyncPath.value || !matrix?.nextSourcePath ||
      sameWorkloadPath(matrix.sourcePath, matrix.nextSourcePath)) return null
  return {source_path: matrix.nextSourcePath, expected_path: matrix.sourcePath}
})
function selectSourcePath(path) {
  if (!canSyncPath.value || !draft.value) return
  if (props.entityId) draft.value.nextSourcePath = path
  else emit('update:sourcePath', path)
}
function sourcePatch() {
  if (pathChange.value) return pathChange.value
  if (draft.value.fromFile && canSyncPath.value && props.entityId) return {expected_path: draft.value.sourcePath}
  return {}
}
function publishSource(response) {
  if (response.source_path == null) return
  emit('update:sourcePath', response.source_path)
  if (response.synced_suborder_count) {
    ElMessage.warning(`已同步 ${response.synced_suborder_count} 条子订单路径，请重新提取子订单工作量。`)
  }
}
const certificateDraft = ref(null)
const savedOrder = ref(null)
const classificationChange = computed(() => savedOrder.value && certificateChange(
  savedOrder.value.certificate, certificateDraft.value, savedOrder.value.projectFileId, props.entityType === 'project'
))
function setBankVariant(variant) {
  if (certificateDraft.value) certificateDraft.value.variant = variant
  else emit('bank-variant', variant)
}
async function loadSavedOrder() {
  const order = props.bankOrder
  if (!order || props.readOnly) return null
  if (order.rootId) {
    return { id: order.id, rootId: order.rootId, certificate: certificateSelection(order.certificate || {category:order.certificateCategory}),
      projectFileId: order.id === order.rootId ? order.projectFileId : undefined }
  }
  if (props.entityType === 'suborder') {
    return { id: order.id, rootId: order.parentProjectId, certificate: certificateSelection(order.certificate) }
  }
  try {
    const [file] = await getProjectFilesByProject(order.id, {skip: 0, limit: 1})
    return { id: order.id, rootId: order.id, projectFileId: file?.id, certificate: projectCertificate(order,file) }
  } catch {
    ElMessage.warning('未能读取文件类型二级，本次仅可修改工作量')
    return null
  }
}
const hybridMode = computed(() => localMode.value && Boolean(props.entityId))
const summary = computed(() => formatWordCountMatrix(props.modelValue))
const hasChanges = computed(() => Boolean(draft.value && original.value && (buildChanges().length || classificationChange.value || pathChange.value)))
const regularMetrics=WORD_COUNT_METRICS.filter(item=>!['minutes','hours'].includes(item.key))
const timeUnits=ref({})
const hasDuration=computed(()=>rows.value.some(row=>row.values.minutes!=null||row.values.hours!=null))
function timeMetric(row){return row.values.hours!=null?'hours':row.values.minutes!=null?'minutes':timeUnits.value[row.key]||'minutes'}
function cellDisabled(row,key){return rowReadonly(row)||(row.scope==='entity'&&['company','customer'].includes(row.dimension)&&isWordCountRegionLocked(row.values,key))}
const rowReadonly = row => props.readOnly || (row.scope === 'entity' && splitLocked.value)
const rowHasValues = row => WORD_COUNT_METRICS.some(({ key }) => row.values[key] != null)
const rowMetricHint = row => row.scope === 'entity' && ['company', 'customer'].includes(row.dimension) ? '同一区域' : '可填写多项'
const cellHint = row => rowReadonly(row) ? '当前入口仅可查看' : '本行已填写其他统计口径，请先点击“清空本行”'
function clearRow(row) {
  if (rowReadonly(row)) return
  WORD_COUNT_METRICS.forEach(({ key }) => { row.values[key] = null })
}
function changeTimeUnit(row,unit){const previous=timeMetric(row),value=row.values[previous];row.values[previous]=null;timeUnits.value[row.key]=unit;if(value!=null)row.values[unit]=Number((unit==='hours'?value/60:value*60).toFixed(4))}

const clone = (value) => JSON.parse(JSON.stringify(value))

function normalizeResponse(data = {}) {
  return {
    sourcePath: data.source_path ?? data.sourcePath,
    canSyncPath: data.can_sync_source_path ?? data.canSyncPath,
    sourceIsSummary: data.source_is_summary ?? data.sourceIsSummary,
    projectFileId: data.project_file_id ?? data.projectFileId,
    simpleRequirementWordCountMatrix:data.simple_requirement_word_count_matrix||data.simpleRequirementWordCountMatrix||{},
    entity_type: data.entity_type || props.entityType,
    entity_id: data.entity_id || props.entityId,
    pageFileName: data.page_file_name ?? data.pageFileName,
    pageOrderNo: data.page_order_no ?? data.pageOrderNo,
    pageSplit: data.page_split ?? data.pageSplit,
    source: data.source,
    wordCountParentOrderNo: data.word_count_parent_order_no ?? data.wordCountParentOrderNo,
    wordCountMatchesParent: data.word_count_matches_parent ?? data.wordCountMatchesParent,
    wordCountByDirection: (data.word_count_by_direction ?? data.wordCountByDirection ?? []).map(item => ({
      languagePair: item.language_pair ?? item.languagePair,
      wordCountMatrix: item.word_count_matrix ?? item.wordCountMatrix,
    })),
    company: normalizeWordCountValues(data.company),
    customer: normalizeWordCountValues(data.customer),
    preliminary: normalizeWordCountValues(data.preliminary),
    translator_estimate: normalizeWordCountValues(data.translator_estimate || data.translatorEstimate),
    translators: (data.translators || []).map((item) => ({
      ...item,
      planned: normalizeWordCountValues(item.planned),
      actual: normalizeWordCountValues(item.actual)
    }))
  }
}

function localArrangementId(item) {
  return item.arrangement_id || item.arrangementId || item.id || item.translator_id || item.translatorId
}

function normalizeLocalTranslators(items = []) {
  return items.map((item) => ({
    arrangement_id: localArrangementId(item),
    translator_id: item.translator_id || item.translatorId,
    translator_name: item.translator_name || item.translatorName || item.translator_name_snapshot,
    dispatch_order_no: item.dispatch_order_no || item.dispatchOrderNo,
    planned: normalizeWordCountValues(item.planned),
    actual: normalizeWordCountValues(item.actual)
  }))
}

const rows = computed(() => {
  if (!draft.value) return []
  const result = [
    { key: 'entity-company', scope: 'entity', dimension: 'company', label: '我司统计', values: draft.value.company },
    { key: 'entity-customer', scope: 'entity', dimension: 'customer', label: '客户统计', values: draft.value.customer },
    { key: 'entity-preliminary', scope: 'entity', dimension: 'preliminary', label: '预统计', hint: '不用以计算费用', values: draft.value.preliminary },
    { key: 'entity-estimate', scope: 'entity', dimension: 'translator_estimate', label: '译员预定（项目预估）', hint: '尚未分配具体译员时使用', values: draft.value.translator_estimate }
  ]
  draft.value.translators.forEach((translator) => {
    const name = translator.translator_name || '当前译员'
    const hint = translator.dispatch_order_no || translator.dispatchOrderNo
    result.push(
      { key: `${translator.arrangement_id}-planned`, scope: 'translator', arrangementId: translator.arrangement_id, dimension: 'planned', label: `${name} · 预定`, hint, values: translator.planned },
      { key: `${translator.arrangement_id}-actual`, scope: 'translator', arrangementId: translator.arrangement_id, dimension: 'actual', label: `${name} · 实际`, hint, values: translator.actual }
    )
  })
  return result
})
const hasEditableRows = computed(() => rows.value.some(row => !rowReadonly(row)))

async function summarySaved(){
  await loadMatrix()
  if(visible.value && draft.value)emit('saved',draft.value,{})
}
async function loadMatrix() {
  opened.value = true
  editing.value = false
  pauseDraft()
  matrixOwner = localStorage.getItem('user_id') || ''
  const sequence = ++loadSequence
  loading.value = true
  try {
    if (localMode.value) {
      const local = normalizeWordCountMatrix(props.modelValue)
      const source = hybridMode.value && !props.readOnly ? await getWordCountMatrix(props.entityType, props.entityId) : {}
      if (sequence !== loadSequence || !visible.value) return
      draft.value = normalizeResponse({
        ...local,
        source_path: source.source_path, can_sync_source_path: source.can_sync_source_path,
        source_is_summary: source.source_is_summary, page_split: source.page_split,
        translator_estimate: local.translatorEstimate,
        translators: normalizeLocalTranslators(props.translators)
      })
    } else {
      const params = props.dispatchId ? { dispatch_id: props.dispatchId } : {}
      const [response, order] = await Promise.all([getWordCountMatrix(props.entityType, props.entityId, params), loadSavedOrder()])
      if (sequence !== loadSequence || !visible.value || matrixOwner !== (localStorage.getItem('user_id') || '')) return
      savedOrder.value = order
      certificateDraft.value = certificateSelection(order?.certificate)
      draft.value = normalizeResponse(response)
      publishMatrix(draft.value)
    }
    original.value = clone(draft.value)
    draftState.baseline = clone(original.value)
    if (!props.readOnly && matrixOwner) {
      if (controlledDraft.value) {
        if (validPending(props.pendingDraft)) draft.value = rebaseDraft(props.pendingDraft.baseline, props.pendingDraft.matrix, original.value)
      } else await beginDraft(scopeKey())
    }
  } catch (error) {
    if (sequence !== loadSequence) return
    ElMessage.error(error.detail || '加载工作量统计失败')
    visible.value = false
  } finally {
    if (sequence === loadSequence) { loading.value = false; editing.value = !props.readOnly && visible.value }
  }
  if (sequence === loadSequence && visible.value) await focusInitialCell()
}

async function refreshPopperPosition() {
  await nextTick()
  await popoverRef.value?.popperRef?.popperInstanceRef?.update()
}

async function focusInitialCell() {
  await nextTick()
  // 异步加载后表格高度会变化，重新定位并把操作栏限制在视口内。
  await popoverRef.value?.popperRef?.popperInstanceRef?.update()
  const body = matrixBody.value
  const target = body?.querySelector('.is-word-count-target')
  if (!visible.value || !target) return
  const scrollContainer = body?.closest('.word-count-matrix__scroll') || body
  // 复用公共字段导航；横向定位只滚动统计表，不带动外层长表单。
  if (scrollContainer.scrollHeight > scrollContainer.clientHeight) scrollFormTarget(target, scrollContainer)
  if (body.scrollWidth > body.clientWidth) {
    const bodyRect = body.getBoundingClientRect()
    const targetRect = target.getBoundingClientRect()
    body.scrollTo({ left: Math.max(0, body.scrollLeft + targetRect.left - bodyRect.left - (body.clientWidth - targetRect.width) / 2) })
  }
  if (!props.readOnly) focusFormTarget(target)
}

function suspendDraft() {
  pauseDraft()
  editing.value = false
  timeUnits.value={}
  loadSequence += 1
  draft.value = null
  original.value = null
  certificateDraft.value = null
  savedOrder.value = null
  loading.value = false
}

function buildChanges(beforeMatrix = original.value, afterMatrix = draft.value) {
  if (!beforeMatrix || !afterMatrix) return []
  const beforeRows = new Map()
  const buildRows = (matrix) => {
    const result = [
      { key: 'entity-company', scope: 'entity', dimension: 'company', values: matrix.company },
      { key: 'entity-customer', scope: 'entity', dimension: 'customer', values: matrix.customer },
      { key: 'entity-preliminary', scope: 'entity', dimension: 'preliminary', values: matrix.preliminary },
      { key: 'entity-estimate', scope: 'entity', dimension: 'translator_estimate', values: matrix.translator_estimate }
    ]
    matrix.translators.forEach((item) => {
      result.push(
        { key: `${item.arrangement_id}-planned`, scope: 'translator', arrangementId: item.arrangement_id, dimension: 'planned', values: item.planned },
        { key: `${item.arrangement_id}-actual`, scope: 'translator', arrangementId: item.arrangement_id, dimension: 'actual', values: item.actual }
      )
    })
    return result
  }
  buildRows(beforeMatrix).forEach((row) => beforeRows.set(row.key, row))
  const changes = []
  buildRows(afterMatrix).forEach((row) => {
    const before = beforeRows.get(row.key)?.values || {}
    WORD_COUNT_METRICS.forEach(({ key }) => {
      const value = row.values[key] === '' || row.values[key] === undefined ? null : row.values[key]
      const previous = before[key] === '' || before[key] === undefined ? null : before[key]
      if (value !== previous) {
        changes.push({
          scope: row.scope,
          dimension: row.dimension,
          metric_type: key,
          value,
          arrangement_id: row.arrangementId || null
        })
      }
    })
  })
  return changes
}

function rebaseDraft(before, edited, current) {
  const result = clone(current)
  if (edited.fromFile || edited.nextSourcePath) {
    if (props.entityId && !sameWorkloadPath(before.sourcePath, current.sourcePath)) {
      ElMessage.warning('原文路径已更改，未恢复旧文件的统计草稿，请重新提取工作量。')
      return result
    }
    result.fromFile = edited.fromFile
    if (current.canSyncPath) result.nextSourcePath = edited.nextSourcePath
  }
  if (edited.pendingSplit) {
    if (!savedOrder.value || current.pageSplit || !sameCertificate(edited.pendingSplit.before, savedOrder.value.certificate)) {
      ElMessage.warning('订单分类或拆页状态已变化，未恢复旧统计草稿，请核对后重新提取。')
      return clone(current)
    }
    result.pendingSplit = edited.pendingSplit
    certificateDraft.value = certificateSelection(edited.pendingSplit.certificate)
  }
  for (const change of buildChanges(normalizeResponse(before), normalizeResponse(edited))) {
    if (change.scope === 'entity') {
      result[change.dimension][change.metric_type] = change.value
    } else {
      const translator = result.translators.find(item => item.arrangement_id === change.arrangement_id)
      if (translator) translator[change.dimension][change.metric_type] = change.value
    }
  }
  return result
}

function publishMatrix(matrix) {
  emit('update:modelValue', {
    company: clone(matrix.company), customer: clone(matrix.customer), preliminary: clone(matrix.preliminary),
    translatorEstimate: clone(matrix.translator_estimate)
  })
}
function clearPending() {
  editing.value = false
  clearDraft()
  if (controlledDraft.value) emit('update:pendingDraft', null)
}
// 外层保存新项目时，同步提交尚未点击统计弹窗“保存”的本账号输入。
function prepareSubmit() {
  if (!controlledDraft.value || !validPending(props.pendingDraft)) return true
  if (props.entityId && props.pendingDraft.matrix.pendingSplit) {
    ElMessage.warning('请先展开工作量统计并保存待拆分的证件，再保存项目。')
    return false
  }
  if (props.entityId && props.pendingDraft.matrix.nextSourcePath &&
      !sameWorkloadPath(props.pendingDraft.matrix.nextSourcePath, props.pendingDraft.baseline.sourcePath)) {
    ElMessage.warning('请先展开工作量统计并保存待同步的原文路径。')
    return false
  }
  const matrix = normalizeResponse(props.pendingDraft.matrix)
  publishMatrix(matrix)
  return true
}
watch([draftState, editing], () => {
  if (!controlledDraft.value || !editing.value || loading.value || !draft.value || !matrixOwner || matrixOwner !== localStorage.getItem('user_id')) return
  const pending = hasChanges.value ? { version:'word-count-matrix-v2', ownerId:matrixOwner, scope:scopeKey(), matrix:clone(draft.value), baseline:clone(original.value) } : null
  if (JSON.stringify(pending) !== JSON.stringify(props.pendingDraft)) emit('update:pendingDraft', pending)
}, {deep:true,flush:'sync'})
watch(()=>props.pendingDraft, pending=>{
  if(editing.value && !hasChanges.value && validPending(pending)) draft.value=rebaseDraft(pending.baseline,pending.matrix,original.value)
}, {deep:true})
watch(()=>[props.entityType,props.entityId,props.dispatchId],()=>{if(visible.value){suspendDraft();visible.value=false}})
const closeForAccountChange=()=>{suspendDraft();visible.value=false}
const accountStorageChanged=event=>{if(event.key==='user_id' && matrixOwner !== (localStorage.getItem('user_id')||''))closeForAccountChange()}
window.addEventListener('auth-session-clearing',closeForAccountChange)
window.addEventListener('storage',accountStorageChanged)
onBeforeUnmount(()=>{loadSequence++;pauseDraft();window.removeEventListener('auth-session-clearing',closeForAccountChange);window.removeEventListener('storage',accountStorageChanged)})
defineExpose({prepareSubmit})

function notifySavedCounts(changes) {
  if (changes.some(change => change.scope === 'entity')) {
    window.dispatchEvent(new CustomEvent('translation-word-count-saved', {
      detail: { entityType: props.entityType, entityId: props.entityId }
    }))
  }
}

async function saveMatrix() {
  if(matrixOwner !== (localStorage.getItem('user_id')||'')){visible.value=false;return}
  if (!draft.value) return
  if (localMode.value) {
    if (saving.value) return
    saving.value = true
    try {
      let saved = clone(draft.value)
      if (hybridMode.value) {
        const entityChanges = buildChanges().filter((change) => change.scope === 'entity')
        if (entityChanges.length || pathChange.value) {
          const response = await patchWordCountMatrix(props.entityType, props.entityId, { changes: entityChanges, ...sourcePatch() })
          publishSource(response)
          saved = normalizeResponse(response)
          notifySavedCounts(entityChanges)
          saved.translators = clone(draft.value.translators)
        }
      }
      emit('update:modelValue', {
        company: clone(saved.company),
        customer: clone(saved.customer),
        preliminary: clone(saved.preliminary),
        translatorEstimate: clone(saved.translator_estimate)
      })
      emit('update:translators', props.translators.map((item) => {
        const key = localArrangementId(item)
        const edited = draft.value.translators.find((row) => row.arrangement_id === key)
        return edited ? { ...item, planned: clone(edited.planned), actual: clone(edited.actual) } : item
      }))
      emit('saved', saved)
      clearPending()
      ElMessage.success(hybridMode.value ? '项目工作量已保存，译员工作量已带回稿件安排' : '工作量统计已保存到当前项目表单')
      visible.value = false
    } catch (error) {
      ElMessage.error(error.detail || '保存工作量统计失败')
    } finally {
      saving.value = false
    }
    return
  }
  const changes = buildChanges()
  const order = savedOrder.value
  const classification = classificationChange.value
  if (!changes.length && !classification && !pathChange.value) {
    clearPending()
    visible.value = false
    return
  }
  if (saving.value) return
  saving.value = true
  try {
    const params = props.dispatchId ? { dispatch_id: props.dispatchId } : {}
    const response = await patchWordCountMatrix(props.entityType, props.entityId, { changes, ...classification, ...sourcePatch() }, params)
    publishSource(response)
    const saved = normalizeResponse(response)
    if (classification) notifyOrderCertificateSaved({...order, certificate:classification.certificate,
      projectFileId:response.project_file_id || order.projectFileId})
    emit('update:modelValue', {
      company: saved.company,
      customer: saved.customer,
      preliminary: saved.preliminary,
      translatorEstimate: saved.translator_estimate
    })
    const splitApplied = !!classification?.certificate?.identity_split
    emit('saved', saved, { sourceChanged: response.source_path != null, pageSplitChanged: splitApplied })
    notifySavedCounts(splitApplied ? [{scope:'entity'}] : changes)
    clearPending()
    ElMessage.success(splitApplied ? '工作量已保存，已按证件类型生成下级子订单'
      : response.source_path != null ? '原文路径和工作量统计已同步保存' : '工作量统计已保存')
    visible.value = false
  } catch (error) {
    ElMessage.error(error.detail || '保存工作量统计失败')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.word-count-matrix {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: min(760px, calc(100vh - 96px));
}
.word-count-matrix__header {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 10px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
}
.word-count-matrix__header-main {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
}
.word-count-matrix__header strong { font-size: 13px; color: var(--el-text-color-primary); }
.word-count-matrix__tip {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  border-bottom: 1px dashed var(--el-border-color-dark);
  cursor: help;
}
.word-count-matrix__header .el-tag { flex-shrink: 0; }
.word-count-matrix__inline-note { font-size: 12px; color: var(--el-text-color-secondary); line-height: 1.5; }
.word-count-matrix__scroll {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-right: 2px;
}
.file-counter-collapse {
  flex: 0 0 auto;
  border: 1px solid var(--color-border, #e2e8f0);
  border-radius: 8px;
  overflow: hidden;
}
.file-counter-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: 0;
}
.file-counter-collapse :deep(.el-collapse-item__content) {
  padding: 8px 10px 10px;
}
.file-counter-collapse :deep(.el-collapse-item__header) {
  box-sizing: border-box;
  width: 100%;
  min-height: 36px;
  height: auto;
  padding: 6px 12px;
  border: 0;
  background: var(--color-surface-muted, #f1f5f9);
  color: var(--color-primary, #334155);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.4;
  cursor: pointer;
  transition: background-color .15s;
}
.file-counter-collapse :deep(.el-collapse-item__header:hover),
.file-counter-collapse :deep(.el-collapse-item__header.is-active) {
  background: var(--color-primary-soft, #e2e8f0);
}
.file-counter-collapse :deep(.el-collapse-item__header:focus-visible) {
  outline: 2px solid var(--color-primary, #334155);
  outline-offset: -3px;
}

.word-count-matrix__body {
  flex: 0 0 auto;
  overflow-x: auto;
  overflow-y: visible;
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
}
table { width: 100%; min-width: 820px; border-collapse: separate; border-spacing: 0; table-layout: fixed; }
th, td { padding: 6px 5px; border-right: 1px solid var(--el-border-color-lighter); border-bottom: 1px solid var(--el-border-color-lighter); background: var(--el-bg-color); vertical-align: middle; }
thead th { padding: 7px 5px; background: var(--el-fill-color-light); color: var(--el-text-color-primary); font-size: 12px; line-height: 1.4; overflow-wrap: anywhere; }
tr:last-child th, tr:last-child td { border-bottom: 0; }
th:last-child, td:last-child { border-right: 0; }
.word-count-matrix__row-title { width: 152px; padding: 6px 10px; text-align: left; background: var(--el-fill-color-lighter); line-height: 1.35; }
.word-count-matrix__row-head { display: flex; align-items: center; justify-content: space-between; gap: 4px; }
.word-count-matrix__row-head span { color: var(--el-text-color-primary); font-size: 12px; font-weight: 600; }
.word-count-matrix__row-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 6px; margin-top: 2px; }
.word-count-matrix__row-meta small { color: var(--el-text-color-secondary); font-size: 11px; font-weight: 400; overflow-wrap: anywhere; }
.word-count-time-col { width: 148px; }
.word-count-time-inline { display: flex; align-items: center; gap: 4px; }
.word-count-time-cell select { flex: 0 0 54px; height: 28px; padding: 0 2px; border: 1px solid var(--el-border-color); border-radius: 6px; background: #fff; color: var(--el-text-color-regular); font-size: 12px; }
.word-count-time-unit { flex: 0 0 auto; font-size: 11px; color: var(--el-text-color-secondary); white-space: nowrap; }
.word-count-pages-btn { display: block; margin-top: 2px; padding: 0; height: auto; font-size: 11px; }
td :deep(.el-input-number) { width: 100%; }
td :deep(.el-input__wrapper) { min-height: 28px; padding: 0 6px; border-radius: 6px; }
.is-word-count-target :deep(.el-input__wrapper) { box-shadow: inset 0 0 0 2px var(--el-color-primary); }
.word-count-matrix__empty { padding: 20px; text-align: center; color: var(--el-text-color-secondary); }
.word-count-matrix__footer { flex: 0 0 auto; display: flex; align-items: center; justify-content: space-between; gap: 10px; padding-top: 8px; border-top: 1px solid var(--el-border-color-lighter); }
.word-count-matrix__footer > span { color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.4; }
.word-count-matrix__footer > div { display: flex; gap: 6px; flex-shrink: 0; }
@media (max-width: 600px) {
  .word-count-matrix__header { flex-direction: column; align-items: flex-start; gap: 6px; padding: 6px 8px; }
}
</style>

<style>
.word-count-matrix-popper { max-width: calc(100vw - 32px) !important; }
.word-count-matrix-popper .app-window-popover__body { display: flex; overflow: hidden; padding: 10px 12px; }
.word-count-matrix-popper .word-count-matrix { flex: 1; min-width: 0; min-height: 0; max-height: min(760px, calc(100vh - 96px)) !important; }
.word-count-matrix-popper.app-window-popover--maximized .word-count-matrix { max-height: none !important; height: 100%; }
</style>
