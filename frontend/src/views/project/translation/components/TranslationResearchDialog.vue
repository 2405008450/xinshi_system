<template>
  <DraggableFormDialog :model-value="!!project" title="情况分析" width="min(960px, calc(100vw - 32px))" top="5vh" class="translation-research-dialog" append-to-body :close-on-click-modal="false" :close-on-press-escape="!saving" :before-close="done=>{if(!saving)done()}" @update:model-value="value=>{if(!value&&!saving)$emit('close')}">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="情况分析" :subtitle="project?.orderNo" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
    <div ref="body" v-loading="loading">
      <p>{{ project?.sourceFileName || project?.projectName || '—' }}</p>
      <el-alert v-if="failure" :title="failure" type="error" :closable="false" />
      <el-button v-if="loadFailed" link type="primary" @click="load">重新加载</el-button>
      <AppForm ref="formRef" :model="form" :rules="rules" :disabled="!canWrite || loading || loadFailed || saving" label-position="top" data-auto-draft="off" @submit.prevent>
        <el-form-item label="总体评价" prop="rating"><el-select v-model="form.rating" placeholder="请选择1—10分" style="width:180px"><el-option v-for="score in 10" :key="score" :label="`${score}分`" :value="score" /></el-select></el-form-item>
        <el-form-item label="情况分析" prop="analysis"><PlainTextInput v-model="form.analysis" type="textarea" :rows="14" maxlength="50000" show-word-limit placeholder="填写项目情况、问题、经验及改进建议" /></el-form-item>
      </AppForm>
    </div>
    <template #footer><el-button :disabled="saving" @click="$emit('close')">关闭</el-button><el-button v-if="canWrite" type="primary" :loading="saving" :disabled="loading || loadFailed" @click="save">保存</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import { reactive, ref, watch, onBeforeUnmount } from 'vue'
import { ElInput as PlainTextInput, ElMessage } from 'element-plus'
import api from '@/api'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({project:Object,canWrite:Boolean})
const emit=defineEmits(['close'])
const body=ref(),formRef=ref(),form=reactive({rating:null,analysis:'',revision:0})
const loading=ref(false),saving=ref(false),loadFailed=ref(false),failure=ref('')
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const rules={rating:[{required:true,message:'请选择1—10分的总体评价',trigger:'change'}]}
const researchPath=()=>`/projects/translation/${props.project?.researchEntityType==='suborder'?'sub-orders/':''}${props.project?.id}/research`
let generation=0,controller
async function load(){
  const current=++generation,id=props.project?.id
  controller?.abort();controller=new AbortController()
  if(!id)return
  loading.value=true;loadFailed.value=false;failure.value=''
  Object.assign(form,{rating:null,analysis:'',revision:0})
  try{const data=await api.get(researchPath(),{signal:controller.signal});if(current===generation)Object.assign(form,data)}
  catch(error){if(current===generation){loadFailed.value=true;failure.value=getLocalizedErrorMessage(error,'情况分析加载失败')}}
  finally{if(current===generation)loading.value=false}
}
async function save(){
  if(saving.value||loading.value||loadFailed.value||!props.canWrite||!await formRef.value?.validate().catch(()=>false))return
  const current=generation,id=props.project?.id
  saving.value=true;failure.value=''
  try{
    const data=await api.put(researchPath(),{rating:form.rating,analysis:form.analysis,revision:form.revision})
    if(current===generation){Object.assign(form,data);ElMessage.success('情况分析已保存');emit('close')}
  }catch(error){if(current===generation)failure.value=getLocalizedErrorMessage(error,'保存失败，请重试')}
  finally{if(current===generation)saving.value=false}
}
watch(()=>[props.project?.id,props.project?.researchEntityType],()=>{clearFieldSearch();saving.value=false;if(props.project)load();else{generation++;controller?.abort()}},{immediate:true})
onBeforeUnmount(()=>{generation++;controller?.abort()})
</script>
<style>
.translation-research-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.translation-research-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.translation-research-dialog>.el-dialog__header,.translation-research-dialog>.el-dialog__footer{flex:none}.translation-research-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}
.research-scope-hint{font-size:12px;line-height:1.6;color:var(--el-text-color-secondary);margin:4px 0 8px}
</style>
