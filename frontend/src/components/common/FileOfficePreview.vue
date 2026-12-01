<template><div class="office-file-preview"><el-alert v-if="error" :title="error" type="error" :closable="false"/><div v-loading="loading" :id="editorId" class="office-file-preview__surface"/></div></template>
<script setup>
import {onMounted,onBeforeUnmount,ref,nextTick} from 'vue'
import api from '@/api'
const props=defineProps({blob:{type:Blob,required:true},name:{type:String,required:true}}),error=ref(''),loading=ref(true),editorId=`office-preview-${crypto.randomUUID()}`
let editor,script,disposed=false,controller=new AbortController()
onMounted(async()=>{try{const form=new FormData();form.append('file',props.blob,props.name);const result=await api.post('/file-preview/office/sessions',form,{headers:{'Content-Type':'multipart/form-data'},signal:controller.signal});if(disposed)return;const url=new URL(result.server);if(url.protocol!=='https:')throw new Error('Office 服务地址无效');if(!window.DocsAPI){await new Promise((resolve,reject)=>{script=document.createElement('script');script.src=result.server+'/web-apps/apps/api/documents/api.js';script.onload=resolve;script.onerror=()=>reject(new Error('ONLYOFFICE 服务连接失败'));document.head.appendChild(script)})}if(disposed)return;await nextTick();editor=new window.DocsAPI.DocEditor(editorId,{...result.config,events:{onDocumentReady:()=>loading.value=false,onError:()=>{loading.value=false;error.value='文档加载失败，请重试或下载原文件'}}})}catch(e){if(!disposed)error.value=e.detail||e.message||'在线查看失败'}finally{if(!disposed)loading.value=false}})
onBeforeUnmount(()=>{disposed=true;controller.abort();editor?.destroyEditor();script?.remove()})
</script>
<style scoped>.office-file-preview,.office-file-preview__surface{height:100%;min-height:65vh;width:100%}</style>
