<template>
 <DraggableFormDialog v-model="visible" title="生成需求发布前提示" class="demand-release-notice-dialog" append-to-body width="min(1000px, calc(100vw - 32px))" top="8vh" :close-on-click-modal="false">
  <div v-loading="loading" class="demand-release-notice-body">
   <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重新读取提示</el-button></el-alert>
   <ReleaseNoticeContent v-else :notice="notice" />
  </div>
  <template #footer><el-button @click="visible=false">取消</el-button><el-button type="primary" :disabled="loading||!!error||!notice" @click="confirm">已阅读，生成需求发布</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import {onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import ReleaseNoticeContent from './ReleaseNoticeContent.vue'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const visible=defineModel({type:Boolean,default:false})
const emit=defineEmits(['confirm'])
const notice=ref(null),loading=ref(false),error=ref('')
let sequence=0,controller
watch(visible,opened=>{if(opened)void load();else{sequence++;controller?.abort()}})
onBeforeUnmount(()=>{sequence++;controller?.abort()})
async function load(){
 const current=++sequence;controller?.abort();controller=new AbortController()
 loading.value=true;error.value='';notice.value=null
 try{const result=await api.get('/projects/interpretation-settings/demand-release-notice',{signal:controller.signal});if(current===sequence)notice.value=result}
 catch(e){if(current===sequence)error.value=getLocalizedErrorMessage(e,'读取生成前提示失败，请重试')}
 finally{if(current===sequence)loading.value=false}
}
function confirm(){if(loading.value||error.value||!notice.value)return;visible.value=false;emit('confirm')}
</script>
<style>
.el-dialog.demand-release-notice-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
.demand-release-notice-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}
.demand-release-notice-dialog>.el-dialog__header,.demand-release-notice-dialog>.el-dialog__footer{flex-shrink:0}
.demand-release-notice-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color-lighter)}
.demand-release-notice-body{min-height:100px}
</style>
