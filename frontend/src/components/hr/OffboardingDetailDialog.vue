<template>
  <DraggableFormDialog
    :model-value="modelValue"
    :title="detail ? `离职办理 · ${detail.case_no}（${detail.employee_name}）` : '离职办理详情'"
    width="min(1060px, calc(100vw - 32px))"
    top="4vh"
    class="offboarding-detail-dialog"
    @update:model-value="$emit('update:modelValue', $event)"
  >
    <div v-loading="loading" class="detail-container">
      <template v-if="detail">
        <!-- 顶部状态与关键操作栏 -->
        <div class="detail-banner">
          <div class="banner-meta">
            <el-tag :type="STATUS_TAG[detail.status] || 'info'" size="large">
              {{ STATUS_LABEL[detail.status] || detail.status }}
            </el-tag>
            <el-tag :type="detail.account_deactivated_at ? 'danger' : 'success'" effect="plain">
              {{ detail.account_deactivated_at ? '账号已停用' : '账号在职可用' }}
            </el-tag>
            <el-tag :type="detail.email_released_at ? 'success' : 'warning'" effect="plain">
              {{ detail.email_released_at ? `邮箱已释放（${detail.released_email || '无邮箱'}）` : `当前邮箱：${detail.current_email || '未绑定'}` }}
            </el-tag>
          </div>
          <div class="banner-actions">
            <el-button v-if="detail.permissions?.can_approve" type="success" size="small" @click="handleApprove">
              审批通过
            </el-button>
            <el-button v-if="detail.permissions?.can_approve" type="danger" plain size="small" @click="handleReject">
              驳回申请
            </el-button>
            <el-button v-if="detail.permissions?.can_release_email" type="warning" plain size="small" @click="handleReleaseEmail">
              提前释放企业邮箱
            </el-button>
            <el-button v-if="detail.permissions?.can_deactivate" type="danger" size="small" @click="handleDeactivate">
              立即停用账号
            </el-button>
            <el-button v-if="detail.permissions?.can_complete" type="primary" size="small" @click="handleComplete">
              确认办结离职
            </el-button>
            <el-button v-if="detail.permissions?.can_cancel" type="info" plain size="small" @click="handleCancel">
              取消/撤回
            </el-button>
          </div>
        </div>

        <el-tabs v-model="activeTab" class="detail-tabs">
          <!-- Tab 1: 总览与基本信息 -->
          <el-tab-pane label="总览与审批" name="overview">
            <el-descriptions :column="2" border size="small">
              <el-descriptions-item label="离职单号">{{ detail.case_no }}</el-descriptions-item>
              <el-descriptions-item label="发起方式">{{ detail.initiate_source === 'self_apply' ? '员工自发起' : '行政直接发起' }}</el-descriptions-item>
              <el-descriptions-item label="离职员工">{{ detail.employee_name }}（{{ detail.username }}）</el-descriptions-item>
              <el-descriptions-item label="部门 / 职位">{{ detail.department || '-' }} / {{ detail.position || '-' }}</el-descriptions-item>
              <el-descriptions-item label="入职日期">{{ detail.hire_date || '-' }}</el-descriptions-item>
              <el-descriptions-item label="离职类型">{{ RESIGNATION_TYPE_LABEL[detail.resignation_type] || detail.resignation_type }}</el-descriptions-item>
              <el-descriptions-item label="最后工作日">{{ detail.last_working_date }}</el-descriptions-item>
              <el-descriptions-item label="计划自动停用时间">
                {{ formatDateTime(detail.scheduled_deactivate_at) }}
                <el-tag size="small" :type="detail.auto_deactivate_enabled ? 'success' : 'info'" style="margin-left: 6px">
                  {{ detail.auto_deactivate_enabled ? '自动停用已开' : '仅手动停用' }}
                </el-tag>
              </el-descriptions-item>
              <el-descriptions-item label="直属主管">{{ detail.manager_approver_name || '-' }}</el-descriptions-item>
              <el-descriptions-item label="行政跟进专员">{{ detail.hr_owner_name || '-' }}</el-descriptions-item>
              <el-descriptions-item label="账号停用时间">
                {{ detail.account_deactivated_at ? `${formatDateTime(detail.account_deactivated_at)}（${detail.account_deactivated_by_name}）` : '尚未停用' }}
              </el-descriptions-item>
              <el-descriptions-item label="邮箱归档与释放">
                {{ detail.email_released_at ? `${detail.released_email || '无邮箱'} · ${formatDateTime(detail.email_released_at)} 已释放` : (detail.current_email || '未绑定') }}
              </el-descriptions-item>
              <el-descriptions-item label="离职原因" :span="2">{{ detail.resignation_reason || '-' }}</el-descriptions-item>
              <el-descriptions-item label="备注" :span="2">{{ detail.remarks || '-' }}</el-descriptions-item>
            </el-descriptions>

            <div class="section-block" style="margin-top: 16px">
              <div class="section-header">
                <h4>凭证附件（离职申请书 / 交接单 / 离职证明）</h4>
                <el-upload
                  :show-file-list="false"
                  :http-request="handleUploadAttachment"
                >
                  <el-button type="primary" plain size="small">上传凭证附件</el-button>
                </el-upload>
              </div>
              <el-table v-if="detail.attachments?.length" :data="detail.attachments" size="small" border>
                <el-table-column prop="original_name" label="文件名" min-width="200" show-overflow-tooltip />
                <el-table-column prop="uploaded_by_name" label="上传人" width="120" />
                <el-table-column label="上传时间" width="160">
                  <template #default="{ row }">{{ formatDateTime(row.uploaded_at) }}</template>
                </el-table-column>
                <el-table-column label="操作" width="120" align="center">
                  <template #default="{ row }">
                    <el-link :href="downloadOffboardingAttachmentUrl(row.id)" target="_blank" type="primary" style="margin-right: 10px">下载</el-link>
                    <el-button link type="danger" size="small" @click="handleDeleteAttachment(row)">删除</el-button>
                  </template>
                </el-table-column>
              </el-table>
              <el-empty v-else description="暂无上传附件" :image-size="48" />
            </div>
          </el-tab-pane>

          <!-- Tab 2: 系统业务全景扫描与一键交接 -->
          <el-tab-pane label="业务全景扫描与一键联动" name="business">
            <template v-if="scan">
              <el-row :gutter="12" class="scan-cards">
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.workflow_task_count }}</div>
                    <div class="scan-label">项目执行任务</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.manager_project_count }}</div>
                    <div class="scan-label">项目/客户主责</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.non_project_task_count }}</div>
                    <div class="scan-label">非项目任务</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.future_shift_count }}</div>
                    <div class="scan-label">未来排班/值班</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.summary.pending_attendance_count }}</div>
                    <div class="scan-label">待审考勤/请假</div>
                  </div>
                </el-col>
                <el-col :xs="12" :sm="4">
                  <div class="scan-card">
                    <div class="scan-num">{{ scan.attendance?.annual_leave_days ?? '-' }}</div>
                    <div class="scan-label">本年年假额度(天)</div>
                  </div>
                </el-col>
              </el-row>

              <!-- 批量转交操作条 -->
              <div v-if="detail.permissions?.can_manage_handover" class="transfer-bar">
                <el-select v-model="transferTargetId" filterable placeholder="选择在职交接人（用于一键转交）" style="width: 260px">
                  <el-option
                    v-for="p in handoverCandidates"
                    :key="p.id"
                    :label="`${p.display_name}${p.department ? `（${p.department}）` : ''}`"
                    :value="p.id"
                  />
                </el-select>
                <el-button
                  type="primary"
                  size="small"
                  :disabled="!transferTargetId || (scan.summary.workflow_task_count + scan.summary.non_project_task_count + scan.summary.active_recurrence_count === 0)"
                  :loading="actionLoading"
                  @click="handleTransferAllTasks"
                >
                  一键转交全部执行/个人任务
                </el-button>
                <el-button
                  type="primary"
                  plain
                  size="small"
                  :disabled="!transferTargetId || scan.summary.manager_project_count === 0"
                  :loading="actionLoading"
                  @click="handleTransferAllManagers"
                >
                  一键转交全部项目主负责人
                </el-button>
                <el-button
                  type="warning"
                  plain
                  size="small"
                  :disabled="scan.summary.future_shift_count === 0"
                  :loading="actionLoading"
                  @click="handleCleanFutureShifts"
                >
                  一键清理未来排班与值班
                </el-button>
                <el-button size="small" @click="refreshDetail">刷新扫描</el-button>
              </div>

              <!-- 明细展示 -->
              <el-collapse v-model="openScanPanels">
                <el-collapse-item :title="`项目执行任务与协作职责（${scan.summary.workflow_task_count}）`" name="wf">
                  <el-table :data="[...(scan.workflow_tasks || []), ...(scan.project_responsibilities || [])]" size="small" border>
                    <el-table-column prop="module" label="板块" width="110" />
                    <el-table-column prop="order_no" label="单号" width="160" />
                    <el-table-column prop="title" label="项目名称" min-width="200" show-overflow-tooltip />
                    <el-table-column prop="status" label="状态" width="120" />
                  </el-table>
                </el-collapse-item>

                <el-collapse-item :title="`项目经理 / 客户经理主责（${scan.summary.manager_project_count}）`" name="pm">
                  <el-table :data="scan.manager_projects || []" size="small" border>
                    <el-table-column prop="module" label="板块" width="110" />
                    <el-table-column prop="role" label="主责角色" width="130" />
                    <el-table-column prop="order_no" label="单号" width="160" />
                    <el-table-column prop="title" label="项目名称" min-width="200" show-overflow-tooltip />
                    <el-table-column prop="status" label="状态" width="120" />
                  </el-table>
                </el-collapse-item>

                <el-collapse-item :title="`非项目任务（${scan.summary.non_project_task_count}）与周期模板（${scan.summary.active_recurrence_count}）`" name="tasks">
                  <el-table :data="scan.non_project_tasks || []" size="small" border>
                    <el-table-column prop="title" label="任务名称" min-width="220" />
                    <el-table-column prop="status" label="状态" width="110" />
                    <el-table-column prop="due_date" label="截止日期" width="130" />
                  </el-table>
                </el-collapse-item>

                <el-collapse-item :title="`最后工作日（${scan.cutoff_date}）之后的未来排班与值班（${scan.summary.future_shift_count}）`" name="shifts">
                  <div class="shift-list">
                    <el-tag v-for="s in scan.future_shift_overrides || []" :key="`o-${s.id}`" style="margin: 4px">
                      单日排班：{{ s.date }} ({{ s.shift_code }})
                    </el-tag>
                    <el-tag v-for="s in scan.future_weekend_duties || []" :key="`w-${s.date}`" type="warning" style="margin: 4px">
                      周末值班：{{ s.date }}
                    </el-tag>
                    <el-tag v-for="s in scan.future_night_duties || []" :key="`n-${s.date}`" type="danger" style="margin: 4px">
                      周末夜班：{{ s.date }}
                    </el-tag>
                    <span v-if="scan.summary.future_shift_count === 0" class="muted-text">无未来排班与值班安排</span>
                  </div>
                </el-collapse-item>
              </el-collapse>
            </template>
          </el-tab-pane>

          <!-- Tab 3: 多部门交接核销清单 -->
          <el-tab-pane :label="`交接核销清单 (${detail.checklist_progress.completed}/${detail.checklist_progress.total})`" name="checklist">
            <div class="section-header" style="margin-bottom: 12px">
              <span class="muted-text">
                办结前必办剩余 {{ detail.checklist_progress.required_pending }} 项 · 停用前必办剩余 {{ detail.checklist_progress.deactivate_blocker_pending }} 项
              </span>
              <el-button v-if="detail.permissions?.can_manage_handover" type="primary" plain size="small" @click="addItemVisible = true">
                增补临时交接项
              </el-button>
            </div>

            <el-table :data="detail.checklist_items || []" size="small" border>
              <el-table-column label="分类" width="130">
                <template #default="{ row }">{{ CATEGORY_LABELS[row.category] || row.category }}</template>
              </el-table-column>
              <el-table-column label="交接事项" min-width="220">
                <template #default="{ row }">
                  <div class="item-title-cell">
                    <span>{{ row.title }}</span>
                    <el-tag v-if="row.is_required_before_deactivate" type="danger" size="small" style="margin-left: 6px">停用必办</el-tag>
                    <el-tag v-else-if="row.is_required_before_complete" type="warning" size="small" style="margin-left: 6px">办结必办</el-tag>
                  </div>
                  <div v-if="row.description" class="item-desc">{{ row.description }}</div>
                </template>
              </el-table-column>
              <el-table-column prop="assignee_name" label="核销责任人" width="120">
                <template #default="{ row }">{{ row.assignee_name || '行政部' }}</template>
              </el-table-column>
              <el-table-column label="核销状态" width="100" align="center">
                <template #default="{ row }">
                  <el-tag :type="row.status === 'completed' ? 'success' : row.status === 'not_applicable' ? 'info' : 'warning'" size="small">
                    {{ row.status === 'completed' ? '已核销' : row.status === 'not_applicable' ? '不涉及' : '待处理' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="核销备注 / 时间" min-width="170">
                <template #default="{ row }">
                  <div>{{ row.note || '-' }}</div>
                  <div v-if="row.completed_at" class="item-desc">{{ row.completed_by_name }} · {{ formatDateTime(row.completed_at) }}</div>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="150" fixed="right" align="center">
                <template #default="{ row }">
                  <template v-if="row.can_operate">
                    <el-button v-if="row.status === 'pending'" link type="success" size="small" @click="handleCheckItem(row, 'completed')">
                      确认核销
                    </el-button>
                    <el-button v-if="row.status === 'pending'" link type="info" size="small" @click="handleCheckItem(row, 'not_applicable')">
                      不涉及
                    </el-button>
                    <el-button v-else link type="warning" size="small" @click="handleCheckItem(row, 'pending')">
                      重置
                    </el-button>
                  </template>
                  <span v-else class="muted-text">-</span>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>

          <!-- Tab 4: 操作与审计时间轴 -->
          <el-tab-pane label="操作与审计日志" name="logs">
            <el-timeline>
              <el-timeline-item
                v-for="log in detail.action_logs || []"
                :key="log.id"
                :timestamp="formatDateTime(log.created_at)"
                placement="top"
              >
                <div class="log-entry">
                  <strong>{{ log.actor_name }}</strong>
                  <span style="margin-left: 8px">{{ log.detail }}</span>
                </div>
              </el-timeline-item>
            </el-timeline>
          </el-tab-pane>
        </el-tabs>
      </template>
    </div>

    <template #footer>
      <el-button @click="$emit('update:modelValue', false)">关闭</el-button>
    </template>

    <!-- 增补临时交接项弹窗 -->
    <DraggableFormDialog v-model="addItemVisible" title="增补临时交接项" width="min(520px, calc(100vw - 32px))" append-to-body>
      <AppForm ref="addItemFormRef" :model="addItemForm" :rules="addItemRules" label-width="105px">
        <el-form-item label="分类" prop="category">
          <el-select v-model="addItemForm.category" style="width: 100%">
            <el-option v-for="(label, key) in CATEGORY_LABELS" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="交接事项" prop="title">
          <el-input v-model="addItemForm.title" maxlength="120" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="addItemForm.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="核销责任人">
          <el-select v-model="addItemForm.assignee_user_id" filterable clearable style="width: 100%">
            <el-option
              v-for="p in handoverCandidates"
              :key="p.id"
              :label="`${p.display_name}${p.department ? `（${p.department}）` : ''}`"
              :value="p.id"
            />
          </el-select>
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="停用前必办">
              <el-switch v-model="addItemForm.is_required_before_deactivate" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="办结前必办">
              <el-switch v-model="addItemForm.is_required_before_complete" />
            </el-form-item>
          </el-col>
        </el-row>
      </AppForm>
      <template #footer>
        <el-button @click="addItemVisible = false">取消</el-button>
        <el-button type="primary" :loading="actionLoading" @click="submitAddItem">确定添加</el-button>
      </template>
    </DraggableFormDialog>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { formatBusinessDateTimeMinute as formatDateTime } from '@/utils/dateTime'
import {
  addOffboardingChecklistItem,
  approveOffboardingCase,
  cancelOffboardingCase,
  cleanOffboardingFutureShifts,
  completeOffboardingCase,
  deactivateOffboardingAccount,
  deleteOffboardingAttachment,
  downloadOffboardingAttachmentUrl,
  getOffboardingCaseDetail,
  getOffboardingPeopleOptions,
  rejectOffboardingCase,
  releaseOffboardingEmail,
  transferOffboardingManagers,
  transferOffboardingTasks,
  updateOffboardingChecklistItem,
  uploadOffboardingAttachment,
} from '@/api/offboarding'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  caseId: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'changed'])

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
const CATEGORY_LABELS = {
  admin_asset: '行政与办公资产',
  it_account: 'IT 与外部账号',
  business: '业务与文档交接',
  finance: '财务与薪资',
  hr: '人事手续',
}

const loading = ref(false)
const actionLoading = ref(false)
const activeTab = ref('overview')
const openScanPanels = ref(['wf', 'pm', 'shifts'])
const detail = ref(null)
const peopleOptions = ref([])
const transferTargetId = ref('')

const addItemVisible = ref(false)
const addItemFormRef = ref(null)
const addItemForm = reactive({
  category: 'admin_asset',
  title: '',
  description: '',
  assignee_user_id: '',
  is_required_before_complete: true,
  is_required_before_deactivate: false,
})
const addItemRules = {
  category: [{ required: true, message: '请选择分类', trigger: 'change' }],
  title: [{ required: true, message: '请输入交接事项', trigger: 'blur' }],
}

const scan = computed(() => detail.value?.business_scan || null)
const handoverCandidates = computed(() =>
  peopleOptions.value.filter((p) => p.id !== detail.value?.employee_id)
)

const refreshDetail = async () => {
  if (!props.caseId) return
  loading.value = true
  try {
    detail.value = await getOffboardingCaseDetail(props.caseId)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载离职详情失败')
  } finally {
    loading.value = false
  }
}

const applyUpdated = (updated, msg) => {
  detail.value = updated
  if (msg) ElMessage.success(msg)
  emit('changed', updated)
}

const handleApprove = async () => {
  try {
    const { value } = await ElMessageBox.prompt('可填写审批意见（选填）', '审批通过确认', {
      confirmButtonText: '同意通过',
      cancelButtonText: '取消',
    })
    const updated = await approveOffboardingCase(props.caseId, { note: value || undefined })
    applyUpdated(updated, '审批已通过')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '操作失败')
  }
}

const handleReject = async () => {
  try {
    const { value } = await ElMessageBox.prompt('请输入驳回原因', '驳回离职申请', {
      confirmButtonText: '确认驳回',
      cancelButtonText: '取消',
      inputValidator: (v) => (v && v.trim() ? true : '请填写驳回原因'),
    })
    const updated = await rejectOffboardingCase(props.caseId, { note: value.trim() })
    applyUpdated(updated, '已驳回离职申请')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '操作失败')
  }
}

const handleCancel = async () => {
  try {
    const { value } = await ElMessageBox.prompt('请输入取消/撤回原因', '取消离职单', {
      confirmButtonText: '确认取消',
      cancelButtonText: '返回',
    })
    const updated = await cancelOffboardingCase(props.caseId, { reason: value || undefined })
    applyUpdated(updated, '离职单已取消')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '取消失败')
  }
}

const handleReleaseEmail = async () => {
  try {
    await ElMessageBox.confirm(
      `确认归档并释放企业邮箱「${detail.value?.current_email || '未绑定'}」？释放后将删除该员工的 SMTP 发件授权并清空其邮箱绑定，以便新员工复用该邮箱。`,
      '释放企业邮箱确认',
      { type: 'warning' }
    )
    const updated = await releaseOffboardingEmail(props.caseId, {})
    applyUpdated(updated, '企业邮箱已归档并释放，可供新员工复用')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '释放邮箱失败')
  }
}

const handleDeactivate = async () => {
  const hasBlockers = (detail.value?.checklist_progress?.deactivate_blocker_pending || 0) > 0
  try {
    await ElMessageBox.confirm(
      hasBlockers
        ? `当前仍有 ${detail.value.checklist_progress.deactivate_blocker_pending} 项「停用前必办」未核销。确认强制立即停用该账号、强制踢出在线会话并释放企业邮箱？`
        : '确认立即停用该员工账号？停用后该员工将被强制下线、禁止登录，同时按配置自动释放企业邮箱并清理未来排班。',
      '立即停用账号确认',
      { type: 'warning', confirmButtonText: '确认停用', cancelButtonText: '取消' }
    )
    const updated = await deactivateOffboardingAccount(props.caseId, {
      force_ignore_blockers: hasBlockers,
      complete_immediately: false,
    })
    applyUpdated(updated, '账号已停用并踢出在线会话')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '停用账号失败')
  }
}

const handleComplete = async () => {
  try {
    await ElMessageBox.confirm(
      '确认办结该离职档案？若账号尚未停用将同步执行停用、邮箱释放与排班清理。',
      '办结离职确认',
      { type: 'warning' }
    )
    const updated = await completeOffboardingCase(props.caseId, {})
    applyUpdated(updated, '离职手续已全部办结')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '办结失败')
  }
}

const handleCheckItem = async (row, nextStatus) => {
  try {
    let note = row.note || ''
    if (nextStatus !== 'pending') {
      const { value } = await ElMessageBox.prompt(
        `交接项「${row.title}」核销备注（选填）`,
        nextStatus === 'completed' ? '确认已核销' : '标记为不涉及',
        { inputValue: note }
      )
      note = value || ''
    }
    const updated = await updateOffboardingChecklistItem(row.id, { status: nextStatus, note })
    applyUpdated(updated, '交接项状态已更新')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '更新失败')
  }
}

const submitAddItem = async () => {
  const valid = await addItemFormRef.value?.validate().catch(() => false)
  if (!valid) return
  actionLoading.value = true
  try {
    const updated = await addOffboardingChecklistItem(props.caseId, {
      ...addItemForm,
      assignee_user_id: addItemForm.assignee_user_id || null,
    })
    addItemVisible.value = false
    addItemForm.title = ''
    addItemForm.description = ''
    applyUpdated(updated, '临时交接项已添加')
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '添加失败')
  } finally {
    actionLoading.value = false
  }
}

const handleTransferAllTasks = async () => {
  actionLoading.value = true
  try {
    const res = await transferOffboardingTasks(props.caseId, {
      target_user_id: transferTargetId.value,
      transfer_all: true,
    })
    applyUpdated(res.case, '已完成在途执行/个人任务一键转交')
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '任务转交失败')
  } finally {
    actionLoading.value = false
  }
}

const handleTransferAllManagers = async () => {
  actionLoading.value = true
  try {
    const res = await transferOffboardingManagers(props.caseId, {
      target_user_id: transferTargetId.value,
      transfer_all: true,
    })
    applyUpdated(res.case, '已完成项目主负责人一键转交')
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '主责转交失败')
  } finally {
    actionLoading.value = false
  }
}

const handleCleanFutureShifts = async () => {
  actionLoading.value = true
  try {
    const res = await cleanOffboardingFutureShifts(props.caseId, {})
    applyUpdated(res.case, '未来排班与值班已清理')
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '排班清理失败')
  } finally {
    actionLoading.value = false
  }
}

const handleUploadAttachment = async ({ file }) => {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('attachment_type', 'handover_form')
  try {
    await uploadOffboardingAttachment(props.caseId, formData)
    ElMessage.success('附件已上传')
    await refreshDetail()
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '上传失败')
  }
}

const handleDeleteAttachment = async (row) => {
  try {
    await ElMessageBox.confirm(`确认删除附件「${row.original_name}」？`, '删除确认', { type: 'warning' })
    await deleteOffboardingAttachment(row.id)
    ElMessage.success('附件已删除')
    await refreshDetail()
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(err?.response?.data?.detail || '删除失败')
  }
}

watch(
  () => [props.modelValue, props.caseId],
  async ([visible, id]) => {
    if (visible && id) {
      activeTab.value = 'overview'
      transferTargetId.value = ''
      refreshDetail()
      try {
        peopleOptions.value = await getOffboardingPeopleOptions()
      } catch {
        peopleOptions.value = []
      }
    }
  }
)
</script>

<style scoped>
.detail-banner {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  background: var(--el-fill-color-lighter);
  border-radius: 8px;
  margin-bottom: 12px;
}
.banner-meta,
.banner-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.scan-cards {
  margin-bottom: 14px;
}
.scan-card {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 10px 12px;
  text-align: center;
  background: var(--el-bg-color);
}
.scan-num {
  font-size: 20px;
  font-weight: 700;
  color: var(--el-color-primary);
}
.scan-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-top: 2px;
}
.transfer-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
  padding: 10px 12px;
  background: var(--el-fill-color-light);
  border-radius: 8px;
}
.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}
.section-header h4 {
  margin: 0;
  font-size: 14px;
}
.item-title-cell {
  display: flex;
  align-items: center;
  font-weight: 500;
}
.item-desc,
.muted-text {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.shift-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
}
</style>
