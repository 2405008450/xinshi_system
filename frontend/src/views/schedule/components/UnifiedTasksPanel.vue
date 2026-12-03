<template>
  <div class="unified-tasks-panel">
    <el-radio-group v-if="!fixedSource" v-model="sourceFilter" size="small" class="source-filter" data-auto-draft="off">
      <el-radio-button value="all">全部（{{ visibleTaskCount }}）</el-radio-button>
      <el-radio-button value="project">项目任务（{{ projectTotalCount }}）</el-radio-button>
      <el-radio-button value="non_project">非项目任务（{{ openNonProjectItems.length }}）</el-radio-button>
    </el-radio-group>

    <section v-if="sourceFilter !== 'non_project'">
      <div v-if="sourceFilter === 'all'" class="subsection-title">项目任务</div>
      <MyTasksPanel
        :active="active"
        :current-user-name="currentUserName"
        :tasks-list="projectItems"
        @visible-count-change="projectVisibleCount = $event"
        @total-count-change="projectTotalCount = $event"
        @open-chat="$emit('open-chat', $event)"
        @open-project="$emit('open-project', $event)"
        @open-manuscript="$emit('open-manuscript', $event)"
        @record-work="openWorkEntry"
        @refresh="$emit('refresh')"
      />
    </section>

    <section v-if="sourceFilter !== 'project'" class="non-project-section">
      <div class="non-project-toolbar">
        <div v-if="sourceFilter === 'all'" class="subsection-title">非项目任务</div>
        <div class="toolbar-actions" data-auto-draft="off">
          <span class="non-project-result">筛选结果 {{ filteredNonProjectItems.length }} 条</span>
          <el-select v-model="nonProjectStatusFilter" size="small" style="width: 120px" @change="runNonProjectSearch">
            <el-option label="进行中" value="open" />
            <el-option label="已完成" value="completed" />
            <el-option label="已取消" value="cancelled" />
            <el-option label="全部状态" value="all" />
          </el-select>
          <el-input
            v-model="keywordDraft"
            size="small"
            clearable
            placeholder="搜索任务名称、具体任务、类型或安排人"
            style="width: 220px"
            @input="onNonProjectKeywordInput"
            @keyup.enter="runNonProjectSearch"
            @clear="runNonProjectSearch"
          />
          <el-button size="small" type="primary" @click="runNonProjectSearch">查询</el-button>
          <el-button size="small" @click="resetNonProjectSearch">重置</el-button>
          <el-button size="small" plain @click="openRecurrenceDialog">周期任务</el-button>
          <el-button size="small" type="primary" @click="openCreateTask(false)">添加个人任务</el-button>
          <el-button v-if="canAssign" size="small" type="success" plain @click="openCreateTask(true)">分配非项目任务</el-button>
        </div>
      </div>

      <div v-if="filteredNonProjectItems.length" class="non-project-pagination non-project-pagination--top">
        <el-pagination
          v-model:current-page="nonProjectPage"
          v-model:page-size="nonProjectPageSize"
          :page-sizes="PAGE_SIZE_OPTIONS"
          :total="filteredNonProjectItems.length"
          layout="total, sizes, prev, pager, next"
          size="small"
          background
          @size-change="handleNonProjectPageSizeChange"
        />
      </div>

      <el-table
        v-if="filteredNonProjectItems.length"
        :data="pagedNonProjectItems"
        border
        size="small"
        class="workbench-data-table non-project-table"
        :row-class-name="nonProjectRowClassName"
      >
        <el-table-column prop="task_type" label="任务类型" width="120" />
        <el-table-column prop="task_name" label="任务名称" min-width="260"><template #default="{row}"><strong>{{row.task_name}}</strong><div class="non-project-specific-task" :title="row.specific_task||''">具体任务：{{row.specific_task||'-'}}</div></template></el-table-column>
        <el-table-column prop="assigner_name" label="安排人" width="120" />
        <el-table-column prop="assignee_name" label="执行人" width="120" />
        <el-table-column label="安排时间" width="165">
          <template #default="{ row }">{{ formatDateTime(row.assigned_at) }}</template>
        </el-table-column>
        <el-table-column label="预定完成时间" width="168">
          <template #default="{ row }">
            <DeadlineHintCell :deadline="row.planned_completion_at" :status="row.status" mode="task" />
          </template>
        </el-table-column>
        <el-table-column label="实际完成时间" width="165">
          <template #default="{ row }">{{ formatDateTime(row.actual_completion_at) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="STATUS_TYPE[row.status] || 'info'" size="small">
              {{ STATUS_LABEL[row.status] || row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.remark || '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="255" fixed="right">
          <template #default="{ row }">
            <el-button v-if="hasAction(row, 'start')" type="primary" link size="small" @click="runAction(row, 'start')">开始</el-button>
            <el-button v-if="hasAction(row, 'work_entry')" type="success" link size="small" @click="openWorkEntry(row)">记进展</el-button>
            <el-button v-if="hasAction(row, 'complete')" type="success" link size="small" @click="runAction(row, 'complete')">完成</el-button>
            <el-button v-if="hasAction(row, 'reopen')" type="warning" link size="small" @click="runAction(row, 'reopen')">重新打开</el-button>
            <el-button v-if="hasAction(row, 'edit')" type="primary" link size="small" @click="openEditTask(row)">编辑</el-button>
            <el-button v-if="hasAction(row, 'cancel')" type="danger" link size="small" @click="runAction(row, 'cancel')">取消</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="filteredNonProjectItems.length" class="non-project-pagination">
        <el-pagination
          v-model:current-page="nonProjectPage"
          v-model:page-size="nonProjectPageSize"
          :page-sizes="PAGE_SIZE_OPTIONS"
          :total="filteredNonProjectItems.length"
          layout="total, sizes, prev, pager, next, jumper"
          size="small"
          background
          @size-change="handleNonProjectPageSizeChange"
        />
      </div>
      <el-empty v-else class="compact-empty" description="暂无非项目任务" :image-size="56" />
    </section>

    <DraggableFormDialog v-model="taskDialogVisible" class="non-project-task-dialog" top="5vh" :title="taskDialogTitle" width="640px" destroy-on-close>
      <template #header><DialogFieldSearchHeader ref="taskFieldSearchRef" v-model="taskFieldSearchKeyword" :title="taskDialogTitle" :fetch-suggestions="fetchTaskFieldSuggestions" @select="locateTaskField" @clear="clearTaskFieldSearch" /></template>
      <div ref="taskBody">
      <AppForm ref="taskFormRef" :model="taskForm" :rules="taskRules" label-width="110px">
        <el-form-item label="任务类型" prop="task_type">
          <el-select v-model="taskForm.task_type" style="width: 100%">
            <el-option v-for="type in TASK_TYPES" :key="type" :label="type" :value="type" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="taskForm.task_type === '自定义'" label="自定义类型" prop="custom_task_type" :rules="[{required:true,whitespace:true,message:'请输入自定义类型',trigger:'blur'}]">
          <el-input
            v-model="taskForm.custom_task_type"
            maxlength="50"
            show-word-limit
            placeholder="请输入具体任务类型"
          />
        </el-form-item>
        <el-form-item label="任务名称" prop="task_name">
          <el-input v-model="taskForm.task_name" maxlength="255" show-word-limit />
        </el-form-item>
        <el-form-item label="具体任务" prop="specific_task"><el-input v-model="taskForm.specific_task" type="textarea" :rows="4" maxlength="10000" show-word-limit placeholder="填写需要执行的具体内容" /></el-form-item>
        <el-form-item v-if="assigning || (editingTask && canAssign)" label="执行人" prop="assignee_id">
          <el-select v-model="taskForm.assignee_id" filterable style="width: 100%">
            <el-option
              v-for="user in users"
              :key="user.id"
              :label="user.is_on_leave ? `${user.full_name || user.username}（请假至 ${formatDateTime(user.leave_end)}）` : (user.full_name || user.username)"
              :value="user.id"
              :disabled="user.is_on_leave"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-else label="执行人">
          <ReadonlyField :model-value="currentDisplayName" source="auto" />
        </el-form-item>
        <el-form-item label="安排人">
          <ReadonlyField :model-value="taskAssignerDisplay" source="auto" />
        </el-form-item>
        <el-form-item label="安排时间">
          <ReadonlyField :model-value="taskAssignedAtDisplay" source="auto" />
        </el-form-item>
        <el-form-item v-if="!editingTask" label="任务周期">
          <el-select v-model="taskForm.frequency" style="width: 100%">
            <el-option label="一次性" value="once" />
            <el-option label="每日" value="daily" />
            <el-option label="工作日" value="workday" />
            <el-option label="每周" value="weekly" />
            <el-option label="每月" value="monthly" />
          </el-select>
        </el-form-item>
        <template v-if="!editingTask && taskForm.frequency !== 'once'">
          <el-form-item label="开始日期">
            <el-date-picker v-model="taskForm.start_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
          </el-form-item>
          <el-form-item label="结束日期">
            <el-date-picker v-model="taskForm.end_date" type="date" value-format="YYYY-MM-DD" clearable style="width: 100%" />
          </el-form-item>
          <el-form-item label="默认截止时间">
            <el-time-picker v-model="taskForm.default_due_time" format="HH:mm" value-format="HH:mm:ss" clearable style="width: 100%" />
          </el-form-item>
        </template>
        <el-form-item v-else label="预定完成时间">
          <el-date-picker
            v-model="taskForm.planned_completion_at"
            type="datetime"
            value-format="YYYY-MM-DDTHH:mm:ss"
            clearable
            style="width: 100%"
            format="YYYY-MM-DD HH:mm"
            time-format="HH:mm"
            :show-now="true"
            :show-confirm="true"
            :show-footer="true"
          />
        </el-form-item>
        <el-form-item label="实际完成时间">
          <ReadonlyField :model-value="taskActualCompletionDisplay" source="auto" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="taskForm.remark" type="textarea" :rows="3" maxlength="5000" show-word-limit />
        </el-form-item>
      </AppForm>
      </div>
      <template #footer>
        <el-button @click="taskDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="taskSubmitting" @click="submitTask">保存</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog v-model="recurrenceVisible" title="周期任务管理" width="900px" destroy-on-close>
      <el-table v-loading="recurrenceLoading" :data="recurrences" border size="small">
        <el-table-column prop="task_type" label="任务类型" width="120" />
        <el-table-column prop="task_name" label="任务名称" min-width="260"><template #default="{row}"><strong>{{row.task_name}}</strong><div class="non-project-specific-task" :title="row.specific_task||''">具体任务：{{row.specific_task||'-'}}</div></template></el-table-column>
        <el-table-column label="周期" width="100">
          <template #default="{ row }">{{ FREQUENCY_LABEL[row.frequency] || row.frequency }}</template>
        </el-table-column>
        <el-table-column prop="start_date" label="开始日期" width="120" />
        <el-table-column prop="end_date" label="结束日期" width="120">
          <template #default="{ row }">{{ row.end_date || '长期' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'" size="small">{{ row.is_active ? '启用' : '暂停' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click="toggleRecurrence(row)">
              {{ row.is_active ? '暂停' : '启用' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </DraggableFormDialog>

    <DraggableFormDialog v-model="workEntryVisible" title="记录今日进展" width="620px" destroy-on-close>
      <AppForm ref="workEntryFormRef" :model="workEntryForm" :rules="workEntryRules" label-width="110px">
        <el-form-item label="关联任务">
          <el-input :model-value="activeWorkItem?.task_name || activeWorkItem?.project_name" disabled />
        </el-form-item>
        <el-form-item label="工作日期" prop="work_date">
          <el-date-picker v-model="workEntryForm.work_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item label="工作进展" prop="progress_content">
          <el-input v-model="workEntryForm.progress_content" type="textarea" :rows="3" maxlength="10000" show-word-limit />
        </el-form-item>
        <el-form-item label="耗时（分钟）" prop="duration_minutes">
          <el-input-number v-model="workEntryForm.duration_minutes" :min="0" :max="1440" controls-position="right" />
        </el-form-item>
        <el-form-item label="工作成果">
          <el-input v-model="workEntryForm.result_content" type="textarea" :rows="2" maxlength="10000" show-word-limit />
        </el-form-item>
      </AppForm>
      <template #footer>
        <el-button @click="workEntryVisible = false">取消</el-button>
        <el-button type="primary" :loading="workEntrySubmitting" @click="submitWorkEntry">保存进展</el-button>
      </template>
    </DraggableFormDialog>
  </div>
</template>

<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { matchesSearchFields } from '@/utils/searchMatching'
import { ElMessage, ElMessageBox } from 'element-plus'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import { useDialogFieldSearch } from '@/composables/useDialogFieldSearch'
import DeadlineHintCell from '@/components/common/DeadlineHintCell.vue'
import MyTasksPanel from './MyTasksPanel.vue'
import { getUsers } from '@/api/users'
import {
  changeNonProjectTaskStatus,
  createNonProjectTask,
  createTaskRecurrence,
  createWorkEntry,
  getTaskRecurrences,
  setTaskRecurrenceActive,
  updateNonProjectTask
} from '@/api/tasks'
import { hasRole, isSuperAdmin } from '@/utils/permission'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { DEADLINE_STATE, compareWorkItemsByDeadline, getWorkItemDeadlineState } from '@/utils/workItemDeadline'
import { WORKBENCH_PAGE_SIZE_OPTIONS, getWorkbenchLastPage, paginateWorkbenchRows } from '@/utils/workbenchList'

const props = defineProps({
  active: { type: Boolean, default: true },
  currentUserName: { type: String, default: '' },
  currentUserId: { type: String, default: '' },
  items: { type: Array, default: () => [] },
  referenceDate: { type: String, default: '' },
  fixedSource: { type: String, default: '' }
})
const emit = defineEmits(['open-chat', 'open-project', 'open-manuscript', 'refresh'])

const TASK_TYPES = ['非项目工作', '自定义']
const FREQUENCY_LABEL = { daily: '每日', workday: '工作日', weekly: '每周', monthly: '每月' }
const STATUS_LABEL = { pending: '待处理', in_progress: '进行中', completed: '已完成', cancelled: '已取消' }
const STATUS_TYPE = { pending: 'info', in_progress: 'primary', completed: 'success', cancelled: 'danger' }

const sourceFilter = ref(props.fixedSource || 'all')
useFilterSession("views/schedule/components/UnifiedTasksPanel.vue", { sourceFilter })

const projectVisibleCount = ref(0)
const projectTotalCount = ref(0)
const keyword = ref('')
const keywordDraft = ref('')
useFilterSession("views/schedule/components/UnifiedTasksPanel.vue", { keywordDraft })

const nonProjectStatusFilter = ref('open')
useFilterSession("views/schedule/components/UnifiedTasksPanel.vue", { nonProjectStatusFilter })

const nonProjectPage = ref(1)
const nonProjectPageSize = ref(10)
const PAGE_SIZE_OPTIONS = WORKBENCH_PAGE_SIZE_OPTIONS
let nonProjectSearchTimer = null
const canAssign = computed(() => isSuperAdmin() || hasRole('项目经理'))
const projectItems = computed(() => props.items.filter(item => item.source_type === 'project'))
const nonProjectItems = computed(() => props.items.filter(item => item.source_type === 'non_project'))
const personalNonProjectItems = computed(() => nonProjectItems.value.filter(item => (
  !props.currentUserId || String(item.assignee_id || '') === props.currentUserId
)))
const openNonProjectItems = computed(() => personalNonProjectItems.value.filter(item => ['pending', 'in_progress'].includes(item.status)))
const filteredNonProjectItems = computed(() => {
  const statusFilter = nonProjectStatusFilter.value
  const value = keyword.value.trim().toLowerCase()
  const list = personalNonProjectItems.value.filter(item => {
    const statusMatches = statusFilter === 'all'
      || (statusFilter === 'open' && ['pending', 'in_progress'].includes(item.status))
      || item.status === statusFilter
    if (!statusMatches) return false
    if (!value) return true
    return matchesSearchFields([item.task_type, item.task_name, item.specific_task, item.assigner_name, item.assignee_name, item.remark], value)
  })
  const now = new Date()
  return list.sort((a, b) => compareWorkItemsByDeadline(a, b, now))
})
const pagedNonProjectItems = computed(() => {
  return paginateWorkbenchRows(filteredNonProjectItems.value, nonProjectPage.value, nonProjectPageSize.value)
})
const visibleTaskCount = computed(() => projectTotalCount.value + openNonProjectItems.value.length)

function runNonProjectSearch() {
  clearTimeout(nonProjectSearchTimer)
  nonProjectSearchTimer = null
  keyword.value = keywordDraft.value.trim()
  nonProjectPage.value = 1
}

function onNonProjectKeywordInput(value) {
  clearTimeout(nonProjectSearchTimer)
  nonProjectSearchTimer = null
  if (!String(value || '').trim()) {
    runNonProjectSearch()
    return
  }
  nonProjectSearchTimer = setTimeout(runNonProjectSearch, 400)
}

function resetNonProjectSearch() {
  keywordDraft.value = ''
  nonProjectStatusFilter.value = 'open'
  runNonProjectSearch()
}
watch(() => props.active, active => {
  if (active) return
  sourceFilter.value = props.fixedSource || 'all'
  resetNonProjectSearch()
})
watch(sourceFilter, source => {
  if (source === 'project') resetNonProjectSearch()
})

function handleNonProjectPageSizeChange() {
  nonProjectPage.value = 1
}

watch(() => filteredNonProjectItems.value.length, (total) => {
  const lastPage = getWorkbenchLastPage(total, nonProjectPageSize.value)
  if (nonProjectPage.value > lastPage) nonProjectPage.value = lastPage
})

onBeforeUnmount(() => clearTimeout(nonProjectSearchTimer))

const deadlineState = getWorkItemDeadlineState

function nonProjectRowClassName({ row }) {
  const state = deadlineState(row)
  if (state === DEADLINE_STATE.OVERDUE) return 'overdue-row'
  if (state === DEADLINE_STATE.URGENT) return 'urgent-row'
  return ''
}

function hasAction(row, action) {
  return Array.isArray(row.available_actions) && row.available_actions.includes(action)
}

const users = ref([])
const taskDialogVisible = ref(false)
const taskSubmitting = ref(false)
const assigning = ref(false)
const editingTask = ref(null)
const taskFormRef = ref(null)
const taskBody=ref(null)
const {fieldSearchRef:taskFieldSearchRef,fieldSearchKeyword:taskFieldSearchKeyword,fetchFieldSuggestions:fetchTaskFieldSuggestions,locateDialogField:locateTaskField,clearFieldSearch:clearTaskFieldSearch}=useDialogFieldSearch(taskBody)
const taskForm = reactive({
  task_type: '非项目工作',
  custom_task_type: '',
  task_name: '',
  specific_task: '',
  assignee_id: '',
  planned_completion_at: '',
  remark: '',
  frequency: 'once',
  start_date: '',
  end_date: '',
  default_due_time: ''
})
const taskRules = {
  task_type: [{ required: true, message: '请选择任务类型', trigger: 'change' }],
  task_name: [{ required: true, message: '请输入任务名称', trigger: 'blur' }],
  assignee_id: [{ required: true, message: '请选择执行人', trigger: 'change' }]
}
const taskDialogTitle = computed(() => editingTask.value ? '编辑非项目任务' : (assigning.value ? '分配非项目任务' : '添加个人任务'))
const currentDisplayName = computed(() => {
  try {
    return localStorage.getItem('user_full_name') || props.currentUserName || '当前登录用户'
  } catch {
    return props.currentUserName || '当前登录用户'
  }
})
const taskAssignerDisplay = computed(() =>
  editingTask.value?.assigner_name || currentDisplayName.value
)
const taskAssignedAtDisplay = computed(() =>
  editingTask.value?.assigned_at
    ? formatDateTime(editingTask.value.assigned_at)
    : '保存后自动记录当前时间'
)
const taskActualCompletionDisplay = computed(() =>
  editingTask.value?.actual_completion_at
    ? formatDateTime(editingTask.value.actual_completion_at)
    : '任务完成后自动记录'
)

function todayString() {
  const date = new Date()
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}

function resetTaskForm() {
  Object.assign(taskForm, {
    task_type: '非项目工作',
    custom_task_type: '',
    task_name: '',
  specific_task: '',
    assignee_id: '',
    planned_completion_at: '',
    remark: '',
    frequency: 'once',
    start_date: todayString(),
    end_date: '',
    default_due_time: ''
  })
}

async function loadUsers() {
  if (!canAssign.value || users.value.length) return
  try {
    users.value = (await getUsers({ limit: 500, include_leave_status: true })).filter(user => user.is_active)
  } catch (error) {
    ElMessage.error(error?.detail || '加载用户失败')
  }
}

function openCreateTask(isAssigning) {
  resetTaskForm()
  editingTask.value = null
  assigning.value = isAssigning
  if (isAssigning) loadUsers()
  taskDialogVisible.value = true
}

function openEditTask(row) {
  resetTaskForm()
  editingTask.value = row
  assigning.value = false
  const isPresetType = TASK_TYPES.includes(row.task_type) && row.task_type !== '自定义'
  Object.assign(taskForm, {
    task_type: isPresetType ? row.task_type : '自定义',
    custom_task_type: isPresetType ? '' : row.task_type,
    task_name: row.task_name,
    specific_task: row.specific_task || '',
    assignee_id: row.assignee_id || '',
    planned_completion_at: row.planned_completion_at ? String(row.planned_completion_at).slice(0, 19) : '',
    remark: row.remark || ''
  })
  if (canAssign.value) loadUsers()
  taskDialogVisible.value = true
}

async function submitTask() {
  try {
    await taskFormRef.value?.validate()
  } catch {
    return
  }
  const effectiveTaskType = taskForm.task_type === '自定义'
    ? taskForm.custom_task_type.trim()
    : taskForm.task_type
  if (!effectiveTaskType) {
    ElMessage.warning('请输入自定义任务类型')
    return
  }
  if (taskSubmitting.value) return
  taskSubmitting.value = true
  try {
    const common = {
      task_type: effectiveTaskType,
      task_name: taskForm.task_name,
      specific_task: taskForm.specific_task,
      assignee_id: taskForm.assignee_id || undefined,
      remark: taskForm.remark || undefined
    }
    if (editingTask.value) {
      await updateNonProjectTask(editingTask.value.source_id, {
        ...common,
        planned_completion_at: taskForm.planned_completion_at || null
      })
    } else if (taskForm.frequency === 'once') {
      await createNonProjectTask({
        ...common,
        planned_completion_at: taskForm.planned_completion_at || null
      })
    } else {
      await createTaskRecurrence({
        ...common,
        frequency: taskForm.frequency,
        start_date: taskForm.start_date,
        end_date: taskForm.end_date || null,
        default_due_time: taskForm.default_due_time || null
      })
    }
    ElMessage.success('任务已保存')
    taskDialogVisible.value = false
    emit('refresh')
  } catch (error) {
    await taskFormRef.value?.applyServerErrors(error)
    ElMessage.error(getLocalizedErrorMessage(error, '保存任务失败'))
  } finally {
    taskSubmitting.value = false
  }
}

async function runAction(row, action) {
  const actionText = { start: '开始', complete: '完成', reopen: '重新打开', cancel: '取消' }[action]
  try {
    if (action !== 'start') {
      await ElMessageBox.confirm(`确定要${actionText}任务“${row.task_name}”吗？`, '任务操作', { type: 'warning' })
    }
    await changeNonProjectTaskStatus(row.source_id, action)
    ElMessage.success(`任务已${actionText}`)
    emit('refresh')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      ElMessage.error(getLocalizedErrorMessage(error, '任务操作失败'))
    }
  }
}

const recurrenceVisible = ref(false)
const recurrenceLoading = ref(false)
const recurrences = ref([])

async function loadRecurrences() {
  recurrenceLoading.value = true
  try {
    recurrences.value = await getTaskRecurrences()
  } catch (error) {
    recurrences.value = []
    ElMessage.error(error?.detail || '加载周期任务失败')
  } finally {
    recurrenceLoading.value = false
  }
}

function openRecurrenceDialog() {
  recurrenceVisible.value = true
  loadRecurrences()
}

async function toggleRecurrence(row) {
  try {
    await setTaskRecurrenceActive(row.id, !row.is_active)
    ElMessage.success(row.is_active ? '周期任务已暂停' : '周期任务已启用')
    await loadRecurrences()
  } catch (error) {
    ElMessage.error(error?.detail || '修改周期任务失败')
  }
}

const workEntryVisible = ref(false)
const workEntrySubmitting = ref(false)
const workEntryFormRef = ref(null)
const activeWorkItem = ref(null)
const workEntryForm = reactive({
  work_date: '',
  progress_content: '',
  duration_minutes: 0,
  result_content: ''
})
const workEntryRules = {
  work_date: [{ required: true, message: '请选择工作日期', trigger: 'change' }],
  progress_content: [{ required: true, message: '请填写工作进展', trigger: 'blur' }]
}

function openWorkEntry(row) {
  activeWorkItem.value = row
  Object.assign(workEntryForm, {
    work_date: props.referenceDate || todayString(),
    progress_content: '',
    duration_minutes: 0,
    result_content: ''
  })
  workEntryVisible.value = true
}

async function submitWorkEntry() {
  try {
    await workEntryFormRef.value?.validate()
  } catch {
    return
  }
  if (workEntrySubmitting.value) return
  workEntrySubmitting.value = true
  try {
    const source = activeWorkItem.value.source_type === 'project'
      ? (activeWorkItem.value.project_responsibility_id
          ? { project_responsibility_id: activeWorkItem.value.project_responsibility_id }
          : { workflow_instance_id: activeWorkItem.value.workflow_instance_id || activeWorkItem.value.source_id })
      : { non_project_task_id: activeWorkItem.value.source_id }
    await createWorkEntry({ ...workEntryForm, ...source })
    ElMessage.success('工作进展已记录')
    workEntryVisible.value = false
    emit('refresh')
  } catch (error) {
    await workEntryFormRef.value?.applyServerErrors(error)
    ElMessage.error(getLocalizedErrorMessage(error, '保存进展失败'))
  } finally {
    workEntrySubmitting.value = false
  }
}

function formatDateTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}
</script>

<style scoped>
.unified-tasks-panel {
  position: relative;
}

.source-filter { margin-bottom: 8px; }
.subsection-title { font-size: 13px; font-weight: 600; color: var(--el-text-color-primary); margin-bottom: 8px; }

.non-project-section { margin-top: 4px; }
.non-project-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.toolbar-actions { display: flex; align-items: center; gap: 6px; margin-left: auto; flex-wrap: wrap; justify-content: flex-end; }
.non-project-result { color: var(--el-text-color-secondary); font-size: 12px; }
.non-project-pagination { display: flex; justify-content: flex-end; margin: 8px 0 12px; }
.non-project-pagination--top { margin-top: 0; padding-bottom: 8px; border-bottom: 1px solid var(--el-border-color-lighter); }
.compact-empty { padding: 12px 0 8px; }
.compact-empty :deep(.el-empty__description) { margin-top: 6px; }
.non-project-table :deep(.overdue-row),
.non-project-table :deep(.overdue-row td) { background-color: #fffafa !important; }
.non-project-table :deep(.overdue-row:hover),
.non-project-table :deep(.overdue-row:hover td) { background-color: #fff5f5 !important; }
.non-project-table :deep(.urgent-row),
.non-project-table :deep(.urgent-row td) { background-color: #fffdf7 !important; }
.non-project-table :deep(.urgent-row:hover),
.non-project-table :deep(.urgent-row:hover td) { background-color: #fff9e8 !important; }

@media (max-width: 900px) {
  .non-project-toolbar {
    align-items: flex-start;
    flex-direction: column;
  }

  .toolbar-actions {
    width: 100%;
    margin-left: 0;
    justify-content: flex-start;
  }

  .non-project-pagination {
    justify-content: flex-start;
    overflow-x: auto;
  }
}
</style>

<style scoped>.non-project-specific-task{font-size:12px;color:#64748b;white-space:pre-wrap;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;margin-top:5px}</style>
<style>.non-project-task-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.non-project-task-dialog .el-dialog__header,.non-project-task-dialog .el-dialog__footer{flex-shrink:0}.non-project-task-dialog .el-dialog__body{flex:1;min-height:0;overflow-y:auto}.non-project-task-dialog .el-dialog__footer{border-top:1px solid #e2e8f0;background:#f8fafc}</style>
