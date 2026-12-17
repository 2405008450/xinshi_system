<template>
  <el-button v-if="allowed && projectId" class="chat-work-report-entry" link :loading="loading" aria-label="填写工作报告" @click="open"><el-icon><Document /></el-icon><span>工作报告</span></el-button>
  <WorkReportDialog v-if="visible" v-model="visible" :project="context" :z-index="dialogZIndex" />
</template>
<script setup>
import {computed,defineAsyncComponent,ref} from 'vue'
import {Document} from '@element-plus/icons-vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {hasPermission} from '@/utils/permission'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
import {chatRequest} from '@/api/projectChat'
import {chatWorkReportPrompt,chatWorkReportContext} from '@/utils/chatWorkReportPrefill'
const props=defineProps({projectId:String,projectType:String,title:String,orderNo:String})
const emit=defineEmits(['opened'])
const WorkReportDialog=defineAsyncComponent(()=>import('@/components/common/WorkReportDialog.vue'))
const allowed=computed(()=>hasPermission('reports:read')||hasPermission('reports:write'))
const visible=ref(false),loading=ref(false),context=ref(null),dialogZIndex=ref(100020)
async function open(event){
  if(loading.value||!props.projectId)return
  loading.value=true
  const id=props.projectId,kind=props.projectType
  dialogZIndex.value=Math.max(100020,chatOverlayZIndex(event?.currentTarget)+4)
  try{
    const result=await chatRequest(`conversations/${kind}/${id}/work-report-context`)
    if(id!==props.projectId||kind!==props.projectType)return
    let fill=true
    try{await ElMessageBox.confirm(chatWorkReportPrompt(result,kind),'工作报告填写方式',{confirmButtonText:'自动带入',cancelButtonText:'空白填写',distinguishCancelAndClose:true,zIndex:dialogZIndex.value+2})}
    catch(action){if(action==='cancel')fill=false;else return}
    context.value=chatWorkReportContext(result,props.title,fill,kind)
    if(fill&&Array.from(result.technicalTask?.content||'').length>10000)ElMessage.warning('开发任务内容超过工作报告单项上限，已带入前10000字，请核对本次具体工作内容')
    if(id!==props.projectId||kind!==props.projectType)return
    visible.value=true;emit('opened')
  }catch(e){ElMessage.error(e.detail||e.message||'打开工作报告失败')}
  finally{loading.value=false}
}
</script>
<style>.chat-work-report-entry.el-button{width:auto!important;min-width:88px;white-space:nowrap;gap:4px}</style>
