<template>
  <DraggableFormDialog
    :model-value="modelValue"
    title="离职交接清单模板配置"
    width="min(960px, calc(100vw - 32px))"
    top="5vh"
    class="offboarding-template-dialog"
    @update:model-value="$emit('update:modelValue', $event)"
  >
    <div class="tpl-toolbar">
      <span class="tpl-hint">配置后，新进入交接阶段的离职单将自动按以下启用模板生成离职交接项。</span>
      <el-button type="primary" size="small" @click="openEdit(null)">新增模板项</el-button>
    </div>

    <el-table :data="templates" v-loading="loading" border size="small" max-height="460">
      <el-table-column prop="sort_order" label="排序" width="64" align="center" />
      <el-table-column prop="category" label="分类" width="120">
        <template #default="{ row }">{{ CATEGORY_LABELS[row.category] || row.category }}</template>
      </el-table-column>
      <el-table-column prop="title" label="交接事项名称" min-width="180" show-overflow-tooltip />
      <el-table-column label="默认经办人" width="150">
        <template #default="{ row }">
          <span v-if="row.default_assignee_type === 'specific_user'">
            {{ row.default_assignee_name || '指定人员' }}
          </span>
          <span v-else>{{ ASSIGNEE_TYPE_LABELS[row.default_assignee_type] }}</span>
        </template>
      </el-table-column>
      <el-table-column label="停用前必办" width="95" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_required_before_deactivate ? 'danger' : 'info'" size="small">
            {{ row.is_required_before_deactivate ? '必办' : '不阻塞' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="办结前必办" width="95" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_required_before_complete ? 'warning' : 'info'" size="small">
            {{ row.is_required_before_complete ? '必办' : '可选' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="74" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'info'" size="small">
            {{ row.is_active ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="110" fixed="right" align="center">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" size="small" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <template #footer>
      <el-button @click="$emit('update:modelValue', false)">关闭</el-button>
    </template>

    <DraggableFormDialog
      v-model="editVisible"
      :title="editForm.id ? '编辑交接模板项' : '新增交接模板项'"
      width="min(620px, calc(100vw - 32px))"
      append-to-body
    >
      <AppForm ref="editFormRef" :model="editForm" :rules="editRules" label-width="115px">
        <el-form-item label="分类" prop="category">
          <el-select v-model="editForm.category" style="width: 100%">
            <el-option v-for="(label, key) in CATEGORY_LABELS" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="事项名称" prop="title">
          <el-input v-model="editForm.title" maxlength="120" />
        </el-form-item>
        <el-form-item label="说明" prop="description">
          <el-input v-model="editForm.description" type="textarea" :rows="2" maxlength="1000" />
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="默认经办人类型" prop="default_assignee_type">
              <el-select v-model="editForm.default_assignee_type" style="width: 100%">
                <el-option label="行政跟进专员" value="hr_owner" />
                <el-option label="直属主管" value="manager" />
                <el-option label="指定固定人员" value="specific_user" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="排序权重" prop="sort_order">
              <el-input-number v-model="editForm.sort_order" :min="0" :max="9999" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item
          v-if="editForm.default_assignee_type === 'specific_user'"
          label="指定经办人"
          prop="default_assignee_user_id"
        >
          <el-select v-model="editForm.default_assignee_user_id" filterable style="width: 100%">
            <el-option
              v-for="p in peopleOptions"
              :key="p.id"
              :label="`${p.display_name}${p.department ? `（${p.department}）` : ''}`"
              :value="p.id"
            />
          </el-select>
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="停用前必办">
              <el-switch v-model="editForm.is_required_before_deactivate" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="办结前必办">
              <el-switch v-model="editForm.is_required_before_complete" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="是否启用">
              <el-switch v-model="editForm.is_active" />
            </el-form-item>
          </el-col>
        </el-row>
      </AppForm>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveEdit">保存</el-button>
      </template>
    </DraggableFormDialog>
  </DraggableFormDialog>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createOffboardingTemplate,
  deleteOffboardingTemplate,
  getOffboardingPeopleOptions,
  getOffboardingTemplates,
  updateOffboardingTemplate,
} from '@/api/offboarding'

const props = defineProps({ modelValue: { type: Boolean, default: false } })
defineEmits(['update:modelValue'])

const CATEGORY_LABELS = {
  admin_asset: '行政与办公资产',
  it_account: 'IT 与外部账号',
  business: '业务与文档交接',
  finance: '财务与薪资',
  hr: '人事手续',
}
const ASSIGNEE_TYPE_LABELS = {
  hr_owner: '行政跟进专员',
  manager: '直属主管',
  specific_user: '指定人员',
}

const loading = ref(false)
const saving = ref(false)
const templates = ref([])
const peopleOptions = ref([])
const editVisible = ref(false)
const editFormRef = ref(null)

const editForm = reactive({
  id: null,
  category: 'admin_asset',
  title: '',
  description: '',
  default_assignee_type: 'hr_owner',
  default_assignee_user_id: '',
  is_required_before_complete: true,
  is_required_before_deactivate: false,
  sort_order: 100,
  is_active: true,
})

const editRules = {
  category: [{ required: true, message: '请选择分类', trigger: 'change' }],
  title: [{ required: true, message: '请输入事项名称', trigger: 'blur' }],
}

const fetchTemplates = async () => {
  loading.value = true
  try {
    templates.value = await getOffboardingTemplates()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载交接模板失败')
  } finally {
    loading.value = false
  }
}

const openEdit = (row) => {
  if (row) {
    Object.assign(editForm, {
      id: row.id,
      category: row.category,
      title: row.title,
      description: row.description || '',
      default_assignee_type: row.default_assignee_type,
      default_assignee_user_id: row.default_assignee_user_id || '',
      is_required_before_complete: row.is_required_before_complete,
      is_required_before_deactivate: row.is_required_before_deactivate,
      sort_order: row.sort_order,
      is_active: row.is_active,
    })
  } else {
    Object.assign(editForm, {
      id: null,
      category: 'admin_asset',
      title: '',
      description: '',
      default_assignee_type: 'hr_owner',
      default_assignee_user_id: '',
      is_required_before_complete: true,
      is_required_before_deactivate: false,
      sort_order: (templates.value.length + 1) * 10,
      is_active: true,
    })
  }
  editVisible.value = true
}

const saveEdit = async () => {
  const valid = await editFormRef.value?.validate().catch(() => false)
  if (!valid) return
  saving.value = true
  try {
    const payload = {
      category: editForm.category,
      title: editForm.title.trim(),
      description: editForm.description || null,
      default_assignee_type: editForm.default_assignee_type,
      default_assignee_user_id: editForm.default_assignee_type === 'specific_user' ? (editForm.default_assignee_user_id || null) : null,
      is_required_before_complete: editForm.is_required_before_complete,
      is_required_before_deactivate: editForm.is_required_before_deactivate,
      sort_order: editForm.sort_order,
      is_active: editForm.is_active,
    }
    if (editForm.id) {
      await updateOffboardingTemplate(editForm.id, payload)
      ElMessage.success('模板项已更新')
    } else {
      await createOffboardingTemplate(payload)
      ElMessage.success('模板项已新增')
    }
    editVisible.value = false
    await fetchTemplates()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

const handleDelete = async (row) => {
  try {
    await ElMessageBox.confirm(`确认删除模板项「${row.title}」？不影响已创建的离职单。`, '删除确认', { type: 'warning' })
    await deleteOffboardingTemplate(row.id)
    ElMessage.success('已删除')
    await fetchTemplates()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error(error?.response?.data?.detail || '删除失败')
  }
}

watch(
  () => props.modelValue,
  async (val) => {
    if (val) {
      fetchTemplates()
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
.tpl-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  gap: 12px;
}
.tpl-hint {
  font-size: 13px;
  color: var(--el-text-color-secondary);
}
</style>
