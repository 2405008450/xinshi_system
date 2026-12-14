<template>
  <div class="layout-task-input">
    <el-checkbox-group :model-value="choices" :aria-label="`${label}固定任务`" @update:model-value="setChoices"><el-checkbox v-for="option in options" :key="option" :value="option">{{option}}</el-checkbox></el-checkbox-group>
    <el-input :model-value="extra" allow-screenshots type="textarea" :autosize="{minRows:2,maxRows:6}" maxlength="10000" :aria-label="`${label}补充内容`" placeholder="可填写其他具体任务或补充说明，支持截图和附件" @update:model-value="setExtra" />
    <div class="layout-task-add"><el-input v-model="newOption" maxlength="80" placeholder="输入自定义固定任务" :aria-label="`${label}新增固定选项`" @keyup.enter.prevent="addOption" /><el-button :loading="saving" :disabled="!newOption.trim()" @click="addOption">添加固定选项</el-button>
     <el-popover title="管理固定选项" trigger="click" placement="bottom-end" :width="480" popper-class="layout-preset-manager" @show="loadOptions">
      <template #reference><el-button :disabled="saving">管理固定选项</el-button></template>
      <p>可修改、删除本人新增的固定选项；系统预设及公共选项不在此处修改。已填写的工作报告保留原内容。</p>
      <el-alert v-if="manageError" :title="manageError" type="error" :closable="false" />
      <div v-loading="loading" class="layout-preset-list">
       <div v-for="name in customOptions" :key="name" class="layout-preset-row">
        <AppForm v-if="editing===name" ref="editForm" :model="editModel" class="layout-preset-edit" @submit.prevent>
         <el-form-item prop="name" :rules="[{required:true,whitespace:true,message:'请填写固定任务名称',trigger:'blur'}]"><el-input v-model="editModel.name" maxlength="80" aria-label="修改固定任务名称" @keyup.enter.prevent="saveEdit" /></el-form-item>
         <el-button type="primary" :loading="saving" @click="saveEdit">保存</el-button><el-button :disabled="saving" @click="editing=''">取消</el-button>
        </AppForm>
        <template v-else><span>{{name}}</span><el-button link :disabled="saving" :aria-label="`修改固定选项：${name}`" @click="startEdit(name)">修改</el-button><el-button link type="danger" :disabled="saving" :aria-label="`删除固定选项：${name}`" @click="removeOption(name)">删除</el-button></template>
       </div>
       <p v-if="!loading&&!customOptions.length">暂无本人新增的固定选项。</p>
      </div>
      <el-button v-if="manageError" link @click="loadOptions">重新加载</el-button>
     </el-popover>
    </div>
  </div>
</template>
<script setup>
import {computed,ref,reactive,watch} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import {createLayoutTaskPreset,updateLayoutTaskPreset,deleteLayoutTaskPreset,getDailyReportEditorContext} from '@/api/tasks'
import {defaultLayoutTasks,layoutTaskExtra,layoutTaskContent} from '@/utils/layoutReportTasks'
const props=defineProps({modelValue:{type:String,default:''},choices:{type:Array,default:()=>[]},presets:{type:Array,default:()=>defaultLayoutTasks},label:{type:String,default:'具体任务'}})
const emit=defineEmits(['update:modelValue','update:choices','change','presets-change'])
const extra=computed(()=>layoutTaskExtra(props.modelValue,props.choices))
const localOptions=ref(null),newOption=ref(''),saving=ref(false),loading=ref(false),customOptions=ref([]),editing=ref(''),editModel=reactive({name:''}),editForm=ref(),manageError=ref('')
watch(()=>props.presets,()=>localOptions.value=null)
const options=computed(()=>[...new Set([...defaultLayoutTasks,...(localOptions.value??props.presets),...props.choices])])
function applyOptions(data){localOptions.value=data.layout_task_presets||[];customOptions.value=data.layout_custom_task_presets||[];emit('presets-change',data);window.dispatchEvent(new CustomEvent('work-report-category-created'))}
async function loadOptions(){if(loading.value||saving.value)return;loading.value=true;manageError.value='';try{applyOptions(await getDailyReportEditorContext())}catch(error){manageError.value=error.detail||'固定选项加载失败，请重试'}finally{loading.value=false}}
function startEdit(name){editing.value=name;editModel.name=name;manageError.value=''}
async function saveEdit(){if(saving.value||!editing.value)return;const form=Array.isArray(editForm.value)?editForm.value[0]:editForm.value;if(!await form?.validate().catch(()=>false))return;saving.value=true;manageError.value='';try{applyOptions(await updateLayoutTaskPreset(editing.value,editModel.name.trim()));editing.value='';ElMessage.success('固定选项已修改，已填写的任务保持原内容')}catch(error){manageError.value=error.detail||'修改固定选项失败'}finally{saving.value=false}}
async function removeOption(name){if(saving.value)return;try{await ElMessageBox.confirm(`删除固定选项“${name}”？仅从个人选项库移除，已填写的任务保留原内容。`,'删除固定选项',{type:'warning',confirmButtonText:'确认删除',cancelButtonText:'取消'})}catch{return}saving.value=true;manageError.value='';try{applyOptions(await deleteLayoutTaskPreset(name));if(editing.value===name)editing.value='';ElMessage.success('固定选项已删除')}catch(error){manageError.value=error.detail||'删除固定选项失败'}finally{saving.value=false}}
function update(choices,text){const content=layoutTaskContent(choices,text);if(content.length>10000){ElMessage.warning('具体任务合计不能超过10000字');return}emit('update:choices',choices);emit('update:modelValue',content);emit('change')}
function setChoices(values){update(values,extra.value)}
function setExtra(value){update(props.choices,value)}
async function addOption(){const name=newOption.value.trim();if(!name||saving.value||loading.value)return;if(options.value.includes(name)){ElMessage.info('该固定选项已存在');return}saving.value=true;try{applyOptions(await createLayoutTaskPreset(name));newOption.value='';ElMessage.success('固定选项已保存')}catch(error){ElMessage.error(error.detail||'添加固定选项失败')}finally{saving.value=false}}
</script>
<style>.layout-preset-manager{max-width:calc(100vw - 24px)}.layout-preset-manager p{font-size:12px;line-height:1.7;color:#64748b}.layout-preset-list{max-height:320px;overflow:auto}.layout-preset-row{display:flex;align-items:center;gap:8px;padding:8px 0;border-bottom:1px solid #e2e8f0}.layout-preset-row>span{flex:1;min-width:0;overflow-wrap:anywhere}.layout-preset-edit{display:flex;align-items:flex-start;gap:6px;width:100%}.layout-preset-edit .el-form-item{flex:1;min-width:0;margin-bottom:0}.layout-preset-edit .el-button{margin-left:0}</style>
<style scoped>.layout-task-input{width:100%}.layout-task-input :deep(.el-checkbox){margin-right:12px;height:26px}.layout-task-add{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.layout-task-add .el-input{min-width:130px;flex:1 1 130px}.layout-task-add .el-button{padding:6px;margin-left:0}</style>
