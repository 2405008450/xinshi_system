<template>
  <DraggableFormDialog
    :model-value="modelValue"
    class="consultation-link-project-dialog"
    :title="dialogTitle"
    width="min(860px, calc(100vw - 32px))"
    top="6vh"
    append-to-body
    :close-on-click-modal="false"
    @update:model-value="$emit('update:modelValue', $event)"
    @opened="handleOpened"
    @close="handleClose"
  >
    <template #usage>
      <p>仅列出尚未关联咨询的{{ projectTypeLabel }}，优先展示同一客户的项目。可按订单号、项目名称、客户名称或客户单号搜索。</p>
      <p>选中项目并核对客户后，点击“{{ confirmText }}”。关联已有项目不会重复建单、发送确认邮件或新建项目群。</p>
      <p v-if="showBackfillOption">勾选同步回填后，只补充咨询表单中的空白项。</p>
    </template>
    <div class="link-project-body">
      <div class="link-project-toolbar">
        <el-input
          v-model="keyword"
          placeholder="搜索订单号、项目名称、客户名称或客户单号"
          clearable
          class="link-project-search"
          @input="handleKeywordInput"
          @keyup.enter="triggerImmediateSearch"
          @clear="handleKeywordClear"
        />
        <el-button type="primary" :loading="loading" @click="triggerImmediateSearch">查询</el-button>
      </div>

      <div class="link-project-table-wrap">
        <el-table
          v-loading="loading"
          :data="items"
          border
          stripe
          highlight-current-row
          row-key="project_id"
          max-height="360"
          :empty-text="loading ? '加载中...' : '暂无可关联的未绑定项目'"
          @current-change="handleCurrentChange"
          @row-dblclick="handleRowDblClick"
        >
          <el-table-column label="选择" width="56" align="center">
            <template #default="{ row }">
              <el-radio
                :model-value="selectedProjectId"
                :value="row.project_id"
                @change="selectProject(row)"
              >
                <span />
              </el-radio>
            </template>
          </el-table-column>
          <el-table-column prop="order_no" label="订单号" width="155" show-overflow-tooltip>
            <template #default="{ row }">
              <span class="link-project-order-no">{{ row.order_no }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="project_name" label="项目名称" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">
              <span>{{ row.project_name || '-' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="客户" min-width="170" show-overflow-tooltip>
            <template #default="{ row }">
              <div class="link-project-client-cell">
                <span>{{ formatClientLabel(row) }}</span>
                <el-tag v-if="row.is_same_client" type="success" size="small" effect="plain">同客户</el-tag>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="创建时间" width="155">
            <template #default="{ row }">
              <span>{{ formatDatetime(row.created_at) }}</span>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div v-if="selectedProject" class="link-project-selected-summary">
        <div class="link-project-selected-summary__info">
          <span class="link-project-selected-summary__label">已选项目：</span>
          <strong>{{ selectedProject.order_no }}</strong>
          <span v-if="selectedProject.project_name"> · {{ selectedProject.project_name }}</span>
          <span v-if="formatClientLabel(selectedProject) !== '-'">（{{ formatClientLabel(selectedProject) }}）</span>
        </div>
        <el-checkbox
          v-if="showBackfillOption"
          v-model="applyBackfill"
        >
          同步回填客户与基础信息到咨询表单（仅填充空白项）
        </el-checkbox>
      </div>
    </div>

    <template #footer>
      <el-button :disabled="submitting" @click="$emit('update:modelValue', false)">取消</el-button>
      <el-button
        type="primary"
        :loading="submitting"
        :disabled="!selectedProject || loading"
        @click="handleConfirm"
      >
        {{ confirmText }}
      </el-button>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import * as consultationApi from '@/api/consultations'
import { formatDateTimeMinute as formatDatetime } from '@/utils/dateTime'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  consultationType: { type: String, default: '' },
  clientId: { type: String, default: '' },
  consultationCode: { type: String, default: '' },
  confirmText: { type: String, default: '确认关联' },
  submitting: { type: Boolean, default: false },
  showBackfillOption: { type: Boolean, default: false },
  defaultBackfill: { type: Boolean, default: true },
})

const emit = defineEmits(['update:modelValue', 'confirm'])

const keyword = ref('')
const loading = ref(false)
const items = ref([])
const selectedProject = ref(null)
const applyBackfill = ref(props.defaultBackfill)

let debounceTimer = null
let activeController = null
let requestSeq = 0

const selectedProjectId = computed(() => selectedProject.value?.project_id || '')

const projectTypeLabel = computed(() => {
  const raw = (props.consultationType || '').trim()
  if (raw.includes('笔译') || raw === 'translation') return '笔译项目'
  if (raw.includes('口译') || raw === 'interpretation') return '口译项目'
  if (raw.includes('标注') || raw === 'annotation') return '标注项目'
  if (raw.includes('开发/AI') || raw === 'development') return '开发/AI项目'
  if (raw.includes('招聘') || raw === 'recruitment') return '招聘项目'
  return '业务项目'
})

const dialogTitle = computed(() => {
  const suffix = props.consultationCode ? `（${props.consultationCode}）` : ''
  return `关联已有${projectTypeLabel.value}${suffix}`
})

const formatClientLabel = (row) => {
  const primary = row?.client_short_name || row?.client_name || ''
  const sub = row?.sub_client_short_name || row?.sub_client_name || ''
  if (primary && sub) return `${primary} / ${sub}`
  return primary || '-'
}

const cancelPendingRequest = () => {
  if (debounceTimer) {
    clearTimeout(debounceTimer)
    debounceTimer = null
  }
  if (activeController) {
    activeController.abort()
    activeController = null
  }
}

const fetchProjects = async () => {
  if (!props.consultationType) {
    items.value = []
    return
  }
  if (activeController) {
    activeController.abort()
  }
  const controller = new AbortController()
  activeController = controller
  const seq = ++requestSeq
  loading.value = true
  try {
    const res = await consultationApi.getLinkableProjects(
      {
        consultation_type: props.consultationType,
        client_id: props.clientId || undefined,
        keyword: keyword.value.trim() || undefined,
        limit: 40,
      },
      { signal: controller.signal },
    )
    if (seq !== requestSeq) return
    items.value = Array.isArray(res?.items) ? res.items : []
    if (selectedProject.value) {
      const matched = items.value.find((row) => row.project_id === selectedProject.value.project_id)
      selectedProject.value = matched || null
    }
  } catch (error) {
    if (error?.code === 'ERR_CANCELED' || error?.name === 'CanceledError' || error?.name === 'AbortError') return
    if (seq !== requestSeq) return
    ElMessage.error(error?.detail || error?.message || '加载可关联项目失败')
  } finally {
    if (seq === requestSeq) {
      loading.value = false
    }
  }
}

const handleKeywordInput = (val) => {
  if (debounceTimer) clearTimeout(debounceTimer)
  if (!String(val || '').trim()) {
    fetchProjects()
    return
  }
  debounceTimer = setTimeout(() => {
    fetchProjects()
  }, 400)
}

const handleKeywordClear = () => {
  if (debounceTimer) clearTimeout(debounceTimer)
  fetchProjects()
}

const triggerImmediateSearch = () => {
  if (debounceTimer) clearTimeout(debounceTimer)
  fetchProjects()
}

const selectProject = (row) => {
  selectedProject.value = row || null
}

const handleCurrentChange = (row) => {
  if (row) selectedProject.value = row
}

const handleRowDblClick = (row) => {
  if (!row || props.submitting) return
  selectedProject.value = row
  handleConfirm()
}

const handleConfirm = () => {
  if (!selectedProject.value) return
  emit('confirm', {
    project: selectedProject.value,
    applyBackfill: props.showBackfillOption ? applyBackfill.value : false,
  })
}

const handleOpened = () => {
  applyBackfill.value = props.defaultBackfill
  fetchProjects()
}

const handleClose = () => {
  cancelPendingRequest()
  keyword.value = ''
  selectedProject.value = null
  items.value = []
}

watch(
  () => [props.consultationType, props.clientId],
  () => {
    if (props.modelValue) fetchProjects()
  },
)

onBeforeUnmount(() => {
  cancelPendingRequest()
})
</script>

<style scoped>
.link-project-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.link-project-toolbar {
  display: flex;
  gap: 8px;
  align-items: center;
}

.link-project-search {
  flex: 1;
}

.link-project-order-no {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.link-project-client-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.link-project-client-cell > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.link-project-selected-summary {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
  font-size: 13px;
}

.link-project-selected-summary__label {
  color: var(--el-text-color-secondary);
}
</style>
