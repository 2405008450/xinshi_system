<template>
  <DraggableFormDialog :model-value="true" title="具体任务与进度" class="allocation-progress-dialog" width="min(800px, calc(100vw - 32px))" top="5vh" append-to-body :before-close="close" @update:model-value="value => { if (!value) $emit('close') }">
    <div v-loading="loading"><el-alert v-if="error" :title="error" type="error" :closable="false" /><template v-if="task">
      <TaskProgressSections ref="sectionsRef" :task="task" @files-changed="value => { task.file_count=value.count; emit('changed') }"><template #update>
        <AppForm ref="form" :model="draft" :rules="rules" label-position="top">
          <el-form-item label="进度（1—100）" prop="percentage"><el-input-number v-model="draft.percentage" :min="1" :max="100" :precision="0" /></el-form-item>
          <div class="progress-entry-row">
            <el-form-item label="具体进度"><el-input v-model="draft.content" type="textarea" :rows="4" maxlength="30000" /></el-form-item>
            <el-form-item label="修改原因" prop="reason"><el-input v-model="draft.reason" type="textarea" :rows="4" maxlength="3000" placeholder="回退进度必填" /></el-form-item>
          </div>
        </AppForm>
      </template></TaskProgressSections>
    </template></div>
    <template #footer><el-button :disabled="saving" @click="$emit('close')">关闭</el-button><el-button type="primary" :loading="saving" :disabled="!task || loading" @click="save">保存进度</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {computed,onMounted,reactive,ref} from 'vue'
import AppForm from '@/components/common/AppForm.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import {getDevelopmentTask,saveDevelopmentProgress} from '@/api/technicalDevelopment'
import TaskProgressSections from './TaskProgressSections.vue'
const sectionsRef=ref(null)
const props=defineProps({taskId:{type:String,required:true}}),emit=defineEmits(['close','changed','completed'])
const task=ref(null),form=ref(null),loading=ref(false),saving=ref(false),error=ref(''),draft=reactive({percentage:1,content:'',reason:''})
const rules=computed(()=>({percentage:[{required:true,type:'number',min:1,max:100,message:'请输入1—100的整数',trigger:'change'}],reason:[{validator:(_,value,done)=>done(draft.percentage<(task.value?.progress||0)&&!value.trim()?new Error('进度回退必须填写原因'):undefined),trigger:'blur'}]}))
function close(done){if(!saving.value){emit('close');done()}}
async function load(){loading.value=true;try{task.value=await getDevelopmentTask(props.taskId);draft.percentage=task.value.progress||1}catch(e){error.value=e.detail||'加载失败'}finally{loading.value=false}}
async function save(){await sectionsRef.value?.openUpdate();if(saving.value||!await form.value.validate().catch(()=>false))return;saving.value=true;error.value='';try{const previousProgress=task.value.progress;task.value=await saveDevelopmentProgress(props.taskId,{...draft,revision:task.value.revision});draft.content='';draft.reason='';emit('changed');if(task.value.progress===100&&(previousProgress!==100||!task.value.completed_on))emit('completed',task.value)}catch(e){error.value=typeof e.detail==='string'?e.detail:'保存失败'}finally{saving.value=false}}
onMounted(load)
</script>
<style>
.allocation-progress-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
.allocation-progress-dialog>.el-dialog__header,.allocation-progress-dialog>.el-dialog__footer{flex-shrink:0}
.allocation-progress-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}
.allocation-progress-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}
</style>
