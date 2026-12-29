<template>
  <DraggableFormDialog
    :model-value="modelValue"
    class="suborder-batch-create-dialog project-suborder-dialog"
    :title="dialogTitle"
    width="min(960px, calc(100vw - 32px))"
    top="5vh"
    append-to-body
    @update:model-value="emit('update:modelValue', $event)"
    @closed="reset"
  >
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="dialogTitle" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
    <template v-if="workflow==='paths'" #usage>
      <p v-if="mode==='directory'">仅读取当前文件夹第一层。每个所选文件创建一条子订单，并保存完整网络路径。</p>
      <p v-if="mode==='localfiles'">选择文件夹时，系统窗口只显示文件夹。选定后，下方会显示目录和文件预览。</p>
      <p v-if="countFolderFiles">{{ selectedExtractionMode === 'pages_only'
        ? '根文件夹作为母订单，按层级提取文件夹名、文件名、份数和页数。跳过字数统计和 OCR。'
        : '根文件夹作为母订单，按层级提取文件夹名、文件名、份数、页数和字数，应用后带入对应子订单的我司统计。' }}</p>
      <p v-else>当前按文件名新增。需要自动统计份数、页数或字数时，请选择本地文件夹，或在 UNC 中勾选“按文件夹层级导入”。</p>
    </template>
    <div ref="editorBodyRef" :data-draft-scope="project.id || project.orderNo" :data-auto-draft="project.id || project.orderNo ? undefined : 'off'">
    <FolderExtractionOptions v-if="countFolderFiles" v-model="selectedExtractionMode" v-model:count-options="countOptions" :disabled="submitting" />
    <el-form-item :label="!project.id?'母订单号':'本窗口预留的首个子订单号'"><ReadonlyField :model-value="!project.id?project.orderNo:numberForm.orderNo" source="auto" placeholder="正在占用编号" /></el-form-item>
    <el-alert v-if="numbering.error.value" :title="numbering.error.value" type="error" :closable="false" />
    <el-tabs v-if="workflow==='paths'" v-model="mode">
      <el-tab-pane v-if="!folderOnly" label="从文件夹选择" name="directory">
        <AppForm label-position="top">
          <el-form-item label="共享文件夹路径">
            <el-input v-model="directoryPath" placeholder="请输入企业 UNC 共享文件夹路径" clearable :disabled="submitting" @keyup.enter="readDirectory">
              <template #append><el-button :loading="directoryLoading" :disabled="submitting || !directoryPath.trim()" @click="readDirectory">读取文件</el-button></template>
            </el-input>
          </el-form-item>
        </AppForm>
        <el-alert v-if="directoryError" :title="directoryError" type="error" :closable="false" />
        <div class="import-summary">
          <el-button :disabled="submitting || !directoryRows.length" @click="selectAllFiles">全选可用文件</el-button>
          <el-button :disabled="submitting" @click="directoryTable?.clearSelection()">清空选择</el-button>
          <span>共 {{ directoryRows.length }} 个文件，已选 {{ selectedFiles.length }} 个</span>
        </div>
        <el-table ref="directoryTable" v-loading="directoryLoading" :data="directoryRows" row-key="path" border max-height="320" @selection-change="selectedFiles = $event">
          <el-table-column type="selection" :selectable="row => row.selectable && !submitting" width="48" />
          <el-table-column prop="name" label="文件名称" min-width="200" show-overflow-tooltip />
          <el-table-column prop="path" label="完整路径" min-width="260" show-overflow-tooltip />
          <el-table-column prop="reason" label="不可选原因" min-width="200" />
          <el-table-column label="操作" width="80" fixed="right"><template #default="{row}"><el-button link type="danger" :disabled="submitting" :aria-label="`删除${row.name}`" @click="removeDirectoryFile(row)">删除</el-button></template></el-table-column>
        </el-table>
      </el-tab-pane>
<el-tab-pane label="UNC" name="unc">
        <el-form-item label="UNC 根文件夹完整路径">
          <el-input v-model="uncPath" placeholder="请输入企业 UNC 共享文件夹路径" clearable @keyup.enter="readUncFolder" />
          <small>{{ canChooseUncFolder ? '可选择共享文件夹，完整路径会自动带入，也可直接填写或修改。' : '已有 UNC 根路径会自动带入。没有时，请从资源管理器复制完整共享路径。' }}</small>
        </el-form-item>
        <el-alert v-if="uncError" :title="uncError" type="error" :closable="false" show-icon />
        <div class="local-file-actions">
          <el-button v-if="canChooseUncFolder" :loading="uncPicking" :disabled="uncLoading" @click="chooseUncFolder">选择 UNC 文件夹</el-button>
          <el-button :loading="uncLoading" :disabled="!uncPath.trim()" @click="readUncFolder">读取共享文件夹</el-button>
          <el-button v-if="!importTree" :disabled="!uncRows.length" @click="selectedUncIds=uncRows.filter(row=>row.status==='create').map(row=>row.id)">全选可用文件</el-button>
          <el-button v-if="!importTree" :disabled="!selectedUncIds.length" @click="selectedUncIds=[]">清空选择</el-button>
        </div>
        <div v-if="!importTree" class="import-summary"><el-tag>共 {{ uncRows.length }} 个文件</el-tag><el-tag type="success">已选 {{ selectedUncIds.length }} 个</el-tag></div>
        <el-checkbox v-if="!folderOnly" v-model="importTree">按文件夹层级导入（根目录作为母订单）</el-checkbox>
        <el-table v-if="!importTree" :data="uncRows" border size="small" max-height="320" empty-text="请先读取 UNC 共享文件夹">
          <el-table-column label="选择" width="64"><template #default="{row}"><el-checkbox :model-value="selectedUncIds.includes(row.id)" :disabled="row.status!=='create'" :aria-label="`选择${row.name}`" @change="checked=>toggleUncFile(row.id,checked)" /></template></el-table-column>
          <el-table-column prop="name" label="文件名称" min-width="260" show-overflow-tooltip />
          <el-table-column label="状态" width="92"><template #default="{row}"><el-tag :type="previewTagType(row.status)" size="small">{{ previewStatusLabel(row.status) }}</el-tag></template></el-table-column>
          <el-table-column prop="reason" label="说明" min-width="200"><template #default="{row}">{{ row.reason || '-' }}</template></el-table-column>
          <el-table-column label="操作" width="80" fixed="right"><template #default="{row}"><el-button link type="danger" :disabled="submitting" :aria-label="`删除${row.name}`" @click="removeFlatFile('unc',row)">删除</el-button></template></el-table-column>
        </el-table>
      </el-tab-pane>
<el-tab-pane label="本地" name="localfiles">
        <div class="local-file-actions">
          <el-button v-if="!folderOnly" @click="localFileInput.click()">选择本地文件（可多选）</el-button>
          <el-button :loading="localLoading" @click="chooseLocalFolder">选择本地文件夹</el-button>
          <input ref="localFileInput" type="file" multiple hidden aria-label="选择本地文件" @change="readLocalFiles" />
          <input ref="localFolderInput" type="file" multiple webkitdirectory hidden aria-label="选择本地文件夹" @change="readLocalFiles" />
          <el-button v-if="!localFolders.length" :disabled="!localRows.length" @click="selectedLocalIds=localRows.filter(row=>row.status==='create').map(row=>row.id)">全选可用文件</el-button>
          <el-button v-if="!localFolders.length" :disabled="!selectedLocalIds.length" @click="selectedLocalIds=[]">清空选择</el-button>
        </div>
        <div v-if="!localFolders.length && !folderOnly" class="import-summary"><el-tag>共 {{ localRows.length }} 个文件</el-tag><el-tag type="success">已选 {{ selectedLocalIds.length }} 个</el-tag></div>
        <el-form-item v-if="localFolders.length || localRootPath" label="本地根文件夹完整路径"><el-input v-model="localRootPath" placeholder="请粘贴所选根文件夹的完整路径，如 D:\项目\客户资料" /><small>{{ localRootPathHint }}</small></el-form-item>
        <el-table v-if="!localFolders.length && !folderOnly" :data="localRows" border size="small" max-height="320" empty-text="请先选择本地文件或文件夹">
          <el-table-column label="选择" width="64"><template #default="{row}"><el-checkbox :model-value="selectedLocalIds.includes(row.id)" :disabled="row.status!=='create'" :aria-label="`选择${row.name}`" @change="checked=>toggleLocalFile(row.id,checked)" /></template></el-table-column>
          <el-table-column prop="name" label="文件名称" min-width="260" show-overflow-tooltip />
          <el-table-column label="状态" width="92"><template #default="{row}"><el-tag :type="previewTagType(row.status)" size="small">{{ previewStatusLabel(row.status) }}</el-tag></template></el-table-column>
          <el-table-column prop="reason" label="说明" min-width="200"><template #default="{row}">{{ row.reason || '-' }}</template></el-table-column>
          <el-table-column label="操作" width="80" fixed="right"><template #default="{row}"><el-button link type="danger" :disabled="submitting" :aria-label="`删除${row.name}`" @click="removeFlatFile('localfiles',row)">删除</el-button></template></el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>
    <div v-if="workflow==='quantity'">
        <AppForm label-position="top">
          <el-row :gutter="16">
            <el-col :xs="24" :md="12"><el-form-item label="生成数量"><el-input-number v-model="form.count" :min="1" :max="500" style="width:100%" /></el-form-item></el-col>
            <el-col :xs="24" :md="12"><el-form-item label="起始序号"><el-input-number v-model="form.startIndex" :min="1" style="width:100%" /></el-form-item></el-col>
          </el-row>
          <el-form-item label="扩展名"><el-input v-model="form.fileExtension" placeholder="如 .docx、.pdf，每条订单对应一个文件" /></el-form-item>
          <el-form-item label="文件名称前缀"><el-input v-model="form.subProjectNamePrefix" maxlength="220" placeholder="留空则以母项目文件名为前缀，序号放在扩展名前" /></el-form-item>
          <CollapsibleHint><el-alert type="info" :closable="false" show-icon :title="`将生成 ${quantityNames.length} 个子订单，文件名称示例：${quantityNames.slice(0, 3).join('、')}`" /></CollapsibleHint>
    </AppForm>

    </div>
    <SubOrderListImport v-if="modelValue && workflow==='copy'" @plan="importPlan=$event" />

    <div v-if="workflow==='paths'" class="local-file-actions">
      <el-button type="danger" plain :disabled="submitting || localLoading || uncLoading || directoryLoading || uncPicking || !hasExtractedContent" @click="clearExtractedContent">清空提取内容</el-button>
      <small>删除行或清空只影响本次导入；文件夹删除包含其下级，原文件和已填路径保留。</small>
    </div>

    <div v-if="workflow === 'paths' && (pathLoading || treeEntries.length)" class="import-summary" role="status">
      <strong>路径读取</strong>
      <span>{{ pathLoading ? '正在读取文件夹和文件路径…' : '已读取 ' + treeEntries.length + ' 个文件夹、' + treeFileCount + ' 个文件' }}</span>
      <span v-if="pathLoading && countFolderFiles">工作量提取：正在准备文件</span>
    </div>
    <template v-if="treeEntries.length">
      <el-alert v-if="project.id && folderOnly" type="info" :closable="false" show-icon
        title="按目录导入会立即保存子订单，并用根文件夹更新母订单名称和路径。请确认原文件已包含在清单中。导入后将打开“子订单管理”。" />
      <div class="import-summary"><el-tag>{{ treeEntries.length }} 个文件夹</el-tag><el-tag>{{ treeFileCount }} 个文件</el-tag><el-tag>生成 {{ treeOrderCount }} 个子订单</el-tag></div>
      <FolderRootComparison :comparison="treePathComparison" :can-restore="mode==='localfiles'"
        @restore="localRootPath = selectedLocalRootPath" />
    </template>
    <el-alert v-if="emptyFolders.length" type="warning" :closable="false" :title="`发现${emptyFolders.length}个空文件夹：不生成订单，确认导入后记录路径、操作人和时间。`" />
    <el-alert v-if="localFolders.length && !folderDetectionComplete && mode==='localfiles'" type="warning" :closable="false" title="兼容选择模式只能读取文件，无法检测空文件夹；本次导入记录会标明这一情况。" />
    <el-table v-if="workflow==='paths' && treeEntries.length" :data="treeRows" border size="small" max-height="380">
      <el-table-column label="层级" width="110"><template #default="{row}">{{ row.level===0?'母订单':row.level+'级子订单' }}</template></el-table-column>
      <el-table-column label="项目名称" min-width="250"><template #default="{row}"><span :style="{paddingLeft:row.level*16+'px'}">{{ row.name }}</span></template></el-table-column>
      <el-table-column prop="kind" label="类型" width="90" />
      <el-table-column prop="path" label="完整路径" min-width="380" />
      <el-table-column label="操作" width="80" fixed="right"><template #default="{row}"><el-button link type="danger" :disabled="submitting || pathLoading" :aria-label="`删除${row.name}`" :title="row.isFolder?'从本次导入移除此文件夹及其全部下级，不删除原文件':'从本次导入移除，不删除原文件'" @click="removeTreeRow(row)">删除</el-button></template></el-table-column>
    </el-table>
    <template v-if="modelValue">
      <PendingOrderFileCounts v-for="job in countJobs" v-show="mode === job.mode" :key="job.id"
        :certificate="isCertificateClient(project)" :disabled="submitting" :plan="job.plan" :rows="job.rows" :local-folder-files="job.files" :unc-listing="job.listing"
        :extraction-mode="selectedExtractionMode" :count-options="countOptions"
        :append-to-project="!!project.id && !folderOnly && initialMode === 'unc'"
        @state="fileCountStates[job.mode] = { id: job.id, ...$event }" />
    </template>
    <template v-if="!treeEntries.length && !folderOnly && !(workflow==='copy' && importPlan?.kind==='tree')">
    <el-divider content-position="left">批量公共字段</el-divider>
    <AppForm label-position="top">
      <el-row :gutter="16">
        <el-col :xs="24" :md="12"><el-form-item label="状态"><el-select v-model="form.status" clearable style="width:100%"><el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item></el-col>
        <el-col :xs="24" :md="12"><el-form-item label="优先级"><el-select v-model="form.priority" clearable style="width:100%"><el-option v-for="item in priorityOptions" :key="item" :label="item" :value="item" /></el-select></el-form-item></el-col>
      </el-row>
      <el-row :gutter="16">
        <el-col :xs="24" :md="12"><el-form-item label="文本类型"><el-input v-model="form.fileTypeSecondary" /></el-form-item></el-col>
        <el-col :xs="24" :md="12"><el-form-item label="翻译方向"><LanguagePairSelect :certificate-client="isCertificateClient(project)" allow-quick-input :hint-reset-key="modelValue" v-model="form.languagePair" allow-proofreading :show-hint="false" /></el-form-item></el-col>
      </el-row>
      <el-row :gutter="16">
        <el-col :xs="24" :md="12"><el-form-item label="客户交稿时间"><el-date-picker v-model="form.customerDeadlineTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
      </el-row>
      <el-row :gutter="16">
        <el-col :xs="24" :md="12"><el-form-item label="发客户时间"><el-date-picker v-model="form.sentToClientTime" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" style="width:100%" format="YYYY-MM-DD HH:mm" time-format="HH:mm" :show-now="true" :show-confirm="true" :show-footer="true" /></el-form-item></el-col>
        <el-col :xs="24" :md="12"><el-form-item label="译员 ID"><el-input v-model="form.translatorId" /></el-form-item></el-col>
      </el-row>
      <OrderInheritedExtras :model="form" />
    </AppForm>

    </template>
    </div>
    <template #footer>
      <span v-if="activeJob && treeFileCount" class="import-count-summary" :class="{ 'is-incomplete': !activeCountBusy && missingFileCounts }" role="status">
        {{ activeCountBusy ? '正在提取工作量…' : `已取得统计 ${treeFileCount - missingFileCounts} / ${treeFileCount} 个文件` }}
      </span>
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="submitting" :disabled="!canSubmit || activeCountBusy" @click="submit">
        {{ mode === 'directory' ? `创建所选子订单 ${selectedFiles.length} 条` : !project.id && (treeEntries.length || importPlan?.kind==='tree') ? '应用到新增表单' : workflow==='copy' ? `确认导入 ${importPlan?.orderCount || 0} 单` : treeEntries.length ? `按目录导入 ${treeOrderCount} 单` : mode !== 'quantity' ? `确认导入 ${previewSummary.create} 条` : `批量创建 ${quantityNames.length} 条` }}
      </el-button>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import SubOrderListImport from './SubOrderListImport.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import OrderInheritedExtras from './OrderInheritedExtras.vue'
import { localSubOrderFiles,localFolderEntries,folderOrderPreview,enumerateFolderHandle,removeFolderPreviewRow } from '@/utils/localSubOrderFiles'
import { translationFileNameError, translationFileExtension } from '@/utils/translationFileName'
import { computed, reactive, ref, watch, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { createSubOrdersBulk, readSubOrderSourceFiles, getSubOrdersByProject, inspectSharedSubOrderFolder, inspectSharedSubOrderTree, importSubOrderFolders } from '@/api/subOrders'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import LanguagePairSelect from '@/components/LanguagePairSelect.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import { createEmptyWordCountMatrix } from '@/utils/wordCountMatrix'
import api from '@/api'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import {useBusinessNumber} from '@/composables/useBusinessNumber'
import {givenLocalRootPath,localFolderCandidates} from '@/utils/localRootPath'
import {compareFolderRoot, normalizeFolderRootInput, selectedFolderName} from '@/utils/translationFolderPaths'
import FolderRootComparison from './FolderRootComparison.vue'
import PendingOrderFileCounts from './PendingOrderFileCounts.vue'
import FolderExtractionOptions from './FolderExtractionOptions.vue'
import { pendingFolderRows } from '@/utils/translationChildSubmission'

import {isCertificateClient} from '@/utils/translationCertificate'
const props = defineProps({
  modelValue: { type: Boolean, default: false },
  project: { type: Object, default: () => ({}) },
  existingNames: { type: Array, default: () => [] },
  folderOnly:Boolean,
  inspectTree:Function,
  initialMode: { type: String, default: 'quantity' },
  extractionMode: { type: String, default: 'full' },
})
const emit = defineEmits(['update:modelValue', 'update:extractionMode', 'created'])
const selectedExtractionMode = ref(props.extractionMode || 'full')
const countOptions = defineModel('countOptions', { type: Object, default: () => ({}) })
watch(() => props.extractionMode, value => { selectedExtractionMode.value = value || 'full' })
watch(selectedExtractionMode, value => emit('update:extractionMode', value))
const workflow=computed(()=>['unc','localfiles','paths','directory'].includes(props.initialMode)||props.folderOnly?'paths':props.initialMode==='filenames'?'copy':'quantity')
// 统计取决于是否按目录导入。folderOnly 仅控制可选入口及编辑空母单的限制。
const countFolderFiles = computed(() => workflow.value === 'paths' && (
  mode.value === 'unc' ? importTree.value : mode.value === 'localfiles' && !localRows.value.length
))
const dialogTitle=computed(()=>({quantity:'按数量批量新增',paths:'读取路径',copy:'复制/文件导入'})[workflow.value])
const importPlan=ref(null),editorBodyRef=ref(null)
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(editorBodyRef)

const numberForm=reactive({orderNo:''})
const numbering=useBusinessNumber({model:()=>numberForm,kind:()=>'translation_suborder',field:()=>'orderNo',active:()=>props.modelValue&&!!props.project.id,parent:()=>props.project.id,date:()=>null})
const statusOptions = [
  ['初步咨询', 'initial_consultation'],
  ['简单需求', 'simple_requirement'], ['原文件+简单需求', 'source_file_simple_requirement'],
  ['待确认', 'pending_confirmation'], ['已确认', 'confirmed'], ['已整理', 'organized'],
  ['已排译员', 'translator_assigned'], ['已发译员', 'sent_to_translator'], ['译员发回', 'translator_returned'],
  ['已专检', 'special_checked'], ['已排版', 'typeset'], ['专检排版完成', 'special_checked_typeset'], ['已审核', 'reviewed'],
  ['已发客户', 'sent_to_client'], ['客户反馈', 'client_feedback'], ['反馈后发客户', 'feedback_sent_to_client'],
  ['已取消', 'cancelled'], ['部分取消', 'partially_cancelled'], ['已暂停', 'paused'],
].map(([label, value]) => ({ label, value }))
const priorityOptions = ['低', '中', '高', '紧急']
const mode = ref('quantity')
const submitting = ref(false)
const directoryPath = ref('')
const directoryFiles = ref([])
const directoryTable = ref(null)
const selectedFiles = ref([])
const directoryLoading = ref(false)
const directoryError = ref('')
const loadedDirectory = ref('')
const loadedExistingNames = ref([])
let directoryController = null
let directoryRequest = 0
const directoryRows = computed(() => {
  const existing = new Set([...props.existingNames, ...loadedExistingNames.value].map(normalizeName))
  return directoryFiles.value.map(row => ({ ...row,
    selectable: row.selectable && !existing.has(normalizeName(row.name)),
    reason: existing.has(normalizeName(row.name)) ? '当前母订单已存在同名子订单' : row.reason,
  }))
})
const clearDirectory = () => {
  directoryRequest += 1
  directoryController?.abort()
  directoryController = null
  directoryLoading.value = false
  directoryFiles.value = []
  selectedFiles.value = []
  loadedDirectory.value = ''
  directoryError.value = ''
  loadedExistingNames.value = []
}
const readDirectory = async () => {
  if (!directoryPath.value.trim() || submitting.value) return
  clearDirectory()
  const request = directoryRequest
  directoryController = new AbortController()
  directoryLoading.value = true
  try {
    const [result, existing] = await Promise.all([
      readSubOrderSourceFiles(directoryPath.value.trim(), directoryController.signal),
      getSubOrdersByProject(props.project.id, directoryController.signal),
    ])
    if (request !== directoryRequest) return
    loadedExistingNames.value = existing.map(row => row.subProjectName)
    loadedDirectory.value = result.storage_path
    directoryFiles.value = result.files
  } catch (error) {
    if (request === directoryRequest) directoryError.value = getLocalizedErrorMessage(error, '读取共享文件夹失败')
  } finally {
    if (request === directoryRequest) directoryLoading.value = false
  }
}
const selectAllFiles = () => {
  directoryTable.value?.clearSelection()
  directoryRows.value.filter(row => row.selectable).forEach(row => directoryTable.value?.toggleRowSelection(row, true))
}
watch(directoryPath, clearDirectory, { flush: 'sync' })
onBeforeUnmount(clearDirectory)
const uncPath = ref('')
const inspectedUncPath = ref('')
const uncRows = ref([])
const selectedUncIds = ref([])
const uncError = ref('')
const uncLoading = ref(false)
const uncPicking = ref(false)
const canChooseUncFolder = Boolean(window.xinshiDesktop?.chooseTranslationFolder)
const isUncPath = path => /^\\\\[^\\]+\\[^\\]+/.test(normalizeFolderRootInput(path).replaceAll('/', '\\'))
let uncRequest = 0
let uncController = null
let uncListing
let originalUncEntries
const clearUncListing = () => {
  uncRequest += 1
  uncController?.abort()
  uncLoading.value = false
  uncRows.value = []
  uncFolders.value = []
  originalUncEntries = undefined
  selectedUncIds.value = []
  inspectedUncPath.value = ''
  uncError.value = ''
}
const toggleUncFile = (id, checked) => {
  selectedUncIds.value = checked ? [...new Set([...selectedUncIds.value, id])] : selectedUncIds.value.filter(value => value !== id)
}
const readUncFolder = async () => {
  clearUncListing()
  const path = normalizeFolderRootInput(uncPath.value)
  if (!path) return
  if (!isUncPath(path)) {
    uncError.value = '请输入完整 UNC 路径，例如 \\\\服务器\\共享目录\\项目。'
    return
  }
  const request = uncRequest
  uncController = new AbortController()
  uncLoading.value = true
  const signal = uncController.signal
  // Read the directory tree and prepare the list for word extraction together.
  uncListing = countFolderFiles.value
    ? api.post('/document-word-count/discover', { path, recursive: true }, { signal, timeout: 60000 }).catch(() => null)
    : undefined
  try {
    const tree=await (props.inspectTree||inspectSharedSubOrderTree)(path,{signal,timeout:60000})
    if(request!==uncRequest)return
    const entries = tree.folderEntries || []
    if (props.folderOnly) validateFolderFiles(entries)
    const root=entries.find(row=>!row.relativePath.includes('/'))
    const rows = props.folderOnly ? [] : localSubOrderFiles((root?.files||[]).map(name=>({name})),props.existingNames)
    inspectedUncPath.value=tree.storagePath
    uncPath.value = tree.storagePath
    uncFolders.value=entries
    originalUncEntries = uncFolders.value
    uncRows.value=rows
    selectedUncIds.value=uncRows.value.filter(row=>row.status==='create').map(row=>row.id)
  } catch (error) {
    if (request === uncRequest) uncError.value = getLocalizedErrorMessage(error, '读取共享文件夹失败')
  } finally {
    if (request === uncRequest) uncLoading.value = false
  }
}
watch(uncPath, path => {
  if (path !== inspectedUncPath.value) clearUncListing()
}, { flush: 'sync' })
onBeforeUnmount(clearUncListing)
watch(() => props.modelValue, visible => { if (!visible) clearUncListing() })
const chooseUncFolder = async () => {
  const request = uncRequest
  uncPicking.value = true
  try {
    const selected = await window.xinshiDesktop.chooseTranslationFolder('unc')
    if (request !== uncRequest || !props.modelValue || !selected?.rootPath) return
    uncPath.value = selected.rootPath
    await readUncFolder()
  } catch (error) {
    if (request === uncRequest && props.modelValue) uncError.value = error.message || '选择 UNC 文件夹失败'
  } finally {
    uncPicking.value = false
  }
}
function validateFolderFiles(entries) {
  for (const entry of entries) {
    for (const name of entry.files || []) {
      const error = translationFileNameError(name)
      if (error) throw new Error(`${name}：${error}`)
    }
  }
}
const localFileInput = ref(null)
const localFolderInput = ref(null)
let localFolderFiles = new Map()
const localLoading = ref(false)
const folderDetectionComplete=ref(true)
const chooseLocalFolder=async()=>{
 if(localLoading.value)return
 localLoading.value=true
 try {
 if(window.xinshiDesktop?.chooseTranslationFolder){
  try{
   const desktop = window.xinshiDesktop
   const selected=await desktop.chooseTranslationFolder('local-count');if(!selected)return
   validateFolderFiles(selected.entries || [])
   localFolderFiles = new Map((selected.folderId && desktop.readTranslationFolderFile
     ? (selected.entries || []).flatMap(entry => entry.files.map(name => {
       const relative = entry.relativePath + '/' + name
       return [relative, {
         getSize: () => desktop.translationFolderFileSize(selected.folderId, relative),
         getFile: async () => new File([await desktop.readTranslationFolderFile(selected.folderId, relative)], name),
       }]
     })) : []))
   localFolders.value=selected.entries||[];selectedLocalRootPath.value=selected.rootPath||'';localRootPath.value=selectedLocalRootPath.value;localRootPathHint.value='已由桌面文件夹选择器获取完整路径，可编辑。';folderDetectionComplete.value=true;localRows.value=[];selectedLocalIds.value=[]
  }catch(error){ElMessage.error(error.message||'读取本地文件夹失败')}
  return
 }
 if(!window.showDirectoryPicker){folderDetectionComplete.value=false;ElMessage.warning('当前浏览器使用兼容文件夹选择，无法识别空文件夹；完整记录空目录请使用本机Chrome/Edge的localhost或HTTPS入口，或使用UNC共享路径');localFolderInput.value.click();return}
 try{
  const handle=await window.showDirectoryPicker({mode:'read'})
  const files = new Map()
  const entries=await enumerateFolderHandle(handle, (relativePath, file) => files.set(relativePath, file))
  localFolderFiles = files
  folderDetectionComplete.value=true;localFolders.value=entries;fillLocalRootPath(entries,{handle});localRows.value=[];selectedLocalIds.value=[]
 }catch(error){if(error.name!=='AbortError')ElMessage.error(error.message||'读取文件夹失败')}
 } finally { localLoading.value=false }
}
const localFolders=ref([])
const localRootPath=ref('')
const localRootPathHint=ref('')
const selectedLocalRootPath = ref('')
const localPathComparison = computed(() => compareFolderRoot(localFolders.value, localRootPath.value, selectedLocalRootPath.value))
function fillLocalRootPath(entries,source={}){
  const rootName = selectedFolderName(entries)
  selectedLocalRootPath.value = givenLocalRootPath(rootName, source)
  localRootPath.value = selectedLocalRootPath.value || givenLocalRootPath(rootName, {
    candidates: localFolderCandidates(localRootPath.value, props.project),
  })
  localRootPathHint.value = selectedLocalRootPath.value ? '已带入选择器提供的完整路径。'
    : localRootPath.value ? '已带入同名的已有路径，请确认它对应所选文件夹。'
      : '浏览器未提供完整路径，请填写所选根文件夹的完整路径。'
}
const uncFolders=ref([])
const importTree=ref(true)
const treeEntries=computed(()=>mode.value==='localfiles'?localFolders.value:mode.value==='unc'&&importTree.value?uncFolders.value:[])
const treePathComparison = computed(() => mode.value === 'localfiles' ? localPathComparison.value
  : compareFolderRoot(treeEntries.value, uncPath.value, inspectedUncPath.value))
const treeRows=computed(()=>folderOrderPreview(treeEntries.value,treePathComparison.value.entered))
const treeFileCount = computed(() => treeEntries.value.reduce((count, entry) => count + entry.files.length, 0))
const treeOrderCount=computed(()=>treeRows.value.filter(row=>row.level>0&&!row.empty).length)
const emptyFolders=computed(()=>treeRows.value.filter(row=>row.empty))
const pathLoading = computed(() => mode.value === 'unc' ? uncLoading.value : localLoading.value)
function removeTreeRow(row) {
  if(submitting.value||pathLoading.value)return
  const entries=removeFolderPreviewRow(treeEntries.value,row)
  if(mode.value==='localfiles'){
    const kept=new Set(entries.flatMap(entry=>entry.files.map(name=>entry.relativePath+'/'+name)))
    localFolderFiles=new Map([...localFolderFiles].filter(([path])=>kept.has(path)))
    localFolders.value=entries
  }else{
    const selectedNames=new Set(uncRows.value.filter(item=>selectedUncIds.value.includes(item.id)).map(item=>item.name))
    uncFolders.value=entries
    const root=entries.find(entry=>!entry.relativePath.includes('/'))
    uncRows.value=localSubOrderFiles((root?.files||[]).map(name=>({name})),props.existingNames)
    selectedUncIds.value=uncRows.value.filter(item=>item.status==='create'&&selectedNames.has(item.name)).map(item=>item.id)
  }
}
function removeFlatFile(kind,row){
  if(submitting.value)return
  const items=kind==='unc'?uncRows:localRows, selected=kind==='unc'?selectedUncIds:selectedLocalIds
  const remaining=items.value.filter(item=>item.id!==row.id)
  items.value=localSubOrderFiles(remaining.map(item=>({name:item.name})),props.existingNames).map((item,index)=>({...item,id:remaining[index].id}))
  selected.value=selected.value.filter(id=>items.value.some(item=>item.id===id&&item.status==='create'))
  if(kind==='unc'){
    const root=uncFolders.value.find(entry=>!entry.relativePath.includes('/'))
    if(root)uncFolders.value=removeFolderPreviewRow(uncFolders.value,{relativePath:root.relativePath+'/'+row.name,isFolder:false})
  }
}
function removeDirectoryFile(row){
  if(submitting.value)return
  selectedFiles.value=selectedFiles.value.filter(item=>item.path!==row.path)
  directoryFiles.value=directoryFiles.value.filter(item=>item.path!==row.path)
}
const hasExtractedContent=computed(()=>directoryFiles.value.length||localRows.value.length||localFolders.value.length||uncRows.value.length||uncFolders.value.length)
function clearExtractedContent(){
  if(submitting.value||localLoading.value||uncLoading.value||directoryLoading.value||uncPicking.value)return
  clearDirectory();clearUncListing()
  uncListing=undefined
  localFolders.value=[];localRows.value=[];selectedLocalIds.value=[];localFolderFiles=new Map()
  for(const key of Object.keys(fileCountStates))delete fileCountStates[key]
}
const folderPlan = computed(() => {
  if (!treeEntries.value.length) return null
  const unc = mode.value === 'unc'
  const rootPath = treePathComparison.value.entered
  return { sourceKind: unc ? 'unc' : 'local', rootPath,
    selectedRootPath: unc ? rootPath : selectedLocalRootPath.value,
    // 预览删除后仍用原清单核对共享目录，实际建单只读取保留的条目。
    ...(unc && originalUncEntries !== treeEntries.value ? { originalEntries: originalUncEntries } : {}),
    entries: treeEntries.value, emptyDetectionComplete: unc || folderDetectionComplete.value }
})
const fileCountStates = reactive({})
let countJobSequence = 0
const jobIds = new WeakMap()
function createCountJob(mode, plan, files, listing) {
  if (!plan.entries.some(entry => entry.files.length)) return null
  if (!jobIds.has(plan.entries)) jobIds.set(plan.entries, ++countJobSequence)
  const { includeHidden, includeExtra } = countOptions.value
  const id = [jobIds.get(plan.entries), selectedExtractionMode.value, !!includeHidden, !!includeExtra, isCertificateClient(props.project), countOptions.value.imageMode ?? 'detect'].join(':')
  return { id, mode, plan, files, listing, rows: pendingFolderRows({
    orderNo: props.project.orderNo, pendingFolderImport: plan,
  }) }
}
const localCountJob = computed(() => createCountJob('localfiles', {
  sourceKind: 'local', rootPath: selectedFolderName(localFolders.value), entries: localFolders.value,
}, localFolderFiles))
const uncCountJob = computed(() => createCountJob('unc', {
  sourceKind: 'unc', rootPath: inspectedUncPath.value, entries: uncFolders.value,
}, null, uncListing))
const countJobs = computed(() => workflow.value === 'paths'
  ? [localCountJob.value, importTree.value && uncCountJob.value].filter(Boolean) : [])
const activeJob = computed(() => countJobs.value.find(job => job.mode === mode.value))
const activeCountState = computed(() => {
  const state = fileCountStates[mode.value]
  return activeJob.value && activeJob.value.id === state?.id ? state : null
})
const activeCountBusy = computed(() => activeCountState.value?.busy
  ?? Boolean(activeJob.value && (mode.value === 'unc' || activeJob.value.files?.size)))
const missingFileCounts = computed(() => treeFileCount.value - (activeCountState.value?.counted ?? 0))
const currentFileDetails = computed(() => Object.fromEntries((activeCountState.value?.items || []).map(item =>
  [item.id, { ...(item.certificate ? {certificate:item.certificate} : {}), wordCountMatrix: { ...createEmptyWordCountMatrix(), company: { ...item.values } } }])))
const localRows = ref([])
const selectedLocalIds = ref([])
const toggleLocalFile = (id, checked) => {
  selectedLocalIds.value = checked ? [...new Set([...selectedLocalIds.value, id])] : selectedLocalIds.value.filter(value => value !== id)
}
const readLocalFiles = (event) => {
  try {
    const directory=Array.from(event.target.files||[]).some(file=>file.webkitRelativePath)
    folderDetectionComplete.value=!directory
    const entries=directory?localFolderEntries(event.target.files):[]
    localFolderFiles = new Map(directory
      ? Array.from(event.target.files, file => [file.webkitRelativePath, file])
      : [])
    localFolders.value=entries
    if(directory)fillLocalRootPath(localFolders.value,{files:event.target.files});else {localRootPath.value='';selectedLocalRootPath.value=''}
    const rows = directory?[]:localSubOrderFiles(event.target.files, props.existingNames)
    localRows.value = rows
    selectedLocalIds.value = rows.filter(row => row.status === 'create').map(row => row.id)
    if (!rows.length && !localFolders.value.length) ElMessage.info('所选文件夹第一层没有可读取的文件')
  } catch (error) {
    localFolders.value=[];localRows.value=[];selectedLocalIds.value=[]
    ElMessage.error(error.message || '读取本地文件失败')
  } finally {
    event.target.value = ''
  }
}

const createForm = () => ({
  serviceContent:props.project.serviceContent||'',
  customerRequirementProfessional:props.project.customerRequirementProfessional||'',
  customerRequirementSpecial:props.project.customerRequirementSpecial||'',
  fileExtension: translationFileExtension(props.project.sourceFileName || props.project.projectName),
  count: 1,
  startIndex: 1,
  subProjectNamePrefix: props.project.projectName ? `${props.project.projectName}-子订单` : '',
  fileTypeSecondary: props.project.fileTypeSecondary || '',
  languagePair: props.project.languagePair || '',
  priority: props.project.priority || '',
  wordCountMatrix: createEmptyWordCountMatrix(),
  customerDeadlineTime: props.project.customerDeadlineTime || '',
  sentToClientTime: props.project.sentToClientTime || '',
  clientFeedback: props.project.clientFeedback || '',
  translatorId: props.project.translatorId || '',
  translatorAssignmentTime: props.project.translatorAssignmentTime || '',
  status: props.project.projectStatus || props.project.status || 'pending_confirmation',
  translatorDeliveryProgress: props.project.translatorDeliveryProgress || '',
  preReviewQcProgress: props.project.preReviewQcProgress || '',
  reviewProgress: props.project.reviewProgress || '',
  review1Progress: props.project.review1Progress || '',
  review2Progress: props.project.review2Progress || '',
  postReviewQcProgress: props.project.postReviewQcProgress || '',
  layoutProgress: props.project.layoutProgress || '',
  consolidationProgress: props.project.consolidationProgress || '',
  networkFilePath: props.project.networkFilePath || '',
  remarks: props.project.remarks || '',
})
const form = reactive(createForm())
const normalizeName = (value) => String(value || '').trim().toLocaleLowerCase()

const quantityNames = computed(() => {
  const source=props.project.sourceFileName || props.project.projectName || ''
  const suffix=translationFileExtension(source)
  const stem=suffix ? source.slice(0,-suffix.length) : source
  const prefix = form.subProjectNamePrefix.trim() || (stem ? `${stem}-子订单` : '子订单')
  const extension=form.fileExtension.trim().replace(/^\.?/,'.')
  return Array.from({ length: Number(form.count) || 0 }, (_, offset) => `${prefix}${String(Number(form.startIndex) + offset).padStart(2, '0')}${extension}`)
})

const previewRows = computed(() => mode.value === 'unc' ? uncRows.value.filter(row=>selectedUncIds.value.includes(row.id)) : mode.value === 'localfiles' ? localRows.value.filter(row=>selectedLocalIds.value.includes(row.id)) : [])
const previewSummary = computed(() => previewRows.value.reduce((summary, row) => {
  summary[row.status] += 1
  return summary
}, { create: 0, duplicate: 0, error: 0 }))
const canSubmit = computed(() => {
  if(workflow.value==='copy')return !submitting.value&&!!(props.project.id||props.project.orderNo)&&!!importPlan.value&&importPlan.value.orderCount>0
  if (submitting.value || (!props.project.id && !props.project.orderNo)) return false
  if (directoryLoading.value) return false
  if (mode.value === 'directory') return Boolean(loadedDirectory.value && selectedFiles.value.length)
  if(props.folderOnly && !treeEntries.value.length)return false
  if (treeEntries.value.length) {
    if (!treeOrderCount.value) return false
    const { entered, nameMismatch } = treePathComparison.value
    return Boolean(entered) && !nameMismatch
  }
  if (mode.value === 'unc' && (!inspectedUncPath.value || uncLoading.value)) return false
  if (mode.value === 'quantity') return quantityNames.value.length > 0 && quantityNames.value.every((name) => !translationFileNameError(name))
  return previewSummary.value.create > 0 && previewSummary.value.error === 0
})

const previewTagType = (status) => ({ create: 'success', duplicate: 'warning', error: 'danger' }[status] || 'info')
const previewStatusLabel = (status) => ({ create: '新增', duplicate: '跳过', error: '错误' }[status] || status)
const progressValue = (value) => value === '' || value === null || value === undefined ? null : String(value)

const buildDefaults = () => ({
  serviceContent:form.serviceContent||null,
  customerRequirementProfessional:form.customerRequirementProfessional||null,
  customerRequirementSpecial:form.customerRequirementSpecial||null,
  fileTypeSecondary: form.fileTypeSecondary || null,
  languagePair: form.languagePair || null,
  priority: form.priority || null,
  wordCountMatrix: form.wordCountMatrix,
  customerDeadlineTime: form.customerDeadlineTime || null,
  sentToClientTime: form.sentToClientTime || null,
  clientFeedback: form.clientFeedback || null,
  translatorId: form.translatorId || null,
  translatorAssignmentTime: form.translatorAssignmentTime || null,
  ...(form.status && form.status !== (props.project.projectStatus || props.project.status)
    ? { status: form.status }
    : {}),
  translatorDeliveryProgress: progressValue(form.translatorDeliveryProgress),
  preReviewQcProgress: progressValue(form.preReviewQcProgress),
  reviewProgress: progressValue(form.reviewProgress),
  review1Progress: progressValue(form.review1Progress),
  review2Progress: progressValue(form.review2Progress),
  postReviewQcProgress: progressValue(form.postReviewQcProgress),
  layoutProgress: progressValue(form.layoutProgress),
  consolidationProgress: progressValue(form.consolidationProgress),
  networkFilePath: ['localfiles', 'unc'].includes(mode.value) ? null : form.networkFilePath || null,
  remarks: form.remarks || null,
})
const submit = async () => {
  if(!await numbering.ensure()){ElMessage.error(numbering.error.value||'请等待订单号占用完成');return}
  if (!canSubmit.value || activeCountBusy.value) return
  if (submitting.value) return
  submitting.value = true
  try {
    if(workflow.value==='copy'&&importPlan.value?.kind==='tree'){
      const plan=importPlan.value
      if(!props.project.id){emit('created',{draftFolderImport:{sourceKind:'manifest',rootPath:plan.rootPath,entries:plan.entries,emptyDetectionComplete:false}});emit('update:modelValue',false);return}
      const result=await importSubOrderFolders({parentProjectId:props.project.id||null,preserveOriginalFile:true,orderNo:!props.project.id?props.project.orderNo:null,sourceKind:'manifest',rootPath:plan.rootPath,entries:plan.entries,emptyDetectionComplete:false},{headers:numbering.headers()})
      ElMessage.success(`清单导入完成：新增${result.createdCount}单，空文件夹仅记录`);emit('created',{...result,rootPath:plan.rootPath});emit('update:modelValue',false);return
    }
    if(workflow.value==='paths'&&treeEntries.value.length){
      if (missingFileCounts.value > 0) {
        const job = activeJob.value
        try {
          await ElMessageBox.confirm(
            `有 ${missingFileCounts.value} 个文件未取得工作量统计。继续导入会保留文件名和层级，缺少的统计需要手动补填。`,
            '工作量未提取完整',
            { type: 'warning', confirmButtonText: '仍然导入', cancelButtonText: '返回检查' },
          )
        } catch { return }
        if (!props.modelValue || job !== activeJob.value || activeCountBusy.value) return
      }
      const rootPath=treePathComparison.value.entered
      if (!props.project.id) {
        emit('created', {
          draftFolderImport: folderPlan.value,
          draftFolderDetails: currentFileDetails.value,
        })
        emit('update:modelValue', false)
        return
      }
      const unc = mode.value === 'unc'
      const result = await importSubOrderFolders({
        parentProjectId: props.project.id, requireEmptyProject: props.folderOnly,
        sourceKind: unc ? 'unc' : 'local', rootPath, entries: treeEntries.value,
        originalEntries: unc && originalUncEntries !== treeEntries.value ? originalUncEntries : undefined,
        emptyDetectionComplete: unc || folderDetectionComplete.value,
        fileCounts: activeCountState.value?.items.map(({ path, values, certificate }) => ({ relativePath: path, values:values || {}, certificate:certificate || undefined })),
      }, { headers: numbering.headers() })
      ElMessage.success(`按目录导入完成：新增${result.createdCount}单，跳过${result.skippedCount}项；空文件夹已记录`)
      emit('created',{...result,rootPath,emptyProjectImport:props.folderOnly});emit('update:modelValue',false);return
    }
    const names = workflow.value==='copy'?importPlan.value.fileNames:mode.value === 'directory' ? selectedFiles.value.map(row => row.name) : mode.value === 'quantity'
      ? quantityNames.value
      : previewRows.value.filter((row) => row.status !== 'error').map((row) => row.name)
    if(!props.project.id){emit('created',{draftNames:names,defaults:buildDefaults()});emit('update:modelValue',false);return}
    const result = await createSubOrdersBulk({ parentProjectId: props.project.id, sourceDirectory: mode.value === 'directory' ? loadedDirectory.value : undefined, preserveOriginalFile:['quantity','filenames'].includes(mode.value), sourceFolderPath: mode.value === 'unc' ? inspectedUncPath.value : null, subProjectNames: names, defaults: buildDefaults() },{headers:numbering.headers()})
    ElMessage.success(`批量创建完成：新增 ${result.createdCount} 条，跳过 ${result.skippedCount} 条`)
    if (result.skippedCount) {
      const reasons = result.skipped.slice(0, 3).map((item) => `${item.name}：${item.reason}`).join('；')
      ElMessage.warning(`已跳过重复文件名称：${reasons}${result.skippedCount > 3 ? '；更多结果未展开' : ''}`)
    }
    emit('created', result)
    emit('update:modelValue', false)
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, '批量创建子订单失败'))
  } finally {
    submitting.value = false
  }
}
const reset = () => {
  importPlan.value=null
  clearDirectory()
  directoryPath.value = ''
  delete fileCountStates.localfiles
  delete fileCountStates.unc
  clearFieldSearch()
  mode.value = props.folderOnly ? (props.initialMode==='unc'?'unc':'localfiles') : ['filenames', 'localfiles', 'unc', 'directory'].includes(props.initialMode) ? props.initialMode : 'quantity'
  localRows.value = []
  localFolders.value=[]
  localFolderFiles = new Map()
  importTree.value=true
  localRootPath.value=''
  selectedLocalRootPath.value=''
  localRootPathHint.value=''
  selectedLocalIds.value = []
  clearUncListing()
  const project = props.project
  const source = normalizeFolderRootInput(project.originalStoragePath || project.pendingFolderImport?.rootPath ||
    project.networkFilePath || project.sourceFolderPath)
  uncPath.value = isUncPath(source) ? source : ''
  directoryPath.value = uncPath.value
  Object.assign(form, createForm())
}
watch(() => props.modelValue, (visible) => { if (visible) reset(); else clearDirectory() }, { immediate: true })
watch(() => props.project.id, reset)
</script>

<style scoped>
.local-file-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.filename-upload { margin: 14px 0; }
.import-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 14px 0 10px; }
.import-summary span { color: var(--el-text-color-secondary); font-size: 12px; }
.import-count-summary { display: inline-block; margin: 4px 14px 4px 0; font-size: 13px; color: var(--el-text-color-regular); }
.import-count-summary.is-incomplete { color: var(--el-color-danger); font-weight: 600; }
.word-count-summary { display: flex; align-items: center; justify-content: space-between; width: 100%; min-height: 32px; gap: 8px; padding: 0 10px; border: 1px solid var(--el-border-color); border-radius: 4px; background: var(--el-fill-color-lighter); }
</style>

<style>
.el-dialog.suborder-batch-create-dialog { display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; max-width: calc(100vw - 32px); }
.suborder-batch-create-dialog > .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; }
.suborder-batch-create-dialog > .el-dialog__header,
.suborder-batch-create-dialog > .el-dialog__footer { flex-shrink: 0; }
.suborder-batch-create-dialog > .el-dialog__footer { border-top: 1px solid var(--el-border-color); background: var(--el-fill-color-light); }
@media (max-width: 768px) {
  .el-dialog.draggable-form-dialog.suborder-batch-create-dialog { width: calc(100vw - 32px) !important; max-width: calc(100vw - 32px); }
}
</style>
