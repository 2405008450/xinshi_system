<template>
  <div v-loading="loading" class="ai-sync-panel">
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <el-alert v-if="options.message || options.configuration_message" :title="options.message || options.configuration_message" :type="options.available ? 'info' : 'warning'" :closable="false" show-icon />
    <el-alert v-for="(warning, index) in state.defaults?.warnings || []" :key="`language-${index}`" :title="warning" type="warning" :closable="false" show-icon />
    <el-card shadow="never">
      <div class="ai-status"><el-tag :type="!binding ? 'info' : binding.sync_status === 'error' ? 'danger' : 'success'">{{ bindingStatusText }}</el-tag><span>最近同步：{{ formatBusinessDateTime(binding?.last_synced_at) }}</span></div>
      <el-alert v-if="!binding && options.configured && options.available !== false && !remoteCandidates.length && !state.remote_candidates_error" :title="`AI 翻译平台中暂未找到单号「${state.defaults?.order_no || ''}」对应的项目，请确认是否需要在 AI 平台新增该任务。`" type="warning" :closable="false" show-icon />
      <template v-if="binding"><p>整体句段翻译进度：{{ remote.translated_segments || 0 }} / {{ remote.total_segments || 0 }}</p><el-progress :percentage="percent(remote.progress)" /></template>
      <div class="ai-actions">
        <el-button v-if="binding?.ai_project_url" tag="a" :href="binding.ai_project_url" target="_blank" rel="noopener noreferrer" type="primary" plain>前往 AI 平台</el-button>
        <el-button :disabled="busy" @click="refresh(false)">刷新进度</el-button>
        <el-button v-if="canWrite" :loading="busy" :disabled="!writable" type="primary" @click="saveProject">{{ binding ? '同步项目变更' : (remoteCandidates.length ? '仍要新建任务' : '在 AI 平台新建任务') }}</el-button>
        <el-button v-if="canWrite && binding" :disabled="busy" type="danger" plain @click="unbind">解除关联</el-button>
      </div>
      <el-alert v-if="state.remote_error || binding?.last_sync_error" :title="state.remote_error || binding.last_sync_error" type="warning" :closable="false" />
    </el-card>
    <el-card v-if="!binding && options.configured && options.available !== false" shadow="never">
      <template #header>
        <div class="ai-candidate-header">
          <span>AI 平台已有项目（按单号匹配）</span>
          <div class="ai-candidate-search">
            <el-input v-model="candidateSearch" size="small" clearable placeholder="输入单号或项目名称搜索" @keyup.enter="searchCandidates" />
            <el-button size="small" :loading="searchingCandidates" @click="searchCandidates">搜索</el-button>
          </div>
        </div>
      </template>
      <el-alert v-if="state.remote_candidates_error" :title="state.remote_candidates_error" type="warning" :closable="false" />
      <el-alert v-else-if="remoteCandidates.length" title="检测到 AI 翻译平台已存在相关项目，建议直接点击「关联此项目」，避免重复生成草稿。" type="info" :closable="false" show-icon />
      <el-table v-if="remoteCandidates.length" :data="remoteCandidates" max-height="260" size="small">
        <el-table-column label="项目名称" min-width="200" show-overflow-tooltip>
          <template #default="{ row }">
            <a v-if="row.ai_project_url" :href="row.ai_project_url" target="_blank" rel="noopener noreferrer" class="ai-link">{{ row.name }}</a>
            <span v-else>{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90"><template #default="{ row }">{{ remoteStatusLabel(row.status) }}</template></el-table-column>
        <el-table-column label="进度" width="80"><template #default="{ row }">{{ percent(row.progress) }}%</template></el-table-column>
        <el-table-column prop="file_count" label="文件数" width="75" />
        <el-table-column prop="creator" label="创建人" width="110" show-overflow-tooltip />
        <el-table-column v-if="canWrite" label="操作" width="110" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link size="small" :loading="busy" @click="bindRemote(row)">关联此项目</el-button>
          </template>
        </el-table-column>
      </el-table>
      <p v-else class="ai-empty-hint">暂未匹配到 AI 平台已有项目，可修改关键词搜索或点击上方「在 AI 平台新建任务」创建。</p>
    </el-card>
    <el-collapse v-model="expanded">
      <el-collapse-item title="项目基础信息" name="project">
        <AppForm ref="formRef" :model="form" :rules="rules" label-position="top" :disabled="!canWrite || busy">
          <div class="ai-grid">
            <el-form-item label="AI 项目名称" prop="name"><el-input v-model="form.name" maxlength="255" /></el-form-item>
            <el-form-item label="截止时间（UTC+8）" prop="deadline"><el-input v-model="form.deadline" placeholder="YYYY-MM-DD HH:mm:ss" /></el-form-item>
            <el-form-item label="源语种" prop="source_language"><ReadonlyField v-if="binding || !canWrite" :model-value="languageName(form.source_language)" source="locked" tooltip="已关联项目的语种不可修改" /><el-select v-else v-model="form.source_language" filterable><el-option v-for="l in languages" :key="l.code" :label="l.name" :value="l.code" /></el-select></el-form-item>
            <el-form-item label="目标语种" prop="target_language"><ReadonlyField v-if="binding || !canWrite" :model-value="languageName(form.target_language)" source="locked" tooltip="已关联项目的语种不可修改" /><el-select v-else v-model="form.target_language" filterable><el-option v-for="l in languages" :key="l.code" :label="l.name" :value="l.code" /></el-select></el-form-item>
            <el-form-item label="工作流模板"><el-select v-model="form.workflow_template_id" clearable :disabled="!!binding"><el-option v-for="t in templates" :key="t.id" :label="t.name || t.label || t.id" :value="t.id" /></el-select></el-form-item>
            <el-form-item label="访问级别"><el-select v-model="form.access_level"><el-option label="团队" value="team" /><el-option label="私有" value="private" /><el-option label="公开" value="public" /></el-select></el-form-item>
            <el-form-item label="翻译规范" class="ai-full"><el-input v-model="form.translation_guidelines" type="textarea" :rows="4" /></el-form-item>
          </div>
        </AppForm>
      </el-collapse-item>
    </el-collapse>
    <el-card v-if="canWrite" shadow="never">
      <template #header>文件上传</template>
      <el-tabs v-model="uploadTab">
        <el-tab-pane label="从共享路径推送" name="unc">
          <el-alert v-for="(message, i) in state.unc_errors || []" :key="i" :title="String(message)" type="warning" :closable="false" />
          <el-table :data="state.unc_files || []" row-key="path" max-height="280" @selection-change="selectedUnc = $event">
            <el-table-column type="selection" width="45" :selectable="file => file.selectable !== false" />
            <el-table-column prop="name" label="文件名" min-width="200" show-overflow-tooltip />
            <el-table-column label="大小" width="100"><template #default="{ row }">{{ sizeLabel(row.size) }}</template></el-table-column>
            <el-table-column label="提示" min-width="150"><template #default="{ row }"><el-tag v-if="duplicate(row.name)" type="warning">AI 平台已有同名文件</el-tag><span v-else>{{ row.reason || '-' }}</span></template></el-table-column>
          </el-table>
          <el-button type="primary" :loading="busy" :disabled="!writable || !selectedUnc.length" @click="upload('unc')">推送所选文件（{{ selectedUnc.length }}）</el-button>
        </el-tab-pane>
        <el-tab-pane label="上传本地文件" name="local">
          <el-upload v-model:file-list="localFiles" drag multiple :auto-upload="false" :disabled="!writable || busy"><div>拖拽文件到这里，或点击选择多个文件</div></el-upload>
          <p v-if="localFiles.some(file => duplicate(file.name))" class="ai-warning">所选文件中存在 AI 平台已有的同名文件，请确认后上传。</p>
          <el-button type="primary" :loading="busy" :disabled="!writable || !localFiles.length" @click="upload('local')">上传所选文件（{{ localFiles.length }}）</el-button>
        </el-tab-pane>
      </el-tabs>
      <el-collapse><el-collapse-item title="上传可选参数" name="upload-options">
        <div class="ai-grid">
          <el-form-item label="解析模式"><el-select v-model="uploadForm.document_parse_mode" :disabled="busy"><el-option v-for="mode in parseModes" :key="mode.value" :label="mode.label" :value="mode.value" /></el-select></el-form-item>
          <el-form-item label="多目标语种"><el-select v-model="uploadForm.target_languages" multiple filterable :disabled="busy"><el-option v-for="l in languages" :key="l.code" :label="l.name" :value="l.code" /></el-select></el-form-item>
          <el-form-item label="翻译记忆库"><el-select v-model="uploadForm.collection_ids" multiple clearable :disabled="busy || multiTarget"><el-option v-for="c in filteredCollections" :key="c.id" :label="c.name" :value="c.id" /></el-select></el-form-item>
          <el-form-item label="术语库"><el-select v-model="uploadForm.term_base_id" clearable :disabled="busy || multiTarget"><el-option v-for="t in filteredTermBases" :key="t.id" :label="t.name" :value="t.id" /></el-select></el-form-item>
          <el-form-item label="记忆匹配阈值"><el-input-number v-model="uploadForm.threshold" :min="0" :max="1" :step="0.05" :disabled="busy" /></el-form-item>
        </div>
        <p v-if="multiTarget">多目标上传不使用记忆库和术语库。</p>
      </el-collapse-item></el-collapse>
      <div v-if="task"><p>解析任务：{{ task.message || task.status }}</p><el-progress :percentage="percent(task.progress)" :status="task.status === 'failed' ? 'exception' : undefined" /><el-button v-if="pollError" @click="resumePolling">重试查询进度</el-button><el-alert v-if="pollError" :title="pollError" type="warning" :closable="false" /></div>
    </el-card>
    <el-card shadow="never"><template #header>AI 平台已有文件</template>
      <el-table :data="remoteFiles" max-height="340">
        <el-table-column prop="filename" label="文件名" min-width="220" show-overflow-tooltip />
        <el-table-column label="语种" min-width="150"><template #default="{ row }">{{ languageName(row.source_language) }} → {{ languageName(row.target_language) }}</template></el-table-column>
        <el-table-column label="状态" width="110"><template #default="{ row }">{{ remoteStatusLabel(row.status) }}</template></el-table-column>
        <el-table-column label="句段翻译进度" min-width="180"><template #default="{ row }"><el-progress :percentage="percent(row.progress)" /><span>{{ row.translated_segments || 0 }} / {{ row.total_segments || 0 }}</span></template></el-table-column>
      </el-table>
    </el-card>
  </div>
</template>
<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import { formatBusinessDateTime, businessDateTimeInputValue } from '@/utils/dateTime'
import { getAiSyncOptions, getAiSync, syncAiProject, searchAiRemoteProjects, bindAiProject, uploadAiLocalFiles, uploadAiUncFiles, getAiImportTask, unbindAiProject } from '@/api/translationAiSync'
const props = defineProps({ projectId: { type: String, required: true }, canWrite: Boolean })
const emit = defineEmits(['changed'])
const state = ref({}), options = ref({}), error = ref(''), loading = ref(false), busy = ref(false), expanded = ref(['project']), uploadTab = ref('unc')
const formRef = ref(null), selectedUnc = ref([]), localFiles = ref([]), task = ref(null), pollError = ref('')
const candidateSearch = ref(''), searchedCandidates = ref(null), searchingCandidates = ref(false)
const form = reactive({ name: '', source_language: '', target_language: '', deadline: '', workflow_template_id: '', access_level: 'team', translation_guidelines: '' })
const uploadForm = reactive({ document_parse_mode: 'full', target_languages: [], collection_ids: [], term_base_id: '', threshold: 0.75 })
const rules = { name: [{ required: true, message: '请输入项目名称', trigger: 'blur' }], source_language: [{ required: true, message: '请选择源语种', trigger: 'change' }], target_language: [{ required: true, message: '请选择目标语种', trigger: 'change' }], deadline: [{ validator: (_, value, callback) => callback(!value || /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?$/.test(value) ? undefined : new Error('请输入 YYYY-MM-DD HH:mm:ss 格式')), trigger: 'blur' }] }
const asList = value => Array.isArray(value) ? value : value?.items || value?.collections || value?.templates || value?.term_bases || []
const binding = computed(() => state.value.binding), remote = computed(() => state.value.remote_project?.project || state.value.remote_project || {})
const remoteCandidates = computed(() => searchedCandidates.value ?? state.value.remote_candidates ?? [])
const remoteFiles = computed(() => asList(state.value.remote_project?.files || remote.value.files || remote.value.documents))
const languages = computed(() => asList(options.value.languages)), templates = computed(() => asList(options.value.workflow_templates)), termBases = computed(() => asList(options.value.term_bases))
const writable = computed(() => props.canWrite && options.value.configured && options.value.available !== false)
const multiTarget = computed(() => uploadForm.target_languages.length > 1)
const filteredTermBases = computed(() => termBases.value.filter(t => (!t.source_language || t.source_language === form.source_language) && (!t.target_language || t.target_language === (uploadForm.target_languages[0] || form.target_language))))
const filteredCollections = computed(() => asList(options.value.collections).filter(c => (!c.source_language || c.source_language === form.source_language) && (!c.target_language || c.target_language === (uploadForm.target_languages[0] || form.target_language))))
const parseModes = computed(() => {
  const modes = (options.value.upload_capabilities?.document_parse_modes || options.value.upload_capabilities?.parse_modes)
  return Array.isArray(modes) && modes.length ? modes.map(m => typeof m === 'string' ? { value: m, label: m } : { value: m.value || m.mode || m.code || m.id, label: m.label || m.name || m.value }) : [{ value: 'full', label: '完整解析' }]
})
const percent = value => Math.min(100, Math.max(0, Number(value) || 0))
const remoteStatusLabel = status => ({
  draft: '草稿',
  pending: '排队中',
  queued: '排队中',
  waiting: '等待中',
  parsing: '解析中',
  importing: '导入中',
  processing: '处理中',
  in_progress: '处理中',
  translating: '翻译中',
  review: '审校中',
  reviewing: '审校中',
  completed: '已完成',
  done: '已完成',
  finished: '已完成',
  success: '已完成',
  succeeded: '已完成',
  failed: '失败',
  error: '异常',
  canceled: '已取消',
  cancelled: '已取消',
  archived: '已归档',
  synced: '已同步',
}[String(status || '').toLowerCase()] || status || '-')
const bindingStatusText = computed(() => {
  if (!binding.value) return '尚未关联 AI 翻译平台'
  if (binding.value.sync_status === 'error') return '同步异常'
  return remote.value.status ? `已同步 · ${remoteStatusLabel(remote.value.status)}` : '已同步'
})
const isConflictError = e => (e?.response?.status ?? e?.status) === 409
const languageName = code => languages.value.find(l => l.code === code)?.name || code || '-'
const sizeLabel = size => size >= 1048576 ? `${(size / 1048576).toFixed(1)} MB` : `${Math.ceil((size || 0) / 1024)} KB`
const duplicate = name => remoteFiles.value.some(file => file.filename?.toLocaleLowerCase() === name?.toLocaleLowerCase())
const message = e => typeof e?.detail === 'string' ? e.detail : e?.message || '操作失败，请稍后重试'
let generation = 0, controller, timer, activeTaskId = '', disposed = false
function stopPolling() { clearTimeout(timer); timer = null }
async function refresh(prefill = false, autoBind = true) {
  const version = ++generation
  controller?.abort(); controller = new AbortController(); loading.value = true; error.value = ''
  try {
    const [settings, data] = await Promise.all([
      getAiSyncOptions({ signal: controller.signal }),
      getAiSync(props.projectId, { signal: controller.signal, params: autoBind ? undefined : { auto_bind: false } }),
    ])
    if (version !== generation) return
    if (!state.value.binding && data.binding) expanded.value = []
    options.value = settings; state.value = data; searchedCandidates.value = null
    if (prefill) {
      const defaults = data.defaults || {}, source = data.binding ? { ...defaults, ...remote.value, ...data.binding, name: remote.value.name || data.binding.ai_project_name } : defaults
      Object.keys(form).forEach(key => { if (source[key] !== undefined && source[key] !== null) form[key] = source[key] })
      form.name ||= defaults.default_name || ''
      form.deadline = source.deadline ? businessDateTimeInputValue(source.deadline) : ''
      if (!form.workflow_template_id && templates.value.length) {
        const preferred = templates.value.find(t => t.id === 'translate_review') || templates.value.find(t => t.id === 'translate') || templates.value[0]
        form.workflow_template_id = preferred?.id || ''
      }
      uploadForm.target_languages = defaults.target_languages || []
      expanded.value = data.binding ? [] : ['project']
    }
  } catch (e) { if (version === generation && e?.code !== 'ERR_CANCELED') error.value = message(e) }
  finally { if (version === generation) loading.value = false }
}
async function projectOptions() {
  if (!(await formRef.value?.validate().catch(() => false))) return null
  return { ...form, deadline: form.deadline ? form.deadline.replace(' ', 'T') + '+08:00' : null, workflow_template_id: form.workflow_template_id || null }
}
async function confirmCreateIfMissing() {
  if (binding.value || remoteCandidates.value.length) return true
  const orderNo = state.value.defaults?.order_no
  const tip = orderNo ? `AI 翻译平台中暂未找到单号「${orderNo}」对应的项目，确定要在 AI 平台新增该任务吗？` : 'AI 翻译平台中暂未找到对应项目，确定要在 AI 平台新增该任务吗？'
  try {
    await ElMessageBox.confirm(tip, '新增 AI 平台任务', {
      confirmButtonText: '确认新增',
      cancelButtonText: '取消',
      type: 'info',
    })
    return true
  } catch {
    return false
  }
}
async function confirmForceCreate(err) {
  try {
    await ElMessageBox.confirm(`${message(err)}。是否仍要新建一个草稿项目？`, '检测到 AI 平台已有项目', {
      confirmButtonText: '仍要新建',
      cancelButtonText: '取消，去关联已有项目',
      type: 'warning',
    })
    return true
  } catch {
    return false
  }
}
async function searchCandidates() {
  searchingCandidates.value = true; error.value = ''
  try { const res = await searchAiRemoteProjects(props.projectId, candidateSearch.value.trim()); searchedCandidates.value = res.items || [] }
  catch (e) { error.value = message(e) }
  finally { searchingCandidates.value = false }
}
async function bindRemote(row) {
  busy.value = true; error.value = ''
  try { await bindAiProject(props.projectId, row.id); ElMessage.success(`已关联项目：${row.name}`); emit('changed'); await refresh(true) }
  catch (e) { error.value = message(e) }
  finally { busy.value = false }
}
async function saveProject() {
  const data = await projectOptions(); if (!data) return
  if (!(await confirmCreateIfMissing())) return
  busy.value = true; error.value = ''
  try { await syncAiProject(props.projectId, data); ElMessage.success('项目已同步'); emit('changed'); await refresh(true) }
  catch (e) {
    if (!binding.value && isConflictError(e) && await confirmForceCreate(e)) {
      try { await syncAiProject(props.projectId, { ...data, force_create: true }); ElMessage.success('项目已同步'); emit('changed'); await refresh(true); return }
      catch (err2) { error.value = message(err2) }
    } else { error.value = message(e) }
  } finally { busy.value = false }
}
async function unbind() {
  try { await ElMessageBox.confirm('仅解除本系统关联，AI 平台项目和文件将保留。', '解除关联', { type: 'warning' }) } catch { return }
  busy.value = true
  try { await unbindAiProject(props.projectId); stopPolling(); task.value = null; activeTaskId = ''; emit('changed'); await refresh(true, false) } catch (e) { error.value = message(e) } finally { busy.value = false }
}
async function upload(source, forceCreate = false) {
  const data = await projectOptions(); if (!data) return
  if (source === 'unc' ? !selectedUnc.value.length : !localFiles.value.length) return
  if (!forceCreate && !(await confirmCreateIfMissing())) return
  busy.value = true; error.value = ''
  try {
    const projectOpts = forceCreate ? { ...data, force_create: true } : data
    const params = { ...uploadForm, source_language: form.source_language, target_language: form.target_language, collection_ids: multiTarget.value ? [] : uploadForm.collection_ids, term_base_id: multiTarget.value ? null : uploadForm.term_base_id || null }
    const result = source === 'unc' ? await uploadAiUncFiles(props.projectId, { ...params, project_options: projectOpts, file_names: selectedUnc.value.map(f => f.name), files: selectedUnc.value.map(f => f.path) }) : await uploadAiLocalFiles(props.projectId, localFiles.value.map(f => f.raw), params, projectOpts)
    if (source === 'local') localFiles.value = []
    selectedUnc.value = []; activeTaskId = result.task_id; emit('changed'); await refresh(false)
    if (activeTaskId) { task.value = { status: 'queued', progress: 0 }; resumePolling() } else ElMessage.success('文件已推送')
  } catch (e) {
    if (!forceCreate && !binding.value && isConflictError(e) && await confirmForceCreate(e)) {
      busy.value = false
      return upload(source, true)
    }
    error.value = message(e)
  } finally { busy.value = false }
}
async function poll() {
  const id = activeTaskId, projectId = props.projectId
  try {
    const result = await getAiImportTask(id)
    if (disposed || id !== activeTaskId || projectId !== props.projectId) return
    task.value = result; pollError.value = ''
    if (['completed', 'success', 'succeeded', 'failed', 'error', 'canceled', 'cancelled'].includes(result.status)) {
      stopPolling(); if (['failed', 'error'].includes(result.status)) error.value = result.error || result.message || '文件解析失败'
      emit('changed'); await refresh(false); return
    }
    timer = setTimeout(poll, 1800)
  } catch (e) { if (!disposed) pollError.value = message(e) }
}
function resumePolling() { stopPolling(); pollError.value = ''; if (activeTaskId) void poll() }
watch(() => props.projectId, () => { stopPolling(); activeTaskId = ''; task.value = null; localFiles.value = []; selectedUnc.value = []; candidateSearch.value = ''; searchedCandidates.value = null; void refresh(true) }, { immediate: true })
watch(() => [form.source_language, form.target_language, ...uploadForm.target_languages], () => { uploadForm.collection_ids = uploadForm.collection_ids.filter(id => filteredCollections.value.some(c => c.id === id)); if (uploadForm.term_base_id && !filteredTermBases.value.some(t => t.id === uploadForm.term_base_id)) uploadForm.term_base_id = ''; if (multiTarget.value) { uploadForm.collection_ids = []; uploadForm.term_base_id = '' } })
onBeforeUnmount(() => { disposed = true; generation++; controller?.abort(); stopPolling() })
</script>
<style scoped>
.ai-sync-panel { display:grid; gap:16px; min-width:0; }
.ai-status,.ai-actions { display:flex; flex-wrap:wrap; align-items:center; gap:12px; }
.ai-status span { color:var(--el-text-color-secondary); font-size:13px; }
.ai-actions { margin-top:16px; }
.ai-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:0 16px; }
.ai-grid .el-select { width:100%; }
.ai-full { grid-column:1/-1; }
.ai-warning { color:var(--el-color-warning); }
.ai-sync-panel .el-alert { margin:0 0 10px; }
.ai-sync-panel .el-table + .el-button { margin-top:12px; }
.ai-candidate-header { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; }
.ai-candidate-search { display:flex; align-items:center; gap:8px; width:min(320px, 100%); }
.ai-link { color:var(--el-color-primary); text-decoration:none; }
.ai-link:hover { text-decoration:underline; }
.ai-empty-hint { margin:0; color:var(--el-text-color-secondary); font-size:13px; }
@media(max-width:640px) { .ai-grid { grid-template-columns:minmax(0,1fr); } .ai-actions .el-button { margin-left:0; } }
</style>
