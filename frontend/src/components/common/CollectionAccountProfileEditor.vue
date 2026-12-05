<template>
  <section v-loading="loading||saving" data-auto-draft="off">
    <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="reload">重新加载</el-button></el-alert>
    <AppForm v-if="ready" ref="formRef" :model="draft" :rules="rules" label-position="top">
      <el-form-item v-if="!company" label="账户形式" prop="account_type">
        <ReadonlyField v-if="fixedType" :model-value="draft.account_type==='bank'?'银行账户':'微信／支付宝账户'" source="auto" />
        <el-radio-group v-else v-model="draft.account_type" :disabled="locked"><el-radio value="bank">银行账户</el-radio><el-radio value="wallet">微信／支付宝账户</el-radio></el-radio-group>
      </el-form-item>
      <template v-if="company||draft.account_type==='bank'">
        <el-form-item v-for="field in bankFields" :key="field.key" :label="field.label" :prop="field.key">
          <ReadonlyField v-if="locked" :model-value="draft[field.key]" source="locked" />
          <el-input v-else v-model="draft[field.key]" :maxlength="field.max" :disabled="saving" />
        </el-form-item>
      </template>
      <el-form-item :label="draft.account_type==='wallet'?'截图、附件与备注':'账户备注与附件'" prop="notes">
        <div class="account-materials" data-screenshot-editor="own" @dragover.prevent @drop.prevent.stop="dropFiles" @paste="pasteFiles">
          <ReadonlyField v-if="locked" :model-value="draft.notes||'未填写'" source="locked" type="textarea" />
          <el-input v-else v-model="draft.notes" type="textarea" :rows="3" maxlength="5000" show-word-limit :disabled="saving" placeholder="填写备注、粘贴截图，或将截图和附件拖到此处" />
          <div class="account-material-actions"><el-button :disabled="locked||saving" :loading="reading" @click="fileInput.click()">上传截图或附件</el-button><small>最多9个附件，合计不超过8MB；支持拖入、粘贴截图。</small><input ref="fileInput" type="file" multiple hidden @change="chooseFiles" /></div>
          <ul v-if="draft.attachments.length" class="account-material-files"><li v-for="(file,index) in draft.attachments" :key="index"><el-button link type="primary" @click="preview(file)">{{file.name}}</el-button><el-button v-if="!locked" link type="danger" :disabled="saving||reading" @click="draft.attachments.splice(index,1)">移除</el-button></li></ul>
          <template v-if="draft.account_type==='wallet'"><small>对账单使用首张有效图片作为收款截图，其他附件仅在账户资料中查看。</small><div class="wallet-screenshot-box"><img v-for="file in draft.attachments.filter(item=>/\.(png|jpe?g|webp)$/i.test(item.name))" :key="file.name" :src="'data:image/'+(/\.jpe?g$/i.test(file.name)?'jpeg':/\.webp$/i.test(file.name)?'webp':'png')+';base64,'+file.content" :alt="file.name" /></div></template>
        </div>
      </el-form-item>
      <div class="account-profile-actions"><el-button :disabled="saving||reading" @click="reload">重新加载</el-button><el-button v-if="!locked" type="primary" :loading="saving" :disabled="reading||!dirty" @click="save">保存{{name}}账户资料</el-button></div>
    </AppForm>
  </section>
</template>
<script setup>
import {computed,onBeforeUnmount,onMounted,reactive,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import AppForm from './AppForm.vue'
import ReadonlyField from './ReadonlyField.vue'
import {openFilePreview} from '@/utils/filePreview'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({company:Boolean,accountKey:{type:String,required:true},name:{type:String,required:true},canWrite:Boolean,active:{type:Boolean,default:true}})
const emit=defineEmits(['saved'])
const draft=reactive({revision:0,account_type:null,bank_name:'',account_name:'',account_number:'',notes:'',attachments:[]})
const ready=ref(false),loading=ref(false),saving=ref(false),reading=ref(false),error=ref(''),fixedType=ref(false),formRef=ref(),fileInput=ref()
const bankFields=[{key:'bank_name',label:'开户行',max:255},{key:'account_name',label:'账户名',max:255},{key:'account_number',label:'账号',max:100}]
const rules={account_type:[{required:true,message:'请选择账户形式',trigger:'change'}]}
const locked=computed(()=>!props.canWrite||!props.active)
let original='',sequence=0,disposed=false
const signature=()=>JSON.stringify(draft)
const dirty=computed(()=>ready.value&&signature()!==original)
const endpoint=()=>`/finance/collection-accounts/${props.company?'companies':'personal'}/${props.accountKey}`
function apply(data){for(const field of Object.keys(draft))draft[field]=field==='attachments'?JSON.parse(JSON.stringify(data.attachments||[])):data[field]??(field==='revision'?0:field==='account_type'?null:'');if(props.company)draft.account_type='bank';fixedType.value=Boolean(data.account_type);original=signature();ready.value=true}
async function load(){const seq=++sequence;loading.value=true;error.value='';try{const data=await api.get(endpoint());if(!disposed&&seq===sequence)apply(data)}catch(e){if(!disposed&&seq===sequence)error.value=getLocalizedErrorMessage(e,'账户资料读取失败')}finally{if(seq===sequence)loading.value=false}}
async function canClose(){if(saving.value||reading.value)return false;if(!dirty.value)return true;try{await ElMessageBox.confirm(`${props.name}有未保存的账户资料，是否放弃？`,'账户资料未保存',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}}
async function reload(){if(await canClose())await load()}
async function save(){if(locked.value||saving.value||reading.value||!dirty.value||!await formRef.value?.validate().catch(()=>false))return;saving.value=true;error.value='';try{const body=JSON.parse(JSON.stringify(draft));if(props.company)delete body.account_type;const data=await api.put(endpoint(),body,{timeout:30000});if(disposed)return;apply(data);ElMessage.success('账户资料已保存');emit('saved')}catch(e){error.value=getLocalizedErrorMessage(e,'保存失败，修改内容已保留')}finally{saving.value=false}}
function readFile(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve({name:file.name,content:String(reader.result).split(',')[1]});reader.onerror=reject;reader.readAsDataURL(file)})}
async function attach(files){if(locked.value||saving.value||reading.value||!files.length)return;const total=draft.attachments.reduce((sum,file)=>sum+file.content.length*3/4-(file.content.match(/=+$/)?.[0].length||0),0)+files.reduce((sum,file)=>sum+file.size,0);if(draft.attachments.length+files.length>9||total>8_000_000)return ElMessage.warning('最多9个附件，合计不超过8MB');if(files.some(file=>!file.size||file.name.length>255))return ElMessage.warning('附件须有内容，名称不超过255字');const seq=sequence;reading.value=true;try{const items=await Promise.all(files.map(readFile));if(!disposed&&seq===sequence)draft.attachments.push(...items)}catch{ElMessage.error('附件读取失败，原内容保留')}finally{reading.value=false}}
function chooseFiles(event){void attach([...event.target.files]);event.target.value=''}
function dropFiles(event){void attach([...(event.dataTransfer?.files||[])])}
function pasteFiles(event){const files=[...(event.clipboardData?.files||[])];if(!files.length)return;event.preventDefault();void attach(files)}
function preview(file){const bytes=Uint8Array.from(atob(file.content),char=>char.charCodeAt(0));openFilePreview(new Blob([bytes],{type:'application/octet-stream'}),file.name)}
defineExpose({canClose})
onMounted(load)
onBeforeUnmount(()=>{disposed=true;sequence++})
</script>
<style scoped>
.account-materials{width:100%;min-width:0}.account-material-actions,.account-material-files li,.account-profile-actions{display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin-top:12px}.account-material-files{list-style:none;padding:0}.account-material-files :deep(.el-button span){white-space:normal;overflow-wrap:anywhere}.account-profile-actions{justify-content:flex-end;border-top:1px solid var(--el-border-color-light);padding-top:12px}.account-material-actions small{color:var(--el-text-color-secondary)}
.wallet-screenshot-box{display:flex;gap:12px;flex-wrap:wrap;margin-top:8px}.wallet-screenshot-box img{max-width:180px;max-height:180px;object-fit:contain;border:1px dashed var(--el-border-color)}
</style>
