<template>
  <div class="profile-page">
    <el-card shadow="never" class="common-page-card profile-card">
      <template #header>
        <div class="card-header">
          <div>
            <h2>个人中心</h2>
            <p>管理登录密码，查看个人账号和发件邮箱状态。</p>
          </div>
          <el-tag :type="statusType" effect="plain">{{ statusLabel }}</el-tag>
        </div>
      </template>

      <CollapsibleHint><el-alert
        title="企业邮箱和 SMTP 发件凭据由管理员统一维护。如需新增、替换或重新验证，请联系系统管理员。"
        type="info"
        :closable="false"
        show-icon
      /></CollapsibleHint>

      <AppForm label-position="top" class="profile-form" @submit.prevent>
        <el-row :gutter="18">
          <el-col :xs="24" :sm="12">
            <el-form-item label="登录账号">
              <ReadonlyField
                :model-value="session.username"
                source="auto"
                tooltip="登录账号由管理员维护，可选中复制"
              />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="姓名">
              <ReadonlyField
                :model-value="session.full_name"
                source="auto"
                tooltip="姓名由管理员维护，可选中复制"
              />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="企业邮箱">
              <ReadonlyField
                :model-value="mailAccount.email"
                source="auto"
                :placeholder="mailAccount.email ? '' : '未配置，请联系管理员'"
                tooltip="企业邮箱由管理员维护，可选中复制"
              />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="最近验证时间">
              <ReadonlyField
                :model-value="formatDateTime(mailAccount.verified_at)"
                source="auto"
                placeholder="尚未验证"
                tooltip="由系统记录的最近 SMTP 验证时间"
              />
            </el-form-item>
          </el-col>
        </el-row>

        <el-divider content-position="left">SMTP 发件状态</el-divider>
        <el-alert
          :title="mailStatusDescription"
          :type="mailAccount.is_verified ? 'success' : 'warning'"
          :closable="false"
          show-icon
        />
      </AppForm>

      <el-divider content-position="left">修改登录密码</el-divider>
      <CollapsibleHint><p class="password-hint">新密码为 8～128 个字符。修改成功后将退出登录，其他设备也需使用新密码重新登录。</p></CollapsibleHint>
      <AppForm
        ref="passwordFormRef"
        :model="passwordForm"
        :rules="passwordRules"
        :disabled="passwordSubmitting"
        label-position="top"
        class="password-form"
        @submit.prevent="submitPassword"
      >
        <el-form-item label="当前密码" prop="current_password">
          <el-input v-model="passwordForm.current_password" type="password" show-password
            autocomplete="current-password" placeholder="请输入当前登录密码" :maxlength="1024" />
        </el-form-item>
        <el-row :gutter="18">
          <el-col :xs="24" :sm="12">
            <el-form-item label="新密码" prop="new_password">
              <el-input v-model="passwordForm.new_password" type="password" show-password
                autocomplete="new-password" placeholder="请输入至少 8 位的新密码" :maxlength="128" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="确认新密码" prop="confirm_password">
              <el-input v-model="passwordForm.confirm_password" type="password" show-password
                autocomplete="new-password" placeholder="请再次输入新密码" :maxlength="128" />
            </el-form-item>
          </el-col>
        </el-row>
        <div class="password-actions">
          <el-button type="primary" native-type="submit" :loading="passwordSubmitting">修改密码</el-button>
          <el-button :disabled="passwordSubmitting" @click="passwordFormRef?.resetFields()">清空</el-button>
        </div>
      </AppForm>

      <el-divider content-position="left">离职申请与交接待办</el-divider>
      <div class="offboarding-profile-section" v-loading="offboardingLoading">
        <div class="offboarding-header-row">
          <span class="offboarding-tip">可在此发起本人离职申请，或处理指派给您的离职审批与交接办理待办。</span>
          <el-button
            type="warning"
            plain
            size="small"
            :disabled="hasActiveSelfOffboarding"
            @click="selfApplyDialogVisible = true"
          >
            {{ hasActiveSelfOffboarding ? '已有进行中的离职单' : '发起离职申请' }}
          </el-button>
        </div>

        <div v-if="myOffboarding.my_cases.length" class="offboarding-subblock">
          <h4>我的离职记录</h4>
          <el-table :data="myOffboarding.my_cases" size="small" border>
            <el-table-column prop="case_no" label="单号" width="150" />
            <el-table-column prop="last_working_date" label="最后工作日" width="115" />
            <el-table-column label="状态" width="120">
              <template #default="{ row }">
                <el-tag size="small">{{ OFFBOARDING_STATUS_LABEL[row.status] || row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="交接进度" width="100">
              <template #default="{ row }">
                {{ row.checklist_progress?.total ? `${row.checklist_progress.completed}/${row.checklist_progress.total}` : '-' }}
              </template>
            </el-table-column>
            <el-table-column label="操作" width="90" align="center">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openOffboardingDetail(row.id)">查看</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <div v-if="myOffboarding.pending_approvals.length" class="offboarding-subblock">
          <h4>待我审批的离职申请（{{ myOffboarding.pending_approvals.length }}）</h4>
          <el-table :data="myOffboarding.pending_approvals" size="small" border>
            <el-table-column prop="case_no" label="单号" width="150" />
            <el-table-column prop="employee_name" label="申请人" width="120" />
            <el-table-column prop="department" label="部门" width="120" />
            <el-table-column prop="last_working_date" label="最后工作日" width="115" />
            <el-table-column label="操作" width="90" align="center">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openOffboardingDetail(row.id)">去审批</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <div v-if="myOffboarding.pending_checklist_items.length" class="offboarding-subblock">
          <h4>待我办理的交接事项（{{ myOffboarding.pending_checklist_items.length }}）</h4>
          <el-table :data="myOffboarding.pending_checklist_items" size="small" border>
            <el-table-column prop="case_no" label="单号" width="150" />
            <el-table-column prop="employee_name" label="离职员工" width="110" />
            <el-table-column prop="title" label="待办交接事项" min-width="180" show-overflow-tooltip />
            <el-table-column prop="last_working_date" label="最后工作日" width="115" />
            <el-table-column label="操作" width="90" align="center">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openOffboardingDetail(row.case_id)">去办理</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </div>
    </el-card>

    <OffboardingFormDialog v-model="selfApplyDialogVisible" mode="self" @created="loadOffboarding" />
    <OffboardingDetailDialog v-model="offboardingDetailVisible" :case-id="selectedOffboardingCaseId" @changed="loadOffboarding" />
  </div>
</template>

<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import { getCurrentSession, getPersonalMailAccount, changePersonalPassword } from '@/api/auth'
import { getMyOffboarding } from '@/api/offboarding'
import { formatBusinessDateTimeMinute as formatDateTime } from '@/utils/dateTime'
import { clearAuthSession } from '@/utils/authSession'
import OffboardingFormDialog from '@/components/hr/OffboardingFormDialog.vue'
import OffboardingDetailDialog from '@/components/hr/OffboardingDetailDialog.vue'

const route = useRoute()
const router = useRouter()
const passwordFormRef = ref(null)
const passwordSubmitting = ref(false)
const passwordForm = reactive({ current_password: '', new_password: '', confirm_password: '' })
const passwordRules = {
  current_password: [{ required: true, message: '请输入当前密码', trigger: 'blur' }],
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 8, max: 128, message: '新密码长度应为 8 到 128 个字符', trigger: 'blur' },
    { validator: (_rule, value, callback) => callback(value && value === passwordForm.current_password
      ? new Error('新密码不能与当前密码相同') : undefined), trigger: 'blur' },
  ],
  confirm_password: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    { validator: (_rule, value, callback) => callback(value !== passwordForm.new_password
      ? new Error('两次输入的新密码不一致') : undefined), trigger: 'blur' },
  ],
}

async function submitPassword() {
  if (passwordSubmitting.value || !passwordFormRef.value) return
  try { await passwordFormRef.value.validate() } catch { return }
  passwordSubmitting.value = true
  try {
    await changePersonalPassword({ ...passwordForm })
  } catch (error) {
    passwordSubmitting.value = false
    await nextTick()
    await passwordFormRef.value?.applyServerErrors(error)
    return
  }
  passwordFormRef.value.resetFields()
  clearAuthSession()
  sessionStorage.setItem('password-change-completed', '1')
  // 整页跳转同时关闭当前页的聊天连接和后台轮询。
  window.location.replace(router.resolve('/login').href)
}

const session = reactive({ username: '', full_name: '' })
const mailAccount = reactive({
  email: null,
  is_bound: false,
  is_verified: false,
  verified_at: null,
  updated_at: null,
})

const statusLabel = computed(() => {
  if (mailAccount.is_verified) return '邮箱已验证'
  if (mailAccount.is_bound) return '邮箱待验证'
  return '邮箱未绑定'
})
const statusType = computed(() => mailAccount.is_verified ? 'success' : (mailAccount.is_bound ? 'warning' : 'info'))
const mailStatusDescription = computed(() => {
  if (mailAccount.is_verified) return '发件邮箱已经由管理员配置并验证，可以发送项目邮件和工作报告。'
  if (mailAccount.is_bound) return '管理员已经保存发件凭据，但尚未通过 SMTP 验证，请联系管理员重新验证。'
  if (mailAccount.email) return '企业邮箱已维护，但管理员尚未配置 SMTP 发件凭据。'
  return '尚未维护企业邮箱，请联系管理员配置。'
})
const OFFBOARDING_STATUS_LABEL = {
  pending_manager: '待主管审批',
  pending_hr: '待行政审批',
  handover_in_progress: '交接办理中',
  deactivated: '已停用待收尾',
  completed: '已办结离职',
  rejected: '已驳回',
  cancelled: '已取消',
}
const offboardingLoading = ref(false)
const selfApplyDialogVisible = ref(false)
const offboardingDetailVisible = ref(false)
const selectedOffboardingCaseId = ref('')
const myOffboarding = reactive({
  my_cases: [],
  pending_approvals: [],
  pending_checklist_items: [],
})
const hasActiveSelfOffboarding = computed(() =>
  myOffboarding.my_cases.some((c) => ['pending_manager', 'pending_hr', 'handover_in_progress', 'deactivated'].includes(c.status))
)
function openOffboardingDetail(caseId) {
  selectedOffboardingCaseId.value = caseId
  offboardingDetailVisible.value = true
}
function syncOffboardingFromRoute() {
  const qId = typeof route.query.offboardingCaseId === 'string' ? route.query.offboardingCaseId.trim() : ''
  if (qId) openOffboardingDetail(qId)
}
watch(() => route.query.offboardingCaseId, (val) => {
  if (typeof val === 'string' && val.trim()) openOffboardingDetail(val.trim())
})
watch(offboardingDetailVisible, (visible) => {
  if (!visible && route.query.offboardingCaseId) {
    const nextQuery = { ...route.query }
    delete nextQuery.offboardingCaseId
    router.replace({ query: nextQuery })
  }
})
async function loadOffboarding() {
  offboardingLoading.value = true
  try {
    const data = await getMyOffboarding()
    myOffboarding.my_cases = data?.my_cases || []
    myOffboarding.pending_approvals = data?.pending_approvals || []
    myOffboarding.pending_checklist_items = data?.pending_checklist_items || []
  } catch {
    // 若离职表尚未迁移则静默降级，不影响个人中心其余功能
  } finally {
    offboardingLoading.value = false
  }
}

async function load() {
  try {
    const [sessionData, accountData] = await Promise.all([
      getCurrentSession(),
      getPersonalMailAccount(),
    ])
    Object.assign(session, sessionData)
    Object.assign(mailAccount, accountData)
  } catch (error) {
    ElMessage.error(error?.detail || '加载个人中心信息失败')
  }
  loadOffboarding()
  syncOffboardingFromRoute()
}

onMounted(load)
</script>

<style scoped>
.profile-page { display: flex; justify-content: center; padding: 8px 0 24px; }
.profile-card { width: min(860px, 100%); }
.card-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; }
.card-header h2 { margin: 0; color: var(--el-text-color-primary); font-size: 20px; }
.card-header p { margin: 6px 0 0; color: var(--el-text-color-secondary); font-size: 13px; }
.profile-form { margin-top: 20px; }
.password-hint { margin: 0 0 18px; font-size: 13px; color: var(--el-text-color-secondary); line-height: 1.6; }
.password-actions { display: flex; gap: 12px; }
.password-actions .el-button + .el-button { margin-left: 0; }
.offboarding-header-row { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.offboarding-tip { font-size: 13px; color: var(--el-text-color-secondary); }
.offboarding-subblock { margin-top: 12px; }
.offboarding-subblock h4 { margin: 0 0 8px; font-size: 14px; color: var(--el-text-color-primary); }
@media (max-width: 600px) {
  .card-header { align-items: stretch; flex-direction: column; }
}
</style>
