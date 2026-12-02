<template><DraggableFormDialog :model-value="true" title="云端附件登录" class="attachment-cloud-login-dialog" width="min(560px, calc(100vw - 32px))" top="5vh" append-to-body :z-index="130000" :close-on-click-modal="false" :before-close="close"><p>当前本机登录凭证未被云端接受。请使用当前账号登录以下云端服务，成功后会重试刚才的附件读取。</p><el-alert v-if="error" :title="error" type="error" :closable="false"/><AppForm ref="formRef" :model="form" :rules="rules" label-position="top" :saved-sync-enabled="false" data-auto-draft="off"><el-form-item label="云端服务"><ReadonlyField :model-value="origin" source="auto"/></el-form-item><el-form-item label="账号"><ReadonlyField :model-value="username" source="auto"/></el-form-item><el-form-item label="云端登录密码" prop="password"><el-input v-model="form.password" type="password" show-password autocomplete="off" maxlength="1024" @keyup.enter="submit"/></el-form-item><el-form-item v-if="captchaRequired" label="验证码" prop="captcha_code"><div class="cloud-captcha"><el-input v-model="form.captcha_code" maxlength="20" autocomplete="off" @keyup.enter="submit"/><img v-if="captchaImage" :src="captchaImage" alt="云端登录验证码"/><el-button :disabled="busy" @click="refreshCaptcha">换一张</el-button></div></el-form-item></AppForm><CollapsibleHint><p class="cloud-login-hint">密码仅用于本次向所示 HTTPS 云端服务登录，不保存。云端凭证仅在本机后端内存中短时保留，并绑定当前登录会话。</p></CollapsibleHint><template #footer><el-button :disabled="busy" @click="close">取消</el-button><el-button type="primary" :loading="busy" :disabled="loading" @click="submit">登录并重试</el-button></template></DraggableFormDialog></template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,onBeforeUnmount,onMounted,reactive,ref} from 'vue'
import api from '@/api'
import AppForm from './AppForm.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import ReadonlyField from './ReadonlyField.vue'
const props=defineProps({request:{type:Object,required:true}}),emit=defineEmits(['close'])
const origin=ref(props.request.context.origin),username=ref(''),error=ref(''),captchaRequired=ref(false),captchaImage=ref(''),busy=ref(false),loading=ref(true),formRef=ref(),form=reactive({password:'',captcha_id:null,captcha_code:''})
const rules=computed(()=>({password:[{required:true,message:'请输入当前账号的云端登录密码'}],captcha_code:captchaRequired.value?[{required:true,message:'请输入验证码'}]:[]}))
let disposed=false,settled=false
async function refreshCaptcha(){const data=await api.get('/chat/attachment-auth/captcha');if(disposed)return;form.captcha_id=data.captcha_id;form.captcha_code='';captchaImage.value=data.image}
function close(){if(busy.value)return;settled=true;form.password='';props.request.reject(new Error('已取消云端附件登录'));emit('close')}
async function submit(){if(busy.value||loading.value||!await formRef.value.validate().catch(()=>false))return;busy.value=true;error.value='';try{await api.post('/chat/attachment-auth/login',{...form},{timeout:60000,skipDraftSubmit:true});if(disposed)return;settled=true;props.request.resolve();emit('close')}catch(e){if(!disposed){error.value=e.rawDetail?.message||e.detail||'云端登录失败';if(e.rawDetail?.captcha_required)captchaRequired.value=true;if(captchaRequired.value)try{await refreshCaptcha()}catch{error.value+='；验证码加载失败，请重新打开登录窗口'}}}finally{form.password='';busy.value=false}}
onMounted(async()=>{try{const data=await api.get('/chat/attachment-auth/context');if(disposed)return;origin.value=data.origin;username.value=data.username;captchaRequired.value=data.captcha_required;if(captchaRequired.value)await refreshCaptcha()}catch(e){if(!disposed)error.value=e.detail||'云端登录服务无法连接'}finally{if(!disposed)loading.value=false}})
onBeforeUnmount(()=>{disposed=true;form.password='';if(!settled)props.request.reject(new Error('云端附件登录窗口已关闭'))})
</script>
<style scoped>.cloud-captcha{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.cloud-captcha .el-input{width:140px}.cloud-captcha img{max-width:180px;max-height:60px}.cloud-login-hint{font-size:12px;color:#64748b;line-height:1.7}</style>

<style>.attachment-cloud-login-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.attachment-cloud-login-dialog .el-dialog__body{flex:1;min-height:0;overflow-y:auto}.attachment-cloud-login-dialog .el-dialog__header,.attachment-cloud-login-dialog .el-dialog__footer{flex:none}</style>
