<template><div class="business-finance-history"><el-button @click="visible=true">修改记录</el-button><FinanceChangeHistoryDialog :client-id="clientId" v-model="visible" :module="module" :project-id="projectId" :order-no="orderNo"/></div></template>
<script setup>
import {ref} from 'vue'
import FinanceChangeHistoryDialog from './FinanceChangeHistoryDialog.vue'
defineProps({clientId:[String,Number],module:String,projectId:String,orderNo:String,revision:Number})
const visible=ref(false)
</script>
<style scoped>.business-finance-history{margin-top:18px}</style>
