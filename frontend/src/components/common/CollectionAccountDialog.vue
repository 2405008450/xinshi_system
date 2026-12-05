<template>
  <FinanceSettingsPanel :embedded="embedded" :model-value="true" class="collection-account-dialog" data-auto-draft="off" width="min(1080px, calc(100vw - 32px))" top="5vh" :before-close="close" :close-on-click-modal="false">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="收款账户管理" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
    <div ref="body" v-loading="loading">
      <el-alert v-if="error" type="error" :title="error" :closable="false"><el-button link @click="load">重新加载账户列表</el-button></el-alert>
      <el-alert v-if="migrationError" type="warning" :title="migrationError" :closable="false" />
      <el-alert v-if="localEnvironment" title="请在正式OA维护账户资料；当前环境只展示账户分组。" type="info" :closable="false" />
      <el-collapse v-model="expanded">
        <el-collapse-item name="company" title="公司账户信息" data-dialog-field-search-label="公司账户信息" data-dialog-field-search-group data-dialog-field-search-group-title="公司账户信息">
          <p>三家公司分别维护，账户资料与对账单共用，备注和附件仅在此处查看。</p>
          <el-collapse v-model="openCompanies" @change="rememberCompanies">
            <el-collapse-item v-for="company in companies" :key="company.subject_key" :name="company.subject_key" :title="company.name" :data-dialog-field-search-label="company.name" data-dialog-field-search-group :data-dialog-field-search-group-title="company.name">
              <CollectionAccountProfileEditor v-if="visitedCompanies.includes(company.subject_key)&&!localEnvironment" :ref="instance=>setEditor('company:'+company.subject_key,instance)" company :account-key="company.subject_key" :name="company.name" :can-write="canWrite" />
            </el-collapse-item>
          </el-collapse>
        </el-collapse-item>
        <el-collapse-item name="personal" title="个人账户信息" data-dialog-field-search-label="个人账户信息" data-dialog-field-search-group data-dialog-field-search-group-title="个人账户信息">
          <div class="personal-account-tools"><el-button :disabled="localEnvironment||!canWrite||loading" @click="openCreate">新增个人账户</el-button><el-checkbox v-model="includeInactive">显示已停用</el-checkbox><el-button link :disabled="loading" @click="load">刷新账户列表</el-button></div>
          <el-collapse v-model="openPersonal" @change="rememberPersonal">
            <el-collapse-item v-for="account in visiblePersonal" :key="account.id" :name="account.id" :data-dialog-field-search-label="account.name" data-dialog-field-search-group :data-dialog-field-search-group-title="account.name">
              <template #title><span>{{account.name}}</span><el-tag v-if="!account.active" type="info" size="small" class="account-status">已停用</el-tag></template>
              <CollectionAccountProfileEditor v-if="visitedPersonal.includes(account.id)&&!localEnvironment" :ref="instance=>setEditor('personal:'+account.id,instance)" :account-key="account.id" :name="account.name" :active="account.active" :can-write="canWrite" @saved="load" />
              <el-button v-if="canManageOptions" link :type="account.active?'danger':'primary'" :disabled="localEnvironment||busy" @click="toggle(account)">{{account.active?'停用此账户':'恢复此账户'}}</el-button>
            </el-collapse-item>
          </el-collapse>
          <el-empty v-if="!visiblePersonal.length&&!loading" description="暂无个人账户" />
        </el-collapse-item>
      </el-collapse>
    </div>
    <DraggableFormDialog v-model="createVisible" class="collection-account-create" width="min(720px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close :close-on-click-modal="false" :before-close="beforeCreateClose">
      <template #header><DialogFieldSearchHeader ref="createSearchRef" v-model="createSearchKeyword" title="新增个人账户" :fetch-suggestions="createSuggestions" @select="locateCreateField" @clear="clearCreateSearch" /></template>
      <div ref="createBody"><AppForm ref="createFormRef" :model="createForm" :rules="createRules" label-position="top" :disabled="busy">
        <el-form-item label="账户名称" prop="name"><el-input v-model="createForm.name" maxlength="50" show-word-limit placeholder="例如：某某银行账户／某某微信" /></el-form-item>
        <el-form-item label="账户形式" prop="account_type"><el-radio-group v-model="createForm.account_type"><el-radio value="bank">银行账户（开户行、账户名、账号及备注附件）</el-radio><el-radio value="wallet">微信／支付宝（截图、附件与备注）</el-radio></el-radio-group></el-form-item>
        <el-alert v-if="createError" :title="createError" type="error" :closable="false" />
      </AppForm></div>
      <template #footer><el-button :disabled="busy" @click="cancelCreate">取消</el-button><el-button type="primary" :loading="busy" @click="create">新增账户</el-button></template>
    </DraggableFormDialog>
    <template #footer><el-button @click="close()">关闭</el-button></template>
  </FinanceSettingsPanel>
</template>
<script setup>
import {computed,nextTick,onBeforeUnmount,onMounted,reactive,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import FinanceSettingsPanel from './FinanceSettingsPanel.vue'
import CollectionAccountProfileEditor from './CollectionAccountProfileEditor.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import AppForm from './AppForm.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {financeSubjectCompanies} from '@/utils/financeSubjects'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {migrateLegacyBusinessOptions,notifyBusinessOptions,changeBusinessOption} from '@/api/businessOptions'
defineProps({embedded:Boolean})
const emit=defineEmits(['close'])
const localEnvironment=import.meta.env.DEV||['localhost','127.0.0.1','[::1]'].includes(window.location.hostname)
const canWrite=hasPermission(['clients:write','finance:write']),canManageOptions=hasPermission('finance:write')
const body=ref(),loading=ref(false),error=ref(''),migrationError=ref(''),expanded=ref([]),companies=ref(Object.entries(financeSubjectCompanies).map(([subject_key,name])=>({subject_key,name}))),personal=ref([]),includeInactive=ref(false),openCompanies=ref([]),openPersonal=ref([]),visitedCompanies=ref([]),visitedPersonal=ref([])
const editors=new Map(),visiblePersonal=computed(()=>personal.value.filter(item=>includeInactive.value||item.active))
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const createBody=ref(),createFormRef=ref(),createVisible=ref(false),busy=ref(false),createError=ref(''),createForm=reactive({name:'',account_type:'bank'})
const createRules={name:[{required:true,whitespace:true,message:'请填写账户名称',trigger:'blur'},{max:50,message:'账户名称最多50字',trigger:'blur'}],account_type:[{required:true,message:'请选择账户形式',trigger:'change'}]}
const {fieldSearchRef:createSearchRef,fieldSearchKeyword:createSearchKeyword,fetchFieldSuggestions:createSuggestions,locateDialogField:locateCreateField,clearFieldSearch:clearCreateSearch}=useDialogFieldSearch(createBody)
let sequence=0,disposed=false
function setEditor(key,instance){if(instance)editors.set(key,instance);else editors.delete(key)}
function rememberCompanies(keys){visitedCompanies.value=[...new Set([...visitedCompanies.value,...keys])]}
function rememberPersonal(keys){visitedPersonal.value=[...new Set([...visitedPersonal.value,...keys])]}
async function load(){const seq=++sequence;loading.value=true;error.value='';migrationError.value='';try{
 try{await migrateLegacyBusinessOptions('payment_account',hasPermission(['projects:write','finance:write']))}catch(e){migrationError.value=getLocalizedErrorMessage(e,e.message||'旧自定义账户同步失败，原内容已保留')}
 const data=await api.get('/finance/collection-accounts');if(disposed||seq!==sequence)return;companies.value=data.companies;personal.value=data.personal
 }catch(e){if(seq===sequence)error.value=getLocalizedErrorMessage(e,'账户列表读取失败')}finally{if(seq===sequence)loading.value=false}}
function openCreate(){createForm.name='';createForm.account_type='bank';createError.value='';clearCreateSearch();createVisible.value=true;void nextTick(()=>createFormRef.value?.clearValidate())}
async function allowCreateClose(){if(busy.value)return false;if(!createForm.name.trim())return true;try{await ElMessageBox.confirm('新增账户尚未保存，是否放弃？','关闭新增账户',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}}
async function beforeCreateClose(done){if(await allowCreateClose())done()}
async function cancelCreate(){if(await allowCreateClose())createVisible.value=false}
async function create(){if(busy.value||!await createFormRef.value?.validate().catch(()=>false))return;busy.value=true;createError.value='';try{
 const row=await api.post('/finance/collection-accounts/personal',{name:createForm.name.trim(),account_type:createForm.account_type});notifyBusinessOptions('payment_account');createVisible.value=false;await load();expanded.value=[...new Set([...expanded.value,'personal'])];openPersonal.value=[...new Set([...openPersonal.value,row.id])];rememberPersonal([row.id]);ElMessage.success('账户已新增，请在展开区域填写资料')
 }catch(e){createError.value=getLocalizedErrorMessage(e,'新增失败，输入已保留')}finally{busy.value=false}}
async function toggle(account){if(await editors.get('personal:'+account.id)?.canClose?.()===false)return;try{await ElMessageBox.confirm(account.active?'停用后，新收款记录不能再选择此账户，历史记录保留。是否继续？':'是否恢复此账户？',account.active?'停用账户':'恢复账户',{confirmButtonText:'确定',cancelButtonText:'取消'});busy.value=true;await changeBusinessOption('payment_account',account,!account.active);await load()}catch(e){if(e!=='cancel'&&e!=='close')error.value=getLocalizedErrorMessage(e,'账户状态更新失败')}finally{busy.value=false}}
async function canClose(){if(busy.value)return false;if(createVisible.value&&!await allowCreateClose())return false;for(const editor of editors.values())if(await editor.canClose?.()===false)return false;return true}
async function close(done){if(!await canClose())return;if(typeof done==='function')done();emit('close')}
defineExpose({canClose})
onMounted(load)
onBeforeUnmount(()=>{disposed=true;sequence++})
</script>
<style scoped>
.personal-account-tools{display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:12px}.account-status{margin-left:12px}
:global(.collection-account-dialog),:global(.collection-account-create){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.collection-account-dialog>.el-dialog__header),:global(.collection-account-dialog>.el-dialog__footer),:global(.collection-account-create>.el-dialog__header),:global(.collection-account-create>.el-dialog__footer){flex:none}
:global(.collection-account-dialog>.el-dialog__body),:global(.collection-account-create>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}
:global(.collection-account-dialog>.el-dialog__footer),:global(.collection-account-create>.el-dialog__footer){border-top:1px solid var(--el-border-color-light);background:var(--el-fill-color-light)}
</style>
