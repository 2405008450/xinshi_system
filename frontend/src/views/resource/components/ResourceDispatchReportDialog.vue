<template>
 <DraggableFormDialog :model-value="true" title="发布执行工作报告" width="min(1500px, calc(100vw - 32px))" top="5vh" append-to-body class="dispatch-work-report" help-scope="none" @update:model-value="value=>!value&&emit('close')">
  <p>已带入发布类型、项目及执行说明。请按实际填写工作量、单位、耗时，再保存云端草稿；请到工作台「我的工作报告」统一确认发送。</p>
  <DailyReportPanel draft-only :report-date="date" :prefill-rows="rows" @update:report-date="date=$event" />
  <template #footer><el-button @click="emit('close')">关闭</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import {computed,ref} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import DailyReportPanel from '@/views/schedule/components/DailyReportPanel.vue'
import {businessDateTimeInputValue} from '@/utils/dateTime'
import {resourceDispatchReportRow} from '@/utils/resourceDispatchReport'
const props=defineProps({context:{type:Object,required:true}}),emit=defineEmits(['close'])
const date=ref(businessDateTimeInputValue().slice(0,10))
const rows=computed(()=>[resourceDispatchReportRow(props.context)])
</script>
<style>.dispatch-work-report.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.dispatch-work-report .el-dialog__body{flex:1;min-height:0;overflow:auto}.dispatch-work-report .el-dialog__header,.dispatch-work-report .el-dialog__footer{flex:none}.dispatch-work-report .el-dialog__footer{border-top:1px solid #dbe3ed}</style>
