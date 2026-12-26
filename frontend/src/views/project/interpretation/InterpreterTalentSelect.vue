<template>
  <el-select ref="selectRef"
    :model-value="modelValue"
    filterable
    remote
    clearable
    :debounce="0"
    :remote-method="queueSearch"
    :loading="loading"
    placeholder="从人才总库搜索姓名、别名或资源编号"
    style="width: 100%"
    @visible-change="handleVisibility"
    @update:model-value="selectTalent"
  >
    <el-option v-for="person in displayOptions" :key="person.id" :label="talentLabel(person)" :value="person.id">
      <div class="interpreter-talent-option" title="左键选定，右键查看资源详情" @mousedown.right.prevent @contextmenu.prevent.stop="openTalentDetail($event,person)">{{ talentLabel(person) }}</div>
    </el-option>
    <template #label="{ label }">{{ selectedLabel || label }}</template>
    <template #empty><div class="el-select__empty">{{ loading ? '正在搜索人才总库…' : '无匹配的人才' }}<el-button v-if="!loading&&lastKeyword&&canCreate" link type="primary" @click="openRegistration(lastKeyword)">登记新译员</el-button></div></template>
  </el-select>
  <InlineTalentRegistrationDialog v-if="registrationReady" ref="registrationRef" @saved="talentCreated" />
  <el-popover v-model:visible="detailVisible" virtual-triggering :virtual-ref="detailAnchor" placement="left" :width="760" title="资源详情" popper-class="interpreter-talent-detail">
    <div v-loading="detailLoading" class="interpreter-talent-detail-body">
      <el-alert v-if="detailError" :title="detailError" type="error" :closable="false"><el-button link @click="loadTalentDetail(detailPerson)">重试</el-button></el-alert>
      <TalentDetailContent v-if="detailPerson" :key="detailPerson.id" :detail="detail || detailPerson" :projects="detailProjects" :projects-error="projectsError" @reload-projects="loadTalentDetail(detailPerson)" />
    </div>
  </el-popover>
</template>

<script setup>
import { computed,nextTick,onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'
import InlineTalentRegistrationDialog from '@/views/resource/components/InlineTalentRegistrationDialog.vue'
import {hasPermission} from '@/utils/permission'
import { getTalentIdentityOptions, getTalent, getTalentProjects } from '@/api/talents'
import TalentDetailContent from '@/views/resource/components/TalentDetailContent.vue'
import { createRemoteTalentSearch } from '@/utils/remoteTalentSearch'

const props=defineProps({
  modelValue: { type: String, default: '' },
  selectedLabel: { type: String, default: '' },
  allowCreate:{type:Boolean,default:true},
})
const emit = defineEmits(['update:modelValue', 'select'])
const options = ref([])
const loading = ref(false)
const selectRef=ref(),registrationRef=ref(),registrationReady=ref(false),searchVisible=ref(false),lastKeyword=ref('')
const canCreate=computed(()=>props.allowCreate&&hasPermission(['talents:write','translators:write']))
let lastPopupKeyword=''
let searchTimer
// Element Plus 需要真实 option 才能可靠渲染远程下拉的已选姓名。
const displayOptions=computed(()=>{
 const rows=options.value
 if(!props.modelValue||!props.selectedLabel||rows.some(row=>String(row.id)===String(props.modelValue)))return rows
 return [{id:props.modelValue,fullName:props.selectedLabel},...rows]
})
const talentLabel = person => person.resourceCode ? `${person.fullName}（${person.resourceCode}）` : person.fullName
const search = createRemoteTalentSearch({
  fetchOptions: (keyword, signal) => getTalentIdentityOptions({ keyword }, { signal }),
  onUpdate: state => {
    options.value = state.items
    loading.value = state.loading
  },
  onError: () => ElMessage.error('人才总库资源加载失败，请重试'),
  onSuccess:(keyword,rows)=>{if(keyword.trim()&&!rows.length&&canCreate.value&&searchVisible.value&&lastPopupKeyword!==keyword.trim())void openRegistration(keyword.trim())},
})

function queueSearch(value) {
  clearTimeout(searchTimer)
  const keyword = value.trim()
  lastKeyword.value=keyword
  if(!keyword)lastPopupKeyword=''
  if (!keyword) {
    void search.search('')
    return
  }
  search.input(keyword)
  loading.value = true
  searchTimer = setTimeout(() => search.search(keyword), 300)
}

function selectTalent(id) {
  const person = displayOptions.value.find(option => option.id === id)
  detailVisible.value=false
  cancelSearch()
  lastKeyword.value=''
  emit('update:modelValue', id || '')
  if (person) emit('select', person)
  else if(!id)emit('select', {resumePath:'',fullName:''})
}

function cancelSearch(){clearTimeout(searchTimer);search.input('')}
function handleVisibility(visible){
  searchVisible.value=visible
  if(visible)detailVisible.value=false
  if(!visible){cancelSearch();lastKeyword.value='';lastPopupKeyword=''}
}

const detailVisible=ref(false),detailAnchor=ref(),detailPerson=ref(),detail=ref(null),detailProjects=ref([])
const detailLoading=ref(false),detailError=ref(''),projectsError=ref('')
let detailController,detailSequence=0
async function openTalentDetail(event,person){
  const rect=event.currentTarget.getBoundingClientRect()
  detailAnchor.value={getBoundingClientRect:()=>rect}
  detailPerson.value=person
  selectRef.value?.blur()
  detailVisible.value=true
  await loadTalentDetail(person)
}
async function loadTalentDetail(person){
  detailController?.abort()
  detailController=new AbortController()
  const sequence=++detailSequence,config={signal:detailController.signal}
  detail.value=null;detailProjects.value=[];detailError.value='';projectsError.value='';detailLoading.value=true
  const [profile,projects]=await Promise.allSettled([getTalent(person.id,config),getTalentProjects(person.id,config)])
  if(sequence!==detailSequence)return
  if(profile.status==='fulfilled')detail.value=profile.value
  else detailError.value=profile.reason.detail||'资源详情加载失败'
  if(projects.status==='fulfilled')detailProjects.value=projects.value
  else projectsError.value=projects.reason.detail||'项目情况加载失败'
  detailLoading.value=false
}

async function openRegistration(name){
 lastPopupKeyword=name;registrationReady.value=true;selectRef.value?.blur();await nextTick();await registrationRef.value?.open(name)
}
function talentCreated(person){
 const option={...person,fullName:person.fullName||person.full_name,resourceCode:person.resourceCode||person.resource_code}
 options.value=[option,...options.value.filter(item=>item.id!==option.id)]
 emit('update:modelValue',option.id);emit('select',option)
}

onBeforeUnmount(() => {
  detailSequence++;detailController?.abort()
  clearTimeout(searchTimer)
  search.dispose()
})
</script>
<style scoped>.interpreter-talent-option{width:100%;min-height:34px;line-height:34px}.interpreter-talent-detail-body{min-height:60px;max-height:min(560px,calc(100vh - 120px));overflow:auto}</style>
<style>.interpreter-talent-detail{max-width:calc(100vw - 32px)}</style>
