<template>
  <DraggableFormDialog
    :model-value="modelValue"
    :title="mode === 'self' ? '发起离职申请' : '发起员工离职办理'"
    width="min(760px, calc(100vw - 32px))"
    top="6vh"
    class="offboarding-form-dialog"
    @update:model-value="$emit('update:modelValue', $event)"
    @close="resetForm"
  >
    <AppForm ref="formRef" :model="form" :rules="rules" label-width="125px" class="offboarding-form">
      <el-alert
        v-if="mode === 'self'"
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 16px"
        title="提交后将先流转至您选择的直属主管审批，再由行政/人事终审并开启离职交接清单。"
      />
      <el-alert
        v-else
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 16px"
        title="行政直接发起将跳过审批直接进入「交接办理中」，系统将自动生成交接清单并通知相关责任人。"
      />

      <el-row :gutter="18">
        <el-col :xs="24" :sm="12">
          <el-form-item v-if="mode === 'hr'" label="离职员工" prop="employee_id">
            <el-select
              v-model="form.employee_id"
              filterable
              placeholder="请选择在职员工"
              style="width: 100%"
            >
              <el-option
                v-for="person in peopleOptions"
                :key="person.id"
                :label="formatPersonLabel(person)"
                :value="person.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item v-else label="申请人">
            <ReadonlyField :model-value="selfDisplayName" source="auto" tooltip="当前登录员工本人" />
          </el-form-item>
        </el-col>

        <el-col :xs="24" :sm="12">
          <el-form-item label="直属主管审批人" prop="manager_approver_id">
            <el-select
              v-model="form.manager_approver_id"
              filterable
              :clearable="mode === 'hr'"
              placeholder="请选择直属主管/部门负责人"
              style="width: 100%"
            >
              <el-option
                v-for="person in managerOptions"
                :key="person.id"
                :label="formatPersonLabel(person, true)"
                :value="person.id"
              />
            </el-select>
          </el-form-item>
        </el-col>
      </el-row>

      <el-row :gutter="18">
        <el-col :xs="24" :sm="12">
          <el-form-item label="离职类型" prop="resignation_type">
            <el-select v-model="form.resignation_type" style="width: 100%">
              <el-option label="主动离职" value="voluntary" />
              <el-option label="被动离职" value="involuntary" />
              <el-option label="合同到期" value="contract_end" />
              <el-option label="试用期未通过" value="probation_fail" />
              <el-option label="退休" value="retirement" />
              <el-option label="其他" value="other" />
            </el-select>
          </el-form-item>
        </el-col>

        <el-col :xs="24" :sm="12">
          <el-form-item label="最后工作日" prop="last_working_date">
            <el-date-picker
              v-model="form.last_working_date"
              type="date"
              value-format="YYYY-MM-DD"
              placeholder="选择最后工作日"
              style="width: 100%"
              @change="handleLastWorkingDateChange"
            />
          </el-form-item>
        </el-col>
      </el-row>

      <el-row v-if="mode === 'hr'" :gutter="18">
        <el-col :xs="24" :sm="12">
          <el-form-item label="计划停用时间" prop="scheduled_deactivate_at">
            <el-date-picker
              v-model="form.scheduled_deactivate_at"
              type="datetime"
              value-format="YYYY-MM-DDTHH:mm:ss+08:00"
              format="YYYY-MM-DD HH:mm"
              placeholder="默认最后工作日 18:30 (UTC+8)"
              style="width: 100%"
            />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="12">
          <el-form-item label="行政跟进专员" prop="hr_owner_id">
            <el-select v-model="form.hr_owner_id" filterable clearable placeholder="默认当前行政" style="width: 100%">
              <el-option
                v-for="person in peopleOptions"
                :key="person.id"
                :label="formatPersonLabel(person)"
                :value="person.id"
              />
            </el-select>
          </el-form-item>
        </el-col>
      </el-row>

      <el-row v-if="mode === 'hr'" :gutter="18">
        <el-col :xs="24" :sm="6">
          <el-form-item label="到期自动停用">
            <el-switch v-model="form.auto_deactivate_enabled" :disabled="form.deactivate_immediately" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="6">
          <el-form-item label="立即停用账号">
            <el-switch v-model="form.deactivate_immediately" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="6">
          <el-form-item label="停用释放邮箱">
            <el-switch v-model="form.release_email_on_deactivate" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="6">
          <el-form-item label="自动清理排班">
            <el-switch v-model="form.clean_future_shifts_on_deactivate" />
          </el-form-item>
        </el-col>
      </el-row>

      <el-alert
        v-if="mode === 'hr' && form.deactivate_immediately"
        type="warning"
        :closable="false"
        show-icon
        style="margin-bottom: 14px"
        title="已开启「立即停用账号」（适用于未走流程直接离岗/失联）：提交后将立刻禁止该员工登录并强制踢出在线会话，同时仍会生成交接清单供后续补办确认。"
      />

      <el-form-item label="离职原因" prop="resignation_reason">
        <el-input
          v-model="form.resignation_reason"
          type="textarea"
          :rows="3"
          maxlength="2000"
          show-word-limit
          placeholder="请简要说明离职原因"
        />
      </el-form-item>

      <el-form-item label="备注" prop="remarks">
        <el-input
          v-model="form.remarks"
          type="textarea"
          :rows="2"
          maxlength="2000"
          placeholder="可选：补充交接安排或特别说明"
        />
      </el-form-item>
    </AppForm>

    <template #footer>
      <div class="dialog-footer">
        <el-button @click="$emit('update:modelValue', false)">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="handleSubmit">
          {{ mode === 'self' ? '提交离职申请' : '确认发起并生成交接单' }}
        </el-button>
      </div>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import { createOffboardingCase, getOffboardingPeopleOptions } from '@/api/offboarding'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  mode: { type: String, default: 'hr' }, // 'hr' | 'self'
  presetEmployeeId: { type: String, default: '' },
})

const emit = defineEmits(['update:modelValue', 'created'])

const formRef = ref(null)
const submitting = ref(false)
const peopleOptions = ref([])

const selfDisplayName = computed(() => {
  return localStorage.getItem('user_full_name') || localStorage.getItem('user_name') || '本人'
})

const form = reactive({
  employee_id: '',
  manager_approver_id: '',
  hr_owner_id: '',
  resignation_type: 'voluntary',
  last_working_date: '',
  scheduled_deactivate_at: '',
  auto_deactivate_enabled: true,
  deactivate_immediately: false,
  release_email_on_deactivate: true,
  clean_future_shifts_on_deactivate: true,
  resignation_reason: '',
  remarks: '',
})

const rules = computed(() => ({
  employee_id: props.mode === 'hr' ? [{ required: true, message: '请选择离职员工', trigger: 'change' }] : [],
  manager_approver_id: props.mode === 'self' ? [{ required: true, message: '请选择直属主管审批人', trigger: 'change' }] : [],
  resignation_type: [{ required: true, message: '请选择离职类型', trigger: 'change' }],
  last_working_date: [{ required: true, message: '请选择最后工作日', trigger: 'change' }],
}))

const managerOptions = computed(() => {
  const excludedId = props.mode === 'hr' ? form.employee_id : localStorage.getItem('user_id')
  return [...peopleOptions.value]
    .filter((p) => p.id !== excludedId)
    .sort((a, b) => Number(b.same_department) - Number(a.same_department))
})

const formatPersonLabel = (person, markSameDept = false) => {
  const dept = person.department ? `（${person.department}）` : ''
  const tag = markSameDept && person.same_department ? ' [同部门]' : ''
  return `${person.display_name}${dept}${tag}`
}

const handleLastWorkingDateChange = (val) => {
  if (val && !form.scheduled_deactivate_at) {
    form.scheduled_deactivate_at = `${val}T18:30:00+08:00`
  }
}

const loadPeople = async () => {
  try {
    peopleOptions.value = await getOffboardingPeopleOptions({ exclude_self: props.mode === 'self' })
  } catch {
    peopleOptions.value = []
  }
}

const resetForm = () => {
  form.employee_id = ''
  form.manager_approver_id = ''
  form.hr_owner_id = ''
  form.resignation_type = 'voluntary'
  form.last_working_date = ''
  form.scheduled_deactivate_at = ''
  form.auto_deactivate_enabled = true
  form.deactivate_immediately = false
  form.release_email_on_deactivate = true
  form.clean_future_shifts_on_deactivate = true
  form.resignation_reason = ''
  form.remarks = ''
  formRef.value?.clearValidate?.()
}

const handleSubmit = async () => {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  submitting.value = true
  try {
    const payload = {
      initiate_source: props.mode === 'self' ? 'self_apply' : 'hr_direct',
      employee_id: props.mode === 'hr' ? form.employee_id : undefined,
      manager_approver_id: form.manager_approver_id || undefined,
      hr_owner_id: props.mode === 'hr' && form.hr_owner_id ? form.hr_owner_id : undefined,
      resignation_type: form.resignation_type,
      last_working_date: form.last_working_date,
      scheduled_deactivate_at: form.scheduled_deactivate_at || undefined,
      auto_deactivate_enabled: form.auto_deactivate_enabled,
      deactivate_immediately: props.mode === 'hr' ? form.deactivate_immediately : false,
      release_email_on_deactivate: form.release_email_on_deactivate,
      clean_future_shifts_on_deactivate: form.clean_future_shifts_on_deactivate,
      resignation_reason: form.resignation_reason || undefined,
      remarks: form.remarks || undefined,
    }
    const created = await createOffboardingCase(payload)
    ElMessage.success(props.mode === 'self' ? '离职申请已提交，等待直属主管审批' : '离职办理单已创建并开启交接')
    emit('created', created)
    emit('update:modelValue', false)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '提交失败，请检查填写内容')
  } finally {
    submitting.value = false
  }
}

watch(
  () => props.modelValue,
  (visible) => {
    if (visible) {
      loadPeople()
      if (props.mode === 'hr' && props.presetEmployeeId) {
        form.employee_id = props.presetEmployeeId
        if (!form.last_working_date) {
          const d = new Date()
          const today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
          form.last_working_date = today
          form.scheduled_deactivate_at = `${today}T18:30:00+08:00`
        }
      }
    }
  }
)
</script>

<style scoped>
.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
