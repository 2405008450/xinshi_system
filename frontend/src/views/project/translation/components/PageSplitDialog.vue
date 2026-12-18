<template>
  <DraggableFormDialog :model-value="modelValue" title="逐页字数" help-scope="local" append-to-body
    destroy-on-close class="page-split-dialog" :width="certificateClient ? 'min(1260px, calc(100vw - 32px))' : 'min(1060px, calc(100vw - 32px))'" top="5vh"
    :close-on-click-modal="false" :close-on-press-escape="!saving" :before-close="beforeClose"
    @update:model-value="updateVisible">
    <template #usage>
      <ol>
        <li>首次请选择与订单同名的 PDF、PPT、PPTX 或 DPS 原文件，也可直接读取订单的 UNC 共享路径。这里使用 A 模式，扫描件请核对识别结果。</li>
        <li>勾选一页或多页可合成一个子订单，也可将所有未拆页各生成一个子订单。空白页保留页码，字数为 0。已分配的页不能重复拆分。</li>
        <li v-if="certificateClient">凯琛留学教育会逐页识别文件类型二级，按拆出的每组及剩余页分别判断份数、匹配单价。同一张身份证的正反面请选中两页合为一单。确认拆分前可修改分类和份数，银行流水需手选版本。</li>
        <li>原单保留未拆页的工作量，全部拆完后原单名称去掉扩展名。拆页子单名称会标注页码，实际原文文件不变。</li>
        <li>我司字数按页实计。客户统计等已有数值按相应指标的占比分配，无对应字数时按页数分配，合计不变。</li>
        <li>原单与拆页子单分别计价。固定金额按本次拆分前的剩余页数分摊，保留到分。尾差留在原单，全部拆完时由最后一单补齐。请核对单价和费用。</li>
        <li>拆分后可直接查看逐页明细。需要调整时，请从原单逐批撤销，最近一批先撤销。拆页子单只能查看。</li>
      </ol>
    </template>
    <section class="page-split" data-auto-draft="off">
      <div class="file-heading">
        <strong>{{ sourceNumber }}</strong>
        <span>{{ fileName }}</span>
        <el-button v-if="!reviewOperation" link type="primary" :disabled="busy" @click="load">重新加载</el-button>
      </div>
      <p v-if="loading" role="status">正在加载逐页字数…</p>
      <el-alert v-if="failure" type="error" :title="failure" :closable="false" show-icon />
      <PageSplitCertificateReview v-if="reviewOperation" :endpoint="endpoint" :operation="reviewOperation.body"
        :pages="pages" :saving="saving" @ready="reviewCertificates = $event" />
      <template v-else-if="detail">
        <p v-if="isChild" class="read-only">正在查看原单全部页码。当前拆页子单 {{ currentNumber }} 只可查看。</p>
        <p v-else-if="detail.reason" class="read-only">{{ detail.reason }}</p>
        <p v-else-if="!editable" class="read-only">当前为只读查看，可核对逐页字数，不能生成或撤销子订单。</p>
        <p v-if="detail.certificate_note && detail.certificate_note !== detail.reason" class="read-only">{{ detail.certificate_note }}</p>
        <div v-if="canPreview" class="extraction">
          <input ref="chooser" hidden type="file" accept=".pdf,.ppt,.pptx,.dps" @change="chooseLocal" />
          <el-button v-if="uncPath" type="primary" :disabled="busy" :title="uncPath" @click="extract()">读取共享原文</el-button>
          <el-button :type="uncPath ? 'default' : 'primary'" :disabled="busy" @click="chooser?.click()">选择本地原文</el-button>
          <el-checkbox v-if="isPresentation" v-model="includeExtra" :disabled="busy" @change="clearPreview">
            计入备注、图表和 SmartArt
          </el-checkbox>
          <span v-if="extracting" role="status">正在提取逐页字数…</span>
          <el-button v-if="extracting" link type="danger" @click="cancelExtraction">取消提取</el-button>
          <span v-else-if="!pages.length">请选择与订单同名的原文件</span>
        </div>
        <p v-if="!canPreview && !pages.length && !detail.reason">此订单暂无逐页统计。</p>
        <template v-if="pages.length">
          <el-alert v-if="difference" :title="difference" type="warning" :closable="false" show-icon />
          <div v-if="needsReview" class="ocr-review">
            <details>
              <summary>查看 OCR 识别文本（第 {{ pageLabel(preview.ocr_pages) }} 页）</summary>
              <pre>{{ preview.ocr_text }}</pre>
            </details>
            <el-checkbox v-if="canSplit" v-model="ocrConfirmed" :disabled="busy">已核对 OCR 识别结果</el-checkbox>
          </div>
          <div class="metrics" aria-live="polite">
            <span>共 {{ pages.length }} 页 · {{ format(totalWords) }} 字</span>
            <span>已分配 {{ pages.length - available.length }} 页 · {{ format(totalWords - remainingWords) }} 字</span>
            <strong>原单剩余 {{ available.length }} 页 · {{ format(remainingWords) }} 字</strong>
            <strong v-if="canSplit">已选 {{ selected.length }} 页 · {{ format(sumWords(selected)) }} 字</strong>
          </div>
          <p v-if="certificateClient && canSplit && available.length" class="certificate-tip">
            <template v-if="preview?.certificate?.category === '身份证'">每处“公民身份号码”配上同页的“出生”或 18 位号码计 1 份，两项都有也只计 1 份。整组都没配上时暂计 1 份，需人工核实。正反面合计 1 份。</template>
            <template v-if="titleRule">按正文中“{{ titleRule.titles.join('”和“') }}”的出现次数合计份数，份数超过页数的两倍时需人工核实。</template>
            <template v-if="retainedCategory === '毕业证/学位证'">“毕业证书”“学位证书”每次各计一份。</template>
            拆分前可修改分类、份数并选择银行流水版本。
            <template v-if="identityGroups.length">点“按证件类型拆分”可保留{{ retainedCategory }}页，将其他页面按类型合为下级子订单。也可以手动选页。</template>
          </p>
          <div class="page-table" tabindex="0" role="region" aria-label="逐页统计">
            <table>
              <thead>
                <tr>
                  <th v-if="canSplit" class="pick">
                    <input type="checkbox" aria-label="全选未拆页" :checked="allSelected"
                      :indeterminate="!!selected.length && !allSelected" :disabled="busy || !available.length"
                      @change="selectAll($event.target.checked)" />
                  </th>
                  <th>页码</th>
                  <template v-if="certificateClient">
                    <th>文件类型二级（逐页识别）</th>
                    <th class="numeric">单页份数</th>
                  </template>
                  <th v-for="metric in metrics" :key="metric.key" class="numeric">{{ metric.label }}</th>
                  <th>分配情况</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in pages" :key="item.page" :class="{
                  assigned: item.child_no, selected: selectedPages.has(item.page) || (isChild && item.child_no === currentNumber),
                }">
                  <td v-if="canSplit" class="pick">
                    <input type="checkbox" :aria-label="'选择第 ' + item.page + ' 页'" :checked="selectedPages.has(item.page)"
                      :disabled="busy || !!item.child_no" @change="selectPage(item.page, $event.target.checked)" />
                  </td>
                  <td>{{ item.page }} <span v-if="item.words === 0" class="empty">空白页</span></td>
                  <template v-if="certificateClient">
                    <td class="page-certificate">
                      <template v-if="item.paired_identity_back">身份证背面（随正面计份）</template>
                      <template v-else>
                        {{ item.certificate?.category || '未识别' }}
                        <CertificateReviewNotice :certificate="item.certificate" />
                      </template>
                    </td>
                    <td class="numeric">{{ item.paired_identity_back ? '—' : format(item.certificate?.documents) }}</td>
                  </template>
                  <td v-for="metric in metrics" :key="metric.key" class="numeric">{{ format(item[metric.key]) }}</td>
                  <td>
                    <span v-if="item.child_no">{{ item.child_no }}</span><span v-else class="remaining">未拆</span>
                    <div v-if="item.order_certificate" class="order-certificate">
                      {{ item.child_no ? '子单' : '原单' }} · {{ item.order_certificate.category }}
                      {{ item.order_certificate.variant || '' }} · {{ item.order_certificate.documents }} 份
                      <CertificateReviewNotice :certificate="item.order_certificate" />
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="pricing">原单和拆页子单分别计价，请核对费用。<template v-if="certificateClient && persisted">逐页识别保留原始判断，订单分类和整单份数见分配情况。</template></p>
        </template>
      </template>
    </section>
    <template #footer>
      <div class="page-split-actions">
        <el-button v-if="canUndo && !reviewOperation" type="danger" plain :disabled="busy" @click="submit('undo')">撤销最近一批</el-button>
        <el-button :disabled="saving" @click="updateVisible(false)">关闭</el-button>
        <template v-if="reviewOperation">
          <el-button :disabled="saving" @click="backToPages">返回选页</el-button>
          <el-button type="primary" :disabled="!ready || !reviewCertificates" @click="submit(reviewOperation.action)">确认拆分</el-button>
        </template>
        <template v-else-if="canSplit && pages.length">
          <el-button v-if="identityGroups.length" type="primary" :disabled="!ready" @click="submit('identity')">按证件类型拆分（{{ identityGroups.length }} 单）</el-button>
          <el-button :disabled="!ready || !available.length" @click="submit('all')">剩余页一页一单（{{ available.length }}）</el-button>
          <el-button :type="identityGroups.length ? 'default' : 'primary'" :disabled="!ready || !selected.length" @click="submit('selected')">选中页合为一单（{{ selected.length }}）</el-button>
        </template>
      </div>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, h, ref, shallowRef, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '@/api'
import { inspectSingleSharedSource, uploadDocumentCount, waitForDocumentCount } from '@/api/documentWordCounts'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import CertificateReviewNotice from '@/components/common/CertificateReviewNotice.vue'
import PageSplitCertificateReview from './PageSplitCertificateReview.vue'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { pageLabel } from '@/utils/pageSplitCertificates'
import { certificateTitleRules } from '@/utils/translationCertificate'
import { documentCountOptions, folderExtractionMetrics } from '@/utils/folderExtraction'
import { normalizeFolderRootInput } from '@/utils/translationFolderPaths'

const props = defineProps({
  modelValue: Boolean,
  row: Object,
  entityType: { type: String, required: true },
  editable: Boolean,
})
const emit = defineEmits(['update:modelValue', 'saved'])
const endpoint = computed(() => '/sub-orders/page-split/' + props.entityType + '/' + props.row?.id)
const metrics = folderExtractionMetrics('full').filter(({ key }) => !['documents', 'pages'].includes(key))
const detail = shallowRef(null)
const certificateClient = computed(() => !!detail.value?.certificate_client)
const reviewOperation = shallowRef(null)
const reviewCertificates = shallowRef(null)
const preview = shallowRef(null)
const chooser = ref()
const includeExtra = ref(false)
const ocrConfirmed = ref(false)
const selectedPages = ref(new Set())
const loading = ref(false)
const extracting = ref(false)
const saving = ref(false)
const failure = ref('')
const busy = computed(() => loading.value || extracting.value || saving.value)
const currentNumber = computed(() => props.row?.subOrderNo || props.row?.orderNo)
const sourceNumber = computed(() => detail.value?.source_no || currentNumber.value)
const fileName = computed(() => detail.value?.file_name || props.row?.pageSplit?.fileName ||
  props.row?.subProjectName || props.row?.sourceFileName || props.row?.projectName || '')
const isPresentation = computed(() => /\.(pptx?|dps)$/i.test(fileName.value))
const uncPath = computed(() => {
  const path = normalizeFolderRootInput(detail.value?.source_path || props.row?.networkFilePath).replaceAll('/', '\\')
  return path.startsWith('\\\\') ? path : ''
})
const isChild = computed(() => detail.value?.role === 'child')
const canEdit = computed(() => props.editable && detail.value?.role === 'source')
const canSplit = computed(() => canEdit.value && detail.value.allow_split)
const latest = computed(() => detail.value?.history?.at(-1))
const canUndo = computed(() => canEdit.value && latest.value?.id && (detail.value.allow_undo ?? detail.value.allow_split))
const persisted = computed(() => !!detail.value?.pages?.length)
const canPreview = computed(() => !persisted.value && detail.value?.role === 'source' && /\.(pdf|pptx?|dps)$/i.test(fileName.value))
const pages = computed(() => persisted.value ? detail.value.pages : preview.value?.page_counts || [])
const identityGroups = computed(() => certificateClient.value && !persisted.value ? preview.value?.identity_groups || [] : [])
const retainedCategory = computed(() => preview.value?.certificate?.category || '原证件')
const titleRule = computed(() => certificateTitleRules[retainedCategory.value])
const available = computed(() => pages.value.filter(item => !item.child_no))
const selected = computed(() => available.value.filter(item => selectedPages.value.has(item.page)))
const allSelected = computed(() => !!available.value.length && available.value.length === selected.value.length)
const needsReview = computed(() => !!(preview.value?.ocr_used || preview.value?.review_required))
const ready = computed(() => canSplit.value && !busy.value && (!needsReview.value || ocrConfirmed.value))
const format = value => value == null ? '—' : Number(value).toLocaleString('zh-CN')
const sumWords = items => items.reduce((sum, item) => sum + item.words, 0)
const totalWords = computed(() => sumWords(pages.value))
const remainingWords = computed(() => sumWords(available.value))
const difference = computed(() => {
  if (!canSplit.value || !preview.value || persisted.value) return ''
  const { owner_words: words, owner_pages: count } = detail.value
  if ((words == null || words === totalWords.value) && (count == null || count === pages.value.length)) return ''
  return '我司原统计为 ' + format(count) + ' 页、' + format(words) + ' 字，逐页合计为 ' +
    pages.value.length + ' 页、' + format(totalWords.value) + ' 字。确认拆分后将使用逐页合计。'
})

function selectPage(page, checked) {
  if (checked) selectedPages.value.add(page)
  else selectedPages.value.delete(page)
}
function selectAll(checked) {
  selectedPages.value = new Set(checked ? available.value.map(item => item.page) : [])
}
function beforeClose(done) { if (!saving.value) done() }
function updateVisible(open) { if (!saving.value) emit('update:modelValue', open) }
function backToPages() {
  reviewOperation.value = null
  reviewCertificates.value = null
  failure.value = ''
}
function clearPreview() {
  backToPages()
  preview.value = null
  ocrConfirmed.value = false
  selectedPages.value.clear()
}

let request
function cancelExtraction() {
  request?.abort()
  extracting.value = false
}
async function load() {
  if (saving.value) return
  request?.abort()
  request = new AbortController()
  const { signal } = request
  detail.value = null
  clearPreview()
  loading.value = true
  try {
    const data = await api.get(endpoint.value, { signal })
    if (!signal.aborted) detail.value = data
  } catch (error) {
    if (!signal.aborted) failure.value = getLocalizedErrorMessage(error, '逐页字数加载失败')
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
watch([() => props.modelValue, endpoint], ([open], _, onCleanup) => {
  if (!open || !props.row?.id) return
  includeExtra.value = false
  load()
  onCleanup(() => {
    request?.abort()
    loading.value = extracting.value = saving.value = false
    detail.value = null
    clearPreview()
  })
}, { immediate: true })

function chooseLocal(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (file) extract(file)
}
function sameName(name) {
  return name?.trim().toLowerCase() === fileName.value.trim().toLowerCase()
}
async function extract(file) {
  if (!canPreview.value || busy.value) return
  clearPreview()
  if (file && !sameName(file.name)) {
    failure.value = '文件名与订单不符，请选择“' + fileName.value + '”。'
    return
  }
  if (file?.size > 50 * 1024 ** 2) {
    failure.value = '单文件不能超过 50 MB。'
    return
  }
  request = new AbortController()
  const { signal } = request
  extracting.value = true
  try {
    const options = documentCountOptions('full', { includeExtra: includeExtra.value }, certificateClient.value)
    const task = file
      ? await uploadDocumentCount([file], signal, options)
      : await inspectSingleSharedSource(uncPath.value, signal, options)
    if (!task.job_id) throw new Error(task.message || '无法提取原文件，请核对路径或改用本地文件。')
    const [result] = await waitForDocumentCount(task.job_id, signal)
    if (signal.aborted) return
    if (result?.status !== 'counted') throw new Error(result?.message || '未取得有效统计，请重新提取。')
    if (!sameName(result.name)) throw new Error('提取的文件名与订单不符，请核对原文。')
    if (!result.page_counts?.length || result.page_counts.length !== result.pages) {
      throw new Error('未取得完整的逐页字数，请检查文件格式并重新提取。')
    }
    preview.value = { ...result, job_id: task.job_id }
  } catch (error) {
    if (!signal.aborted) failure.value = getLocalizedErrorMessage(error, '提取失败，请检查原文或改用本地文件。')
  } finally {
    if (!signal.aborted) extracting.value = false
  }
}

async function submit(action) {
  const undo = action === 'undo'
  if (busy.value || (undo ? !canUndo.value : !ready.value)) return
  const others = new Set(action === 'identity' ? identityGroups.value.flat() : [])
  const chosen = action === 'identity' ? available.value.filter(item => others.has(item.page))
    : action === 'all' ? available.value : selected.value
  if (!undo && !chosen.length) return
  const numbers = chosen.map(item => item.page)
  const groups = action === 'identity' ? identityGroups.value : action === 'all' ? numbers.map(n => [n]) : [numbers]
  const body = { revision: detail.value.revision }
  if (undo) body.undo_id = latest.value.id
  else Object.assign(body, {
    groups, job_id: preview.value?.job_id, ocr_confirmed: ocrConfirmed.value,
    accept_recount: !!difference.value,
  })
  if (!undo && certificateClient.value) {
    if (!reviewOperation.value) {
      failure.value = ''
      reviewOperation.value = { action, body }
      return
    }
    if (!reviewCertificates.value) return
    body.certificates = reviewCertificates.value
  }
  const lines = undo ? [
    '将撤销最近一批拆分，删除子订单 ' + latest.value.order_nos.join('、') + '，第 ' +
      pageLabel(latest.value.pages) + ' 页的工作量退回原单。',
    '请核对已安排的任务及费用。',
  ] : [
    '将原单 ' + sourceNumber.value + ' 的第 ' + pageLabel(numbers) + ' 页（共 ' + format(sumWords(chosen)) +
      ' 字）' + (action === 'identity' ? '按证件类型生成 ' + groups.length + ' 个下级子订单，' + retainedCategory.value + '页留在原单。'
        : action === 'all' ? '按一页一单生成 ' + groups.length + ' 个子订单。' : '合为一个子订单。'),
    difference.value,
    body.certificates?.some(item => item.category === '银行流水' && !item.variant)
      ? '存在未选择银行流水版本的订单，暂不匹配流水单价。' : '',
    body.certificates?.some(item => item.review) ? '仍有待核实的证件，拆分后请继续核实。' : '',
    chosen.length === available.value.length ? '本次将拆完所有剩余页，原单名称将去掉扩展名，原文件不变。' : '',
    '客户统计等已有数值按比例分配，固定金额按页数分摊，尾差留给原单或全拆时的最后一单。请核对各单费用。',
  ]
  const message = h('div', { style: { maxHeight: '55vh', overflowY: 'auto', overflowWrap: 'anywhere' } },
    lines.filter(Boolean).map(line => h('p', { style: { margin: '6px 0' } }, line)))
  const { signal } = request
  saving.value = true
  try {
    await ElMessageBox.confirm(message, undo ? '撤销最近一批拆分' : '确认按页拆分', {
      type: 'warning', confirmButtonText: undo ? '确认撤销' : '确认拆分', cancelButtonText: '取消',
      closeOnClickModal: false,
    })
    if (signal.aborted || !props.editable) return
    failure.value = ''
    const data = await api.post(endpoint.value, body, { timeout: 120000 })
    if (signal.aborted) return
    detail.value = data
    clearPreview()
    ElMessage.success(undo ? '已撤销最近一批拆分' : '已生成 ' + groups.length + ' 个拆页子单')
    emit('saved')
  } catch (error) {
    if (!signal.aborted && error !== 'cancel' && error !== 'close') {
      failure.value = getLocalizedErrorMessage(error, '请重新加载并核对拆分结果。')
    }
  } finally {
    if (!signal.aborted) saving.value = false
  }
}
</script>

<style scoped>
:global(.el-dialog.draggable-form-dialog.page-split-dialog:not(.is-maximized)) { max-width: calc(100vw - 32px); max-height: 90vh; }
.page-split { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
.page-split p { margin: 0; }
.file-heading, .extraction, .metrics, .page-split-actions { display: flex; align-items: center; gap: 8px 16px; flex-wrap: wrap; }
.file-heading { font-size: 15px; color: var(--el-text-color-primary); overflow-wrap: anywhere; }
.file-heading span { flex: 1; }
.extraction, .metrics { background: var(--el-fill-color-light); padding: 10px 12px; border-radius: 6px; }
.read-only, .pricing, .empty, .extraction span { font-size: 13px; color: var(--el-text-color-secondary); }
.empty { margin-left: 5px; }
.remaining, .metrics strong { color: var(--el-color-primary); }
.certificate-tip { font-size:13px; line-height:1.65; color:var(--el-text-color-regular) }
.page-certificate, .order-certificate { min-width:180px; max-width:270px; white-space:normal; overflow-wrap:anywhere }
.order-certificate { margin-top:4px; font-size:13px }
.ocr-review summary { cursor: pointer; color: var(--el-color-primary); }
.ocr-review pre { max-height: 20vh; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; }
.page-table { overflow: auto; max-height: 43vh; border: 1px solid var(--el-border-color); border-radius: 6px; }
table { width: 100%; border-spacing: 0; text-align: left; font-variant-numeric: tabular-nums; white-space: nowrap; }
th, td { padding: 9px 12px; border-bottom: 1px solid var(--el-border-color-lighter); }
tr:last-child td { border-bottom: 0; }
th { position: sticky; top: 0; background: var(--el-fill-color-light); color: var(--el-text-color-regular); }
.pick { width: 24px; text-align: center; }
.pick input { width: 16px; height: 16px; margin: 0; vertical-align: middle; accent-color: var(--el-color-primary); }
.pick input:enabled { cursor: pointer; }
.numeric { text-align: right; }
.assigned { color: var(--el-text-color-secondary); }
tr.selected { color: var(--el-text-color-primary); background: var(--el-color-primary-light-9); }
.page-split-actions { justify-content: flex-end; gap: 8px; }
.page-split-actions .el-button, .extraction .el-button { margin: 0; }
.page-split-actions .el-button--danger { margin-right: auto; }
</style>
