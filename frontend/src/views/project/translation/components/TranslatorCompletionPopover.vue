<template>
  <div class="translator-return-cell" :class="{ 'translator-return-cell--paired': paired }">
    <el-popover title="译员回稿及结算信息"
      v-model:visible="visible"
      trigger="click"
      :placement="placement"
      :width="680"
      popper-class="translator-completion-popover"
      :disabled="!normalizedTranslators.length"
      @show="loadDraft"
      @hide="closeDraft"
    >
      <template #reference>
        <button
          type="button"
          class="translator-return-trigger business-clickable-cell"
          :class="{ 'is-disabled': !normalizedTranslators.length }"
          :title="normalizedTranslators.length ? '点击编辑译员回稿时间、任务完成情况及价格' : '暂无已指派译员'"
          @click.stop
        >
          <div
            v-if="deadlineItems.length"
            class="translator-return-deadlines"
            :class="{ 'is-expanded': deadlinesExpanded }"
          >
            <div v-for="item in visibleDeadlineItems" :key="item.arrangementId" class="translator-return-deadline">
              <span v-if="showNames" class="translator-return-deadline__name">{{ item.translatorName }}</span>
              <DeadlineHintCell v-if="item.returnTime" :deadline="item.returnTime" :status="status" mode="translator" />
              <span v-else>-</span>
            </div>
          </div>
          <span v-else>-</span>
        </button>
      </template>

      <AppForm ref="completionFormRef" :model="{ draft }" :disabled="saving || detailLoading || detailFailed" v-loading="detailLoading" class="translator-completion-panel">
        <div class="translator-completion-panel__header">

          <span>修改会同步回写当前项目对应的稿件安排，并影响回稿提醒和紧急度排序</span>
        </div>

        <div class="translator-completion-panel__body">
          <div v-for="item in draft" :key="item.arrangementId" class="translator-completion-row">
            <div class="translator-completion-row__meta">
              <strong>{{ item.translatorName }}</strong>
              <span v-if="item.dispatchOrderNo">派稿单号 {{ item.dispatchOrderNo }}</span>
              <span>当前回稿时间：{{ formatDateTime(item.returnTime) }}</span>
            </div>
            <div class="translator-completion-row__fields">
              <label class="translator-completion-field">
                <span>译员回稿时间</span>
                <el-date-picker
                  v-if="editable"
                  v-model="item.returnTime"
                  type="datetime"
                  value-format="YYYY-MM-DD HH:mm:ss"
                  format="YYYY-MM-DD HH:mm"
                  time-format="HH:mm"
                  :clearable="false"
                  :show-now="true"
                  :show-confirm="true"
                  :show-footer="true"
                  style="width: 100%"
                />
                <div v-else class="translator-completion-row__readonly">
                  {{ formatDateTime(item.returnTime) }}
                </div>
              </label>
              <div class="translator-completion-row__prices">
                <label class="translator-completion-field">
                  <span>译员单价</span>
                  <el-input-number
                    v-if="editable"
                    v-model="item.translatorUnitPrice"
                    :min="0"
                    :precision="4"
                    :controls="false"
                    placeholder="请输入单价"
                  />
                  <div v-else class="translator-completion-row__readonly">
                    {{ formatTranslatorPrice(item.translatorUnitPrice, 4) }}
                  </div>
                </label>
                <label class="translator-completion-field">
                  <span>译员总价</span>
                  <el-input-number
                    v-if="editable"
                    v-model="item.translatorTotalPrice"
                    :min="0"
                    :precision="2"
                    :controls="false"
                    placeholder="请输入总价"
                  />
                  <div v-else class="translator-completion-row__readonly">
                    {{ formatTranslatorPrice(item.translatorTotalPrice, 2) }}
                  </div>
                </label>
              </div>
              <label class="translator-completion-field">
                <span>任务完成情况</span>
                <el-input
                  v-if="editable"
                  v-model="item.completionRemarks"
                  :disabled="saving"
                  type="textarea"
                  :autosize="{ minRows: 2, maxRows: 4 }"
                  maxlength="255"
                  show-word-limit
                  clearable
                  placeholder="请输入该译员的任务完成情况"
                />
                <div v-else class="translator-completion-row__readonly">
                  <ScreenshotText :text="item.completionRemarks || '-'" />
                </div>
              </label>
            </div>
          </div>
        </div>

        <div class="translator-completion-panel__footer">
          <el-button :disabled="saving" @click="visible = false">{{ editable ? '取消' : '关闭' }}</el-button>
          <el-button v-if="editable" type="primary" :loading="saving" :disabled="detailLoading || detailFailed" @click="handleSave">保存</el-button>
        </div>
      </AppForm>
    </el-popover>
    <button
      v-if="deadlineItems.length > TRANSLATOR_PREVIEW_COUNT"
      type="button"
      class="translator-return-toggle"
      :aria-expanded="deadlinesExpanded"
      @click.stop="deadlinesExpanded = !deadlinesExpanded"
    >
      {{ deadlinesExpanded ? `收起（共 ${deadlineItems.length} 笔）` : `展开其余 ${deadlineItems.length - TRANSLATOR_PREVIEW_COUNT} 笔` }}
      <el-icon><ArrowUp v-if="deadlinesExpanded" /><ArrowDown v-else /></el-icon>
    </button>
  </div>
</template>

<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { ArrowDown, ArrowUp } from '@element-plus/icons-vue'
import DeadlineHintCell from '@/components/common/DeadlineHintCell.vue'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
const completionFormRef=ref()
import { formatBusinessDateTime } from '@/utils/deadlineDisplay'
import {
  buildTranslatorAssignmentDetailUpdates,
  formatTranslatorPrice,
  normalizeTranslatorAssignmentDetails,
  TRANSLATOR_PREVIEW_COUNT,
} from '@/utils/translatorAssignmentDetails'

const props = defineProps({
  translators: { type: Array, default: () => [] },
  showNames: Boolean,
  paired: Boolean,
  status: { type: String, default: '' },
  editable: { type: Boolean, default: false },
  save: { type: Function, default: null },
  load: { type: Function, default: null },
  placement: { type: String, default: 'left' },
})

const emit = defineEmits(['saved'])
const visible = ref(false)
const saving = ref(false)
const draft = ref([])
const loadedTranslators = ref(null), detailLoading = ref(false), detailFailed = ref(false)
let loadSequence = 0
const deadlinesExpanded = defineModel('expanded', { type: Boolean, default: false })

const normalizedTranslators = computed(() => normalizeTranslatorAssignmentDetails(loadedTranslators.value || props.translators))

// 与姓名列逐行对应，尚未登记时间的派稿也占一行。
const deadlineItems = computed(() => props.paired
  ? normalizedTranslators.value
  : normalizedTranslators.value.filter((item) => item.returnTime))
const visibleDeadlineItems = computed(() => (
  deadlinesExpanded.value ? deadlineItems.value : deadlineItems.value.slice(0, TRANSLATOR_PREVIEW_COUNT)
))
// 切换项目数据后恢复收起状态，避免分页时沿用上一条记录的展开状态。
watch(
  () => normalizedTranslators.value.map((item) => item.arrangementId).join('|'),
  () => { deadlinesExpanded.value = false },
)
const formatDateTime = (value) => value ? formatBusinessDateTime(value) : '-'

const resetDraft = () => {
  draft.value = normalizedTranslators.value.map((item) => ({ ...item }))
}
function closeDraft() { loadSequence++; loadedTranslators.value = null; detailLoading.value = false; resetDraft() }
onBeforeUnmount(closeDraft)
async function loadDraft() {
  const sequence = ++loadSequence
  detailFailed.value = false
  if (!props.load) { resetDraft(); return }
  detailLoading.value = true; draft.value = []
  try {
    const details = await props.load()
    if (sequence !== loadSequence || !visible.value) return
    loadedTranslators.value = details; resetDraft()
  } catch (error) {
    if (sequence === loadSequence) { detailFailed.value = true; ElMessage.error(getLocalizedErrorMessage(error, '加载译员详情失败')) }
  } finally { if (sequence === loadSequence) detailLoading.value = false }
}

const handleSave = async () => {
  if (!props.save || saving.value || detailLoading.value || detailFailed.value) return
  const originalById = new Map(
    normalizedTranslators.value.map((item) => [String(item.arrangementId), item.returnTime || '']),
  )
  const returnTimeChanged = draft.value.some((item) => (
    (item.returnTime || '') !== originalById.get(String(item.arrangementId))
  ))
  if (returnTimeChanged) {
    try {
      await ElMessageBox.confirm(
        '修改后会更新系统内的回稿提醒和紧急度排序，但不会自动重发派稿邮件或通知译员。确认保存吗？',
        '确认修改译员回稿时间',
        { type: 'warning', confirmButtonText: '确认保存', cancelButtonText: '取消' },
      )
    } catch {
      return
    }
  }
  if (saving.value) return
  saving.value = true
  try {
    if(!await completionFormRef.value?.validate().catch(()=>false))return
    if(!visible.value)return
    const details = buildTranslatorAssignmentDetailUpdates(draft.value)
    const updated = await props.save(details)
    emit('saved', updated)
    ElMessage.success('译员回稿及结算信息已保存')
    visible.value = false
  } catch (error) {
    ElMessage.error(error?.detail || '译员回稿及结算信息保存失败')
  } finally {
    saving.value = false
  }
}
</script>

<style>
.translator-completion-popover { max-width: calc(100vw - 32px) !important; }
.translator-return-cell { display: flex; min-width: 0; flex-direction: column; gap: 4px; }
.translator-return-trigger { width: 100%; padding: 0; border: 0; background: transparent; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.translator-return-trigger:hover { color: var(--el-color-primary); }
.translator-return-trigger.is-disabled { cursor: default; }
.translator-return-trigger.is-disabled:hover { color: inherit; }
.translator-return-deadlines { display: flex; min-width: 0; flex-direction: column; gap: 4px; }
.translator-return-deadlines.is-expanded { max-height: 240px; overflow-y: auto; overscroll-behavior: contain; }
.translator-return-toggle { display: inline-flex; align-items: center; align-self: flex-start; gap: 4px; padding: 2px 0; border: 0; background: transparent; color: var(--el-color-primary); font: inherit; font-size: 12px; line-height: 20px; cursor: pointer; }
.translator-return-toggle:hover { text-decoration: underline; }
.translator-return-toggle:focus-visible { outline: 2px solid var(--el-color-primary); outline-offset: 2px; border-radius: 2px; }
.translator-return-deadline { display: flex; align-items: start; gap: 5px; }
.translator-return-cell--paired .translator-return-deadlines.is-expanded { max-height: none; }
.translator-return-cell--paired .translator-return-deadline { height: 22px; align-items: center; }
.translator-return-cell--paired .deadline-cell { flex-direction: row; align-items: center; padding: 0; }
.translator-return-deadline__name { max-width: 72px; overflow: hidden; padding-top: 2px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 18px; text-overflow: ellipsis; white-space: nowrap; }
.translator-completion-panel__header { display: flex; flex-direction: column; gap: 4px; padding-bottom: 12px; border-bottom: 1px solid var(--el-border-color-lighter); }
.translator-completion-panel__header span { color: var(--el-text-color-secondary); font-size: 12px; }
.translator-completion-panel__body { display: flex; max-height: min(460px, calc(100vh - 210px)); flex-direction: column; gap: 14px; padding: 14px 2px; overflow-y: auto; }
.translator-completion-row { display: grid; grid-template-columns: minmax(140px, 190px) minmax(0, 1fr); align-items: start; gap: 12px; }
.translator-completion-row__meta { display: flex; min-width: 0; flex-direction: column; gap: 4px; }
.translator-completion-row__meta strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.translator-completion-row__meta span { color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.5; overflow-wrap: anywhere; }
.translator-completion-row__fields { display: flex; min-width: 0; flex-direction: column; gap: 10px; }
.translator-completion-row__prices { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.translator-completion-field { display: flex; min-width: 0; flex-direction: column; gap: 5px; }
.translator-completion-field > span { color: var(--el-text-color-regular); font-size: 12px; line-height: 18px; }
.translator-completion-field .el-input-number { width: 100%; }
.translator-completion-row__readonly { min-height: 32px; padding: 6px 10px; border-radius: 4px; background: var(--el-fill-color-light); line-height: 20px; white-space: pre-wrap; word-break: break-word; }
.translator-completion-panel__footer { display: flex; justify-content: flex-end; gap: 8px; padding-top: 12px; border-top: 1px solid var(--el-border-color-lighter); }
@media (max-width: 640px) {
  .translator-completion-row { grid-template-columns: 1fr; gap: 6px; }
  .translator-completion-row__prices { grid-template-columns: 1fr; }
}
</style>
