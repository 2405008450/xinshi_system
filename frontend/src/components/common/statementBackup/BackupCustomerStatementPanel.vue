<template>
  <CustomerStatementWorkspace v-if="projectId" :project-id="projectId" :billing-month="billingMonth" />
  <CollapsibleHint v-else><el-alert  title="请先保存项目，再编排对账单" type="info" :closable="false" /></CollapsibleHint>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import CustomerStatementWorkspace from './BackupCustomerStatementWorkspace.vue'
defineProps({projectId:{type:[String,Number],default:''},orderId:{type:[String,Number],default:''},clientId:{type:[String,Number],default:''},billingMonth:String})
</script>
