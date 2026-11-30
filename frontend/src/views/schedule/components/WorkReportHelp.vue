<template>
  <DraggableFormDialog v-model="visible" title="工作报告帮助" class="work-report-help" width="min(1080px, calc(100vw - 32px))" top="5vh" append-to-body>
    <ProjectOperationHelp title="工作报告使用帮助" intro="填写、客户选择、开发任务、复制与自动保存的操作说明。" :sections="workReportHelpSections" :updated-at="workReportHelpUpdatedAt" module-label="工作报告" id-prefix="work-report-help-" />
    <template #footer><el-button @click="visible=false">关闭</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {computed} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import ProjectOperationHelp from '@/components/common/ProjectOperationHelp.vue'
import {workReportHelpSections,workReportHelpUpdatedAt} from '@/utils/workReportHelp'
const props=defineProps({modelValue:Boolean})
const emit=defineEmits(['update:modelValue'])
const visible=computed({get:()=>props.modelValue,set:value=>emit('update:modelValue',value)})
</script>
<style>.work-report-help.el-dialog{display:flex;flex-direction:column;height:90vh;max-height:90vh;overflow:hidden}.work-report-help .el-dialog__body{flex:1;min-height:0;overflow:hidden;display:flex;flex-direction:column}.work-report-help .project-operation-help{flex:1;min-height:0}.work-report-help .el-dialog__header,.work-report-help .el-dialog__footer{flex:none}</style>
