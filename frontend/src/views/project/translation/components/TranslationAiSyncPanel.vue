<template>
  <div v-loading="loading" class="ai-sync-panel">
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <el-alert v-if="options.message || options.configuration_message" :title="options.message || options.configuration_message" :type="options.available ? 'info' : 'warning'" :closable="false" show-icon />
    <el-alert v-for="(warning, index) in state.defaults?.warnings || []" :key="`language-${index}`" :title="warning" type="warning" :closable="false" show-icon />
    <el-card shadow="never">
      <div class="ai-status"><el-tag :type="!binding ? 'info' : binding.sync_status === 'error' ? 'danger' : 'success'">{{ bindingStatusText }}</el-tag><el-tag v-if="options.sso_enabled" type="success" effect="plain" size="small">单点登录已启用</el-tag><span>最近同步：{{ formatBusinessDateTime(binding?.last_synced_at) }}</span></div>
      <el-alert v-if="!binding && options.configured && options.available !== false && !remoteCandidates.length && !state.remote_candidates_error" :title="`AI 翻译平台中暂未找到单号「${state.defaults?.order_no || ''}」对应的项目，请确认是否需要在 AI 平台新增该任务。`" type="warning" :closable="false" show-icon />
      <template v-if="binding"><p>整体句段翻译进度：{{ remote.translated_segments || 0 }} / {{ remote.total_segments || 0 }}</p><el-progress :percentage="percent(remote.progress)" /></template>
      <div class="ai-actions">
        <el-button v-if="binding?.ai_project_id || options.configured" :loading="launchingSso" type="primary" plain @click="openAiPlatform(binding?.ai_project_id, binding?.ai_project_url)">{{ binding?.ai_project_id ? '前往 AI 平台项目' : '前往 AI 平台' }}</el-button>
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
            <el-button v-if="row.id || row.ai_project_url" link type="primary" class="ai-link" @click="openAiPlatform(row.id, row.ai_project_url)">{{ row.name }}</el-button>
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
            <el-form-item label="源语种" prop="source_language"><ReadonlyField v-if="binding || !canWrite" :model-value="languageName(form.source_language)" source="locked" tooltip="已关联项目的语种不可修改" /><el-select v-else v-model="form.source_language" filterable :clearable="isProofreadTemplate" :placeholder="isProofreadTemplate ? '校对流程可留空' : '请选择源语种'"><el-option v-for="l in languages" :key="l.code" :label="l.name" :value="l.code" /></el-select></el-form-item>
            <el-form-item label="目标语种" prop="target_language"><ReadonlyField v-if="binding || !canWrite" :model-value="languageName(form.target_language)" source="locked" tooltip="已关联项目的语种不可修改" /><el-select v-else v-model="form.target_language" filterable :clearable="isProofreadTemplate" :placeholder="isProofreadTemplate ? '校对流程可留空' : '请选择目标语种'"><el-option v-for="l in languages" :key="l.code" :label="l.name" :value="l.code" /></el-select></el-form-item>
            <el-form-item label="项目流程" prop="workflow_template_id" data-dialog-field-search-aliases="工作流模板,流程模板,流程阶段">
              <ReadonlyField v-if="binding || !canWrite" :model-value="workflowTemplateLabel" source="locked" tooltip="已关联项目的流程不可修改" />
              <el-select v-else v-model="form.workflow_template_id" placeholder="请选择项目流程" @change="onWorkflowTemplateChange">
                <el-option v-for="t in templates" :key="t.id" :label="t.name || t.label || t.id" :value="t.id">
                  <div class="ai-workflow-option">
                    <span>{{ t.name || t.label || t.id }}</span>
                    <span v-if="templateStepSummary(t)" class="ai-workflow-option__steps">{{ templateStepSummary(t) }}</span>
                  </div>
                </el-option>
              </el-select>
            </el-form-item>
            <el-form-item label="访问级别"><el-select v-model="form.access_level"><el-option label="团队" value="team" /><el-option label="私有" value="private" /><el-option label="公开" value="public" /></el-select></el-form-item>
            <div v-if="form.workflow_template_id || form.workflow_steps.length" class="ai-full ai-workflow-box" data-dialog-field-search-label="流程阶段" data-dialog-field-search-aliases="项目流程,项目流程阶段,工作流步骤">
              <div class="ai-workflow-box__head">
                <span class="ai-workflow-box__title">项目流程阶段</span>
                <span v-if="workflowTemplateDescription" class="ai-workflow-box__desc">{{ workflowTemplateDescription }}</span>
              </div>
              <div v-if="binding || !canWrite" class="ai-workflow-readonly">
                <template v-for="(step, idx) in form.workflow_steps" :key="`${step.step_key || idx}-${idx}`">
                  <el-tag size="small" effect="plain">{{ idx + 1 }}. {{ step.name }}</el-tag>
                  <span v-if="idx < form.workflow_steps.length - 1" class="ai-workflow-arrow">→</span>
                </template>
                <span v-if="!form.workflow_steps.length" class="ai-empty-hint">-</span>
              </div>
              <div v-else class="ai-workflow-editor">
                <div v-for="(step, idx) in form.workflow_steps" :key="`${step.step_key || idx}-${idx}`" class="ai-workflow-editor__row">
                  <span class="ai-workflow-editor__index">{{ idx + 1 }}</span>
                  <el-input v-model="step.name" size="small" maxlength="80" :disabled="idx === 0 || isProofreadTemplate" placeholder="请输入阶段名称" />
                  <el-button v-if="idx > 0 && !isProofreadTemplate" type="danger" link size="small" @click="removeWorkflowStep(idx)">删除</el-button>
                </div>
                <div class="ai-workflow-editor__footer">
                  <el-button v-if="!isProofreadTemplate" size="small" plain @click="addWorkflowStep">+ 添加阶段</el-button>
                  <span v-else class="ai-workflow-editor__hint">该校对流程的阶段固定，不可增删修改；源/目标语种可留空或按需填写。</span>
                </div>
              </div>
            </div>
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
    <el-card shadow="never">
      <template #header>
        <div class="ai-files-header">
          <span>AI 平台已有文件（{{ remoteFiles.length }}）</span>
          <div v-if="binding && remoteFiles.length" class="ai-files-actions">
            <el-button v-if="canWrite" size="small" :type="pretranslateConfigOpen ? 'primary' : 'default'" plain @click="pretranslateConfigOpen = !pretranslateConfigOpen">
              {{ pretranslateConfigOpen ? '收起预翻译配置' : '预翻译配置' }}
            </el-button>
            <el-button v-if="canWrite" size="small" type="primary" :loading="pretranslateStarting" :disabled="!writable || !selectedRemoteFiles.length" @click="startPretranslate">
              开始预翻译（{{ selectedRemoteFiles.length }}）
            </el-button>
          </div>
        </div>
      </template>

      <div v-if="pretranslateTasks.length" class="ai-pretranslate-progress">
        <div class="ai-pretranslate-progress__head">
          <strong>预翻译实时进度</strong>
          <span class="ai-pretranslate-progress__summary">{{ pretranslateSummaryText }}</span>
        </div>
        <el-progress v-if="pretranslateRun" :percentage="percent(pretranslateRun.progress)" :status="pretranslateRunStatus" />
        <div class="ai-pretranslate-task-list">
          <div v-for="item in pretranslateTasks" :key="item.id" class="ai-pretranslate-task-item">
            <div class="ai-pretranslate-task-item__top">
              <span class="ai-pretranslate-task-item__name">{{ item.filename || fileNameById(item.file_record_id) }}</span>
              <div class="ai-pretranslate-task-item__meta">
                <el-tag size="small" :type="pretranslateTagType(item.status)">{{ remoteStatusLabel(item.status) }}</el-tag>
                <span v-if="item.total_segments">{{ item.processed_segments || 0 }} / {{ item.total_segments }} 句</span>
                <el-button v-if="canWrite && isPretranslateActive(item.status)" link type="danger" size="small" :loading="cancelingTaskId === item.id" @click="cancelPretranslate(item)">取消</el-button>
              </div>
            </div>
            <el-progress :percentage="percent(item.progress)" :stroke-width="8" :status="item.status === 'failed' ? 'exception' : item.status === 'completed' ? 'success' : undefined" />
            <div v-if="item.message || item.error" class="ai-pretranslate-task-item__msg" :class="{ 'ai-pretranslate-task-item__msg--err': item.status === 'failed' }">{{ item.error || item.message }}</div>
          </div>
        </div>
        <el-alert v-if="pretranslatePollError" :title="pretranslatePollError" type="warning" :closable="false" />
      </div>

      <div v-if="canWrite && binding && remoteFiles.length && pretranslateConfigOpen" class="ai-pretranslate-config">
        <div class="ai-pretranslate-toggles">
          <el-checkbox v-model="pretranslateForm.use_tm">记忆库（TM）预匹配</el-checkbox>
          <el-checkbox v-model="pretranslateForm.use_llm">AI 大模型翻译</el-checkbox>
          <el-checkbox v-model="pretranslateForm.use_term_base">绑定术语库</el-checkbox>
          <el-checkbox v-model="pretranslateForm.use_glossary">启用词汇表（LLM）</el-checkbox>
        </div>
        <div class="ai-grid">
          <template v-if="pretranslateForm.use_tm">
            <el-form-item label="记忆库范围">
              <el-select v-model="pretranslateForm.tm_scope_mode">
                <el-option label="同语种全部记忆库（推荐）" value="language_pair_all" />
                <el-option label="仅所选记忆库" value="selected" />
              </el-select>
            </el-form-item>
            <el-form-item label="TM 匹配阈值">
              <el-input-number v-model="pretranslateForm.tm_threshold" :min="0.5" :max="1" :step="0.05" />
            </el-form-item>
            <el-form-item v-if="pretranslateForm.tm_scope_mode === 'selected'" label="指定记忆库" class="ai-full">
              <el-select v-model="pretranslateForm.tm_collection_ids" multiple filterable clearable placeholder="请选择用于预匹配的记忆库">
                <el-option v-for="c in filteredCollections" :key="c.id" :label="c.name" :value="c.id" />
              </el-select>
            </el-form-item>
            <div class="ai-full ai-pretranslate-subchecks">
              <el-checkbox v-model="pretranslateForm.tm_skip_confirmed">跳过已确认句段</el-checkbox>
              <el-checkbox v-model="pretranslateForm.tm_overwrite_fuzzy">覆盖模糊译文</el-checkbox>
              <el-checkbox v-model="pretranslateForm.tm_auto_confirm_exact">100% 精确匹配自动确认</el-checkbox>
            </div>
          </template>
          <template v-if="pretranslateForm.use_llm">
            <el-form-item label="AI 翻译模型">
              <el-select v-model="pretranslateForm.llm_model" filterable @change="syncLlmProvider">
                <el-option v-for="m in llmModels" :key="m.id" :label="m.name" :value="m.id" />
              </el-select>
            </el-form-item>
            <el-form-item label="翻译范围">
              <el-select v-model="pretranslateForm.llm_scope">
                <el-option label="全部未确认句段（含模糊与无匹配）" value="all" />
                <el-option label="仅无匹配句段" value="none_only" />
                <el-option label="仅模糊匹配句段" value="fuzzy_only" />
                <el-option label="仅空译文句段" value="empty_target_only" />
                <el-option label="全部句段（含 100% 匹配）" value="all_with_exact" />
              </el-select>
            </el-form-item>
            <el-form-item label="翻译单位">
              <el-select v-model="pretranslateForm.llm_translation_unit">
                <el-option label="按段落（上下文更连贯）" value="paragraph" />
                <el-option label="按句段" value="sentence" />
              </el-select>
            </el-form-item>
            <el-form-item label="翻译场景">
              <el-select v-model="pretranslateForm.llm_translation_scenario">
                <el-option label="标准文档翻译" value="standard" />
                <el-option label="多语混排 / 复杂场景" value="mixed" />
              </el-select>
            </el-form-item>
            <el-form-item label="补充翻译指令（选填）" class="ai-full">
              <el-input v-model="pretranslateForm.temporary_prompt" type="textarea" :rows="2" placeholder="可选：补充本次预翻译的语气、术语或格式要求" />
            </el-form-item>
          </template>
          <el-form-item v-if="pretranslateForm.use_term_base" label="选择术语库" class="ai-full">
            <el-select v-model="pretranslateForm.term_base_ids" multiple filterable clearable placeholder="请选择术语库">
              <el-option v-for="t in filteredTermBases" :key="t.id" :label="t.name" :value="t.id" />
            </el-select>
          </el-form-item>
          <el-form-item v-if="pretranslateForm.use_glossary" label="选择词汇表" class="ai-full">
            <el-select v-model="pretranslateForm.glossary_base_ids" multiple filterable clearable placeholder="请选择用于 LLM 的词汇表">
              <el-option v-for="g in glossaryBases" :key="g.id" :label="g.name" :value="g.id" />
            </el-select>
          </el-form-item>
        </div>
      </div>

      <el-table :data="remoteFiles" row-key="id" max-height="340" @selection-change="selectedRemoteFiles = $event">
        <el-table-column v-if="canWrite" type="selection" width="45" />
        <el-table-column prop="filename" label="文件名" min-width="200" show-overflow-tooltip />
        <el-table-column label="语种" min-width="140"><template #default="{ row }">{{ languageName(row.source_language) }} → {{ languageName(row.target_language) }}</template></el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag v-if="activeTaskByFileId[row.id]" size="small" type="primary">预翻译中 {{ percent(activeTaskByFileId[row.id].progress) }}%</el-tag>
            <span v-else>{{ remoteStatusLabel(row.status) }}</span>
          </template>
        </el-table-column>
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
import { getAiSyncOptions, getAiSync, syncAiProject, searchAiRemoteProjects, bindAiProject, uploadAiLocalFiles, uploadAiUncFiles, getAiImportTask, createAiSsoLaunch, startAiPretranslation, getAiPretranslationRun, getAiActivePretranslationTasks, cancelAiPretranslationTask, unbindAiProject } from '@/api/translationAiSync'
const props = defineProps({ projectId: { type: String, required: true }, canWrite: Boolean })
const emit = defineEmits(['changed'])
const state = ref({}), options = ref({}), error = ref(''), loading = ref(false), busy = ref(false), launchingSso = ref(false), expanded = ref(['project']), uploadTab = ref('unc')
const formRef = ref(null), selectedUnc = ref([]), localFiles = ref([]), task = ref(null), pollError = ref('')
const selectedRemoteFiles = ref([]), pretranslateConfigOpen = ref(false), pretranslateStarting = ref(false), cancelingTaskId = ref('')
const pretranslateRun = ref(null), pretranslateTasks = ref([]), pretranslatePollError = ref('')
const candidateSearch = ref(''), searchedCandidates = ref(null), searchingCandidates = ref(false)
const form = reactive({ name: '', source_language: '', target_language: '', deadline: '', workflow_template_id: '', workflow_steps: [], access_level: 'team', translation_guidelines: '' })
const PROOFREAD_WORKFLOW_TEMPLATES = new Set(['proofread', 'proofread_only'])
const WORKFLOW_TEMPLATE_DESCRIPTIONS = {
  translate: '翻译原文并导出译文。',
  translate_review: '先翻译，再审校。',
  translate_review_proofread: '翻译、审校后，对已有句段进行 LLM 校对，无需重新对齐。',
  proofread_only: '导入已有对应关系的 Excel 原文列和译文列，直接校对，无需对齐。',
  proofread: '分别上传原文与译文文档，先确认对齐关系，再进行校对。',
}
const isProofreadTemplate = computed(() => PROOFREAD_WORKFLOW_TEMPLATES.has(form.workflow_template_id))
const cloneWorkflowSteps = steps => Array.isArray(steps) ? steps.map((s, idx) => ({
  step_key: s?.step_key || `step_${idx + 1}`,
  name: String(s?.name || '').trim() || `阶段 ${idx + 1}`,
  step_type: s?.step_type || (idx === 0 ? 'translation' : 'custom'),
})) : []
const templateStepSummary = tpl => Array.isArray(tpl?.steps) && tpl.steps.length ? tpl.steps.map(s => s.name).filter(Boolean).join(' → ') : ''
const currentWorkflowTemplate = computed(() => templates.value.find(t => t.id === form.workflow_template_id) || null)
const workflowTemplateLabel = computed(() => currentWorkflowTemplate.value?.name || currentWorkflowTemplate.value?.label || form.workflow_template_id || '-')
const workflowTemplateDescription = computed(() => WORKFLOW_TEMPLATE_DESCRIPTIONS[form.workflow_template_id] || '')
const workflowSummaryText = computed(() => {
  const steps = form.workflow_steps.map(s => String(s?.name || '').trim()).filter(Boolean).join(' → ')
  const name = workflowTemplateLabel.value
  if (name && name !== '-' && steps) return `${name}（${steps}）`
  return steps || (name !== '-' ? name : '')
})
function applyWorkflowTemplateSteps(templateId) {
  const tpl = templates.value.find(t => t.id === templateId)
  form.workflow_steps = tpl ? cloneWorkflowSteps(tpl.steps) : []
}
function onWorkflowTemplateChange(templateId) {
  applyWorkflowTemplateSteps(templateId)
  formRef.value?.clearValidate?.(['source_language', 'target_language', 'workflow_template_id'])
}
function addWorkflowStep() {
  if (isProofreadTemplate.value) return
  const next = form.workflow_steps.length + 1
  form.workflow_steps.push({ step_key: `step_${next}`, name: `阶段 ${next}`, step_type: 'custom' })
}
function removeWorkflowStep(index) {
  if (index <= 0 || isProofreadTemplate.value) return
  form.workflow_steps.splice(index, 1)
}
const uploadForm = reactive({ document_parse_mode: 'full', target_languages: [], collection_ids: [], term_base_id: '', threshold: 0.75 })
const pretranslateForm = reactive({
  use_tm: true,
  tm_scope_mode: 'language_pair_all',
  tm_collection_ids: [],
  tm_threshold: 0.75,
  tm_skip_confirmed: true,
  tm_overwrite_fuzzy: true,
  tm_auto_confirm_exact: true,
  use_llm: true,
  llm_provider: 'openrouter',
  llm_model: 'google/gemini-4-hydrogen',
  llm_scope: 'all',
  llm_translation_unit: 'paragraph',
  llm_translation_scenario: 'standard',
  use_term_base: false,
  term_base_ids: [],
  use_glossary: false,
  glossary_base_ids: [],
  temporary_prompt: '',
})
const rules = computed(() => ({
  name: [{ required: true, message: '请输入项目名称', trigger: 'blur' }],
  source_language: [
    ...(isProofreadTemplate.value ? [] : [{ required: true, message: '请选择源语种', trigger: 'change' }]),
    {
      validator: (_, value, callback) => {
        if (isProofreadTemplate.value && !value && form.target_language) return callback(new Error('已选目标语种时请同时选择源语种'))
        if (value && form.target_language && value === form.target_language) return callback(new Error('源语种与目标语种不能相同'))
        callback()
      },
      trigger: 'change',
    },
  ],
  target_language: [
    ...(isProofreadTemplate.value ? [] : [{ required: true, message: '请选择目标语种', trigger: 'change' }]),
    {
      validator: (_, value, callback) => {
        if (isProofreadTemplate.value && !value && form.source_language) return callback(new Error('已选源语种时请同时选择目标语种'))
        if (value && form.source_language && value === form.source_language) return callback(new Error('源语种与目标语种不能相同'))
        callback()
      },
      trigger: 'change',
    },
  ],
  workflow_template_id: !binding.value && templates.value.length ? [{ required: true, message: '请选择项目流程', trigger: 'change' }] : [],
  deadline: [{ validator: (_, value, callback) => callback(!value || /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?$/.test(value) ? undefined : new Error('请输入 YYYY-MM-DD HH:mm:ss 格式')), trigger: 'blur' }],
}))
const asList = value => Array.isArray(value) ? value : value?.items || value?.collections || value?.templates || value?.term_bases || []
const binding = computed(() => state.value.binding), remote = computed(() => state.value.remote_project?.project || state.value.remote_project || {})
const remoteCandidates = computed(() => searchedCandidates.value ?? state.value.remote_candidates ?? [])
const remoteFiles = computed(() => asList(state.value.remote_project?.files || remote.value.files || remote.value.documents))
const languages = computed(() => asList(options.value.languages)), templates = computed(() => asList(options.value.workflow_templates)), termBases = computed(() => asList(options.value.term_bases))
const glossaryBases = computed(() => asList(options.value.glossary_bases))
const llmModels = computed(() => asList(options.value.llm_models).length ? asList(options.value.llm_models) : [{ id: 'google/gemini-4-hydrogen', name: 'Gemini 4 Hydrogen（默认）', provider: 'openrouter' }])
const PRETRANSLATE_ACTIVE_STATUSES = new Set(['queued', 'running', 'canceling'])
const isPretranslateActive = status => PRETRANSLATE_ACTIVE_STATUSES.has(String(status || '').toLowerCase())
const activeTaskByFileId = computed(() => {
  const map = {}
  for (const item of pretranslateTasks.value) {
    if (item?.file_record_id && isPretranslateActive(item.status)) map[item.file_record_id] = item
  }
  return map
})
const pretranslateRunStatus = computed(() => {
  const st = String(pretranslateRun.value?.status || '').toLowerCase()
  if (st === 'failed') return 'exception'
  if (st === 'completed') return 'success'
  return undefined
})
const pretranslateSummaryText = computed(() => {
  if (pretranslateRun.value) {
    const r = pretranslateRun.value
    return `${r.message || remoteStatusLabel(r.status)}（已完成 ${r.completed_files || 0} / ${r.total_files || pretranslateTasks.value.length} 个文件）`
  }
  const activeCount = pretranslateTasks.value.filter(item => isPretranslateActive(item.status)).length
  return activeCount ? `当前有 ${activeCount} 个文件正在后台预翻译` : '预翻译任务已结束'
})
const fileNameById = id => remoteFiles.value.find(f => f.id === id)?.filename || id
const pretranslateTagType = status => ({ completed: 'success', failed: 'danger', canceled: 'info', canceling: 'warning', running: 'primary', queued: 'info' }[String(status || '').toLowerCase()] || 'info')
function syncLlmProvider(modelId) {
  const found = llmModels.value.find(m => m.id === modelId)
  pretranslateForm.llm_provider = found?.provider || (String(modelId || '').startsWith('deepseek/') && String(modelId) === 'deepseek/deepseek-chat' ? 'deepseek' : 'openrouter')
}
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
let generation = 0, controller, timer, pretranslateTimer, activeTaskId = '', activePretranslateRunId = '', disposed = false
function stopPolling() { clearTimeout(timer); timer = null }
function stopPretranslatePolling() { clearTimeout(pretranslateTimer); pretranslateTimer = null }
async function loadActivePretranslation() {
  if (!binding.value || !options.value.configured || options.value.available === false) {
    stopPretranslatePolling(); pretranslateRun.value = null; pretranslateTasks.value = []; activePretranslateRunId = ''
    return
  }
  try {
    const res = await getAiActivePretranslationTasks(props.projectId)
    if (disposed) return
    const tasks = Array.isArray(res?.tasks) ? res.tasks : []
    if (tasks.length) {
      pretranslateTasks.value = tasks
      const firstRunId = tasks.find(t => t.run_id)?.run_id || ''
      if (firstRunId) activePretranslateRunId = firstRunId
      schedulePretranslatePoll()
    } else if (!activePretranslateRunId) {
      pretranslateTasks.value = []
      pretranslateRun.value = null
    }
  } catch { /* 非阻塞恢复 */ }
}
function schedulePretranslatePoll() {
  stopPretranslatePolling()
  pretranslateTimer = setTimeout(pollPretranslation, 2000)
}
async function pollPretranslation() {
  const projectId = props.projectId, runId = activePretranslateRunId
  try {
    pretranslatePollError.value = ''
    if (runId) {
      const run = await getAiPretranslationRun(projectId, runId)
      if (disposed || projectId !== props.projectId) return
      pretranslateRun.value = run
      pretranslateTasks.value = Array.isArray(run?.tasks) ? run.tasks : []
      const stillActive = isPretranslateActive(run?.status) || pretranslateTasks.value.some(t => isPretranslateActive(t.status))
      if (stillActive) { schedulePretranslatePoll(); return }
      stopPretranslatePolling(); activePretranslateRunId = ''
      emit('changed'); await refresh(false)
      return
    }
    const res = await getAiActivePretranslationTasks(projectId)
    if (disposed || projectId !== props.projectId) return
    const tasks = Array.isArray(res?.tasks) ? res.tasks : []
    pretranslateTasks.value = tasks
    if (tasks.some(t => isPretranslateActive(t.status))) { schedulePretranslatePoll(); return }
    stopPretranslatePolling()
    emit('changed'); await refresh(false)
  } catch (e) {
    if (!disposed) pretranslatePollError.value = message(e)
  }
}
async function startPretranslate() {
  if (!selectedRemoteFiles.value.length) { ElMessage.warning('请先勾选至少一个文件'); return }
  if (!(pretranslateForm.use_tm || pretranslateForm.use_llm || pretranslateForm.use_term_base || pretranslateForm.use_glossary)) {
    ElMessage.warning('请至少启用一种预翻译方式'); pretranslateConfigOpen.value = true; return
  }
  if (pretranslateForm.use_tm && pretranslateForm.tm_scope_mode === 'selected' && !pretranslateForm.tm_collection_ids.length) {
    ElMessage.warning('请选择用于预匹配的记忆库，或切换为“同语种全部记忆库”'); pretranslateConfigOpen.value = true; return
  }
  if (pretranslateForm.use_term_base && !pretranslateForm.term_base_ids.length) {
    ElMessage.warning('请选择术语库'); pretranslateConfigOpen.value = true; return
  }
  if (pretranslateForm.use_glossary && !pretranslateForm.glossary_base_ids.length) {
    ElMessage.warning('请选择词汇表'); pretranslateConfigOpen.value = true; return
  }
  pretranslateStarting.value = true; error.value = ''; pretranslatePollError.value = ''
  try {
    syncLlmProvider(pretranslateForm.llm_model)
    const payload = {
      ...pretranslateForm,
      file_ids: selectedRemoteFiles.value.map(f => f.id),
      tm_collection_ids: pretranslateForm.tm_scope_mode === 'selected' ? pretranslateForm.tm_collection_ids : [],
      term_base_ids: pretranslateForm.use_term_base ? pretranslateForm.term_base_ids : [],
      glossary_base_ids: pretranslateForm.use_glossary ? pretranslateForm.glossary_base_ids : [],
    }
    const run = await startAiPretranslation(props.projectId, payload)
    pretranslateRun.value = run
    pretranslateTasks.value = Array.isArray(run?.tasks) ? run.tasks : []
    activePretranslateRunId = run?.id || ''
    pretranslateConfigOpen.value = false
    ElMessage.success('已发起预翻译任务，正在实时更新进度')
    schedulePretranslatePoll()
  } catch (e) {
    error.value = message(e)
  } finally {
    pretranslateStarting.value = false
  }
}
async function cancelPretranslate(item) {
  cancelingTaskId.value = item.id
  try {
    await cancelAiPretranslationTask(props.projectId, item.id)
    ElMessage.success('已请求取消该文件预翻译')
    await pollPretranslation()
  } catch (e) {
    error.value = message(e)
  } finally {
    cancelingTaskId.value = ''
  }
}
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
      Object.keys(form).forEach(key => {
        if (key === 'workflow_steps') return
        if (source[key] !== undefined && source[key] !== null) form[key] = source[key]
      })
      form.name ||= defaults.default_name || ''
      form.deadline = source.deadline ? businessDateTimeInputValue(source.deadline) : ''
      if (data.binding) {
        form.workflow_template_id = remote.value.workflow_template_id || ''
        if (Array.isArray(remote.value.workflow_steps) && remote.value.workflow_steps.length) {
          form.workflow_steps = cloneWorkflowSteps(remote.value.workflow_steps)
        } else {
          applyWorkflowTemplateSteps(form.workflow_template_id)
        }
      } else {
        if (!form.workflow_template_id && templates.value.length) {
          const preferred = templates.value.find(t => t.id === 'translate_review') || templates.value.find(t => t.id === 'translate') || templates.value[0]
          form.workflow_template_id = preferred?.id || ''
        }
        applyWorkflowTemplateSteps(form.workflow_template_id)
      }
      uploadForm.target_languages = defaults.target_languages || []
      expanded.value = data.binding ? [] : ['project']
    }
    if (data.binding) void loadActivePretranslation()
  } catch (e) { if (version === generation && e?.code !== 'ERR_CANCELED') error.value = message(e) }
  finally { if (version === generation) loading.value = false }
}
async function projectOptions() {
  if (!(await formRef.value?.validate().catch(() => false))) return null
  let workflowSteps = null
  if (!binding.value && form.workflow_steps.length) {
    for (let i = 0; i < form.workflow_steps.length; i += 1) {
      if (!String(form.workflow_steps[i]?.name || '').trim()) {
        ElMessage.warning(`第 ${i + 1} 个项目流程阶段名称不能为空`)
        return null
      }
    }
    workflowSteps = isProofreadTemplate.value
      ? form.workflow_steps.map((s, idx) => ({ step_key: s.step_key || `step_${idx + 1}`, name: String(s.name).trim(), step_type: s.step_type || 'custom' }))
      : form.workflow_steps.map((s, idx) => ({
          step_key: idx === 0 ? 'translate' : (s.step_key || `step_${idx + 1}`),
          name: idx === 0 ? '翻译' : String(s.name).trim(),
          step_type: idx === 0 ? 'translation' : (s.step_type || 'custom'),
        }))
  }
  return {
    name: form.name,
    source_language: form.source_language || null,
    target_language: form.target_language || null,
    deadline: form.deadline ? form.deadline.replace(' ', 'T') + '+08:00' : null,
    workflow_template_id: form.workflow_template_id || null,
    ...(workflowSteps ? { workflow_steps: workflowSteps } : {}),
    access_level: form.access_level,
    translation_guidelines: form.translation_guidelines,
  }
}
async function confirmCreateIfMissing() {
  if (binding.value || remoteCandidates.value.length) return true
  const orderNo = state.value.defaults?.order_no
  const flowTip = workflowSummaryText.value ? `，项目流程将设为「${workflowSummaryText.value}」` : ''
  const tip = orderNo
    ? `AI 翻译平台中暂未找到单号「${orderNo}」对应的项目${flowTip}。确定要在 AI 平台新增该任务吗？`
    : `AI 翻译平台中暂未找到对应项目${flowTip}。确定要在 AI 平台新增该任务吗？`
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
async function openAiPlatform(aiProjectId = null, fallbackUrl = '') {
  const popup = window.open('about:blank', '_blank')
  if (popup) popup.opener = null
  launchingSso.value = true
  error.value = ''
  try {
    const payload = aiProjectId ? { ai_project_id: aiProjectId } : { target_path: '/projects' }
    const res = await createAiSsoLaunch(payload)
    const targetUrl = res?.launch_url || fallbackUrl
    if (!targetUrl) {
      popup?.close()
      ElMessage.warning('尚未获取到 AI 翻译平台访问地址')
      return
    }
    if (popup && !popup.closed) {
      popup.location.replace(targetUrl)
    } else {
      window.open(targetUrl, '_blank', 'noopener,noreferrer')
    }
  } catch (e) {
    if (fallbackUrl && popup && !popup.closed) {
      popup.location.replace(fallbackUrl)
      ElMessage.warning(`单点登录签发失败（${message(e)}），已为您打开普通页面`)
    } else {
      popup?.close()
      error.value = message(e)
    }
  } finally {
    launchingSso.value = false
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
  try { await unbindAiProject(props.projectId); stopPolling(); task.value = null; activeTaskId = ''; form.workflow_template_id = ''; form.workflow_steps = []; emit('changed'); await refresh(true, false) } catch (e) { error.value = message(e) } finally { busy.value = false }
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
watch(() => props.projectId, () => { stopPolling(); stopPretranslatePolling(); activeTaskId = ''; activePretranslateRunId = ''; task.value = null; pretranslateRun.value = null; pretranslateTasks.value = []; selectedRemoteFiles.value = []; localFiles.value = []; selectedUnc.value = []; candidateSearch.value = ''; searchedCandidates.value = null; form.workflow_template_id = ''; form.workflow_steps = []; void refresh(true) }, { immediate: true })
watch(() => [form.source_language, form.target_language, ...uploadForm.target_languages], () => { uploadForm.collection_ids = uploadForm.collection_ids.filter(id => filteredCollections.value.some(c => c.id === id)); if (uploadForm.term_base_id && !filteredTermBases.value.some(t => t.id === uploadForm.term_base_id)) uploadForm.term_base_id = ''; if (multiTarget.value) { uploadForm.collection_ids = []; uploadForm.term_base_id = '' } })
onBeforeUnmount(() => { disposed = true; generation++; controller?.abort(); stopPolling(); stopPretranslatePolling() })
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
.ai-files-header { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; }
.ai-files-actions { display:flex; flex-wrap:wrap; align-items:center; gap:8px; }
.ai-pretranslate-config { margin-bottom:14px; padding:12px 14px; border:1px solid var(--el-border-color-lighter); border-radius:8px; background:var(--el-fill-color-lighter); }
.ai-pretranslate-toggles,.ai-pretranslate-subchecks { display:flex; flex-wrap:wrap; gap:8px 18px; margin-bottom:10px; }
.ai-pretranslate-progress { margin-bottom:14px; padding:12px 14px; border:1px solid var(--el-color-primary-light-7); border-radius:8px; background:var(--el-color-primary-light-9); display:grid; gap:10px; }
.ai-pretranslate-progress__head { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; font-size:13px; }
.ai-pretranslate-progress__summary { color:var(--el-text-color-secondary); }
.ai-pretranslate-task-list { display:grid; gap:10px; }
.ai-pretranslate-task-item { padding:8px 10px; border-radius:6px; background:#fff; border:1px solid var(--el-border-color-lighter); display:grid; gap:6px; }
.ai-pretranslate-task-item__top { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; font-size:13px; }
.ai-pretranslate-task-item__name { font-weight:500; word-break:break-all; }
.ai-pretranslate-task-item__meta { display:flex; align-items:center; gap:8px; color:var(--el-text-color-secondary); font-size:12px; }
.ai-pretranslate-task-item__msg { font-size:12px; color:var(--el-text-color-secondary); }
.ai-pretranslate-task-item__msg--err { color:var(--el-color-danger); }
.ai-workflow-option { display:flex; align-items:center; justify-content:space-between; gap:12px; width:100%; }
.ai-workflow-option__steps { color:var(--el-text-color-secondary); font-size:12px; }
.ai-workflow-box { margin-bottom:18px; padding:12px 14px; border:1px solid var(--el-border-color-lighter); border-radius:8px; background:var(--el-fill-color-lighter); display:grid; gap:10px; }
.ai-workflow-box__head { display:flex; flex-wrap:wrap; align-items:baseline; gap:6px 12px; }
.ai-workflow-box__title { font-size:13px; font-weight:600; color:var(--el-text-color-primary); }
.ai-workflow-box__desc { font-size:12px; color:var(--el-text-color-secondary); }
.ai-workflow-readonly { display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
.ai-workflow-arrow { color:var(--el-text-color-placeholder); font-size:12px; }
.ai-workflow-editor { display:grid; gap:8px; }
.ai-workflow-editor__row { display:flex; align-items:center; gap:8px; }
.ai-workflow-editor__index { flex:none; width:22px; height:22px; border-radius:50%; background:var(--el-color-primary-light-9); color:var(--el-color-primary); font-size:12px; font-weight:600; display:inline-flex; align-items:center; justify-content:center; }
.ai-workflow-editor__footer { display:flex; align-items:center; gap:10px; padding-top:2px; }
.ai-workflow-editor__hint { font-size:12px; color:var(--el-text-color-secondary); }
@media(max-width:640px) { .ai-grid { grid-template-columns:minmax(0,1fr); } .ai-actions .el-button { margin-left:0; } }
</style>
