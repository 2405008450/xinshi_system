<template>
  <div class="project-contact-fields">
    <el-row :gutter="16">
      <el-col :xs="24" :md="$slots.afterName ? 8 : 12"><el-form-item label="客户联系人" prop="contactName" :rules="contactRules"><el-autocomplete v-model="name" @select="reloadSelection" :fetch-suggestions="suggest" value-key="name" :trigger-on-focus="true" :debounce="0" maxlength="100" clearable placeholder="选择已有联系人，或填写新姓名" style="width:100%" /></el-form-item></el-col>
      <slot name="afterName" />
    </el-row>
    <details ref="detailsRef" class="contact-details">
      <summary>联系人详细信息（职位、部门、联系方式等）</summary>
      <el-row :gutter="16">
        <el-col :xs="24" :md="12"><el-form-item label="职位" prop="clientContactJobTitle"><el-input v-model="jobTitle" @update:model-value="recordEdit('clientContactJobTitle', $event)" :disabled="loading" maxlength="100" placeholder="请输入职位（选填）" /></el-form-item></el-col>
        <el-col :xs="24" :md="12"><el-form-item label="部门" prop="clientContactDepartment"><el-input v-model="department" @update:model-value="recordEdit('clientContactDepartment', $event)" :disabled="loading" maxlength="100" placeholder="请输入部门（选填）" /></el-form-item></el-col>
        <el-col :xs="24" :md="12"><el-form-item label="所在公司" prop="clientContactCompany"><el-input v-model="company" @update:model-value="recordEdit('clientContactCompany', $event)" :disabled="loading" maxlength="200" placeholder="请输入所在公司（选填）" /></el-form-item></el-col>
        <el-col :xs="24" :md="12"><el-form-item label="联系人联系方式" prop="clientContactMethod"><ClientContactMethods v-if="visible" v-model="method" @update:model-value="recordEdit('clientContactMethod', $event)" label="客户联系人联系方式" /><ReadonlyField v-else model-value="仅客户部、销售部、行政与财务部可查看" source="locked" /></el-form-item></el-col>
      </el-row>
      <el-form-item label="联系人说明" prop="clientContactDescription"><el-input v-model="description" @update:model-value="recordEdit('clientContactDescription', $event)" :disabled="loading" type="textarea" :rows="2" maxlength="5000" placeholder="填写联系偏好或其他说明（选填）" /></el-form-item>
    </details>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
  </div>
</template>
<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import api from '@/api'
import ReadonlyField from './ReadonlyField.vue'
import ClientContactMethods from './ClientContactMethods.vue'
import {matchesSearch} from '@/utils/searchMatching'
import { contactIdentity, editContactField } from '@/utils/projectClientContacts'
const emit = defineEmits(['update:contactEdits'])
const props=defineProps({clientId:String,subClientId:String,active:{type:Boolean,default:true},contactEdits:Object})
const name=defineModel('contactName',{type:String,default:''}),method=defineModel('contactMethod'),description=defineModel('contactDescription',{type:String,default:''}),version=defineModel('contactVersion'),visible=defineModel('contactsVisible',{type:Boolean,default:false})
const jobTitle=defineModel('contactJobTitle',{type:String,default:''}),department=defineModel('contactDepartment',{type:String,default:''}),company=defineModel('contactCompany',{type:String,default:''})
const detailsRef=ref()
watch(()=>props.active,()=>{if(detailsRef.value)detailsRef.value.open=false})
const people=ref([]),loading=ref(false),error=ref('')
const contactRules=[{required:true,whitespace:true,message:'请选择或填写客户联系人',trigger:['blur','change']},
  {validator:(_rule,_value,done)=>done(loading.value?new Error('正在读取联系人资料，请稍后保存'):error.value?new Error(error.value):undefined),trigger:'change'}]
let sequence=0,controller
function currentPerson() {
  const key = String(name.value || '').trim().toLowerCase()
  return people.value.find(item => item.name.trim().toLowerCase() === key)
}
function identity() {
  return contactIdentity(props.clientId, props.subClientId, name.value)
}
function recordEdit(field, value) {
  if (loading.value || error.value) return
  emit('update:contactEdits', editContactField(props.contactEdits, identity(), currentPerson(), field, value))
}
function selectCurrent(canView = visible.value) {
  if (loading.value || error.value) return
  const row = currentPerson()
  const sameContact = props.contactEdits?.identity === identity()
  if (props.contactEdits && !sameContact) emit('update:contactEdits', null)
  const pending = sameContact ? props.contactEdits.values : {}
  method.value = canView ? (pending.clientContactMethod ?? row?.contact_method ?? '') : undefined
  description.value = pending.clientContactDescription ?? row?.description ?? ''
  jobTitle.value = pending.clientContactJobTitle ?? row?.job_title ?? ''
  department.value = pending.clientContactDepartment ?? row?.department ?? ''
  company.value = pending.clientContactCompany ?? row?.company ?? ''
  version.value = row?.version || 'new'
}
function reloadSelection() {
  // 同名重选不会触发 name 的侦听器，显式重新读取所选联系人的资料。
  emit('update:contactEdits', null)
  return load()
}
async function load() {
  const current = ++sequence
  controller?.abort()
  if (!props.active) return
  controller = new AbortController()
  loading.value = true
  version.value = undefined
  method.value = undefined
  description.value = jobTitle.value = department.value = company.value = ''
  people.value = []
  error.value = ''
  visible.value = false
  try {
    const { signal } = controller
    const result = props.clientId
      ? await api.get('/client-contact-people', { params: { client_id: props.clientId, sub_client_id: props.subClientId || undefined }, signal })
      : await api.get('/client-contact-people/access', { signal })
    if (current !== sequence) return
    people.value = result.contact_people || []
    const canView = result.can_view_contacts === true
    visible.value = canView
    loading.value = false
    selectCurrent(canView)
  } catch {
    if (current === sequence) error.value = '客户联系人资料加载失败，请重新选择客户后重试'
  } finally {
    if (current === sequence) loading.value = false
  }
}
function suggest(keyword,done){done(people.value.filter(item=>matchesSearch(item.name,keyword)).map(item=>({name:item.name})))}
watch([() => props.clientId, () => props.subClientId, () => props.active], load, { immediate: true })
watch(name, () => selectCurrent())
onBeforeUnmount(()=>{sequence++;controller?.abort()})
</script>
<style scoped>
.project-contact-fields{min-width:0;width:100%}
.contact-details{margin-bottom:18px}
.contact-details summary{cursor:pointer;color:var(--el-color-primary);font-size:13px;margin:0 0 12px 120px}
@media(max-width:600px){.contact-details summary{margin-left:0}}
</style>
