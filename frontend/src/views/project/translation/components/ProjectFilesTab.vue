<template>
  <div class="path-group-panel">
    <el-empty v-if="!projectId && !allowDraft" description="请先选择项目" />
    <template v-else>
    <div class="files-header">
      <div>
        <strong>关联订单：{{ associatedOrderNo || '保存项目后自动生成' }}</strong>
        <div class="files-description">
          每个项目固定维护一组文件分类和流程路径，无需新增文件条目。
        </div>
      </div>
    </div>

    <CollapsibleHint v-if="entityType === 'suborder'"><el-alert

      type="info"
      :closable="false"
      class="files-hint"
      title="当前查看的是子订单，路径组归属于所属母订单。"
    /></CollapsibleHint>
    <CollapsibleHint v-else-if="!projectId"><el-alert

      type="info"
      :closable="false"
      class="files-hint"
      title="可直接填写路径组，保存项目时会自动关联到新订单。"
    /></CollapsibleHint>

    <el-alert v-if="fileLoadError" type="error" :closable="false" show-icon>
      <template #title>{{ fileLoadError }}</template>
      <el-button :loading="fileLoading" @click="loadFiles">重新加载</el-button>
    </el-alert>

    <AppForm
      v-if="sourceFileName !== undefined"
      :model="{ sourceFileName }"
      :disabled="!sourceFileNameEditable"
      label-width="130px"
      class="source-file-name-form"
    >
      <el-form-item label="项目名称" data-dialog-field-search-aliases="文件名称,原文文件名">
        <div class="source-file-name-field">
          <el-input
            :model-value="sourceFileName"
            clearable
            maxlength="255"
            show-word-limit
            placeholder="请输入真实文件名，保留扩展名"
            @update:model-value="emit('update:sourceFileName', $event)"
          />
          <div class="source-file-name-hint">选择一个文件回填名称；选择多个文件后，保存项目时自动创建对应子订单。</div>
        </div>
      </el-form-item>
    </AppForm>

    <AppForm
      ref="pathGroupFormRef"
      v-loading="fileLoading"
      :model="pathGroupForm"
      :rules="pathGroupRules"
      :disabled="!canWrite || fileLoading || Boolean(fileLoadError)"
      label-width="130px"
      class="path-group-form"
    >
      <el-collapse v-model="expandedSections" class="file-edit-collapse">
        <el-collapse-item name="paths">
          <template #title>
            <div class="file-edit-collapse__title">
              <span>文件路径</span>
              <span class="file-edit-collapse__hint">填写任一信息后原文路径必填，其他路径按流程补充</span>
            </div>
          </template>
          <div class="file-edit-collapse__body">
            <el-form-item label="原文路径" prop="storage_path">
              <el-input
                v-model="pathGroupForm.storage_path"
                @change="value => emit('source-edited', value)"
                placeholder="如 \\win-server\原文"

              >
                <template #append>
                  <el-button
                    :loading="sourceNameLoading"
                    :disabled="!canWrite || !String(pathGroupForm.storage_path || '').trim()"
                    @click="handleSourceNameReload"
                  >
                    读取并选择文件
                  </el-button>
                </template>
              </el-input>
            </el-form-item>
            <el-form-item label="派稿文路径">
              <el-input v-model="pathGroupForm.dispatch_path" placeholder="如 \\win-server\派稿" />
            </el-form-item>
            <el-form-item v-if="referenceFilePathOne !== undefined" label="参考文件路径一">
              <el-input
                :model-value="referenceFilePathOne"
                type="textarea"
                :rows="2"
                placeholder="供稿件安排发信时引用，通过项目外键自动带入"
                @update:model-value="emit('update:referenceFilePathOne', $event)"
              />
            </el-form-item>
            <el-form-item label="译文路径">
              <el-input v-model="pathGroupForm.translation_path" placeholder="如 \\win-server\译文" />
            </el-form-item>
            <el-form-item label="译员发回路径">
              <el-input v-model="pathGroupForm.translator_return_path" placeholder="填写后项目状态自动变为“译员发回”" />
            </el-form-item>
            <el-form-item label="发客户路径">
              <el-input v-model="pathGroupForm.client_delivery_path" placeholder="填写后项目状态自动变为“已发客户”" />
            </el-form-item>
            <el-form-item label="项目反馈路径">
              <el-input v-model="pathGroupForm.project_feedback_path" placeholder="填写后项目状态自动变为“客户反馈”" />
            </el-form-item>
            <el-form-item label="反馈后发客户路径">
              <el-input v-model="pathGroupForm.feedback_delivery_path" placeholder="填写后项目状态自动变为“反馈后发客户”" />
            </el-form-item>
          </div>
        </el-collapse-item>
        <el-collapse-item name="classification">
          <template #title>
            <div class="file-edit-collapse__title">
              <span>文件分类</span>
              <span class="file-edit-collapse__hint">领域、类型、格式、属性和难度</span>
            </div>
          </template>
          <div class="file-edit-collapse__body">
            <el-row :gutter="16">
              <el-col :xs="24" :md="12">
                <el-form-item label="翻译文本领域一级">
                  <el-input v-model="pathGroupForm.translation_domain_level1" clearable placeholder="请输入一级领域" />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :md="12">
                <el-form-item label="翻译文本领域二级">
                  <el-input
                    v-model="pathGroupForm.translation_domain_level2"
                    clearable
                    :disabled="!canWrite || !pathGroupForm.translation_domain_level1"
                    placeholder="请输入二级领域"
                  />
                </el-form-item>
              </el-col>
              <el-col v-if="!contactFileTypeDefault" :xs="24" :md="12">
                <el-form-item label="文件类型一级">
                  <el-input v-model="pathGroupForm.file_type" clearable placeholder="请输入一级类型" />
                </el-form-item>
              </el-col>
              <el-col v-if="!contactFileTypeDefault && !summary" :xs="24" :md="12">
                <el-form-item label="文件类型二级">
                  <el-input
                    v-model="pathGroupForm.file_type_secondary"
                    clearable
                    :disabled="!canWrite || !pathGroupForm.file_type"
                    placeholder="请输入二级类型"
                  />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :md="12">
                <el-form-item label="文件格式">
                  <el-input v-model="pathGroupForm.file_format" clearable placeholder="如 DOCX、PDF、XLSX" />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :md="12">
                <el-form-item label="文件难度">
                  <el-input v-model="pathGroupForm.file_difficulty" clearable placeholder="请输入文件难度" />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :md="8">
                <el-form-item label="文件属性一级">
                  <el-input v-model="pathGroupForm.file_attribute_level1" clearable placeholder="一级属性" />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :md="8">
                <el-form-item label="文件属性二级">
                  <el-input
                    v-model="pathGroupForm.file_attribute_level2"
                    clearable
                    :disabled="!canWrite || !pathGroupForm.file_attribute_level1"
                    placeholder="二级属性"
                  />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :md="8">
                <el-form-item label="文件属性三级">
                  <el-input
                    v-model="pathGroupForm.file_attribute_level3"
                    clearable
                    :disabled="!canWrite || !pathGroupForm.file_attribute_level2"
                    placeholder="三级属性"
                  />
                </el-form-item>
              </el-col>
            </el-row>
          </div>
        </el-collapse-item>

      </el-collapse>
    </AppForm>

    <div v-if="canWrite && showSaveAction && projectId" class="path-group-actions">
      <el-button
        v-if="pathGroupForm.id"
        type="danger"
        plain
        :disabled="fileSaving"
        @click="handlePathGroupDelete"
      >
        清空路径组
      </el-button>
      <el-button type="primary" :loading="fileSaving" @click="savePathGroup()">
        保存路径组
      </el-button>
    </div>
    </template>
    <div v-if="selectedFiles.length" class="files-hint">
      <el-alert :title="'保存后将新增 ' + selectedFiles.length + ' 个子订单，编号由系统生成'" type="info" :closable="false" />
      <el-tag v-for="file in selectedFiles" :key="file.path" closable @close="emit('files-selected', selectedFiles.filter(item => item.path !== file.path))">{{ file.name }}</el-tag>
    </div>
    <SourceFilePicker v-model="pickerVisible" :path="pathGroupForm.storage_path" :multiple="allowMultipleFiles" :existing="existingSubOrders" @confirm="applySelectedFiles" />
  </div>
</template>

<script setup>
import { notifyOrderCertificateSaved, onOrderCertificateSaved } from '@/utils/orderCertificateSync'
import { certificateSelection, identitySplit } from '@/utils/translationCertificate'
import SourceFilePicker from './SourceFilePicker.vue'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import {
  createProjectFile,
  deleteProjectFile,
  getProjectFilesByProject,
  inspectProjectSourcePath,
  updateProjectFile
} from '@/api/projectFiles'
import { hasPermission } from '@/utils/permission'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'

const emit = defineEmits(['status-change', 'update:referenceFilePathOne', 'update:sourceFileName', 'update:sourcePath', 'source-edited', 'files-selected', 'update:draft'])
const props = defineProps({
  contactFileTypeDefault: { type: String, default: '' },
  summary: Boolean,
  splitSource: Boolean,
  allowMultipleFiles: Boolean,
  existingSubOrders: { type: Array, default: () => [] },
  selectedFiles: { type: Array, default: () => [] },
  draft: { type: Object, default: undefined },
  manualSourceExtraction: Boolean,
  sourcePath: { type: String, default: undefined },
  projectId: {
    type: [String, Number],
    default: ''
  },
  orderNo: {
    type: String,
    default: ''
  },
  entityType: {
    type: String,
    default: 'project'
  },
  active: {
    type: Boolean,
    default: false
  },
  showSaveAction: {
    type: Boolean,
    default: true
  },
  allowDraft: {
    type: Boolean,
    default: false
  },
  referenceFilePathOne: {
    type: String,
    default: undefined
  },
  sourceFileName: {
    type: String,
    default: undefined
  },
  sourceFileNameEditable: {
    type: Boolean,
    default: false
  }
})

const createEmptyPathGroup = () => ({
  id: null,
  file_name: '',
  storage_path: '',
  dispatch_path: '',
  translation_path: '',
  translator_return_path: '',
  client_delivery_path: '',
  project_feedback_path: '',
  feedback_delivery_path: '',
  translation_domain_level1: '',
  translation_domain_level2: '',
  file_type: '',
  file_type_secondary: '',
  certificate: null,
  bank_variant: null,
  file_format: '',
  file_attribute_level1: '',
  file_attribute_level2: '',
  file_attribute_level3: '',
  file_difficulty: ''
})
const pathGroupDataKeys = Object.keys(createEmptyPathGroup()).filter((key) => !['id', 'file_name', 'certificate'].includes(key))
const canWrite = computed(() => hasPermission('project_files:write'))
const associatedOrderNo = computed(() => props.orderNo || '')
const fileLoading = ref(false)
const fileLoadError = ref('')
let fileRequestId = 0
let loadedProjectId = null
let fileLoadRequest = null
const fileSaving = ref(false)
const pickerVisible = ref(false)
const sourceNameLoading = ref(false)
let sourceNameRequest = null
let sourceNameRequestPath = ''
let sourceNameRequestId = 0
const pathGroupFormRef = ref(null)
const expandedSections = ref(['classification', 'paths'])
const pathGroupForm = reactive(createEmptyPathGroup())
let savedCategory = ''
let savedVariant = null
onBeforeUnmount(onOrderCertificateSaved(change => {
  if (props.splitSource || !props.contactFileTypeDefault || props.projectId !== change.id || fileSaving.value) return
  const variant = change.certificate?.variant || null
  if ((pathGroupForm.file_type_secondary || '') === savedCategory && (pathGroupForm.bank_variant || null) === savedVariant) {
    if (change.certificateCategory) pathGroupForm.file_type = props.contactFileTypeDefault
    pathGroupForm.file_type_secondary = change.certificateCategory || ''
    pathGroupForm.bank_variant = variant
    pathGroupForm.certificate = change.certificate || null
  }
  if (change.projectFileId) pathGroupForm.id = change.projectFileId
  savedCategory = change.certificateCategory || ''
  savedVariant = variant
}))
function publishCategory(projectId, file) {
  if (props.splitSource || !props.contactFileTypeDefault || !projectId) return
  savedCategory = file?.file_type === props.contactFileTypeDefault ? file.file_type_secondary || '' : ''
  const certificate = certificateSelection({ ...file?.certificate, category: savedCategory, variant: file?.bank_variant })
  savedVariant = certificate?.variant || null
  notifyOrderCertificateSaved({id:projectId, rootId:projectId, projectFileId:file?.id || null, certificateCategory:savedCategory, certificate})
}
// 使用同一份路径组。仅展示默认值时不写入草稿，切换客户不会带走未经确认的默认分类。
const fileTypes = computed({
  get: () => ({
    first: pathGroupForm.file_type || props.contactFileTypeDefault,
    second: pathGroupForm.file_type_secondary || '',
    certificate: pathGroupForm.certificate,
    variant: pathGroupForm.bank_variant || null,
  }),
  set: ({ first, second, variant, certificate }) => {
    pathGroupForm.file_type = first
    pathGroupForm.file_type_secondary = second
    pathGroupForm.bank_variant = first === '证件类' && second === '银行流水' ? variant || null : null
    pathGroupForm.certificate = first === '证件类' && second && certificate?.category === second
      ? certificateSelection({ ...certificate, variant: pathGroupForm.bank_variant }) : null
  }
})
function getPathGroupSnapshot() {
  const { first, second, variant } = fileTypes.value
  if (props.summary && !props.projectId) {
    return { ...pathGroupForm, file_type: first, file_type_secondary: '', bank_variant: null, certificate: null }
  }
  return { ...pathGroupForm, file_type: first,
    certificate: props.contactFileTypeDefault && !props.summary ? pathGroupForm.certificate : null,
    bank_variant: props.contactFileTypeDefault && first === '证件类' && second === '银行流水' ? variant : null }
}
const pathGroupRules = {
  storage_path: [{ validator: validateStoragePath, trigger: 'blur' }]
}

const hasPathGroupData = () => pathGroupDataKeys.some((key) => String(pathGroupForm[key] || '').trim())

function validateStoragePath(_rule, value, callback) {
  if ((pathGroupForm.id || hasPathGroupData()) && !String(value || '').trim()) {
    callback(new Error('填写路径组时请输入原文路径'))
    return
  }
  callback()
}

function assignPathGroup(source = {}) {
  Object.assign(pathGroupForm, createEmptyPathGroup(), source)
  expandedSections.value = ['classification', 'paths']
  pathGroupFormRef.value?.clearValidate()
}

async function fillSourceFileNameFromPath({ force = false, notifySuccess = true, notifyError = true } = {}) {
  if (props.selectedFiles.length) return null
  if (!force && String(props.sourceFileName || '').trim()) return props.sourceFileName
  const scopeId = sourceNameRequestId
  if (props.projectId && loadedProjectId !== props.projectId) await loadFiles()
  if (scopeId !== sourceNameRequestId) return null
  const storagePath = String(pathGroupForm.storage_path || '').trim()
  if (!storagePath) return null
  if (!force && String(props.sourceFileName || '').trim()) return props.sourceFileName
  if (!force && sourceNameRequest && sourceNameRequestPath === storagePath) return sourceNameRequest

  const requestId = ++sourceNameRequestId
  sourceNameRequestPath = storagePath
  sourceNameLoading.value = true
  sourceNameRequest = inspectProjectSourcePath(storagePath)
    .then((response) => {
      if (requestId !== sourceNameRequestId || storagePath !== String(pathGroupForm.storage_path || '').trim()) return null
      if (!force && String(props.sourceFileName || '').trim()) return props.sourceFileName
      emit('update:sourceFileName', response.source_file_name || '')
      if (notifySuccess) {
        ElMessage.success(`已从原文路径读取 ${response.file_count} 个文件名`)
      }
      return response
    })
    .catch((error) => {
      if (requestId !== sourceNameRequestId) return null
      if (notifyError) ElMessage.error(getLocalizedErrorMessage(error, '读取原文路径中的文件名失败'))
      throw error
    })
    .finally(() => {
      if (requestId === sourceNameRequestId) {
        sourceNameLoading.value = false
        sourceNameRequest = null
      }
    })
  return sourceNameRequest
}

function handleSourcePathBlur() {
  if (props.manualSourceExtraction) return
  void fillSourceFileNameFromPath({ notifySuccess: false }).catch(() => {})
}

function handleSourceNameReload() {
  pickerVisible.value = true
}

function applySelectedFiles(files) {
  if (!files.length) return
  // 单选和多选均以第一个选中文件命名，重新选择时同步替换旧名称。
  emit('update:sourceFileName', files[0].name)
  if (files.length === 1) {
    if (files[0].path !== pathGroupForm.storage_path) emit('source-edited', files[0].path)
    pathGroupForm.storage_path = files[0].path
    emit('files-selected', [])
  } else {
    emit('files-selected', files)
  }
}

function acceptSavedSourcePath(path, fileId) {
  // 工作量浮层可能首次创建路径组。保留当前未保存的其余路径和文件属性。
  if (fileId) pathGroupForm.id = fileId
  pathGroupForm.storage_path = path
}

function resetPathGroup() {
  pickerVisible.value = false
  sourceNameRequestId += 1
  sourceNameRequest = null
  sourceNameLoading.value = false
  // 重置时使上一次请求失效，避免关闭或切换订单后回填旧数据。
  fileRequestId += 1
  fileLoadRequest = null
  loadedProjectId = null
  savedCategory = ''
  savedVariant = null
  fileLoading.value = false
  fileLoadError.value = ''
  assignPathGroup()
}

async function loadFiles() {
  if (!props.projectId) {
    resetPathGroup()
    return
  }
  if (fileLoadRequest) return fileLoadRequest

  const projectId = props.projectId
  const requestId = ++fileRequestId
  fileLoading.value = true
  fileLoadError.value = ''
  fileLoadRequest = (async () => {
    try {
      const response = await getProjectFilesByProject(projectId, { skip: 0, limit: 1 })
      if (requestId !== fileRequestId || projectId !== props.projectId) return
      const source=Array.isArray(response) && response.length ? response[0] : {}
      assignPathGroup({...source,storage_path:source.storage_path||props.sourcePath||''})
      savedCategory = source.file_type_secondary || ''
      savedVariant = source.bank_variant || null
      loadedProjectId = projectId
    } catch (error) {
      if (requestId !== fileRequestId || projectId !== props.projectId) return
      fileLoadError.value = getLocalizedErrorMessage(error, '加载项目路径组失败，请重新加载')
    } finally {
      if (requestId === fileRequestId) {
        fileLoading.value = false
        fileLoadRequest = null
      }
    }
  })()
  return fileLoadRequest
}

async function awaitPathGroupReady() {
  if(fileLoadRequest)await fileLoadRequest
  if(fileLoading.value)throw new Error('项目文件正在加载，请稍后保存')
  if(fileLoadError.value)throw new Error('项目文件加载失败，请在“项目文件”中重新加载后保存')
  await nextTick()
}

async function validatePathGroup() {
  if (!canWrite.value) return true
  await awaitPathGroupReady()
  if (!pathGroupForm.id && !hasPathGroupData()) return true
  const valid = await pathGroupFormRef.value?.validate().catch(() => false)
  if (!valid && !expandedSections.value.includes('paths')) {
    expandedSections.value = [...expandedSections.value, 'paths']
  }
  return Boolean(valid)
}

function buildPayload(orderNo) {
  const payload = getPathGroupSnapshot()
  delete payload.id
  payload.file_name = payload.file_name || orderNo || associatedOrderNo.value || '项目文件'
  pathGroupDataKeys.filter((key) => key !== 'storage_path').forEach((key) => {
    if (!payload[key]) payload[key] = null
  })
  // 拆页后的核实与选版已按页组单独保存，保存项目路径时保留原文件的分类和核实记录。
  if (props.splitSource) {
    for (const key of ['file_type', 'file_type_secondary', 'bank_variant', 'certificate']) delete payload[key]
  }
  return payload
}

function getStatusMessage(savedFile, payload) {
  if (savedFile?.project_status === 'feedback_sent_to_client' && payload.feedback_delivery_path) return '，项目状态已更新为“反馈后发客户”'
  if (savedFile?.project_status === 'client_feedback' && payload.project_feedback_path) return '，项目状态已更新为“客户反馈”'
  if (savedFile?.project_status === 'sent_to_client' && payload.client_delivery_path) return '，项目状态已更新为“已发客户”'
  if (savedFile?.project_status === 'translator_returned' && payload.translator_return_path) return '，项目状态已更新为“译员发回”'
  return ''
}

async function savePathGroup(options = {}) {
  if (!canWrite.value) return null
  if (fileSaving.value) return null
  if (!options.snapshot && identitySplit(pathGroupForm.certificate)) {
    ElMessage.warning('本文件包含待拆分的证件页，请使用项目窗口底部的“保存”，一并保存工作量和下级子订单。')
    return null
  }
  await awaitPathGroupReady()
  // 新项目取得 ID 后文件页会重新挂载，恢复保存前已校验的完整路径组。
  if(options.snapshot)assignPathGroup({...options.snapshot,id:pathGroupForm.id||options.snapshot.id})
  if (!pathGroupForm.id && !hasPathGroupData()) return null

  const valid = await validatePathGroup()
  if (!valid) {
    const error = new Error('请在“项目文件”中填写原文路径')
    error.validationFailed = true
    throw error
  }

  const targetProjectId = options.projectId || props.projectId
  const targetOrderNo = options.orderNo || associatedOrderNo.value
  if (!targetProjectId) throw new Error('请先保存项目，再关联路径组')

  if (fileSaving.value) return

  fileSaving.value = true
  try {
    const payload = buildPayload(targetOrderNo)
    const savedFile = pathGroupForm.id
      ? await updateProjectFile(pathGroupForm.id, payload)
      : await createProjectFile({
          translation_project_id: targetProjectId,
          ...payload,
          uploaded_by: localStorage.getItem('user_id') || null
        })
    assignPathGroup(savedFile)
    publishCategory(targetProjectId, savedFile)
    if (savedFile?.project_status) emit('status-change', savedFile.project_status)
    if (!options.silent) {
      ElMessage.success(`路径组保存成功${getStatusMessage(savedFile, payload)}`)
    }
    return savedFile
  } catch (error) {
    if (!options.silent) ElMessage.error(getLocalizedErrorMessage(error, '路径组保存失败'))
    throw error
  } finally {
    fileSaving.value = false
  }
}

async function handlePathGroupDelete() {
  if (!pathGroupForm.id) return
  try {
    await ElMessageBox.confirm('确认清空该项目的整组文件路径吗？', '提示', { type: 'warning' })
    await deleteProjectFile(pathGroupForm.id)
    resetPathGroup()
    publishCategory(props.projectId, null)
    ElMessage.success('路径组已清空')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      ElMessage.error(error?.detail || '清空路径组失败')
    }
  }
}

watch(
  () => [props.projectId, props.active],
  ([projectId, active], previous = []) => {
    const [previousProjectId] = previous
    if (projectId !== previousProjectId) resetPathGroup()
    if (!projectId) return
    // 页签往返保留尚未保存的输入；失败后再次进入仍可重试。
    if ((active || props.sourcePath !== undefined) && loadedProjectId !== projectId && !fileLoading.value) void loadFiles()
  },
  { immediate: true }
)

onBeforeUnmount(() => { fileRequestId += 1; sourceNameRequestId += 1 })

// 两个入口编辑同一个路径组；不另建网络路径字段或在切换页签时重新覆盖。
watch(() => props.sourcePath, value => {
  if (value !== undefined && value !== pathGroupForm.storage_path) pathGroupForm.storage_path = value
}, { immediate: true })
watch(() => pathGroupForm.storage_path, value => {
  if (props.selectedFiles.length) emit('files-selected', [])
  if (props.sourcePath !== undefined && value !== props.sourcePath) emit('update:sourcePath', value || '')
})

let applyingPathDraft = false
watch(() => props.draft, value => {
  if (props.projectId || !value) return
  const restored = { ...createEmptyPathGroup(), ...value, id: null }
  if (JSON.stringify(restored) === JSON.stringify(pathGroupForm)) return
  applyingPathDraft = true
  try { assignPathGroup(restored) } finally { applyingPathDraft = false }
}, { immediate: true, deep: true })
watch(pathGroupForm, value => {
  if (props.projectId || props.draft === undefined || applyingPathDraft) return
  const draft = { ...value, id: null }
  if (JSON.stringify(draft) !== JSON.stringify(props.draft)) emit('update:draft', draft)
}, { deep: true, flush: 'sync' })

watch(
  () => pathGroupForm.translation_domain_level1,
  (value) => {
    if (!value) pathGroupForm.translation_domain_level2 = ''
  }
)

watch(
  () => pathGroupForm.file_type,
  (value) => {
    if (!value) pathGroupForm.file_type_secondary = ''
  }
)

watch(
  () => pathGroupForm.file_attribute_level1,
  (value) => {
    if (!value) {
      pathGroupForm.file_attribute_level2 = ''
      pathGroupForm.file_attribute_level3 = ''
    }
  }
)

watch(
  () => pathGroupForm.file_attribute_level2,
  (value) => {
    if (!value) pathGroupForm.file_attribute_level3 = ''
  }
)

defineExpose({
  acceptSavedSourcePath,
  awaitPathGroupReady,
  getPathGroupSnapshot,
  fileTypes,
  fileLoading,
  fileLoadError,
  fillSourceFileNameFromPath,
  loadFiles,
  resetPathGroup,
  savePathGroup,
  validatePathGroup
})
</script>

<style scoped>
.path-group-panel {
  min-height: 160px;
}

.files-hint {
  margin-bottom: 12px;
}

.files-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 14px;
}

.files-description {
  margin-top: 4px;
  color: #909399;
  font-size: 13px;
}

.path-group-form {
  min-height: 120px;
}

.file-edit-collapse__title {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 12px;
  color: var(--el-text-color-primary);
  font-weight: 600;
}

.file-edit-collapse__hint {
  overflow: hidden;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  font-weight: 400;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-edit-collapse__body {
  padding: 16px 12px 0;
}

:deep(.file-edit-collapse .el-collapse-item__header) {
  height: 48px;
  padding: 0 12px;
  background: var(--el-fill-color-lighter);
}

:deep(.file-edit-collapse .el-collapse-item__content) {
  padding-bottom: 8px;
}

.path-group-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding-top: 16px;
}

@media (max-width: 768px) {
  .file-edit-collapse__hint {
    display: none;
  }
}
</style>
