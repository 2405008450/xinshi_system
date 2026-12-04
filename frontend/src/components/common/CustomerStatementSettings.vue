<template>
  <FinanceSettingsPanel :embedded="embedded" :model-value="true" class="statement-settings-dialog" data-auto-draft="off" append-to-body width="min(760px, calc(100vw - 32px))" top="5vh" :before-close="close" :close-on-click-modal="false">
    <template #header>
      <DialogFieldSearchHeader v-if="ready" ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="settingsTitle" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" />
      <span v-else class="el-dialog__title">{{settingsTitle}}</span>
    </template>
    <div ref="body" v-loading="loading||saving">
      <p>{{logoOnly?'按公司主体维护公司Logo，笔译、口译、标注、招聘四类项目共用。':'本设置统一维护四类项目对账单的公司印章。开户资料请在收款账户管理→公司账户信息维护。'}}</p>
      <CollapsibleHint v-if="localEnvironment"><el-alert :title="logoOnly?'请登录正式线上系统，在「财务管理 → 设置 → 公司Logo」维护公司Logo。':'请登录正式线上系统，在「财务管理 → 设置 → 公司印章管理 → 公司公章」维护印章。'" type="info" :closable="false" /></CollapsibleHint>
      <CollapsibleHint v-else-if="!canWrite"><el-alert :title="'当前账号没有编辑'+settingsTitle+'的权限。'" type="info" :closable="false" /></CollapsibleHint>
      <template v-else>
      <CollapsibleHint v-if="!logoOnly"><p>点击公司主体切换印章。公司账户资料已移至收款账户管理。新生成单据读取所选主体的账户和印章；已有单据可点击「更新账户/印章」应用最新资料。</p></CollapsibleHint>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <AppForm v-if="ready" ref="form" :model="draft" :disabled="saving||loading||!canWrite" label-position="top">
        <el-form-item v-if="!fixedSubject" label="公司主体" prop="company"><el-radio-group :model-value="draft.company" @change="switchCompany"><el-radio-button v-for="company in companies" :key="company" :value="company">{{company}}</el-radio-button></el-radio-group></el-form-item>
        <el-form-item v-if="logoOnly" label="公司Logo" prop="logo_image">
          <div class="logo-upload">
            <div class="logo-drop-zone" :class="{'is-dragging':logoDragging,'is-disabled':!canEditLogo}" :tabindex="canEditLogo?0:-1" role="group" aria-label="公司Logo拖入或粘贴区域" :aria-disabled="!canEditLogo" @dragover.prevent="logoDragging=canEditLogo" @dragleave.self="logoDragging=false" @drop.prevent.stop="dropLogo" @paste="pasteLogo">
              <img v-if="draft.logo_image" :src="draft.logo_image" class="logo-preview" alt="公司Logo预览" draggable="false" />
              <p v-else>暂未设置Logo</p>
              <p>{{logoReading?'正在读取图片…':'将截图或图片拖到这里，也可点击此区域后按 Ctrl+V 粘贴截图'}}</p>
            </div>
            <div class="stamp-actions"><el-button :disabled="!canEditLogo" @click="logoFileInput.click()">上传／更换Logo</el-button><el-button :disabled="!canEditLogo||!draft.logo_image" @click="removeLogo">移除Logo</el-button></div><small>PNG、JPG或WebP，最大2MB，建议使用透明底PNG。生成的对账单右上角显示该主体的Logo，Excel及PDF同步显示。修改后点击“保存设置”生效。</small><p v-if="!logoReady">Logo设置存储尚未初始化。</p><input ref="logoFileInput" type="file" accept="image/png,image/jpeg,image/webp" hidden @change="chooseLogo" />
          </div>
        </el-form-item>
        <el-form-item v-if="!logoOnly" label="印章图片" prop="stamp_image">
          <div><img :src="draft.stamp_image||defaultStamp" class="stamp-preview" alt="对账单印章预览" /><div class="stamp-actions"><el-button @click="fileInput.click()">更换印章图片</el-button><el-button @click="draft.stamp_image=null">恢复示例章</el-button></div><small>支持PNG、JPG、WebP，最大2MB。透明底PNG可保留真实盖章的叠印效果。</small><input ref="fileInput" type="file" accept="image/png,image/jpeg,image/webp" hidden @change="chooseStamp" /></div>
        </el-form-item>
      </AppForm>
      </template>
    </div>
    <template #footer><el-button :disabled="saving" @click="close()">关闭</el-button><el-button v-if="ready&&canWrite" type="primary" :disabled="loading||logoReading" :loading="saving" @click="save">保存设置</el-button></template>
  </FinanceSettingsPanel>
</template>
<script setup>
import FinanceSettingsPanel from './FinanceSettingsPanel.vue'
const props=defineProps({embedded:Boolean,logoOnly:Boolean,fixedSubject:{type:String,default:''}})
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,reactive,ref,onMounted,onBeforeUnmount} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import AppForm from './AppForm.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {getStatementSettings,saveStatementSettings,getCompanyLogo,saveCompanyLogo} from '@/api/customerStatements'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const emit=defineEmits(['close'])
const settingsTitle=computed(()=>props.logoOnly?'公司Logo':'公司公章')
const localEnvironment=import.meta.env.DEV||['localhost','127.0.0.1','[::1]'].includes(window.location.hostname)
const canWrite=hasPermission('clients:write')
const ready=ref(false),loading=ref(false),saving=ref(false),error=ref(''),defaultStamp=ref(''),body=ref(),form=ref(),fileInput=ref()
const subjects={'广州信实翻译服务有限公司':'guangzhou','广州信实翻译服务有限公司深圳分公司':'shenzhen','广州信实翻译服务有限公司上海分公司':'shanghai'}
const companies=Object.keys(subjects)
const logoFileInput=ref(),logoReady=ref(false)
const logoDragging=ref(false),logoReading=ref(false)
const canEditLogo=computed(()=>logoReady.value&&canWrite&&!localEnvironment&&!loading.value&&!saving.value)
let logoReadSequence=0
const draft=reactive({logo_image:null,logo_revision:0,revision:0,company:companies[0],bank_name:'',account_name:'',account_number:'',stamp_image:null})
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
let original='',sequence=0
const signature=()=>JSON.stringify(draft)
function apply(data){logoReady.value=!!data.logo_settings_available;for(const key of Object.keys(draft))draft[key]=key==='company'?(data[key]||companies[0]):data[key];defaultStamp.value=data.default_stamp;original=signature();ready.value=true}
async function switchCompany(company){
  if(company===draft.company)return
  if(signature()!==original){
    try{await ElMessageBox.confirm('当前主体有未保存的修改，确定切换？','切换公司主体',{confirmButtonText:'放弃修改并切换',cancelButtonText:'继续编辑'})}
    catch{return}
  }
  await load(subjects[company])
}
async function load(subjectKey){
  if(localEnvironment||!canWrite)return
  const seq=++sequence
  loading.value=true;error.value=''
  try{
    const key=subjectKey||props.fixedSubject||undefined
    const data=await (props.logoOnly?getCompanyLogo(key||'guangzhou'):getStatementSettings(key))
    if(seq===sequence)apply(data)
  }catch(e){
    if(seq===sequence)error.value=getLocalizedErrorMessage(e,settingsTitle.value+'加载失败')
  }finally{
    if(seq===sequence)loading.value=false
  }
}
async function readLogo(file){
  if(!canEditLogo.value||!file)return
  if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>2_000_000)return ElMessage.error('请选择2MB以内的PNG、JPG或WebP Logo')
  const seq=sequence,readSeq=++logoReadSequence
  logoReading.value=true
  try{
    const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(file)})
    if(seq===sequence&&readSeq===logoReadSequence)draft.logo_image=data
  }catch{if(seq===sequence&&readSeq===logoReadSequence)ElMessage.error('Logo读取失败')}
  finally{if(readSeq===logoReadSequence)logoReading.value=false}
}
function chooseLogo(event){const file=event.target.files?.[0];event.target.value='';void readLogo(file)}
function dropLogo(event){logoDragging.value=false;if(!canEditLogo.value)return;const files=[...(event.dataTransfer?.files||[])];if(files.length!==1)return ElMessage.error('请每次拖入一张Logo图片');void readLogo(files[0])}
function pasteLogo(event){if(!canEditLogo.value)return;const images=[...(event.clipboardData?.items||[])].filter(item=>item.kind==='file'&&item.type.startsWith('image/'));if(!images.length)return;event.preventDefault();if(images.length!==1)return ElMessage.error('请每次粘贴一张Logo图片');void readLogo(images[0].getAsFile())}
function removeLogo(){logoReadSequence++;logoReading.value=false;draft.logo_image=null}
async function chooseStamp(event){const file=event.target.files?.[0];event.target.value='';if(!file)return;if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>2_000_000)return ElMessage.error('请选择2MB以内的PNG、JPG或WebP图片');const seq=sequence;try{const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(file)});if(seq===sequence)draft.stamp_image=data}catch{ElMessage.error('图片读取失败')}}
async function save(){
  if(!canWrite||saving.value||loading.value||logoReading.value||!ready.value||!await form.value?.validate().catch(()=>false))return
  saving.value=true
  error.value=''
  try{
    if(props.logoOnly)apply(await saveCompanyLogo({logo_image:draft.logo_image,logo_revision:draft.logo_revision},subjects[draft.company]))
    else {const data={revision:draft.revision,company:draft.company,stamp_image:draft.stamp_image};apply(await saveStatementSettings(data,subjects[draft.company]))}
    ElMessage.success(settingsTitle.value+'已保存')
    emit('close')
  }catch(e){
    error.value=getLocalizedErrorMessage(e,'设置保存失败，请重新打开后编辑')
  }finally{
    saving.value=false
  }
}
async function canClose(){
  if(saving.value)return false
  if(ready.value&&signature()!==original){
    try{
      await ElMessageBox.confirm(settingsTitle.value+'有未保存的修改，确定放弃？','关闭设置',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})
    }catch{return false}
  }
  return true
}
async function close(done){
  if(!await canClose())return
  sequence++
  if(typeof done==='function')done()
  emit('close')
}
defineExpose({canClose})
onMounted(load)
onBeforeUnmount(()=>sequence++)
</script>
<style scoped>
.logo-upload{width:100%}.logo-drop-zone{border:1px dashed var(--el-border-color);border-radius:8px;padding:16px;text-align:center;background:var(--el-bg-color);transition:border-color .15s,background .15s}.logo-drop-zone.is-dragging,.logo-drop-zone:focus-visible{border-color:var(--el-color-primary);outline:2px solid var(--el-color-primary-light-7);outline-offset:2px}.logo-drop-zone.is-dragging{background:var(--el-color-primary-light-9)}.logo-drop-zone.is-disabled{opacity:.6}.logo-preview{max-width:100%;width:240px;max-height:120px;object-fit:contain}.stamp-preview{width:150px;height:150px;object-fit:contain;border:1px dashed var(--el-border-color);background:#fff}.stamp-actions{margin:12px 0}small,p{color:var(--el-text-color-secondary)}
:global(.statement-settings-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.statement-settings-dialog .el-dialog__header),:global(.statement-settings-dialog .el-dialog__footer){flex:none}:global(.statement-settings-dialog .el-dialog__body){flex:1;min-height:0;overflow:auto}:global(.statement-settings-dialog .el-dialog__footer){border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}
</style>
