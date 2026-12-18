<template><DraggableFormDialog v-model="visible" :title="`财务修改记录 · ${orderNo||''}`" width="min(1000px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close class="finance-change-history-dialog"><FinanceChangeHistory :client-id="clientId" v-if="visible&&projectId" :module="module" :scope="scope" :project-id="projectId" :order-no="orderNo"/><template #footer><el-button @click="visible=false">关闭</el-button></template></DraggableFormDialog></template>
<script setup>
import DraggableFormDialog from './DraggableFormDialog.vue'
import FinanceChangeHistory from './FinanceChangeHistory.vue'
const visible=defineModel({type:Boolean,default:false})
defineProps({clientId:[String,Number],module:String,projectId:String,orderNo:String,scope:{type:String,default:'project'}})
</script>
<style>.finance-change-history-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.finance-change-history-dialog>.el-dialog__header,.finance-change-history-dialog>.el-dialog__footer{flex-shrink:0}.finance-change-history-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.finance-change-history-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color-lighter);background:var(--el-fill-color-extra-light)}</style>
