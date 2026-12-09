<template><div class="office-file-preview"><el-alert v-if="error" :title="error" type="error" :closable="false"/><div v-loading="loading" :id="editorId" class="office-file-preview__surface"/></div></template>
<script setup>
import { createUuid } from '@/utils/uuid'
import {onMounted,onBeforeUnmount,ref,nextTick} from 'vue'
import api from '@/api'
import {loadOfficeScript} from '@/utils/officeScript'
const props=defineProps({blob:{type:Blob,required:true},name:{type:String,required:true}}),error=ref(''),loading=ref(true),editorId=`office-preview-${createUuid()}`
let editor,disposed=false,readyTimeout
const controller=new AbortController()
onMounted(async()=>{
 try{
  const form=new FormData();form.append('file',props.blob,props.name)
  const result=await api.post('/file-preview/office/sessions',form,{headers:{'Content-Type':'multipart/form-data'},signal:controller.signal,timeout:120000})
  if(disposed)return
  const url=new URL(result.server);if(url.protocol!=='https:')throw new Error('Office 服务地址无效')
  const sdk=await loadOfficeScript(result.script_url || result.server+'/web-apps/apps/api/documents/api.js')
  if(disposed)return
  await nextTick()
  readyTimeout=window.setTimeout(()=>{if(!disposed){loading.value=false;error.value='ONLYOFFICE 文件打开超时，请重新打开或下载原文件'}},45000)
  editor=new sdk.DocEditor(editorId,{...result.config,events:{
   onDocumentReady:()=>{window.clearTimeout(readyTimeout);if(!disposed)loading.value=false},
   onError:()=>{window.clearTimeout(readyTimeout);if(!disposed){loading.value=false;error.value='文档加载失败，请重新打开或下载原文件'}}
  }})
 }catch(e){if(!disposed){error.value=e.detail||e.message||'在线查看失败';loading.value=false}}
})
onBeforeUnmount(()=>{disposed=true;window.clearTimeout(readyTimeout);controller.abort();editor?.destroyEditor()})
</script>
<style scoped>.office-file-preview,.office-file-preview__surface{height:100%;min-height:65vh;width:100%}</style>
