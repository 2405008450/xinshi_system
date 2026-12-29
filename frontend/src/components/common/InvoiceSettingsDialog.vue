<template>
  <FinanceSettingsPanel :embedded="embedded" :model-value="true" :title="'财务设置 · ' + label" width="min(620px, calc(100vw - 32px))"
    append-to-body :close-on-click-modal="false" :before-close="close">
    <div v-loading="loading">
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <el-button v-if="error && !settings" @click="load">重新加载</el-button>
      <AppForm v-if="settings" :model="form" label-position="top">
        <el-form-item label="适用开票主体"><el-select :model-value="subjectKey" aria-label="适用开票主体" :disabled="busy||loading" @update:model-value="switchSubject"><el-option label="广州总公司" value="guangzhou" /><el-option label="深圳分公司" value="shenzhen" /><el-option label="上海分公司" value="shanghai" /></el-select></el-form-item>
        <p v-if="adjustment">红冲和作废共用此名单。可选择多人，先点「确认」，再点「保存接收人」。未设置时优先发给原开票人，其次使用原开票需求接收人，最后使用开票接收人设置。清空并保存即可恢复此规则。</p>
        <el-alert v-if="settings.unavailable_count" type="warning" :closable="false" title="名单中有已停用人员，保存时将移除。若无在用人员，请重新选择或保存空名单。"/>
        <el-form-item :label="label">
          <el-select v-model="form.userIds" multiple filterable :disabled="!canEdit || busy" style="width:100%" :aria-label="label" :clearable="adjustment" :placeholder="adjustment ? '未设置，沿用原规则' : '请选择开票接收人'">
            <el-option-group v-for="group in groups" :key="group.label" :label="group.label">
              <el-option v-for="person in group.users" :key="person.id" :value="person.id" :disabled="!adjustment && person.id===testAccount?.id"
                :label="[person.name, person.department].filter(Boolean).join(' · ')" />
            </el-option-group>
          </el-select>
        </el-form-item>
        <p v-if="!adjustment && testAccount && form.userIds.includes(testAccount.id)">三个开票主体均默认包含发票接收测试账号。其他接收人按当前主体单独设置。</p>
        <template v-else-if="!adjustment && !testAccount && canCreateTest">
          <el-form-item label="测试账号密码"><el-input v-model="form.password" type="password" show-password autocomplete="new-password" /></el-form-item>
          <el-button :disabled="form.password.length < 12" :loading="busy" @click="createTest">创建客户部测试账号</el-button>
        </template>
      </AppForm>
    </div>
    <template #footer>
      <el-button :disabled="busy" @click="close()">关闭</el-button>
      <el-button v-if="canEdit" type="primary" :loading="busy" :disabled="loading || !settings || (!adjustment && !form.userIds.length)" @click="save">保存接收人</el-button>
    </template>
  </FinanceSettingsPanel>
</template>

<script setup>
import FinanceSettingsPanel from './FinanceSettingsPanel.vue'
const props = defineProps({embedded:Boolean, adjustment:Boolean})
const label = props.adjustment ? '红冲、作废接收人' : '开票接收人'
const endpoint = props.adjustment ? '/invoice-workflow/adjustment-settings' : '/invoice-workflow/settings'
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
async function switchSubject(key) {
  if (key === subjectKey.value || !await canClose()) return
  subjectKey.value = key
  form.password = ''
  await load()
}
async function load() {
  loading.value = true
  settings.value = null
  error.value = ''
  try {
    settings.value = await api.get(endpoint,{params:{subject_key:subjectKey.value||undefined}})
    form.userIds = [...settings.value.user_ids]
  } catch (e) { error.value = getLocalizedErrorMessage(e, '读取财务设置失败') }
  finally { loading.value = false }
}
async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    settings.value = await api.put(endpoint, {revision:settings.value.scope_revision??settings.value.revision, user_ids:form.userIds},{params:{subject_key:subjectKey.value||undefined}})
    form.userIds = [...settings.value.user_ids]
    ElMessage.success(label + '已保存')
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
 try{await ElMessageBox.confirm(label + '有未保存的修改，是否放弃？','关闭财务设置',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}
}
async function close(done){if(!await canClose())return;if(typeof done==='function')done();emit('close')}
defineExpose({canClose})
onMounted(load)
</script>
