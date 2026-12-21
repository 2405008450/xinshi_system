<template>
<div v-if="column.key === 'orderNo'" class="order-no-actions">
            <BusinessDetailPopover
              :row="detailRow"
              title="项目详情"
              :items="context.getTranslationClientDetailItems(detailItems, detailRow)"
              :loading="detailLoading"
              :disabled="detailLoading || detailFailed"
              @show="loadDetails"
              @hide="cancelDetailLoad"
              :status-label="context.getStatusLabel"
              :status-type="context.getStatusType"
              :editable="context.canWriteProjects && !context.deleteMode"
              :save-field="saveDetailField"
              @conflict="context.fetchData"
            >
              <template #reference>
                <el-button type="primary" link class="order-no-link business-clickable-cell" :title="`${row.orderNo}（点击查看详情）`" @click.stop>
                  {{ row.orderNo }}
                </el-button>
              </template>
            </BusinessDetailPopover>
            <PathActionButtons v-if="context.canReadProjectFiles" @open="context.openOriginalPath(row)" @copy="context.copyOriginalPath(row)" />
          </div>
          <template v-else-if="column.key === 'aiSync'">
            <el-button v-if="row.aiSync?.synced || row.ai_sync?.synced" type="primary" link @click.stop="context.openAiSync(row)"><el-tag size="small" type="success">已同步</el-tag></el-button><span v-else>-</span>
          </template>
          <TranslationClientManagerCell v-else-if="column.key === 'clientManager'" :row="row" :editable="context.canWriteProjects && !context.deleteMode" @saved="updated => { Object.assign(row, updated); context.fetchData() }" />
          <span v-else-if="column.key === 'sourceFileName'" class="project-name-ellipsis" :title="row.sourceFileName || '-'">{{ row.sourceFileName || '-' }}</span>
          <el-button v-else-if="column.key === 'projectStatus'" type="primary" link :disabled="context.deleteMode" @click="context.openProjectProgress(row)" @contextmenu="context.openArrangementFromStatus($event,row)"><el-tag :type="context.getStatusType(row.projectStatus)">{{ context.getStatusLabel(row.projectStatus) }}</el-tag></el-button>
          <DeadlineHintCell
            v-else-if="column.key === 'customerDeadlineTime'"
            :deadline="row.customerDeadlineTime"
            :status="row.projectStatus"
          />
          <TranslatorCompletionPopover
            v-else-if="column.key === 'translatorReturnTime'"
            :translators="row.assignedTranslators"
            :load="row.listProjection ? loadTranslatorDetails : null"
            :status="row.projectStatus"
            :editable="context.canWriteProjects && !context.deleteMode"
            :save="(completions) => context.saveProjectTranslatorCompletions(row, completions)"
          />
          <LanguagePairText v-else-if="column.key === 'languagePair'" :value="certificateDirection(row.languagePair,isCertificateClient(row))"
            :full-primary="isCertificateClient(row) && isChineseEnglish(row.languagePair?.split(/[；;,，、\n]/)[0])" />
          <div
            v-else-if="column.key === 'assignedTranslators'"
            class="compact-cell-value"
            :title="context.formatAssignedTranslators(row.assignedTranslators, row.translatorName)"
          >
            <span class="compact-cell-value__primary">{{ translatorSummary.primary }}</span>
            <span v-if="translatorSummary.extraCount" class="compact-cell-value__count">
              +{{ translatorSummary.extraCount }}
            </span>
          </div>
          <div v-else-if="column.key === 'wordCountMatrix'" class="word-count-list-cell">
            <WordCountMatrixPopover
              v-model="row.wordCountMatrix"
              :bank-order="context.canRecount && !context.deleteMode && isCertificateClient(row) && !isFolderSummaryOrder(row) ? row : null"
              entity-type="project"
              :entity-id="row.id"
              title="项目工作量统计"
              @saved="context.fetchData"
            >
              <template #reference>
                <el-button type="primary" link class="word-count-compact-link business-clickable-cell" :title="wordCountSummary.title">
                  <span class="compact-cell-value">
                    <span class="compact-cell-value__primary">{{ wordCountSummary.primary }}</span>
                    <span v-if="wordCountSummary.extraCount" class="compact-cell-value__count">
                      +{{ wordCountSummary.extraCount }}
                    </span>
                  </span>
                </el-button>
              </template>
            </WordCountMatrixPopover>
            <el-button v-if="context.canRecount && !context.deleteMode && !row.pageSplit"
              link type="primary" @click.stop="context.recount(row)">重新提取工作量</el-button>
            <small v-if="row.pageSplit" class="word-count-list-source" :title="row.pageSplit.label">
              {{ row.pageSplit.role === 'source' ? '已拆页 · 剩余 ' + row.pageSplit.remainingPages + ' 页' : '含拆页 · 分别计价' }}
            </small>
            <small v-else-if="wordCountSummary.sourceLabel" class="word-count-list-source">子订单汇总</small>
          </div>
          <span v-else>{{ context.formatTableColumnValue(row, column) }}</span>
</template>
<script setup>
import { computed, ref, onBeforeUnmount } from 'vue'
import { getProject } from '@/api/projects'
import { ElMessage } from 'element-plus'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import BusinessDetailPopover from '@/components/common/BusinessDetailPopover.vue'
import { certificateDirection, isCertificateClient, isChineseEnglish } from '@/utils/translationCertificate'
import { isFolderSummaryOrder } from '@/utils/translationFileCounts'
import LanguagePairText from '@/components/common/LanguagePairText.vue'
import TranslationClientManagerCell from '@/components/common/ProjectClientManagerCell.vue'
import {CaretBottom,Check} from '@element-plus/icons-vue'
import PathActionButtons from '@/components/common/PathActionButtons.vue'
import DeadlineHintCell from '@/components/common/DeadlineHintCell.vue'
import WordCountMatrixPopover from '@/components/common/WordCountMatrixPopover.vue'
import TranslatorCompletionPopover from './TranslatorCompletionPopover.vue'
const props = defineProps({row:{type:Object,required:true},column:{type:Object,required:true},context:{type:Object,required:true}})
const translatorSummary = computed(() => props.context.getAssignedTranslatorSummary(props.row))
const detailRow = ref({}), detailLoading = ref(false), detailFailed = ref(false)
const detailItems = computed(() => isFolderSummaryOrder(detailRow.value.id ? detailRow.value : props.row)
  ? props.context.projectDetailItems.filter(item => item.key !== 'projectFileTypeLevel2')
  : props.context.projectDetailItems)
let detailSequence = 0
function cancelDetailLoad() { detailSequence++; detailLoading.value = false }
onBeforeUnmount(cancelDetailLoad)
async function loadDetails() {
  const sequence = ++detailSequence, id = props.row.id
  detailRow.value = {}; detailLoading.value = true; detailFailed.value = false
  try {
    const detail = await getProject(id)
    if (sequence === detailSequence && id === props.row.id) detailRow.value = detail
  } catch (error) {
    if (sequence === detailSequence) { detailFailed.value = true; ElMessage.error(getLocalizedErrorMessage(error, '加载项目详情失败')) }
  } finally { if (sequence === detailSequence) detailLoading.value = false }
}
async function saveDetailField(field, value) {
  const updated = await props.context.saveProjectTextField(detailRow.value, field, value)
  Object.assign(detailRow.value, updated)
  Object.assign(props.row, updated)
  return updated
}
async function loadTranslatorDetails() { return (await getProject(props.row.id)).assignedTranslators || [] }
const wordCountSummary = computed(() => props.context.getWordCountListSummary(props.row))
</script>
<style scoped>
.order-no-actions { display: flex; align-items: center; gap: 6px; }
.order-no-actions :deep(.el-popover__reference-wrapper) { flex: 1; min-width: 0; }
.order-no-link,
.sub-order-no-link { display: block; width: 100%; height: auto; min-width: 0; padding: 0; overflow: hidden; text-align: left; text-overflow: ellipsis; white-space: nowrap; }
.status-switch-tag.el-tag { display: inline-flex; align-items: center; gap: 4px; flex-wrap: nowrap; max-width: 100%; cursor: pointer; user-select: none; vertical-align: middle; transition: opacity 0.15s ease; }
.status-switch-tag :deep(.el-tag__content) { display: inline-flex; align-items: center; gap: 4px; flex-wrap: nowrap; white-space: nowrap; line-height: 1; }
.status-switch-text { line-height: 1; }
.status-switch-caret { width: 10px; height: 10px; flex-shrink: 0; margin: 0; font-size: 10px; }
.status-switch-tag:hover { opacity: 0.85; }
.status-switch-tag.is-updating { pointer-events: none; opacity: 0.55; }
.status-option-row { display: inline-flex; align-items: center; gap: 8px; width: 100%; }
.status-current-icon { color: var(--el-color-primary); }
.compact-cell-value { display: flex; align-items: center; min-width: 0; gap: 5px; white-space: nowrap; }
.compact-cell-value__primary { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.compact-cell-value__count { flex-shrink: 0; padding: 0 5px; border-radius: 8px; background: var(--el-color-primary-light-9); color: var(--el-color-primary); font-size: 12px; line-height: 18px; }

.word-count-list-cell { display: flex; flex-direction: column; align-items: flex-start; min-width: 0; }
.word-count-list-source { color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.4; }
.word-count-compact-link { max-width: 100%; height: auto; padding: 0; }
.word-count-compact-link :deep(.compact-cell-value) { max-width: 100%; }
.word-count-compact-link :deep(.compact-cell-value__primary) { color: inherit; }

.project-name-ellipsis{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

</style>
