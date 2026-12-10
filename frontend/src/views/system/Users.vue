<template>
  <el-card class="common-page-card page-card compact-list-card users-card">
    <template #header>
      <div class="card-header">
        <div>
          <span class="header-title">人员管理</span>
        </div>
        <div class="header-actions">
          <AttendanceRulesPopover annual-only />
          <TableColumnSettings settings-key="system-users" v-model="visibleColumnKeys" :columns="userColumns" title="用户列表字段" @reset="resetColumns" />
          <BatchDeleteToolbar v-if="canWriteUsers" :active="deleteMode" :selected-count="selectedRows.length" :loading="deleting" @enter="enterDeleteMode" @exit="exitDeleteMode" @confirm="confirmBatchDelete" />
          <el-button v-if="canWriteUsers && !deleteMode" type="primary" :icon="Plus" @click="handleAdd">新增用户</el-button>
        </div>
      </div>
    </template>

    <CollapsibleHint><el-alert
      class="mail-account-guide"
      title="发件邮箱由管理员统一维护：先填写用户的企业邮箱地址，再点击列表中的“配置凭据”填写 SMTP 密码或授权码并验证。"
      type="info"
      :closable="false"
      show-icon
    /></CollapsibleHint>

    <AppForm data-auto-draft="off" :inline="true" :model="searchForm" class="search-form">
      <el-form-item label="用户名">
        <el-input
          v-model="searchForm.username"
          placeholder="请输入用户名"
          clearable
          @input="handleTextInput"
          @clear="handleSearch"
          @keyup.enter="handleSearch"
        />
      </el-form-item>
      <el-form-item label="姓名">
        <el-input
          v-model="searchForm.full_name"
          placeholder="请输入姓名"
          clearable
          @input="handleTextInput"
          @clear="handleSearch"
          @keyup.enter="handleSearch"
        />
      </el-form-item>
      <el-form-item label="部门">
        <el-select v-model="searchForm.department" clearable placeholder="全部部门" style="width: 150px" @change="handleSearch">
          <el-option v-for="department in departments" :key="department" :label="department" :value="department" />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="handleSearch">查询</el-button>
        <el-button @click="resetSearch">重置</el-button>
      </el-form-item>
    </AppForm>
    <p v-if="officeFilterId" class="office-people-filter">当前：{{officeFilterLabel}} · {{officeFilterActive?'在用人员':'全部登记人员'}} <el-button link type="primary" @click="clearOfficeFilter">清除办公室筛选</el-button></p>

    <el-table ref="userTableRef" :data="tableData" v-loading="loading" row-key="id" border @selection-change="handleDeleteSelectionChange">
<OrderedTableColumns settings-key="system-users">
      <el-table-column v-if="deleteMode" type="selection" width="48" fixed="left" />
      <el-table-column column-key="username" v-if="isColumnVisible('username')" prop="username" label="用户名" min-width="120" show-overflow-tooltip />
      <el-table-column column-key="full_name" v-if="isColumnVisible('full_name')" prop="full_name" label="姓名" min-width="100" show-overflow-tooltip>
        <template #default="{ row }">{{ row.full_name || '-' }}</template>
      </el-table-column>
      <el-table-column column-key="city" v-if="isColumnVisible('city')" prop="city" label="城市" min-width="110"><template #default="{row}">{{row.city||'未设置'}}</template></el-table-column>
      <el-table-column column-key="department" v-if="isColumnVisible('department')" prop="department" label="所属部门" min-width="230">
        <template #default="{ row }"><button v-if="canManageDepartments && !deleteMode" type="button" class="department-cell-button" :aria-label="`调整${row.full_name || row.username}的所属部门`" title="点击调整所属部门" @click="openDepartmentDialog(row)"><DepartmentMemberships :user-id="row.id" :primary="row.department" :people="organizationPeople" /></button><DepartmentMemberships v-else :user-id="row.id" :primary="row.department" :people="organizationPeople" /></template>
      </el-table-column>
      <el-table-column column-key="is_management_trainee" v-if="isColumnVisible('is_management_trainee')" label="身份" min-width="110"><template #default="{row}"><el-tag v-if="row.is_management_trainee" type="success">管培生</el-tag><span v-else>普通员工</span></template></el-table-column>
      <el-table-column column-key="hire_date" v-if="isColumnVisible('hire_date')" label="入职时间" min-width="150"><template #default="{row}">{{annualLeaveDateLabel(row.hire_date)}}</template></el-table-column>
      <el-table-column column-key="annual_leave_days" v-if="isColumnVisible('annual_leave_days')" label="年假额度" min-width="170"><template #default="{row}">{{row.annual_leave_days==null?'待填写入职时间':`${row.annual_leave_days}天`}}</template></el-table-column>
      <el-table-column column-key="email" v-if="isColumnVisible('email')" prop="email" label="邮箱" min-width="220" show-overflow-tooltip>
        <template #default="{ row }">{{ row.email || '-' }}</template>
      </el-table-column>
      <el-table-column column-key="mail_profile" v-if="isColumnVisible('mail_profile')" label="邮件资料" min-width="240">
        <template #default="{ row }">
          <div class="mail-profile-cell">
            <span class="mail-profile-name" :title="row.mail_display_name || ''">
              {{ row.mail_display_name || row.full_name || row.username }}
            </span>
            <el-tag size="small" :type="row.mail_signature_enabled ? 'success' : 'info'">
              {{ row.mail_signature_enabled ? '签名已启用' : '无签名' }}
            </el-tag>
            <el-button v-if="canManageMailProfile && !deleteMode" type="primary" link size="small" @click="openMailProfileDialog(row)">管理</el-button>
          </div>
        </template>
      </el-table-column>
      <el-table-column column-key="mail_account" v-if="isColumnVisible('mail_account')" label="发件邮箱" width="170" align="center">
        <template #default="{ row }">
          <div class="mail-account-cell">
            <el-tag
              size="small"
              :type="row.mail_account_verified ? 'success' : (row.mail_account_bound ? 'warning' : 'info')"
            >
              {{ row.mail_account_verified ? '已验证' : (row.mail_account_bound ? '待验证' : '未配置') }}
            </el-tag>
            <el-button
              v-if="canManageMailAccount && !deleteMode"
              type="primary"
              link
              size="small"
              @click="openMailAccountDialog(row)"
            >配置凭据</el-button>
          </div>
        </template>
      </el-table-column>
      <el-table-column column-key="roles" v-if="isColumnVisible('roles')" label="角色" min-width="180">
        <template #default="{ row }">
          <template v-if="row.roles?.length">
            <el-tag
              v-for="role in row.roles"
              :key="role.id"
              class="role-tag"
              type="info"
            >
              {{ role.role_name }}
            </el-tag>
          </template>
          <el-text v-else type="info">未分配角色</el-text>
        </template>
      </el-table-column>
      <el-table-column column-key="is_active" v-if="isColumnVisible('is_active')" prop="is_active" label="状态" width="80" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'danger'">
            {{ row.is_active ? '启用' : '禁用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column column-key="created_at" v-if="isColumnVisible('created_at')" prop="created_at" label="创建时间" width="170">
        <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="详情" width="100" fixed="right" align="center">
        <template #default="{ row }">
          <BusinessDetailPopover :row="row" title="用户详情" popper-class="user-detail-popover">
            <template #content>
              <div class="user-detail-content">
                <el-descriptions :column="2" border size="small">
                  <el-descriptions-item label="用户名">{{ row.username || '-' }}</el-descriptions-item>
                  <el-descriptions-item label="姓名">{{ row.full_name || '-' }}</el-descriptions-item>
                  <el-descriptions-item label="城市">{{row.city||'未设置'}}</el-descriptions-item>
                  <el-descriptions-item label="部门"><DepartmentMemberships :user-id="row.id" :primary="row.department" :people="organizationPeople" /></el-descriptions-item>
                  <el-descriptions-item label="状态">{{ row.is_active ? '启用' : '禁用' }}</el-descriptions-item>
                  <el-descriptions-item label="邮箱" :span="2">{{ row.email || '-' }}</el-descriptions-item>
                  <el-descriptions-item label="角色" :span="2">{{ row.roles?.map(role => role.role_name).join('、') || '未分配角色' }}</el-descriptions-item>
                  <el-descriptions-item label="邮件显示名">{{ row.mail_display_name || row.full_name || row.username || '-' }}</el-descriptions-item>
                  <el-descriptions-item label="邮件签名">{{ row.mail_signature_enabled ? '签名已启用' : '无签名' }}</el-descriptions-item>
                  <el-descriptions-item label="发件邮箱">{{ row.mail_account_verified ? '已验证' : (row.mail_account_bound ? '待验证' : '未配置') }}</el-descriptions-item>
                  <el-descriptions-item label="创建时间">{{ row.created_at ? formatDateTime(row.created_at) : '-' }}</el-descriptions-item>
                </el-descriptions>
                <div v-if="canManageMailProfile && !deleteMode" class="user-detail-actions">
                  <el-button link type="primary" @click="openMailProfileDialog(row)">管理邮件资料</el-button>
                </div>
              </div>
            </template>
          </BusinessDetailPopover>
        </template>
      </el-table-column>
      <el-table-column v-if="!deleteMode" label="操作" width="260" fixed="right" align="center">
        <template #default="{ row }">
          <div class="user-row-actions">
            <el-button v-if="canWriteUsers" type="primary" link size="small" @click="handleEdit(row)">编辑</el-button>
            <el-button v-if="canAssignRoles" type="primary" link size="small" @click="handleAssignRoles(row)">角色</el-button>
            <el-button v-if="canResetPassword" type="primary" link size="small" @click="handleResetPassword(row)">改密</el-button>
            <el-button v-if="canManageSchedule" type="primary" link size="small" @click="handleShiftSettings(row)">排班设置</el-button>
            <el-button v-if="canManageOffboarding && row.is_active" type="danger" link size="small" @click="handleStartOffboarding(row)">离职</el-button>
          </div>
        </template>
      </el-table-column>
    </OrderedTableColumns>
</el-table>

    <el-pagination
      v-model:current-page="pagination.page"
      v-model:page-size="pagination.limit"
      :total="pagination.total"
      :page-sizes="[10, 20, 50]"
      layout="total, sizes, prev, pager, next, jumper"
      @size-change="handleSizeChange"
      @current-change="handleCurrentChange"
      style="margin-top: 20px"
    />

    <UserDepartmentDialog v-model="departmentDialogVisible" :user="departmentTarget" @saved="departmentSaved" />

    <!-- 对话框 -->
    <DraggableFormDialog
      v-model="dialogVisible"
      :title="dialogTitle"
      width="min(760px, calc(100vw - 32px))" top="5vh"
      class="user-employment-dialog"
      @close="resetForm"
    >
      <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="dialogTitle" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
      <div ref="userDialogBodyRef"><AppForm
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="100px"
      >
        <el-form-item label="用户名" prop="username">
          <el-input v-model="form.username" />
        </el-form-item>
        <el-form-item label="密码" prop="password" v-if="!form.id">
          <el-input v-model="form.password" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-form-item label="姓名" prop="full_name">
          <el-input v-model="form.full_name" />
        </el-form-item>
        <el-form-item label="城市" prop="office_city_id"><el-select v-model="form.office_city_id" clearable filterable placeholder="选择办公室城市" :disabled="!officesReady" @visible-change="value=>value&&loadOfficeCities()" style="width:100%"><el-option v-for="office in officeCities" :key="office.id" :label="office.city" :value="office.id" /></el-select><span v-if="officeError" class="office-city-error">{{officeError}}</span><span v-else>城市选项与办公室管理同步。</span></el-form-item>
        <el-form-item label="邮箱" prop="email">
          <el-input v-model="form.email" />
        </el-form-item>
        <el-form-item label="部门" prop="department">
          <el-select v-model="form.department" clearable placeholder="请选择部门" style="width: 100%">
            <el-option v-for="department in departments" :key="department" :label="department" :value="department" />
          </el-select>
        </el-form-item>
        <el-form-item label="身份" prop="is_management_trainee"><UserIdentityField v-model="form.is_management_trainee" /></el-form-item>
        <el-form-item label="入职时间" prop="hire_date"><el-date-picker v-model="form.hire_date" type="date" value-format="YYYY-MM-DD" format="YYYY年MM月DD日" placeholder="选择入职日期" clearable style="width:100%" /></el-form-item>
        <el-form-item label="当前年假额度"><ReadonlyField :model-value="annualPreview==null?'待填写入职时间':`${annualPreview}天`" source="auto" /></el-form-item>
        <p class="employment-hint"><span v-if="nextIncrease">下次增加：{{annualLeaveDateLabel(nextIncrease)}}。</span>6月30日及之前入职首年1天；之后入职首年0天、次年1月1日获1天。此后每满周年再过3个月加1天，上限10天。<AttendanceRulesPopover annual-only /></p>
        <el-form-item label="状态" prop="is_active">
          <el-switch v-model="form.is_active" />
        </el-form-item>
      </AppForm></div>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSubmit">确定</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="mailProfileDialogVisible"
      title="用户邮件资料"
      width="min(860px, calc(100vw - 32px))"
      top="5vh"
      class="user-mail-profile-dialog"
      :close-on-click-modal="false"
      @closed="resetMailProfileDialog"
    >
      <div v-loading="mailProfileLoading" class="mail-profile-dialog-body">
    <CollapsibleHint><el-alert
          :title="`当前用户：${mailProfileTargetUser?.full_name || mailProfileTargetUser?.username || ''}`"
          description="邮件显示名用于收件人和抄送栏；启用签名后，系统会在邮件发送时自动追加并保存快照。"
          type="info"
          :closable="false"
          show-icon
        /></CollapsibleHint>
        <AppForm :model="mailProfileForm" label-position="top" @submit.prevent>
          <el-form-item label="邮件显示名">
            <el-input
              v-model="mailProfileForm.recipient_display_name"
              maxlength="255"
              show-word-limit
              :placeholder="mailProfileTargetUser?.full_name || mailProfileTargetUser?.username || '请输入邮件显示名'"
            />
          </el-form-item>
          <el-form-item label="启用邮件签名">
            <el-switch v-model="mailProfileForm.signature_enabled" />
          </el-form-item>
          <el-form-item label="富文本签名">
            <MailSignatureEditor
              v-model="mailProfileForm.signature_html"
              v-model:text-value="mailProfileForm.signature_text"
            />
          </el-form-item>
        </AppForm>
      </div>
      <template #footer>
        <el-button :disabled="mailProfileSaving" @click="mailProfileDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="mailProfileSaving" @click="saveMailProfile">保存邮件资料</el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="mailAccountDialogVisible"
      title="配置用户发件邮箱"
      width="min(560px, calc(100vw - 32px))"
      @closed="resetMailAccountDialog"
    >
      <CollapsibleHint><el-alert
        :title="`当前用户：${mailTargetUser?.full_name || mailTargetUser?.username || ''}`"
        description="SMTP 密码或授权码将使用 AES-256-GCM 加密保存，保存后不会在页面或接口中回显。"
        type="info"
        :closable="false"
        show-icon
      /></CollapsibleHint>
      <el-descriptions class="mail-account-summary" :column="1" border size="small">
        <el-descriptions-item label="企业邮箱">{{ mailTargetUser?.email || '未配置' }}</el-descriptions-item>
        <el-descriptions-item label="验证状态">
          <el-tag :type="mailAccount.is_verified ? 'success' : (mailAccount.is_bound ? 'warning' : 'info')">
            {{ mailAccount.is_verified ? '已验证' : (mailAccount.is_bound ? '待验证' : '未配置') }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="最近验证">{{ formatDateTime(mailAccount.verified_at) || '-' }}</el-descriptions-item>
      </el-descriptions>
      <AppForm label-position="top" class="mail-account-form" @submit.prevent>
        <el-form-item :label="mailAccount.is_bound ? '新 SMTP 密码/授权码（填写后覆盖原凭据）' : 'SMTP 密码/授权码'" required>
          <el-input
            v-model="mailAuthorizationCode"
            type="password"
            show-password
            maxlength="500"
            autocomplete="new-password"
            :disabled="!mailTargetUser?.email"
            placeholder="请输入该企业邮箱的 SMTP 密码或授权码"
            @keyup.enter="saveAndVerifyMailAccount"
          />
        </el-form-item>
      </AppForm>
      <el-alert
        v-if="!mailTargetUser?.email"
        title="请先编辑该用户并填写企业邮箱地址，再配置发件凭据。"
        type="warning"
        :closable="false"
        show-icon
      />
      <template #footer>
        <div class="mail-account-footer">
          <el-button
            v-if="mailAccount.is_bound"
            type="danger"
            plain
            :loading="mailAccountSubmitting"
            @click="removeMailAccount"
          >解除绑定</el-button>
          <span class="footer-spacer" />
          <el-button
            v-if="mailAccount.is_bound"
            :loading="mailAccountSubmitting"
            @click="verifyMailAccount"
          >重新验证</el-button>
          <el-button
            type="primary"
            :loading="mailAccountSubmitting"
            :disabled="!mailTargetUser?.email || !mailAuthorizationCode.trim()"
            @click="saveAndVerifyMailAccount"
          >保存并验证</el-button>
        </div>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="passwordDialogVisible"
      title="修改用户密码"
      width="480px"
      @closed="resetPasswordForm"
    >
      <el-alert
        :title="`当前用户：${passwordTargetUser?.full_name || passwordTargetUser?.username || ''}`"
        description="系统不会读取或展示该用户的旧密码。修改后请将新密码安全告知用户。"
        type="warning"
        :closable="false"
        show-icon
      />
      <AppForm
        ref="passwordFormRef"
        :model="passwordForm"
        :rules="passwordRules"
        label-width="100px"
        class="password-form"
      >
        <el-form-item label="新密码" prop="newPassword">
          <el-input
            v-model="passwordForm.newPassword"
            type="password"
            show-password
            autocomplete="new-password"
            maxlength="128"
            placeholder="至少输入 8 个字符"
          />
        </el-form-item>
        <el-form-item label="确认密码" prop="confirmPassword">
          <el-input
            v-model="passwordForm.confirmPassword"
            type="password"
            show-password
            autocomplete="new-password"
            maxlength="128"
            @keyup.enter="submitPasswordReset"
          />
        </el-form-item>
      </AppForm>
      <template #footer>
        <el-button @click="passwordDialogVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="passwordSubmitting"
          @click="submitPasswordReset"
        >
          确认修改
        </el-button>
      </template>
    </DraggableFormDialog>

    <DraggableFormDialog
      v-model="roleDialogVisible"
      title="分配用户角色"
      width="520px"
      @closed="resetRoleForm"
    >
      <CollapsibleHint><el-alert
        :title="`当前用户：${selectedUser?.full_name || selectedUser?.username || ''}`"
        type="info"
        :closable="false"
        show-icon
      /></CollapsibleHint>
      <AppForm label-width="90px" class="role-form">
        <el-form-item label="角色">
          <el-select
            v-model="selectedRoleIds"
            multiple
            filterable
            collapse-tags
            collapse-tags-tooltip
            placeholder="请选择角色"
            style="width: 100%"
          >
            <el-option
              v-for="role in availableRoles"
              :key="role.id"
              :label="role.role_name"
              :value="role.id"
            />
          </el-select>
        </el-form-item>
      </AppForm>
      <template #footer>
        <el-button @click="roleDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingRoles" @click="saveUserRoles">
          保存角色
        </el-button>
      </template>
    </DraggableFormDialog>
    <EmployeeShiftTemplateDialog v-model="shiftDialogVisible" :employee="shiftEmployee" @saved="fetchData" />
    <OffboardingFormDialog
      v-model="offboardingDialogVisible"
      mode="hr"
      :preset-employee-id="offboardingEmployeeId"
      @created="handleOffboardingCreated"
    />
  </el-card>
</template>

<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import AttendanceRulesPopover from '@/components/common/AttendanceRulesPopover.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {annualLeaveDays,nextAnnualLeaveIncrease,annualLeaveDateLabel} from '@/utils/annualLeave'
import OrderedTableColumns from '@/components/common/OrderedTableColumns.vue'
import { computed, ref, reactive, onBeforeUnmount, onMounted, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import {getOffices} from '@/api/offices'
import * as userApi from '@/api/users'
import UserIdentityField from '@/components/common/UserIdentityField.vue'
import * as userRoleApi from '@/api/userRoles'
import { getRoles } from '@/api/roles'
import { canManageDepartments as canManageDepartmentsAccess, canManageHr, hasPermission, isSuperAdmin } from '@/utils/permission'
import { useRouter } from 'vue-router'
import OffboardingFormDialog from '@/components/hr/OffboardingFormDialog.vue'
import { formatDateTimeMinute as formatDateTime } from '@/utils/dateTime'
import { DEPARTMENT_NAMES, normalizeDepartment } from '@/constants/departments'
import EmployeeShiftTemplateDialog from '@/views/schedule/components/EmployeeShiftTemplateDialog.vue'
import MailSignatureEditor from '@/components/common/MailSignatureEditor.vue'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import BatchDeleteToolbar from '@/components/common/BatchDeleteToolbar.vue'
import BusinessDetailPopover from '@/components/common/BusinessDetailPopover.vue'
import { useTableColumns } from '@/composables/useTableColumns'
import { useBatchDelete } from '@/composables/useBatchDelete'
import DepartmentMemberships from '@/components/common/DepartmentMemberships.vue'
import UserDepartmentDialog from '@/components/common/UserDepartmentDialog.vue'
import { useOrganizationDirectory } from '@/composables/useOrganizationDirectory'
const { people: organizationPeople, directory: organizationDirectory, refresh: refreshOrganization }=useOrganizationDirectory()
const canManageDepartments=computed(()=>Boolean(organizationDirectory.value?.canManage&&organizationDirectory.value?.membershipReady))
const router = useRouter()
const canManageOffboarding = computed(() => canManageHr() || canManageDepartmentsAccess())
const offboardingDialogVisible = ref(false)
const offboardingEmployeeId = ref('')
function handleStartOffboarding(row) {
  offboardingEmployeeId.value = row.id
  offboardingDialogVisible.value = true
}
async function handleOffboardingCreated(created) {
  await Promise.all([refreshOrganization(), fetchData()])
  if (created?.id) {
    await router.push({ path: '/hr-management/organization', query: { tab: 'offboarding', caseId: created.id } })
  }
}
const departmentDialogVisible=ref(false),departmentTarget=ref(null)
function openDepartmentDialog(row){departmentTarget.value=row;departmentDialogVisible.value=true}
async function departmentSaved(){await Promise.all([refreshOrganization(),fetchData()])}

const props=defineProps({officeCityId:{type:String,default:''},officeActiveOnly:{type:Boolean,default:false}})
const emit=defineEmits(['clear-office-filter'])
const officeFilterId=ref(props.officeCityId),officeFilterActive=ref(props.officeActiveOnly),officeCities=ref([]),officesReady=ref(false),officeError=ref('')
let officeController,officeSequence=0
async function loadOfficeCities(){officeController?.abort();officeController=new AbortController();const seq=++officeSequence;try{const value=await getOffices({signal:officeController.signal});if(seq===officeSequence){officeCities.value=value.items||[];officesReady.value=Boolean(value.ready);officeError.value=''}}catch(e){if(seq===officeSequence&&e.code!=='ERR_CANCELED')officeError.value=typeof e.detail==='string'?e.detail:'城市读取失败'}}
function officeCitiesChanged(){loadOfficeCities();fetchData()}
function clearOfficeFilter(){officeFilterId.value='';officeFilterActive.value=false;emit('clear-office-filter');handleSearch()}
const officeFilterLabel=computed(()=>officeCities.value.find(row=>row.id===officeFilterId.value)?.name||'所选办公室')
const loading = ref(false)
const userTableRef = ref(null)
const canWriteUsers = computed(() => hasPermission(['system:users:write','system:organization:write']))
const userColumns = [
  { key: 'username', label: '用户名' },
  { key: 'full_name', label: '姓名' },
  {key:'city',label:'城市'},
  { key: 'department', label: '部门' },
  {key:'is_management_trainee',label:'身份'},
  { key: 'hire_date', label: '入职时间' },
  { key: 'annual_leave_days', label: '年假额度' },
  { key: 'email', label: '邮箱' },
  { key: 'mail_profile', label: '邮件资料' },
  { key: 'mail_account', label: '发件邮箱' },
  { key: 'roles', label: '角色' },
  { key: 'is_active', label: '状态' },
  { key: 'created_at', label: '创建时间' },
]
const { selectedKeys: visibleColumnKeys, isVisible: isColumnVisible, reset: resetColumns } = useTableColumns(
  'system-users', userColumns, ['username', 'full_name', 'city', 'department', 'is_management_trainee', 'hire_date', 'annual_leave_days', 'email', 'mail_account', 'roles', 'is_active'],
  {legacyDefaultKeys:['username','full_name','department','hire_date','annual_leave_days','email','mail_account','roles','is_active']},
)
const dialogVisible = ref(false)
const dialogTitle = ref('新增用户')
const formRef = ref(null)
const userDialogBodyRef=ref(null)
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(userDialogBodyRef)
const roleDialogVisible = ref(false)
const savingRoles = ref(false)
const selectedUser = ref(null)
const selectedRoleIds = ref([])
const availableRoles = ref([])
const userRoleRows = ref([])
const canAssignRoles = computed(() => hasPermission('system:user_roles:write'))
const canResetPassword = computed(() => isSuperAdmin())
const canManageSchedule = computed(() => hasPermission('schedule:write'))
const canManageMailAccount = computed(() => hasPermission('system:users:write'))
const canManageMailProfile = computed(() => hasPermission('system:users:write'))
const departments = DEPARTMENT_NAMES
const shiftDialogVisible = ref(false)
const shiftEmployee = ref(null)
const passwordDialogVisible = ref(false)
const passwordSubmitting = ref(false)
const passwordFormRef = ref(null)
const passwordTargetUser = ref(null)
const passwordForm = reactive({
  newPassword: '',
  confirmPassword: ''
})
const mailAccountDialogVisible = ref(false)
const mailAccountSubmitting = ref(false)
const mailTargetUser = ref(null)
const mailAuthorizationCode = ref('')
const mailAccount = reactive({
  email: null,
  is_bound: false,
  is_verified: false,
  verified_at: null,
  updated_at: null
})
const mailProfileDialogVisible = ref(false)
const mailProfileLoading = ref(false)
const mailProfileSaving = ref(false)
const mailProfileTargetUser = ref(null)
const mailProfileForm = reactive({
  recipient_display_name: '',
  signature_html: '',
  signature_text: '',
  signature_enabled: false
})
const validateConfirmPassword = (_rule, value, callback) => {
  if (!value) {
    callback(new Error('请再次输入新密码'))
    return
  }
  if (value !== passwordForm.newPassword) {
    callback(new Error('两次输入的密码不一致'))
    return
  }
  callback()
}

const passwordRules = {
  newPassword: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 8, max: 128, message: '密码长度应为 8 到 128 个字符', trigger: 'blur' }
  ],
  confirmPassword: [
    { required: true, validator: validateConfirmPassword, trigger: 'blur' }
  ]
}

const tableData = ref([])
const pagination = reactive({
  page: 1,
  limit: 10,
  total: 0
})
useFilterSession("views/system/Users.vue", { pagination })


const searchForm = reactive({
  username: '',
  full_name: '',
  department: ''
})
useFilterSession("views/system/Users.vue", { searchForm })


const { deleteMode, deleting, selectedRows, enterDeleteMode, exitDeleteMode, handleDeleteSelectionChange, confirmBatchDelete } = useBatchDelete({
  rows: tableData,
  tableRef: userTableRef,
  pagination,
  deleteRow: row => userApi.deleteUser(row.id),
  getLabel: row => row.full_name || row.username,
  reload: async()=>{await fetchData();window.dispatchEvent(new Event('office-people-changed'))},
  entityName: '用户',
})

const form = reactive({
  id: null,
  username: '',
  password: '',
  full_name: '',
  email: '',
  department: '',
  hire_date: null,
  is_management_trainee: false,
  office_city_id: null,
  is_active: true
})

const annualPreview=computed(()=>annualLeaveDays(form.hire_date)),nextIncrease=computed(()=>nextAnnualLeaveIncrease(form.hire_date))
watch(dialogVisible,value=>{if(value){clearFieldSearch();loadOfficeCities()}})

watch(() => DEPARTMENT_NAMES.join('|'), () => {
  form.department = normalizeDepartment(form.department)
  searchForm.department = normalizeDepartment(searchForm.department)
})
const validateEmail = async (_rule, value) => {
  const email = String(value || '').trim()
  if (!email) return
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    throw new Error('请输入正确的邮箱地址')
  }
  try {
    const result = await userApi.checkEmailAvailability(email, form.id)
    if (!result.available) {
      throw new Error('该邮箱已被其他用户绑定，请使用其他邮箱')
    }
  } catch (error) {
    if (error instanceof Error) throw error
    throw new Error(error.detail || '邮箱校验失败，请稍后重试')
  }
}

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
  email: [{ validator: validateEmail, trigger: 'blur' }]
}

let searchTimer = null
let requestController = null
let requestSequence = 0

const fetchData = async () => {
  requestController?.abort()
  requestController = new AbortController()
  const sequence = ++requestSequence
  loading.value = true
  try {
    const userParams = {
      skip: (pagination.page - 1) * pagination.limit,
      limit: pagination.limit
    }
    if (searchForm.username) userParams.username = searchForm.username
    if (searchForm.full_name) userParams.full_name = searchForm.full_name
    if (searchForm.department) userParams.department = searchForm.department
    if(officeFilterId.value)userParams.office_city_id=officeFilterId.value
    if(officeFilterActive.value)userParams.active_only=true

    const requests = [userApi.getUserPage(userParams, requestController.signal)]
    if (canAssignRoles.value) {
      requests.push(userRoleApi.getUserRoles({ skip: 0, limit: 5000 }))
    }
    const [page, roleRows = []] = await Promise.all(requests)
    if (sequence !== requestSequence) return
    userRoleRows.value = roleRows
    tableData.value = (page?.items || []).map((user) => ({
      ...user,
      roles: roleRows
        .filter((item) => item.user_id === user.id)
        .map((item) => ({
          id: item.role_id,
          role_name: item.role_name,
          user_role_id: item.id
        }))
    }))
    pagination.total = page?.total || 0

    const lastPage = Math.max(1, Math.ceil(pagination.total / pagination.limit))
    if (pagination.page > lastPage) {
      pagination.page = lastPage
      await fetchData()
    }
  } catch (error) {
    if (error.code !== 'ERR_CANCELED' && sequence === requestSequence) ElMessage.error('获取数据失败')
  } finally {
    if (sequence === requestSequence) loading.value = false
  }
}

const handleSearch = () => {
  clearTimeout(searchTimer)
  pagination.page = 1
  fetchData()
}

const handleTextInput = (value) => {
  clearTimeout(searchTimer)
  if (!value) return handleSearch()
  searchTimer = setTimeout(handleSearch, 400)
}

const resetSearch = () => {
  searchForm.username = ''
  searchForm.full_name = ''
  searchForm.department = ''
  officeFilterId.value='';officeFilterActive.value=false;emit('clear-office-filter')
  handleSearch()
}

const handleSizeChange = () => {
  pagination.page = 1
  fetchData()
}

const handleCurrentChange = () => {
  fetchData()
}

const handleAssignRoles = async (user) => {
  selectedUser.value = user
  selectedRoleIds.value = (user.roles || []).map((role) => role.id)
  roleDialogVisible.value = true
  if (!availableRoles.value.length) {
    try {
      availableRoles.value = await getRoles({ skip: 0, limit: 1000 })
    } catch (error) {
      ElMessage.error(error.detail || '获取角色列表失败')
    }
  }
}

const saveUserRoles = async () => {
  if (!selectedUser.value) return
  if (savingRoles.value) return
  savingRoles.value = true
  try {
    const currentRows = userRoleRows.value.filter(
      (item) => item.user_id === selectedUser.value.id
    )
    const currentIds = new Set(currentRows.map((item) => item.role_id))
    const targetIds = new Set(selectedRoleIds.value)
    const additions = [...targetIds].filter((roleId) => !currentIds.has(roleId))
    const removals = currentRows.filter((item) => !targetIds.has(item.role_id))

    await Promise.all([
      ...additions.map((roleId) =>
        userRoleApi.createUserRole({
          user_id: selectedUser.value.id,
          role_id: roleId
        })
      ),
      ...removals.map((item) => userRoleApi.deleteUserRole(item.id))
    ])
    ElMessage.success('用户角色已更新；该用户重新登录后前端菜单将同步刷新')
    roleDialogVisible.value = false
    await fetchData()
  } catch (error) {
    ElMessage.error(error.detail || '保存角色失败')
  } finally {
    savingRoles.value = false
  }
}

const resetRoleForm = () => {
  selectedUser.value = null
  selectedRoleIds.value = []
}

const handleAdd = () => {
  dialogTitle.value = '新增用户'
  resetForm()
  dialogVisible.value = true
}

const handleEdit = (row) => {
  dialogTitle.value = '编辑用户'
  Object.assign(form, {
    id: row.id,
    username: row.username,
    password: '',
    full_name: row.full_name || '',
    email: row.email || '',
    department: normalizeDepartment(row.department),
    hire_date: row.hire_date||null,
    is_management_trainee: !!row.is_management_trainee,
    office_city_id: row.office_city_id||null,
    is_active: row.is_active
  })
  dialogVisible.value = true
}

const handleResetPassword = (row) => {
  passwordTargetUser.value = row
  passwordForm.newPassword = ''
  passwordForm.confirmPassword = ''
  passwordDialogVisible.value = true
}

const handleShiftSettings = (row) => {
  shiftEmployee.value = { ...row, name: row.full_name || row.username }
  shiftDialogVisible.value = true
}

const submitPasswordReset = async () => {
  if (!passwordFormRef.value || !passwordTargetUser.value) return
  try {
    await passwordFormRef.value.validate()
  } catch {
    return
  }

  if (passwordSubmitting.value) return

  passwordSubmitting.value = true
  try {
    await userApi.resetUserPassword(
      passwordTargetUser.value.id,
      passwordForm.newPassword
    )
    ElMessage.success('密码修改成功')
    passwordDialogVisible.value = false
  } catch (error) {
    await passwordFormRef.value?.applyServerErrors(error)
    ElMessage.error(error.detail || '密码修改失败')
  } finally {
    passwordSubmitting.value = false
  }
}

const resetPasswordForm = () => {
  passwordTargetUser.value = null
  passwordForm.newPassword = ''
  passwordForm.confirmPassword = ''
  passwordFormRef.value?.resetFields()
}

const loadMailAccount = async () => {
  if (!mailTargetUser.value) return
  Object.assign(mailAccount, await userApi.getUserMailAccount(mailTargetUser.value.id))
}

const openMailAccountDialog = async (row) => {
  mailTargetUser.value = row
  mailAuthorizationCode.value = ''
  mailAccountDialogVisible.value = true
  try {
    await loadMailAccount()
  } catch (error) {
    ElMessage.error(error.detail || '加载发件邮箱配置失败')
  }
}

const saveAndVerifyMailAccount = async () => {
  if (!mailTargetUser.value?.email || !mailAuthorizationCode.value.trim()) return
  if (mailAccountSubmitting.value) return
  mailAccountSubmitting.value = true
  try {
    Object.assign(
      mailAccount,
      await userApi.saveUserMailAccount(
        mailTargetUser.value.id,
        mailAuthorizationCode.value.trim()
      )
    )
    mailAuthorizationCode.value = ''
    ElMessage.success('发件邮箱凭据已加密保存并验证')
    await fetchData()
  } catch (error) {
    try { await loadMailAccount() } catch {}
    ElMessage.error(error.detail || '发件邮箱保存或验证失败')
  } finally {
    mailAccountSubmitting.value = false
  }
}

const verifyMailAccount = async () => {
  if (!mailTargetUser.value) return
  mailAccountSubmitting.value = true
  try {
    Object.assign(mailAccount, await userApi.verifyUserMailAccount(mailTargetUser.value.id))
    ElMessage.success('发件邮箱验证成功')
    await fetchData()
  } catch (error) {
    ElMessage.error(error.detail || '发件邮箱验证失败')
  } finally {
    mailAccountSubmitting.value = false
  }
}

const removeMailAccount = async () => {
  if (!mailTargetUser.value) return
  try {
    await ElMessageBox.confirm(
      `确认解除 ${mailTargetUser.value.full_name || mailTargetUser.value.username} 的发件邮箱凭据吗？`,
      '解除发件邮箱绑定',
      { type: 'warning', confirmButtonText: '确认解除', cancelButtonText: '取消' }
    )
    mailAccountSubmitting.value = true
    await userApi.deleteUserMailAccount(mailTargetUser.value.id)
    await loadMailAccount()
    await fetchData()
    ElMessage.success('发件邮箱凭据已解除')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      ElMessage.error(error.detail || '解除发件邮箱失败')
    }
  } finally {
    mailAccountSubmitting.value = false
  }
}

const resetMailAccountDialog = () => {
  mailTargetUser.value = null
  mailAuthorizationCode.value = ''
  Object.assign(mailAccount, {
    email: null,
    is_bound: false,
    is_verified: false,
    verified_at: null,
    updated_at: null
  })
}

const openMailProfileDialog = async (row) => {
  mailProfileTargetUser.value = row
  mailProfileDialogVisible.value = true
  mailProfileLoading.value = true
  try {
    const profile = await userApi.getUserMailProfile(row.id)
    Object.assign(mailProfileForm, {
      recipient_display_name: profile.recipient_display_name || '',
      signature_html: profile.signature_html || '',
      signature_text: profile.signature_text || '',
      signature_enabled: Boolean(profile.signature_enabled)
    })
  } catch (error) {
    ElMessage.error(error.detail || '加载用户邮件资料失败')
  } finally {
    mailProfileLoading.value = false
  }
}

const saveMailProfile = async () => {
  if (!mailProfileTargetUser.value) return
  if (mailProfileForm.signature_enabled && !mailProfileForm.signature_text.trim()) {
    ElMessage.warning('启用签名前请先填写签名内容')
    return
  }
  if (mailProfileSaving.value) return
  mailProfileSaving.value = true
  try {
    await userApi.saveUserMailProfile(mailProfileTargetUser.value.id, {
      recipient_display_name: mailProfileForm.recipient_display_name.trim() || null,
      signature_html: mailProfileForm.signature_html || null,
      signature_enabled: mailProfileForm.signature_enabled
    })
    ElMessage.success('用户邮件资料已保存')
    mailProfileDialogVisible.value = false
    await fetchData()
  } catch (error) {
    ElMessage.error(error.detail || '保存用户邮件资料失败')
  } finally {
    mailProfileSaving.value = false
  }
}

const resetMailProfileDialog = () => {
  mailProfileTargetUser.value = null
  Object.assign(mailProfileForm, {
    recipient_display_name: '',
    signature_html: '',
    signature_text: '',
    signature_enabled: false
  })
}

const handleSubmit = async () => {
  if (!formRef.value) return
  
  await formRef.value.validate(async (valid, fields) => {
    if (!valid) {
      const emailError = fields?.email?.[0]?.message
      if (emailError) ElMessage.error(emailError)
      return
    }
    try {
      const payload = {
        ...form,
        email: form.email.trim() || null,
        hire_date: form.hire_date||null,
        is_management_trainee: form.is_management_trainee,
        office_city_id:form.office_city_id||null
      }
      if (form.id) {
        const updateData = { ...payload }
        delete updateData.password
        delete updateData.id
        await userApi.updateUser(form.id, updateData)
        ElMessage.success('更新成功')
      } else {
        await userApi.createUser(payload)
        ElMessage.success('创建成功')
      }
      dialogVisible.value = false
      window.dispatchEvent(new Event('office-people-changed'))
      fetchData()
    } catch (error) {
    await formRef.value?.applyServerErrors(error)
      ElMessage.error(error.detail || '操作失败')
    }
  })
}

const resetForm = () => {
  formRef.value?.resetFields()
  Object.assign(form, {
    id: null,
    username: '',
    password: '',
    full_name: '',
    email: '',
    department: '',
    hire_date: null,
  is_management_trainee: false,
  office_city_id: null,
    is_active: true
  })
  formRef.value?.clearValidate()
}

watch(()=>[props.officeCityId,props.officeActiveOnly],([id,active])=>{officeFilterId.value=id;officeFilterActive.value=active;handleSearch()})
onMounted(() => {
  loadOfficeCities();window.addEventListener('office-cities-changed',officeCitiesChanged)
  fetchData()
})
onBeforeUnmount(() => {
  officeSequence++;officeController?.abort();window.removeEventListener('office-cities-changed',officeCitiesChanged)
  clearTimeout(searchTimer)
  requestController?.abort()
})
</script>

<style scoped>
.page-card {
  min-height: calc(100vh - 120px);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.header-icon {
  font-size: 20px;
  color: var(--color-primary);
}

.header-title {
  font-size: 18px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.mail-account-guide {
  margin-bottom: 16px;
}

.mail-account-cell {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}
.mail-profile-cell{display:flex;align-items:center;gap:6px;min-width:0}.mail-profile-name{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.mail-profile-cell .el-tag,.mail-profile-cell .el-button{flex-shrink:0}.mail-profile-dialog-body{display:flex;flex-direction:column;gap:14px}.mail-profile-dialog-body :deep(.el-form-item__content){display:block}:global(.user-mail-profile-dialog){display:flex;max-height:90vh;overflow:hidden;flex-direction:column}:global(.user-mail-profile-dialog .el-dialog__header),:global(.user-mail-profile-dialog .el-dialog__footer){flex:none}:global(.user-mail-profile-dialog .el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.user-mail-profile-dialog .el-dialog__footer){border-top:1px solid var(--el-border-color-lighter);background:var(--el-fill-color-light)}

.mail-account-summary {
  margin-top: 18px;
}

.mail-account-form {
  margin-top: 18px;
}

.mail-account-footer {
  display: flex;
  align-items: center;
  width: 100%;
  gap: 10px;
}

.footer-spacer {
  flex: 1;
}

.el-table {
  margin-top: 16px;
}

.search-form {
  margin-bottom: 4px;
}

.el-table :deep(.el-table__cell) {
  padding: 9px 0;
}

.user-row-actions { display: flex; align-items: center; justify-content: center; gap: 6px; flex-wrap: wrap; }
.user-row-actions .el-button + .el-button { margin-left: 0; }
.user-detail-content { max-height: 560px; overflow-y: auto; overflow-wrap: anywhere; }
.user-detail-actions { margin-top: 12px; }
:global(.user-detail-popover) { max-width: calc(100vw - 32px); }
.users-card .search-form :deep(.el-input) { width: 220px; }

.role-tag {
  margin: 2px 6px 2px 0;
}

.role-form {
  margin-top: 20px;
}

.password-form {
  margin-top: 20px;
}
</style>
<style scoped>
.department-cell-button{display:block;width:100%;text-align:left;border:0;background:transparent;padding:6px 0;color:inherit;font:inherit;cursor:pointer;border-radius:4px}.department-cell-button:hover{background:#eff6ff}.department-cell-button:focus-visible{outline:2px solid #409eff;outline-offset:2px}
</style>

<style>.user-employment-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.user-employment-dialog>.el-dialog__header,.user-employment-dialog>.el-dialog__footer{flex-shrink:0}.user-employment-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.user-employment-dialog>.el-dialog__footer{border-top:1px solid #e2e8f0;background:#f8fafc}.employment-hint{font-size:12px;color:#64748b;line-height:1.8}</style>
