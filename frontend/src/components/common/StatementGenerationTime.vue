<template><span class="statement-generation-time" data-statement-system-meta>账单生成时间：{{value?formatBusinessDateTime(value).replace(/^(\d{4})\/(\d{2})\/(\d{2})/,'$1年$2月$3日'):'未记录'}}</span></template>
<script setup>
import {formatBusinessDateTime} from '@/utils/dateTime'
defineProps({value:String})
</script>
<style scoped>.statement-generation-time{color:var(--el-text-color-secondary);font-size:12px;white-space:nowrap}@media print{.statement-generation-time{display:none!important}}</style>
