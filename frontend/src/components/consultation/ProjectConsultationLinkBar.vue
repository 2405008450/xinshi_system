<template>
  <span
    v-if="visible"
    class="project-consultation-link-tool"
    @mousedown.stop
  >
    <el-dropdown
      v-if="linkStatus?.linked_consultation"
      trigger="click"
      @command="handleDropdownCommand"
    >
      <el-button
        :loading="statusLoading || unlinking"
        class="consultation-link-trigger is-linked"
        :title="`已关联咨询 ${linkStatus.linked_consultation.consultation_code}${linkStatus.linked_consultation.consultation_time ? `（${formatDatetime(linkStatus.linked_consultation.consultation_time)}）` : ''}`"
      >
        <span class="link-dot link-dot--linked" />
        <span class="link-trigger-text">{{ linkStatus.linked_consultation.consultation_code }}</span>
        <span class="link-trigger-caret">▾</span>
      </el-button>
      <template #dropdown>
        <el-dropdown-menu>
          <el-dropdown-item command="view">查看关联咨询</el-dropdown-item>
          <el-dropdown-item v-if="canWriteConsultation" command="unlink" divided class="dropdown-item-danger">
            解除关联
          </el-dropdown-item>
        </el-dropdown-menu>
      </template>
    </el-dropdown>

    <el-dropdown
      v-else-if="linkStatus && linkStatus.can_link && canWriteConsultation"
      trigger="click"
      @command="handleDropdownCommand"
    >
      <el-button
        :loading="statusLoading"
        class="consultation-link-trigger is-unlinked"
        title="该项目尚未关联新咨询记录，点击可一键补录或关联已有咨询"
      >
        <span class="link-dot link-dot--unlinked" />
        <span class="link-trigger-text">关联咨询</span>
        <span class="link-trigger-caret">▾</span>
      </el-button>
      <template #dropdown>
        <el-dropdown-menu>
          <el-dropdown-item command="quick-create">一键补录咨询</el-dropdown-item>
          <el-dropdown-item command="bind-existing">关联已有咨询</el-dropdown-item>
        </el-dropdown-menu>
      </template>
    </el-dropdown>

    <el-tag
      v-else-if="linkStatus && linkStatus.can_link"
      type="warning"
      size="small"
      effect="plain"
      title="当前账号仅可查看咨询状态"
    >
      未关联咨询
    </el-tag>

    <!-- 一键补录咨询弹窗 -->
    <DraggableFormDialog
      v-model="quickCreateVisible"
      class="quick-create-consultation-dialog"
      :title="`一键补录关联咨询（${linkStatus?.order_no || ''}）`"
      width="min(760px, calc(100vw - 32px))"
      top="6vh"
      append-to-body
      :close-on-click-modal="false"
      @close="resetQuickCreateForm"
    >
      <div class="quick-create-body">
        <el-alert
          type="info"
          :closable="false"
          show-icon
          title="系统已自动带入当前项目的客户与项目信息；提交后将创建“已确认”状态的咨询单并自动关联当前项目，不会重复建单或发送邮件。"
        />
        <AppForm
          ref="quickFormRef"
          :model="quickForm"
          :rules="quickRules"
          label-width="110px"
          class="quick-create-form"
        >
          <el-row :gutter="16">
            <el-col :xs="24" :md="12">
              <el-form-item label="咨询类型">
                <ReadonlyField :model-value="linkStatus?.backfill_defaults?.consultation_type || '-'" source="auto" />
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="客户名称">
                <ReadonlyField
                  :model-value="displayClientName"
                  source="auto"
                  placeholder="当前项目未绑定客户"
                />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="16">
            <el-col :xs="24" :md="12">
              <el-form-item label="关联订单号">
                <ReadonlyField :model-value="linkStatus?.order_no || '-'" source="auto" />
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="项目名称">
                <ReadonlyField :model-value="linkStatus?.project_name || '-'" source="auto" placeholder="未填写项目名称" />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="16">
            <el-col :xs="24" :md="12">
              <el-form-item label="咨询时间" prop="consultation_time">
                <StableDateTimePicker
                  v-model="quickForm.consultation_time"
                  placeholder="请选择咨询时间"
                  style="width: 100%"
                />
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="客户来源" prop="client_source">
                <el-input
                  v-model="quickForm.client_source"
                  maxlength="100"
                  clearable
                  placeholder="例如：老客户、百度、转介绍，不知道可写“未知”"
                />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="16">
            <el-col :xs="24" :md="12">
              <el-form-item label="咨询方式" prop="consultation_method">
                <el-select v-model="quickForm.consultation_method" placeholder="请选择咨询方式" style="width: 100%">
                  <el-option
                    v-for="item in CONSULTATION_METHOD_OPTIONS"
                    :key="item.value"
                    :label="item.label"
                    :value="item.value"
                  />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="方式说明">
                <el-input
                  v-model="quickForm.consultation_method_detail"
                  maxlength="255"
                  clearable
                  :placeholder="quickForm.consultation_method === 'other' ? '请输入具体咨询方式' : '可补充号码/邮箱/微信号（选填）'"
                />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="16">
            <el-col :xs="24" :md="12">
              <el-form-item label="来源关键词">
                <el-input v-model="quickForm.source_keyword" maxlength="255" clearable placeholder="选填" />
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="处理方式">
                <el-input v-model="quickForm.handling_method" maxlength="100" clearable placeholder="选填" />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="16">
            <el-col :xs="24" :md="8">
              <el-form-item label="客户经理">
                <el-select v-model="quickForm.customer_service_id" clearable filterable placeholder="选填" style="width: 100%">
                  <el-option v-for="u in userOptions" :key="u.id" :label="u.full_name || u.username" :value="u.id" />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="8">
              <el-form-item label="销售人员">
                <el-select v-model="quickForm.sales_person_id" clearable filterable placeholder="选填" style="width: 100%">
                  <el-option v-for="u in userOptions" :key="u.id" :label="u.full_name || u.username" :value="u.id" />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="8">
              <el-form-item label="跟进人">
                <el-select v-model="quickForm.follow_up_person_id" clearable filterable placeholder="默认当前用户" style="width: 100%">
                  <el-option v-for="u in userOptions" :key="u.id" :label="u.full_name || u.username" :value="u.id" />
                </el-select>
              </el-form-item>
            </el-col>
          </el-row>

          <el-form-item label="咨询描述" prop="consultation_description">
            <el-input
              v-model="quickForm.consultation_description"
              type="textarea"
              :rows="3"
              placeholder="默认带入项目任务描述或项目名称，可按需补充"
            />
          </el-form-item>

          <el-form-item label="备注">
            <el-input v-model="quickForm.remarks" type="textarea" :rows="2" placeholder="选填" />
          </el-form-item>
        </AppForm>
      </div>
      <template #footer>
        <el-button :disabled="quickSubmitting" @click="quickCreateVisible = false">取消</el-button>
        <el-button type="primary" :loading="quickSubmitting" @click="submitQuickCreate">创建并关联</el-button>
      </template>
    </DraggableFormDialog>

    <!-- 关联已有咨询弹窗 -->
    <DraggableFormDialog
      v-model="selectDialogVisible"
      class="select-consultation-dialog"
      :title="`关联已有咨询（${linkStatus?.order_no || ''}）`"
      width="min(860px, calc(100vw - 32px))"
      top="6vh"
      append-to-body
      :close-on-click-modal="false"
      @opened="fetchLinkableConsultations"
      @close="handleSelectDialogClose"
    >
      <div class="select-consultation-body">
        <el-alert
          type="info"
          :closable="false"
          show-icon
          title="仅展示同板块且尚未关联任何项目的咨询记录，同客户咨询优先排在最前。"
        />

        <div class="select-consultation-toolbar">
          <el-input
            v-model="consultKeyword"
            placeholder="搜索咨询编号、客户名称、项目名称或咨询描述"
            clearable
            class="select-consultation-search"
            @input="handleConsultKeywordInput"
            @keyup.enter="triggerImmediateConsultSearch"
            @clear="handleConsultKeywordClear"
          />
          <el-button type="primary" :loading="consultLoading" @click="triggerImmediateConsultSearch">查询</el-button>
        </div>

        <el-table
          v-loading="consultLoading"
          :data="consultItems"
          border
          stripe
          highlight-current-row
          row-key="id"
          max-height="360"
          :empty-text="consultLoading ? '加载中...' : '暂无可关联的未绑定咨询'"
          @current-change="handleConsultCurrentChange"
          @row-dblclick="handleConsultDblClick"
        >
          <el-table-column label="选择" width="56" align="center">
            <template #default="{ row }">
              <el-radio
                :model-value="selectedConsultationId"
                :value="row.id"
                @change="selectedConsultation = row"
              >
                <span />
              </el-radio>
            </template>
          </el-table-column>
          <el-table-column prop="consultation_code" label="咨询编号" width="150" show-overflow-tooltip>
            <template #default="{ row }">
              <strong>{{ row.consultation_code }}</strong>
            </template>
          </el-table-column>
          <el-table-column label="客户" min-width="160" show-overflow-tooltip>
            <template #default="{ row }">
              <div class="select-consultation-client">
                <span>{{ formatConsultClient(row) }}</span>
                <el-tag v-if="row.is_same_client" type="success" size="small" effect="plain">同客户</el-tag>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="咨询描述 / 项目名" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">
              <span>{{ row.project_name || row.consultation_description || '-' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="consultation_time" label="咨询时间" width="150">
            <template #default="{ row }">
              <span>{{ formatDatetime(row.consultation_time || row.created_at) }}</span>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <template #footer>
        <el-button :disabled="bindSubmitting" @click="selectDialogVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="bindSubmitting"
          :disabled="!selectedConsultation || consultLoading"
          @click="submitBindExistingConsultation"
        >
          确认关联
        </el-button>
      </template>
    </DraggableFormDialog>
    <LinkedConsultationDialog v-if="linkedDetailVisible && linkStatus?.linked_consultation?.id" :key="linkStatus.linked_consultation.id" :consultation-id="linkStatus.linked_consultation.id" :consultation-code="linkStatus.linked_consultation.consultation_code" @close="linkedDetailVisible=false" />
  </span>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import StableDateTimePicker from '@/components/common/StableDateTimePicker.vue'
import * as consultationApi from '@/api/consultations'
import * as userApi from '@/api/users'
import { formatDateTimeMinute as formatDatetime } from '@/utils/dateTime'
import { hasPermission } from '@/utils/permission'

const CONSULTATION_METHOD_OPTIONS = [
  { label: '微信', value: 'wechat' },
  { label: '电话', value: 'phone' },
  { label: '邮件', value: 'email' },
  { label: '在线咨询', value: 'online' },
  { label: '上门', value: 'onsite' },
  { label: '其他', value: 'other' },
]

const props = defineProps({
  projectType: {
    type: String,
    required: true,
    validator: (v) => ['translation', 'interpretation', 'annotation', 'recruitment'].includes(v),
  },
  projectId: {
    type: String,
    default: '',
  },
})

const emit = defineEmits(['linked', 'unlinked'])

const LinkedConsultationDialog=defineAsyncComponent(()=>import('./LinkedConsultationDialog.vue'))
const linkedDetailVisible=ref(false)
const canReadConsultation = computed(() => hasPermission('consultations:read') || hasPermission('consultations:write'))
const canWriteConsultation = computed(() => hasPermission('consultations:write'))

const statusLoading = ref(false)
const linkStatus = ref(null)
const unlinking = ref(false)
const userOptions = ref([])

const visible = computed(() => (
  Boolean(props.projectId)
  && canReadConsultation.value
  && (!linkStatus.value || linkStatus.value.can_link || Boolean(linkStatus.value.linked_consultation))
))

const displayClientName = computed(() => {
  const b = linkStatus.value?.backfill_defaults || {}
  return b.client_short_name || b.client_name || ''
})

let statusRequestSeq = 0
const loadLinkStatus = async () => {
  if (!props.projectId || !canReadConsultation.value) {
    linkStatus.value = null
    return
  }
  const seq = ++statusRequestSeq
  statusLoading.value = true
  try {
    const res = await consultationApi.getProjectConsultationLink(props.projectType, props.projectId)
    if (seq !== statusRequestSeq) return
    linkStatus.value = res
  } catch {
    if (seq !== statusRequestSeq) return
    linkStatus.value = null
  } finally {
    if (seq === statusRequestSeq) statusLoading.value = false
  }
}

const ensureUsersLoaded = async () => {
  if (userOptions.value.length) return
  try {
    const res = await userApi.getUsers()
    userOptions.value = Array.isArray(res) ? res : (res?.items || [])
  } catch {
    userOptions.value = []
  }
}

const goToConsultation = () => {
  if (!linkStatus.value?.linked_consultation?.id) return
  linkedDetailVisible.value=true
}

const handleDropdownCommand = (command) => {
  if (command === 'view') return goToConsultation()
  if (command === 'unlink') return handleUnlink()
  if (command === 'quick-create') return openQuickCreateDialog()
  if (command === 'bind-existing') return openSelectConsultationDialog()
}

const handleUnlink = async () => {
  const consult = linkStatus.value?.linked_consultation
  if (!consult?.id || unlinking.value) return
  try {
    await ElMessageBox.confirm(
      `确定解除当前项目与咨询 ${consult.consultation_code} 的关联吗？解除后不会删除咨询记录。`,
      '解除咨询关联',
      { type: 'warning', confirmButtonText: '确认解除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  unlinking.value = true
  try {
    await consultationApi.unlinkExistingProject(consult.id)
    ElMessage.success('已解除咨询关联')
    await loadLinkStatus()
    emit('unlinked')
  } catch (error) {
    ElMessage.error(error?.detail || error?.message || '解除关联失败')
  } finally {
    unlinking.value = false
  }
}

// 一键补录咨询弹窗
const quickCreateVisible = ref(false)
const quickSubmitting = ref(false)
const quickFormRef = ref(null)
const currentUserId = localStorage.getItem('user_id') || null

const defaultQuickForm = () => ({
  consultation_time: '',
  consultation_method: 'wechat',
  consultation_method_detail: '',
  client_source: '老客户',
  source_keyword: '',
  consultation_description: '',
  handling_method: '',
  customer_service_id: null,
  sales_person_id: null,
  follow_up_person_id: currentUserId,
  remarks: '',
})

const quickForm = reactive(defaultQuickForm())
const quickRules = {
  consultation_time: [{ required: true, message: '请选择咨询时间', trigger: 'change' }],
  consultation_method: [{ required: true, message: '请选择咨询方式', trigger: 'change' }],
  client_source: [{ required: true, message: '请填写客户来源', trigger: 'blur' }],
  consultation_description: [{ required: true, message: '请填写咨询描述', trigger: 'blur' }],
}

const resetQuickCreateForm = () => {
  Object.assign(quickForm, defaultQuickForm())
  quickFormRef.value?.clearValidate()
}

const openQuickCreateDialog = async () => {
  const defaults = linkStatus.value?.backfill_defaults || {}
  Object.assign(quickForm, defaultQuickForm(), {
    consultation_time: defaults.consultation_time || '',
    consultation_description: defaults.consultation_description || linkStatus.value?.project_name || '',
    customer_service_id: defaults.customer_service_id || null,
    remarks: defaults.remarks || '',
  })
  quickCreateVisible.value = true
  void ensureUsersLoaded()
}

const submitQuickCreate = async () => {
  if (!quickFormRef.value || quickSubmitting.value) return
  const valid = await quickFormRef.value.validate().catch(() => false)
  if (!valid) return
  quickSubmitting.value = true
  try {
    const res = await consultationApi.quickCreateConsultationForProject(
      props.projectType,
      props.projectId,
      {
        consultation_time: quickForm.consultation_time,
        consultation_method: quickForm.consultation_method,
        consultation_method_detail: quickForm.consultation_method_detail?.trim() || null,
        client_source: quickForm.client_source.trim(),
        source_keyword: quickForm.source_keyword?.trim() || null,
        consultation_description: quickForm.consultation_description.trim(),
        handling_method: quickForm.handling_method?.trim() || null,
        customer_service_id: quickForm.customer_service_id || null,
        sales_person_id: quickForm.sales_person_id || null,
        follow_up_person_id: quickForm.follow_up_person_id || null,
        remarks: quickForm.remarks?.trim() || null,
      },
    )
    quickCreateVisible.value = false
    ElMessage.success(`已补录并关联咨询 ${res?.consultation?.consultation_code || ''}`)
    await loadLinkStatus()
    emit('linked', res)
  } catch (error) {
    const detail = error?.response?.data?.detail ?? error?.detail
    ElMessage.error((typeof detail === 'object' ? detail?.message : detail) || error?.message || '补录咨询失败')
  } finally {
    quickSubmitting.value = false
  }
}

// 关联已有咨询弹窗
const selectDialogVisible = ref(false)
const consultKeyword = ref('')
const consultLoading = ref(false)
const consultItems = ref([])
const selectedConsultation = ref(null)
const bindSubmitting = ref(false)

let consultDebounceTimer = null
let consultAbortController = null
let consultRequestSeq = 0

const selectedConsultationId = computed(() => selectedConsultation.value?.id || '')

const formatConsultClient = (row) => {
  const primary = row?.client_short_name || row?.client_name || ''
  const sub = row?.sub_client_short_name || row?.sub_client_name || ''
  if (primary && sub) return `${primary} / ${sub}`
  return primary || '-'
}

const cancelConsultSearch = () => {
  if (consultDebounceTimer) {
    clearTimeout(consultDebounceTimer)
    consultDebounceTimer = null
  }
  if (consultAbortController) {
    consultAbortController.abort()
    consultAbortController = null
  }
}

const fetchLinkableConsultations = async () => {
  if (!props.projectId) return
  if (consultAbortController) consultAbortController.abort()
  const controller = new AbortController()
  consultAbortController = controller
  const seq = ++consultRequestSeq
  consultLoading.value = true
  try {
    const clientId = linkStatus.value?.backfill_defaults?.client_id || undefined
    const res = await consultationApi.getLinkableConsultations(
      {
        project_type: props.projectType,
        client_id: clientId,
        keyword: consultKeyword.value.trim() || undefined,
        limit: 40,
      },
      { signal: controller.signal },
    )
    if (seq !== consultRequestSeq) return
    consultItems.value = Array.isArray(res?.items) ? res.items : []
    if (selectedConsultation.value) {
      selectedConsultation.value = consultItems.value.find((item) => item.id === selectedConsultation.value.id) || null
    }
  } catch (error) {
    if (error?.code === 'ERR_CANCELED' || error?.name === 'CanceledError' || error?.name === 'AbortError') return
    if (seq !== consultRequestSeq) return
    ElMessage.error(error?.detail || error?.message || '加载可关联咨询失败')
  } finally {
    if (seq === consultRequestSeq) consultLoading.value = false
  }
}

const openSelectConsultationDialog = () => {
  selectDialogVisible.value = true
}

const handleConsultKeywordInput = (val) => {
  if (consultDebounceTimer) clearTimeout(consultDebounceTimer)
  if (!String(val || '').trim()) {
    fetchLinkableConsultations()
    return
  }
  consultDebounceTimer = setTimeout(() => {
    fetchLinkableConsultations()
  }, 400)
}

const handleConsultKeywordClear = () => {
  if (consultDebounceTimer) clearTimeout(consultDebounceTimer)
  fetchLinkableConsultations()
}

const triggerImmediateConsultSearch = () => {
  if (consultDebounceTimer) clearTimeout(consultDebounceTimer)
  fetchLinkableConsultations()
}

const handleConsultCurrentChange = (row) => {
  if (row) selectedConsultation.value = row
}

const handleConsultDblClick = (row) => {
  if (!row || bindSubmitting.value) return
  selectedConsultation.value = row
  submitBindExistingConsultation()
}

const handleSelectDialogClose = () => {
  cancelConsultSearch()
  consultKeyword.value = ''
  selectedConsultation.value = null
  consultItems.value = []
}

const submitBindExistingConsultation = async () => {
  if (!selectedConsultation.value || bindSubmitting.value) return
  bindSubmitting.value = true
  try {
    const consultId = selectedConsultation.value.id
    const doBind = (confirmMismatch) => consultationApi.linkExistingProject(consultId, {
      project_type: props.projectType,
      project_id: props.projectId,
      confirm_client_mismatch: confirmMismatch,
      mark_confirmed: true,
    })

    let res
    try {
      res = await doBind(false)
    } catch (error) {
      const detail = error?.response?.data?.detail ?? error?.detail
      if (detail && typeof detail === 'object' && detail.code === 'CLIENT_MISMATCH') {
        try {
          await ElMessageBox.confirm(
            detail.message || '当前项目客户与所选咨询客户不一致，确认仍要关联吗？',
            '客户不一致确认',
            { type: 'warning', confirmButtonText: '仍要关联', cancelButtonText: '取消' }
          )
        } catch {
          return
        }
        res = await doBind(true)
      } else {
        throw error
      }
    }

    selectDialogVisible.value = false
    ElMessage.success(`已关联咨询 ${res?.consultation?.consultation_code || ''}`)
    await loadLinkStatus()
    emit('linked', res)
  } catch (error) {
    const detail = error?.response?.data?.detail ?? error?.detail
    ElMessage.error((typeof detail === 'object' ? detail?.message : detail) || error?.message || '关联咨询失败')
  } finally {
    bindSubmitting.value = false
  }
}

watch(
  () => [props.projectType, props.projectId],
  () => {
    linkedDetailVisible.value=false
    void loadLinkStatus()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  cancelConsultSearch()
})
</script>

<style scoped>
.project-consultation-link-tool {
  display: inline-flex;
  align-items: center;
}

.consultation-link-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.consultation-link-trigger.is-linked {
  color: #0f766e;
  border-color: #99f6e4;
  background-color: #f0fdfa;
}

.consultation-link-trigger.is-linked:hover {
  color: #115e59;
  border-color: #5eead4;
  background-color: #ccfbf1;
}

.link-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}

.link-dot--linked {
  background-color: #10b981;
}

.link-dot--unlinked {
  background-color: #f59e0b;
}

.link-trigger-text {
  line-height: 1;
}

.link-trigger-caret {
  font-size: 11px;
  opacity: 0.7;
  margin-left: 1px;
}

:deep(.dropdown-item-danger) {
  color: var(--el-color-danger);
}

.quick-create-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.quick-create-form {
  margin-top: 2px;
}

.select-consultation-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.select-consultation-toolbar {
  display: flex;
  gap: 8px;
  align-items: center;
}

.select-consultation-search {
  flex: 1;
}

.select-consultation-client {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.select-consultation-client > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
