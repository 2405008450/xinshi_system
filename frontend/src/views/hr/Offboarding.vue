<template>
  <el-card class="offboarding-page">
    <div class="top-actions-bar">
      <div class="header-actions">
        <el-popover placement="bottom-end" :width="260" trigger="click">
          <template #reference>
            <el-button>字段设置</el-button>
          </template>
          <div class="column-popover">
            <div class="column-popover-header">
              <span>自定义显示字段</span>
              <el-button link type="primary" size="small" @click="resetColumns">恢复默认</el-button>
            </div>
            <el-checkbox-group v-model="visibleColumnKeys" class="column-checkboxes">
              <el-checkbox v-for="col in ALL_COLUMNS" :key="col.key" :value="col.key">
                {{ col.label }}
              </el-checkbox>
            </el-checkbox-group>
          </div>
        </el-popover>
        <el-button @click="templateDialogVisible = true">交接模板配置</el-button>
        <el-button type="primary" @click="createDialogVisible = true">发起离职办理</el-button>
      </div>
    </div>

    <!-- 统计看板 -->
    <el-row :gutter="12" class="stats-row">
      <el-col :xs="12" :sm="4">
        <div class="stat-card" @click="quickFilterStatus('pending_hr')">
          <div class="stat-value warning">{{ stats.pending_approval }}</div>
          <div class="stat-label">待审批</div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="5">
        <div class="stat-card" @click="quickFilterStatus('handover_in_progress')">
          <div class="stat-value primary">{{ stats.handover_in_progress }}</div>
          <div class="stat-label">交接办理中</div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="5">
        <div class="stat-card">
          <div class="stat-value danger">{{ stats.deactivating_soon }}</div>
          <div class="stat-label">3日内待停用</div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="5">
        <div class="stat-card" @click="quickFilterStatus('deactivated')">
          <div class="stat-value info">{{ stats.deactivated }}</div>
          <div class="stat-label">已停用待收尾</div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="5">
        <div class="stat-card" @click="quickFilterStatus('completed')">
          <div class="stat-value success">{{ stats.completed }}</div>
          <div class="stat-label">已办结离职</div>
        </div>
      </el-col>
    </el-row>

    <!-- 查询栏：常用条件常驻 + 高级条件悬浮 -->
    <div class="filter-bar">
      <el-input
        v-model="filters.keyword"
        placeholder="搜索单号 / 员工姓名 / 账号 / 部门 / 释放邮箱"
        clearable
        style="width: 280px"
        @input="handleKeywordInput"
        @clear="handleKeywordClear"
        @keyup.enter="triggerSearchImmediate"
      />
      <el-select
        v-model="filters.status"
        placeholder="办理状态"
        clearable
        style="width: 150px"
        @change="triggerSearchImmediate"
      >
        <el-option v-for="(label, key) in STATUS_LABEL" :key="key" :label="label" :value="key" />
      </el-select>
      <el-select
        v-model="filters.resignation_type"
        placeholder="离职类型"
        clearable
        style="width: 140px"
        @change="triggerSearchImmediate"
      >
        <el-option v-for="(label, key) in RESIGNATION_TYPE_LABEL" :key="key" :label="label" :value="key" />
      </el-select>

      <el-button type="primary" @click="triggerSearchImmediate">查询</el-button>
      <el-button @click="resetAllFilters">重置</el-button>

      <el-popover
        v-model:visible="advancedFilterVisible"
        title="高级筛选"
        placement="bottom-end"
        :width="Math.min(720, viewportWidth - 32)"
        trigger="click"
      >
        <template #reference>
          <el-button>
            高级筛选
            <el-badge v-if="activeAdvancedCount > 0" :value="activeAdvancedCount" style="margin-left: 6px" />
          </el-button>
        </template>
        <div class="advanced-popover">
          <el-form label-width="100px" size="small">
            <el-row :gutter="16">
              <el-col :span="12">
                <el-form-item label="所属部门">
                  <el-input v-model="advancedFilters.department" clearable placeholder="输入部门关键词" @input="handleKeywordInput" />
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="最后工作日">
                  <el-date-picker
                    v-model="advancedFilters.dateRange"
                    type="daterange"
                    value-format="YYYY-MM-DD"
                    range-separator="至"
                    start-placeholder="开始日期"
                    end-placeholder="结束日期"
                    style="width: 100%"
                    @change="triggerSearchImmediate"
                  />
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="账号状态">
                  <el-select v-model="advancedFilters.account_deactivated" clearable placeholder="全部" style="width: 100%" @change="triggerSearchImmediate">
                    <el-option label="已停用" :value="true" />
                    <el-option label="未停用" :value="false" />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="企业邮箱">
                  <el-select v-model="advancedFilters.email_released" clearable placeholder="全部" style="width: 100%" @change="triggerSearchImmediate">
                    <el-option label="已归档释放" :value="true" />
                    <el-option label="未释放" :value="false" />
                  </el-select>
                </el-form-item>
              </el-col>
            </el-row>
          </el-form>
          <div class="advanced-footer">
            <el-button size="small" @click="clearAdvancedFilters">清空高级条件</el-button>
            <el-button size="small" type="primary" @click="advancedFilterVisible = false">关闭</el-button>
          </div>
        </div>
      </el-popover>
    </div>

    <!-- 主表格 -->
    <el-table :data="tableData" v-loading="loading" border stripe>
      <el-table-column type="index" label="序号" width="58" align="center" />

      <el-table-column v-if="isColVisible('case_no')" prop="case_no" label="离职单号" width="150" />
      <el-table-column v-if="isColVisible('employee_name')" label="员工" min-width="140">
        <template #default="{ row }">
          <strong>{{ row.employee_name }}</strong>
          <div class="sub-text">{{ row.username }}</div>
        </template>
      </el-table-column>
      <el-table-column v-if="isColVisible('department')" label="部门 / 职位" min-width="150" show-overflow-tooltip>
        <template #default="{ row }">{{ row.department || '-' }} {{ row.position ? `· ${row.position}` : '' }}</template>
      </el-table-column>
      <el-table-column v-if="isColVisible('resignation_type')" label="离职类型" width="110">
        <template #default="{ row }">
          <el-tag size="small" effect="plain">{{ RESIGNATION_TYPE_LABEL[row.resignation_type] || row.resignation_type }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column v-if="isColVisible('last_working_date')" prop="last_working_date" label="最后工作日" width="115" />
      <el-table-column v-if="isColVisible('scheduled_deactivate_at')" label="计划停用时间" width="155">
        <template #default="{ row }">{{ formatDateTime(row.scheduled_deactivate_at) }}</template>
      </el-table-column>
      <el-table-column v-if="isColVisible('checklist_progress')" label="交接进度" width="120" align="center">
        <template #default="{ row }">
          <span v-if="row.checklist_progress?.total">
            {{ row.checklist_progress.completed }} / {{ row.checklist_progress.total }}
          </span>
          <span v-else class="sub-text">待生成</span>
        </template>
      </el-table-column>
      <el-table-column v-if="isColVisible('account_status')" label="账号 / 邮箱" width="160">
        <template #default="{ row }">
          <div>
            <el-tag :type="row.account_deactivated_at ? 'danger' : 'success'" size="small">
              {{ row.account_deactivated_at ? '已停用' : '正常' }}
            </el-tag>
            <el-tag :type="row.email_released_at ? 'success' : 'info'" size="small" style="margin-left: 4px">
              {{ row.email_released_at ? '邮箱已释放' : '邮箱未释' }}
            </el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column v-if="isColVisible('status')" label="状态" width="120" align="center">
        <template #default="{ row }">
          <el-tag :type="STATUS_TAG[row.status] || 'info'" size="small">
            {{ STATUS_LABEL[row.status] || row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column v-if="isColVisible('hr_owner_name')" prop="hr_owner_name" label="跟进专员" width="110">
        <template #default="{ row }">{{ row.hr_owner_name || '-' }}</template>
      </el-table-column>

      <!-- 独立「详情」列（右侧固定） -->
      <el-table-column label="详情" width="90" fixed="right" align="center">
        <template #default="{ row }">
          <el-popover title="离职办理详情" placement="left" :width="760" trigger="click">
            <template #reference>
              <el-button link type="primary" size="small">查看详情</el-button>
            </template>
            <div class="detail-popover-wrap">
              <el-descriptions :column="2" border size="small">
                <el-descriptions-item label="离职单号">{{ row.case_no }}</el-descriptions-item>
                <el-descriptions-item label="办理状态">{{ STATUS_LABEL[row.status] || row.status }}</el-descriptions-item>
                <el-descriptions-item label="员工姓名">{{ row.employee_name }}（{{ row.username }}）</el-descriptions-item>
                <el-descriptions-item label="部门 / 职位">{{ row.department || '-' }} / {{ row.position || '-' }}</el-descriptions-item>
                <el-descriptions-item label="入职日期">{{ row.hire_date || '-' }}</el-descriptions-item>
                <el-descriptions-item label="离职类型">{{ RESIGNATION_TYPE_LABEL[row.resignation_type] || row.resignation_type }}</el-descriptions-item>
                <el-descriptions-item label="最后工作日">{{ row.last_working_date }}</el-descriptions-item>
                <el-descriptions-item label="计划停用时间">{{ formatDateTime(row.scheduled_deactivate_at) }}</el-descriptions-item>
                <el-descriptions-item label="直属主管">{{ row.manager_approver_name || '-' }}</el-descriptions-item>
                <el-descriptions-item label="跟进专员">{{ row.hr_owner_name || '-' }}</el-descriptions-item>
                <el-descriptions-item label="账号停用时间">{{ row.account_deactivated_at ? formatDateTime(row.account_deactivated_at) : '-' }}</el-descriptions-item>
                <el-descriptions-item label="归档释放邮箱">{{ row.released_email || row.current_email || '-' }}</el-descriptions-item>
                <el-descriptions-item label="离职原因" :span="2">{{ row.resignation_reason || '-' }}</el-descriptions-item>
                <el-descriptions-item label="备注" :span="2">{{ row.remarks || '-' }}</el-descriptions-item>
              </el-descriptions>
            </div>
          </el-popover>
        </template>
      </el-table-column>

      <!-- 独立「操作」列（右侧固定） -->
      <el-table-column label="操作" width="90" fixed="right" align="center">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openDetail(row.id)">办理</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      v-model:current-page="pagination.page"
      v-model:page-size="pagination.limit"
      :total="pagination.total"
      :page-sizes="[10, 20, 50]"
      layout="total, sizes, prev, pager, next, jumper"
      style="margin-top: 16px"
      @size-change="fetchData"
      @current-change="fetchData"
    />

    <OffboardingFormDialog v-model="createDialogVisible" mode="hr" @created="handleCaseCreated" />
    <OffboardingTemplateDialog v-model="templateDialogVisible" />
    <OffboardingDetailDialog v-model="detailDialogVisible" :case-id="selectedCaseId" @changed="fetchData" />
  </el-card>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { formatBusinessDateTimeMinute as formatDateTime } from '@/utils/dateTime'
import { getOffboardingCases } from '@/api/offboarding'
import OffboardingFormDialog from '@/components/hr/OffboardingFormDialog.vue'
import OffboardingTemplateDialog from '@/components/hr/OffboardingTemplateDialog.vue'
import OffboardingDetailDialog from '@/components/hr/OffboardingDetailDialog.vue'

const STATUS_LABEL = {
  pending_manager: '待主管审批',
  pending_hr: '待行政审批',
  handover_in_progress: '交接办理中',
  deactivated: '已停用待收尾',
  completed: '已办结离职',
  rejected: '已驳回',
  cancelled: '已取消',
}
const STATUS_TAG = {
  pending_manager: 'warning',
  pending_hr: 'warning',
  handover_in_progress: 'primary',
  deactivated: 'danger',
  completed: 'success',
  rejected: 'info',
  cancelled: 'info',
}
const RESIGNATION_TYPE_LABEL = {
  voluntary: '主动离职',
  involuntary: '被动离职',
  contract_end: '合同到期',
  probation_fail: '试用期未通过',
  retirement: '退休',
  other: '其他',
}

const ALL_COLUMNS = [
  { key: 'case_no', label: '离职单号', defaultVisible: true },
  { key: 'employee_name', label: '员工', defaultVisible: true },
  { key: 'department', label: '部门 / 职位', defaultVisible: true },
  { key: 'resignation_type', label: '离职类型', defaultVisible: true },
  { key: 'last_working_date', label: '最后工作日', defaultVisible: true },
  { key: 'scheduled_deactivate_at', label: '计划停用时间', defaultVisible: false },
  { key: 'checklist_progress', label: '交接进度', defaultVisible: true },
  { key: 'account_status', label: '账号 / 邮箱状态', defaultVisible: true },
  { key: 'status', label: '办理状态', defaultVisible: true },
  { key: 'hr_owner_name', label: '跟进专员', defaultVisible: false },
]
const DEFAULT_COLUMN_KEYS = ALL_COLUMNS.filter((c) => c.defaultVisible).map((c) => c.key)
const COLUMN_STORAGE_KEY = `offboarding_columns_${localStorage.getItem('user_id') || 'default'}`

const loadColumns = () => {
  try {
    const raw = localStorage.getItem(COLUMN_STORAGE_KEY)
    if (!raw) return [...DEFAULT_COLUMN_KEYS]
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return [...DEFAULT_COLUMN_KEYS]
    const validKeys = new Set(ALL_COLUMNS.map((c) => c.key))
    return parsed.filter((k) => validKeys.has(k))
  } catch {
    localStorage.removeItem(COLUMN_STORAGE_KEY)
    return [...DEFAULT_COLUMN_KEYS]
  }
}

const visibleColumnKeys = ref(loadColumns())
watch(visibleColumnKeys, (keys) => {
  localStorage.setItem(COLUMN_STORAGE_KEY, JSON.stringify(keys))
}, { deep: true })
const isColVisible = (key) => visibleColumnKeys.value.includes(key)
const resetColumns = () => {
  visibleColumnKeys.value = [...DEFAULT_COLUMN_KEYS]
}

const viewportWidth = ref(window.innerWidth)
const loading = ref(false)
const tableData = ref([])
const stats = reactive({
  pending_approval: 0,
  handover_in_progress: 0,
  deactivating_soon: 0,
  deactivated: 0,
  completed: 0,
})
const pagination = reactive({ page: 1, limit: 20, total: 0 })

const filters = reactive({
  keyword: '',
  status: '',
  resignation_type: '',
})
const advancedFilterVisible = ref(false)
const advancedFilters = reactive({
  department: '',
  dateRange: null,
  account_deactivated: null,
  email_released: null,
})

const activeAdvancedCount = computed(() => {
  let count = 0
  if (advancedFilters.department?.trim()) count += 1
  if (advancedFilters.dateRange?.length === 2) count += 1
  if (advancedFilters.account_deactivated !== null && advancedFilters.account_deactivated !== '') count += 1
  if (advancedFilters.email_released !== null && advancedFilters.email_released !== '') count += 1
  return count
})

const createDialogVisible = ref(false)
const templateDialogVisible = ref(false)
const detailDialogVisible = ref(false)
const selectedCaseId = ref('')

let debounceTimer = null
let activeController = null
let requestSeq = 0

const buildQueryParams = () => ({
  keyword: filters.keyword?.trim() || undefined,
  status: filters.status || undefined,
  resignation_type: filters.resignation_type || undefined,
  department: advancedFilters.department?.trim() || undefined,
  date_from: advancedFilters.dateRange?.[0] || undefined,
  date_to: advancedFilters.dateRange?.[1] || undefined,
  account_deactivated: advancedFilters.account_deactivated ?? undefined,
  email_released: advancedFilters.email_released ?? undefined,
  skip: (pagination.page - 1) * pagination.limit,
  limit: pagination.limit,
})

const fetchData = async () => {
  if (activeController) activeController.abort()
  activeController = new AbortController()
  const seq = ++requestSeq
  loading.value = true
  try {
    const res = await getOffboardingCases(buildQueryParams(), { signal: activeController.signal })
    if (seq !== requestSeq) return
    tableData.value = res.items || []
    pagination.total = res.total || 0
    if (res.stats) Object.assign(stats, res.stats)
  } catch (error) {
    if (error?.name === 'CanceledError' || error?.code === 'ERR_CANCELED') return
    if (seq !== requestSeq) return
    ElMessage.error(error?.response?.data?.detail || '加载离职办理列表失败')
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

const triggerSearchImmediate = () => {
  clearTimeout(debounceTimer)
  pagination.page = 1
  fetchData()
}

const handleKeywordInput = () => {
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    pagination.page = 1
    fetchData()
  }, 400)
}

const handleKeywordClear = () => {
  clearTimeout(debounceTimer)
  pagination.page = 1
  fetchData()
}

const clearAdvancedFilters = () => {
  advancedFilters.department = ''
  advancedFilters.dateRange = null
  advancedFilters.account_deactivated = null
  advancedFilters.email_released = null
  triggerSearchImmediate()
}

const resetAllFilters = () => {
  filters.keyword = ''
  filters.status = ''
  filters.resignation_type = ''
  clearAdvancedFilters()
}

const quickFilterStatus = (statusVal) => {
  filters.status = filters.status === statusVal ? '' : statusVal
  triggerSearchImmediate()
}

const route = useRoute()
const router = useRouter()

const openDetail = (id) => {
  selectedCaseId.value = id
  detailDialogVisible.value = true
}

const syncCaseFromRoute = () => {
  const qCaseId = typeof route.query.caseId === 'string' ? route.query.caseId.trim() : ''
  if (qCaseId) {
    openDetail(qCaseId)
  }
}

watch(() => route.query.caseId, (val) => {
  if (typeof val === 'string' && val.trim()) {
    openDetail(val.trim())
  }
})

watch(detailDialogVisible, (visible) => {
  if (!visible && route.query.caseId) {
    const nextQuery = { ...route.query }
    delete nextQuery.caseId
    router.replace({ query: nextQuery })
  }
})

const handleCaseCreated = (created) => {
  fetchData()
  if (created?.id) openDetail(created.id)
}

onMounted(() => {
  fetchData()
  syncCaseFromRoute()
})

onBeforeUnmount(() => {
  clearTimeout(debounceTimer)
  if (activeController) activeController.abort()
})
</script>

<style scoped>
.top-actions-bar {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  margin-bottom: 12px;
}
.header-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.stats-row {
  margin-bottom: 14px;
}
.stat-card {
  padding: 13px 16px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}
.stat-card:hover {
  transform: translateY(-2px);
  border-color: #93c5fd;
  box-shadow: 0 6px 16px rgba(15, 23, 42, 0.08);
}
.stat-value {
  font-size: 22px;
  font-weight: 700;
  line-height: 1.2;
}
.stat-value.primary { color: #2563eb; }
.stat-value.warning { color: #d97706; }
.stat-value.danger { color: #dc2626; }
.stat-value.success { color: #16a34a; }
.stat-value.info { color: #475569; }
.stat-label {
  font-size: 12px;
  color: #64748b;
  margin-top: 4px;
}
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  margin-bottom: 14px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}
.offboarding-page :deep(.el-table) {
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid #e2e8f0;
}
.offboarding-page :deep(.el-table th.el-table__cell) {
  background: #f8fafc;
  color: #475569;
  font-weight: 600;
}
.sub-text {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.column-popover-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-weight: 500;
}
.column-checkboxes {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.advanced-popover {
  max-height: min(560px, calc(100vh - 120px));
  overflow-y: auto;
}
.advanced-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}
.detail-popover-wrap {
  max-height: 560px;
  overflow-y: auto;
}
.detail-popover-title {
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 10px;
}
</style>
