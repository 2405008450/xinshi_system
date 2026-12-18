<template><DraggableFormDialog v-model="visible" :title="title+'帮助'" :z-index="dialogZIndex" class="module-help-dialog" width="min(1120px, calc(100vw - 32px))" top="5vh" append-to-body><ProjectOperationHelp :title="title+'使用帮助'" intro="模块用途、业务流程、当前界面入口及填写说明。" :sections="sections" :updated-at="updatedAt" :module-label="title" id-prefix="module-help-" /><template #footer><el-button @click="visible=false">关闭</el-button></template></DraggableFormDialog></template>
<script setup>
import {computed} from 'vue'
import {workflowHelpFor} from '@/utils/workflowNov30Help'
import DraggableFormDialog from './DraggableFormDialog.vue'
import ProjectOperationHelp from './ProjectOperationHelp.vue'
import {workReportHelpSections} from '@/utils/workReportHelp'
import {translationHelpSections} from '@/views/project/translation/translationHelpContent'
import {interpretationHelpSections} from '@/views/project/interpretation/interpretationHelpContent'
import {customerManagementHelpSections} from '@/utils/customerManagementHelp'
import {financeWorkflowSections} from '@/utils/financeWorkflowHelp'
import {buildModuleHelp} from '@/utils/moduleHelpContent'
const props=defineProps({modelValue:Boolean,context:{type:Object,default:()=>({})},contextTitle:String,dialogZIndex:Number})
const emit=defineEmits(['update:modelValue'])
const visible=computed({get:()=>props.modelValue,set:v=>emit('update:modelValue',v)})
const title=computed(()=>props.contextTitle||props.context.title||'当前模块')
const sections=computed(()=>{
 const path=props.context.path||'',base=buildModuleHelp(path,title.value,props.context)
 let detailed=[]
 if(/工作报告|未完成任务|休息时间|空闲时间|工作时间请假|晚餐时间|自定义分类|日报/.test(title.value+' '+(props.context.currentTabs||[]).join(' ')))detailed=workReportHelpSections
 else if(/translation/.test(path)&&!/finance/.test(path))detailed=translationHelpSections
 else if(/interpretation/.test(path)&&!/finance/.test(path))detailed=interpretationHelpSections
 else if(/clients/.test(path))detailed=customerManagementHelpSections
 else if(/finance|statement/.test(path))detailed=financeWorkflowSections
  return [...base,...workflowHelpFor(path,title.value),...detailed.filter(section=>!base.some(item=>item.id===section.id)).map(section=>({...section,id:'detail-'+section.id}))]
})
const updatedAt=computed(()=>sections.value.reduce((latest,section)=>section.updatedAt>latest?section.updatedAt:latest,'2026-12-14'))
</script>
<style>.module-help-dialog.el-dialog{display:flex;flex-direction:column;height:90vh;max-height:90vh;overflow:hidden}.module-help-dialog .el-dialog__body{display:flex;flex-direction:column;flex:1;min-height:0;overflow:hidden}.module-help-dialog .project-operation-help{flex:1;min-height:0}.module-help-dialog .el-dialog__header,.module-help-dialog .el-dialog__footer{flex:none}</style>
