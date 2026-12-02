<template>
 <DraggableFormDialog v-model="visible" title="新增自定义分类" width="min(640px, calc(100vw - 32px))" top="5vh" append-to-body :close-on-click-modal="false" :close-on-press-escape="!saving" :before-close="done=>{if(!saving)done()}">
  <CollapsibleHint><p>一级只能从系统预设选择；二级必填，三级、四级可选。新增分类仅本人可用，赵震锋可查询新增记录。开发工作暂不设下级。</p></CollapsibleHint>
  <AppForm ref="formRef" :model="form" label-position="top" @keydown.enter="enter" @submit.prevent>
   <el-form-item label="一级分类名称" prop="parent" :rules="[{required:true,message:'请选择预设一级分类',trigger:'change'}]"><el-select v-model="form.parent" filterable aria-label="自定义分类一级" @change="resetChildren"><el-option v-for="root in roots" :key="root" :value="root" :label="root" :disabled="root==='开发工作'" /></el-select></el-form-item>
   <el-form-item label="二级分类名称" prop="secondary" :rules="[{required:true,whitespace:true,message:'请填写或选择二级分类名称',trigger:'change'}]"><el-select v-model="form.secondary" filterable :allow-create="form.parent!=='项目工作'||canAddProjectCategory" default-first-option :disabled="!form.parent" placeholder="填写或选择二级分类" aria-label="自定义分类二级"><el-option v-for="name in categories[form.parent]||[]" :key="name" :value="name" :label="name" /></el-select></el-form-item>
   <el-form-item label="三级分类名称（选填）"><el-input v-model="form.tertiary" maxlength="80" :disabled="!form.secondary" placeholder="留空则保存至二级" /></el-form-item>
   <el-form-item label="四级分类名称（选填）"><el-input v-model="form.quaternary" maxlength="80" :disabled="!form.tertiary.trim()" placeholder="填写四级前先填写三级" /></el-form-item>
  </AppForm>
  <el-alert v-if="saved" :title="'分类已保存。'+(savedAt?'新增时间：'+formatBusinessDateTime(savedAt)+'。':'')+'再次按Enter或点击填入工作报告。'" type="success" :closable="false" />
  <el-alert v-if="error" :title="error" type="error" :closable="false" />
  <template #footer><el-button :disabled="saving" @click="visible=false">取消</el-button><el-button type="primary" :loading="saving" @click="action">{{saved?'填入工作报告':'保存分类'}}</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {reactive,ref,watch} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import AppForm from '@/components/common/AppForm.vue'
import presets from '@/data/workReportPresets.json'
import {createPrivateReportCategory} from '@/api/tasks'
import {acknowledgeUnsavedModel} from '@/utils/windowUnsavedState'
import {formatBusinessDateTime} from '@/utils/dateTime'
const savedAt=ref(null)
const props=defineProps({categories:{type:Object,default:()=>({})},canAddProjectCategory:Boolean})
const emit=defineEmits(['saved','select'])
const visible=ref(false),saving=ref(false),saved=ref(''),error=ref(''),formRef=ref(),form=reactive({parent:'',secondary:'',tertiary:'',quaternary:''})
const roots=Object.keys(presets).filter(value=>!value.includes('::'))
watch(form,()=>saved.value='',{deep:true})
watch(()=>form.tertiary,value=>{if(!value.trim())form.quaternary=''})
function resetChildren(){form.secondary='';form.tertiary='';form.quaternary=''}
function open(path=[]){Object.assign(form,{parent:roots.includes(path[0])&&path[0]!=='开发工作'?path[0]:'',secondary:path[1]||'',tertiary:'',quaternary:''});saved.value='';error.value='';visible.value=true}
function enter(event){if(event.isComposing||event.repeat||event.target?.getAttribute('role')==='combobox'&&event.target?.getAttribute('aria-expanded')==='true')return;event.preventDefault();event.stopPropagation();action()}
async function action(){if(saving.value)return;if(saved.value){emit('select',saved.value);visible.value=false;return}if(!await formRef.value.validate().catch(()=>false))return;saving.value=true;error.value='';try{const result=await createPrivateReportCategory({...form});saved.value=result.selected_path;savedAt.value=result.created_at;window.dispatchEvent(new CustomEvent('work-report-category-created'));acknowledgeUnsavedModel(form);emit('saved',result)}catch(e){error.value=e.detail||'保存分类失败'}finally{saving.value=false}}
defineExpose({open})
</script>
