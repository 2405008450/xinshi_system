<template>
  <FinanceSettingsPanel :embedded="embedded" :model-value="true" title="财务设置 · 开票接收人" width="min(620px, calc(100vw - 32px))"
    append-to-body :close-on-click-modal="false" :before-close="close">
    <div v-loading="loading">
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <el-button v-if="error && !settings" @click="load">重新加载</el-button>
      <AppForm v-if="settings" :model="form" label-position="top">
        <el-form-item label="适用开票主体"><el-select v-model="subjectKey" aria-label="适用开票主体" :disabled="busy||loading" @change="load"><el-option label="广州总公司" value="guangzhou" /><el-option label="深圳分公司" value="shenzhen" /><el-option label="上海分公司" value="shanghai" /></el-select></el-form-item>
        <el-form-item label="开票接收人">
          <el-select v-model="form.userIds" multiple filterable :disabled="!canEdit" style="width:100%" aria-label="开票接收人">
            <el-option-group v-for="group in groups" :key="group.label" :label="group.label">
              <el-option v-for="person in group.users" :key="person.id" :value="person.id" :disabled="person.id===testAccount?.id"
                :label="[person.name, person.department].filter(Boolean).join(' · ')" />
            </el-option-group>
          </el-select>
        </el-form-item>
        <p v-if="testAccount && form.userIds.includes(testAccount.id)">三个开票主体均默认包含发票接收测试账号。其他接收人按当前主体单独设置。</p>
        <template v-else-if="!testAccount && canCreateTest">
          <el-form-item label="测试账号密码"><el-input v-model="form.password" type="password" show-password autocomplete="new-password" /></el-form-item>
          <el-button :disabled="form.password.length < 12" :loading="busy" @click="createTest">创建客户部测试账号</el-button>
        </template>
      </AppForm>
    </div>
    <template #footer>
      <el-button :disabled="busy" @click="close()">关闭</el-button>
      <el-button v-if="canEdit" type="primary" :loading="busy" :disabled="loading || !settings || !form.userIds.length" @click="save">保存接收人</el-button>
    </template>
  </FinanceSettingsPanel>
</template>

<script setup>
import FinanceSettingsPanel from './FinanceSettingsPanel.vue'
defineProps({embedded:Boolean})
import {computed, onMounted, reactive, ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import AppForm from './AppForm.vue'

const emit = defineEmits(['close'])
const subjectKey=ref('guangzhou')
const settings = ref(), loading = ref(false), busy = ref(false), error = ref('')
const form = reactive({userIds:[], password:''})
const canCreateTest = hasPermission('system:users:write')
const canEdit = canCreateTest || hasPermission('finance:write') || hasPermission('projects:write')
const users = computed(() => settings.value?.users || [])
const testAccount = computed(() => users.value.find(person => person.username === 'invoice_receiver_test'))
const groups = computed(() => [
  {label:'客户部 / 销售部', users:users.value.filter(person => person.customer_department)},
  {label:'其他部门', users:users.value.filter(person => !person.customer_department)},
])
async function load() {
  loading.value = true
  settings.value = null
  error.value = ''
  try {
    settings.value = await api.get('/invoice-workflow/settings',{params:{subject_key:subjectKey.value||undefined}})
    form.userIds = [...settings.value.user_ids]
  } catch (e) { error.value = getLocalizedErrorMessage(e, '读取财务设置失败') }
  finally { loading.value = false }
}
async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    settings.value = await api.put('/invoice-workflow/settings', {revision:settings.value.scope_revision??settings.value.revision, user_ids:form.userIds},{params:{subject_key:subjectKey.value||undefined}})
    form.userIds = [...settings.value.user_ids]
    ElMessage.success('开票接收人已保存')
  } catch (e) { error.value = getLocalizedErrorMessage(e, '保存财务设置失败') }
  finally { busy.value = false }
}
async function createTest() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await api.post('/invoice-workflow/settings/test-recipient', {password:form.password})
    form.password = ''
    const current = form.userIds
    await load()
    if (testAccount.value) form.userIds = [...new Set([...current,testAccount.value.id])]
    ElMessage.success('发票接收测试账号已创建')
  } catch (e) { error.value = getLocalizedErrorMessage(e, '创建测试账号失败') }
  finally { busy.value = false }
}
async function canClose(){
 if(busy.value)return false
 const changed=settings.value&&(JSON.stringify([...form.userIds].sort())!==JSON.stringify([...(settings.value.user_ids||[])].sort())||form.password)
 if(!changed)return true
 try{await ElMessageBox.confirm('开票接收人有未保存的修改，是否放弃？','关闭财务设置',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}
}
async function close(done){if(!await canClose())return;if(typeof done==='function')done();emit('close')}
defineExpose({canClose})
onMounted(load)
</script>
